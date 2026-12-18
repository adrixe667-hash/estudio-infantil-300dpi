"""Servidor FastAPI 100% local para captura, edición y exportación de foto infantil 300 DPI."""

from __future__ import annotations

import os
import secrets
import threading
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from app.camera import dshow_camera
from app.config import (
    ALLOWED_IMAGE_EXTENSIONS,
    DPI,
    EXPORTS_DIR,
    INDIVIDUAL_FILENAME,
    MAX_UPLOAD_BYTES,
    PHOTO_HEIGHT_PX,
    PHOTO_WIDTH_PX,
    SHEET_FILENAME,
    STATIC_DIR,
)
from app.exporter import (
    build_sheet_image,
    compute_sheet_layout,
    export_individual_jpg,
    export_sheet_jpg,
    save_exports_to_disk,
)
from app.processing import (
    EditParams,
    analyze_frame_darkness,
    apply_photo_adjustments,
    crop_to_5x6,
    decode_image_bytes,
    encode_bgr_to_jpg,
    estimate_auto_white_balance,
    select_best_burst_frame,
)
from app.segmentation import segmenter


class EditParamsPayload(BaseModel):
    """Parámetros validados enviados desde la interfaz local."""

    zoom: float = Field(default=1.0, ge=1.0, le=4.0)
    offset_x: float = Field(default=0.0, ge=-0.5, le=0.5)
    offset_y: float = Field(default=0.0, ge=-0.5, le=0.5)
    rotate_deg: float = Field(default=0.0, ge=-15.0, le=15.0)
    flip_horizontal: bool = False
    temperature: float = Field(default=0.0, ge=-100.0, le=100.0)
    brightness: float = Field(default=0.0, ge=-50.0, le=50.0)
    contrast: float = Field(default=0.0, ge=-50.0, le=50.0)
    sharpness: float = Field(default=15.0, ge=0.0, le=100.0)
    white_bg: bool = False
    edge_softness: float = Field(default=0.5, ge=0.0, le=1.0)

    def to_edit_params(self) -> EditParams:
        return EditParams(
            zoom=self.zoom,
            offset_x=self.offset_x,
            offset_y=self.offset_y,
            rotate_deg=self.rotate_deg,
            flip_horizontal=self.flip_horizontal,
            temperature=self.temperature,
            brightness=self.brightness,
            contrast=self.contrast,
            sharpness=self.sharpness,
            white_bg=self.white_bg,
            edge_softness=self.edge_softness,
        ).clamped()


class DirectShowBurstPayload(BaseModel):
    mode: str = Field(default="sharpest", pattern="^(sharpest|denoise)$")
    flip_horizontal: bool = False


@dataclass
class PhotoSession:
    """Sesión en memoria acotada con caché de recorte/máscara para respuesta instantánea."""

    session_id: str
    source_bgr: np.ndarray
    lock: threading.Lock = field(default_factory=threading.Lock)
    crop_cache_key: Optional[tuple] = None
    cached_crop_2x: Optional[np.ndarray] = None
    matte_cache_key: Optional[tuple] = None
    cached_fg_clean: Optional[np.ndarray] = None
    cached_alpha: Optional[np.ndarray] = None
    exported_individual: Optional[bytes] = None
    exported_sheet: Optional[bytes] = None

    def render(self, params: EditParams, final_size: Tuple[int, int]) -> Tuple[Image.Image, bool]:
        """Renderiza usando caché de recorte y máscara para sliders fluidos en tiempo real."""
        p = params.clamped()
        work_size = (PHOTO_WIDTH_PX * 2, PHOTO_HEIGHT_PX * 2)  # 590 x 708 px
        crop_key = (
            round(p.zoom, 4),
            round(p.offset_x, 4),
            round(p.offset_y, 4),
            round(p.rotate_deg, 2),
            p.flip_horizontal,
        )

        with self.lock:
            if self.crop_cache_key != crop_key or self.cached_crop_2x is None:
                self.cached_crop_2x = crop_to_5x6(
                    self.source_bgr,
                    zoom=p.zoom,
                    offset_x=p.offset_x,
                    offset_y=p.offset_y,
                    rotate_deg=p.rotate_deg,
                    flip_horizontal=p.flip_horizontal,
                    output_size=work_size,
                )
                self.crop_cache_key = crop_key
                self.matte_cache_key = None
                self.cached_fg_clean = None
                self.cached_alpha = None

            cropped_2x = self.cached_crop_2x

            if p.white_bg:
                matte_key = (crop_key, round(p.edge_softness, 3))
                if self.matte_cache_key != matte_key or self.cached_fg_clean is None or self.cached_alpha is None:
                    fg_clean, alpha = segmenter.compute_matte_and_decontaminated_fg(
                        cropped_2x,
                        edge_softness=p.edge_softness,
                    )
                    self.cached_fg_clean = fg_clean
                    self.cached_alpha = alpha
                    self.matte_cache_key = matte_key

                fg_clean = self.cached_fg_clean
                alpha = self.cached_alpha
            else:
                fg_clean = None
                alpha = None

        seg_warning = False
        if p.white_bg and fg_clean is not None and alpha is not None:
            if float(np.mean(alpha)) >= 0.025:
                fg_adjusted = apply_photo_adjustments(
                    fg_clean,
                    temperature=p.temperature,
                    brightness=p.brightness,
                    contrast=p.contrast,
                    sharpness=p.sharpness,
                ).astype(np.float32)
                white_canvas = np.full_like(fg_adjusted, 255.0)
                alpha_3 = alpha[..., None]
                result_bgr = np.clip(
                    fg_adjusted * alpha_3 + white_canvas * (1.0 - alpha_3),
                    0.0,
                    255.0,
                ).astype(np.uint8)
            else:
                seg_warning = True
                result_bgr = apply_photo_adjustments(
                    cropped_2x,
                    temperature=p.temperature,
                    brightness=p.brightness,
                    contrast=p.contrast,
                    sharpness=p.sharpness,
                )
        else:
            result_bgr = apply_photo_adjustments(
                cropped_2x,
                temperature=p.temperature,
                brightness=p.brightness,
                contrast=p.contrast,
                sharpness=p.sharpness,
            )

        rgb = cv2.cvtColor(result_bgr, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)
        if pil_img.size != final_size:
            pil_img = pil_img.resize(final_size, Image.Resampling.LANCZOS)
        return pil_img, seg_warning


class SessionStore:
    """Almacén LRU seguro en memoria (máximo 6 sesiones para cuidar la RAM)."""

    def __init__(self, max_items: int = 6) -> None:
        self._lock = threading.Lock()
        self._max_items = max_items
        self._items: "OrderedDict[str, PhotoSession]" = OrderedDict()

    def create(self, source_bgr: np.ndarray) -> PhotoSession:
        sid = secrets.token_urlsafe(12)
        session = PhotoSession(session_id=sid, source_bgr=source_bgr)
        with self._lock:
            self._items[sid] = session
            self._items.move_to_end(sid)
            while len(self._items) > self._max_items:
                self._items.popitem(last=False)
        return session

    def get(self, sid: str) -> PhotoSession:
        with self._lock:
            session = self._items.get(sid)
            if session is None:
                raise HTTPException(status_code=404, detail="Sesión de foto no encontrada. Toma o sube una foto nuevamente.")
            self._items.move_to_end(sid)
            return session


sessions = SessionStore(max_items=6)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    yield
    dshow_camera.close()
    segmenter.close()


app = FastAPI(
    title="Estudio Foto Infantil 300 DPI (Local)",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "offline": True,
        "dpi": DPI,
        "layout": compute_sheet_layout().to_dict(),
        "segmentation": segmenter.status(),
        "exports_dir": str(EXPORTS_DIR),
    }


# ---------- Cámara Windows DirectShow (cv2.CAP_DSHOW) ----------

@app.post("/api/camera/dshow/start")
def start_dshow_camera(device_index: int = Query(default=0, ge=0, le=10)) -> dict:
    try:
        return dshow_camera.open(device_index=device_index)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/camera/dshow/stop")
def stop_dshow_camera() -> dict:
    dshow_camera.close()
    return {"active": False}


@app.get("/api/camera/dshow/status")
def dshow_camera_status() -> dict:
    return dshow_camera.status()


@app.get("/api/camera/dshow/stream")
def dshow_camera_stream() -> StreamingResponse:
    if not dshow_camera.status()["active"]:
        try:
            dshow_camera.open(device_index=0)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return StreamingResponse(
        dshow_camera.mjpeg_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/camera/dshow/burst")
def dshow_camera_burst(payload: DirectShowBurstPayload) -> dict:
    try:
        frames = dshow_camera.capture_burst(count=5, interval_sec=0.11)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    best_frame, burst_meta = select_best_burst_frame(frames, mode=payload.mode)
    if payload.flip_horizontal:
        best_frame = cv2.flip(best_frame, 1)

    darkness = analyze_frame_darkness(best_frame)
    auto_temp = estimate_auto_white_balance(best_frame)
    session = sessions.create(best_frame)
    h, w = best_frame.shape[:2]

    return {
        "session_id": session.session_id,
        "width": int(w),
        "height": int(h),
        "burst": burst_meta,
        "darkness": darkness,
        "auto_temperature": auto_temp,
    }


# ---------- Captura en ráfaga desde navegador (getUserMedia) y Subida local ----------

async def _read_upload_bounded(upload: UploadFile) -> bytes:
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 25 MB.")
    if not data:
        raise HTTPException(status_code=400, detail="El archivo enviado está vacío.")
    return data


@app.post("/api/capture/burst")
async def capture_browser_burst(
    files: List[UploadFile] = File(...),
    mode: str = Form("sharpest"),
    flip_horizontal: bool = Form(False),
) -> dict:
    if not files or len(files) > 8:
        raise HTTPException(status_code=400, detail="Envía entre 1 y 8 cuadros para la ráfaga.")
    if mode not in {"sharpest", "denoise"}:
        raise HTTPException(status_code=400, detail="Modo de ráfaga inválido.")

    decoded_frames: List[np.ndarray] = []
    for item in files:
        raw = await _read_upload_bounded(item)
        try:
            decoded_frames.append(decode_image_bytes(raw))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    best_frame, burst_meta = select_best_burst_frame(decoded_frames, mode=mode)
    if flip_horizontal:
        best_frame = cv2.flip(best_frame, 1)

    darkness = analyze_frame_darkness(best_frame)
    auto_temp = estimate_auto_white_balance(best_frame)
    session = sessions.create(best_frame)
    h, w = best_frame.shape[:2]

    return {
        "session_id": session.session_id,
        "width": int(w),
        "height": int(h),
        "burst": burst_meta,
        "darkness": darkness,
        "auto_temperature": auto_temp,
    }


@app.post("/api/upload")
async def upload_local_photo(file: UploadFile = File(...)) -> dict:
    ext = Path(file.filename or "foto.jpg").suffix.lower()
    if ext and ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Formato no soportado. Usa JPG, PNG, WebP o BMP.",
        )

    raw = await _read_upload_bounded(file)
    try:
        bgr = decode_image_bytes(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Limitar resoluciones gigantes (>3600 px) preservando máxima calidad de impresión
    h, w = bgr.shape[:2]
    max_side = max(h, w)
    if max_side > 3600:
        scale = 3600.0 / max_side
        bgr = cv2.resize(bgr, (int(round(w * scale)), int(round(h * scale))), interpolation=cv2.INTER_AREA)
        h, w = bgr.shape[:2]

    darkness = analyze_frame_darkness(bgr)
    auto_temp = estimate_auto_white_balance(bgr)
    session = sessions.create(bgr)

    return {
        "session_id": session.session_id,
        "width": int(w),
        "height": int(h),
        "filename": Path(file.filename or "foto_local.jpg").name,
        "darkness": darkness,
        "auto_temperature": auto_temp,
    }


# ---------- Edición interactiva y vistas previas ----------

@app.get("/api/session/{session_id}/source.jpg")
def get_session_source(session_id: str) -> Response:
    session = sessions.get(session_id)
    src = session.source_bgr
    h, w = src.shape[:2]
    if max(h, w) > 1600:
        scale = 1600.0 / max(h, w)
        src = cv2.resize(src, (int(round(w * scale)), int(round(h * scale))), interpolation=cv2.INTER_AREA)
    return Response(
        content=encode_bgr_to_jpg(src, quality=92),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/session/{session_id}/auto-wb")
def compute_auto_wb(session_id: str, payload: EditParamsPayload) -> dict:
    session = sessions.get(session_id)
    p = payload.to_edit_params()
    cropped = crop_to_5x6(
        session.source_bgr,
        zoom=p.zoom,
        offset_x=p.offset_x,
        offset_y=p.offset_y,
        rotate_deg=p.rotate_deg,
        flip_horizontal=p.flip_horizontal,
        output_size=(PHOTO_WIDTH_PX, PHOTO_HEIGHT_PX),
    )
    return {"temperature": estimate_auto_white_balance(cropped)}


@app.post("/api/session/{session_id}/preview")
def render_preview(session_id: str, payload: EditParamsPayload) -> Response:
    session = sessions.get(session_id)
    try:
        pil_img, seg_warning = session.render(
            payload.to_edit_params(),
            final_size=(PHOTO_WIDTH_PX * 2, PHOTO_HEIGHT_PX * 2),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    bgr = cv2.cvtColor(np.asarray(pil_img, dtype=np.uint8), cv2.COLOR_RGB2BGR)
    headers = {"Cache-Control": "no-store"}
    if seg_warning:
        headers["X-Segmentation-Warning"] = "no-subject"
    return Response(
        content=encode_bgr_to_jpg(bgr, quality=92),
        media_type="image/jpeg",
        headers=headers,
    )


@app.post("/api/session/{session_id}/sheet-preview")
def render_sheet_preview(session_id: str, payload: EditParamsPayload) -> Response:
    session = sessions.get(session_id)
    try:
        individual, _ = session.render(payload.to_edit_params(), final_size=(PHOTO_WIDTH_PX, PHOTO_HEIGHT_PX))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    sheet_img, _ = build_sheet_image(individual)
    preview_sheet = sheet_img.resize((900, 600), Image.Resampling.LANCZOS)
    bgr = cv2.cvtColor(np.asarray(preview_sheet, dtype=np.uint8), cv2.COLOR_RGB2BGR)
    return Response(
        content=encode_bgr_to_jpg(bgr, quality=90),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


# ---------- Exportación exacta 300 DPI (Farmacias Guadalajara 4x6") ----------

@app.post("/api/session/{session_id}/export")
def export_files(session_id: str, payload: EditParamsPayload) -> dict:
    session = sessions.get(session_id)
    try:
        individual_img, _ = session.render(
            payload.to_edit_params(),
            final_size=(PHOTO_WIDTH_PX, PHOTO_HEIGHT_PX),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    ind_bytes = export_individual_jpg(individual_img)
    sheet_bytes, layout = export_sheet_jpg(individual_img)

    with session.lock:
        session.exported_individual = ind_bytes
        session.exported_sheet = sheet_bytes

    saved = save_exports_to_disk(ind_bytes, sheet_bytes, EXPORTS_DIR)

    return {
        "ok": True,
        "disk_warning": saved.get("disk_warning"),
        "layout": layout.to_dict(),
        "files": {
            "individual": {
                "filename": INDIVIDUAL_FILENAME,
                "width": PHOTO_WIDTH_PX,
                "height": PHOTO_HEIGHT_PX,
                "dpi": DPI,
                "bytes": len(ind_bytes),
                "download_url": f"/api/session/{session_id}/download/individual",
                "saved_path": saved["individual_path"],
            },
            "sheet": {
                "filename": SHEET_FILENAME,
                "width": layout.canvas_width,
                "height": layout.canvas_height,
                "dpi": DPI,
                "bytes": len(sheet_bytes),
                "download_url": f"/api/session/{session_id}/download/sheet",
                "saved_path": saved["sheet_path"],
            },
        },
    }


@app.get("/api/session/{session_id}/download/individual")
def download_individual(session_id: str) -> Response:
    session = sessions.get(session_id)
    with session.lock:
        payload = session.exported_individual
    if payload is None:
        raise HTTPException(status_code=400, detail="Primero genera la exportación para descargar.")
    return Response(
        content=payload,
        media_type="image/jpeg",
        headers={
            "Content-Disposition": f'attachment; filename="{INDIVIDUAL_FILENAME}"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/session/{session_id}/download/sheet")
def download_sheet(session_id: str) -> Response:
    session = sessions.get(session_id)
    with session.lock:
        payload = session.exported_sheet
    if payload is None:
        raise HTTPException(status_code=400, detail="Primero genera la exportación para descargar.")
    return Response(
        content=payload,
        media_type="image/jpeg",
        headers={
            "Content-Disposition": f'attachment; filename="{SHEET_FILENAME}"',
            "Cache-Control": "no-store",
        },
    )


@app.post("/api/exports/open-folder")
def open_exports_folder() -> dict:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(EXPORTS_DIR))  # noqa: S606 - carpeta local fija del proyecto
    return {"opened": True, "path": str(EXPORTS_DIR)}