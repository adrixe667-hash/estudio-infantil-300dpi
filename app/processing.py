"""Procesamiento local de imagen para foto infantil (ráfaga, oscuridad, recorte 5:6, ajustes, fondo blanco)."""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.config import (
    ASPECT_RATIO,
    DARK_FRAME_MEAN_THRESHOLD,
    DARK_FRAME_STD_THRESHOLD,
    PHOTO_HEIGHT_PX,
    PHOTO_WIDTH_PX,
)
from app.segmentation import segmenter


@dataclass(frozen=True)
class EditParams:
    """Parámetros completos de encuadre y revelado fotográfico."""

    zoom: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    rotate_deg: float = 0.0
    flip_horizontal: bool = False
    temperature: float = 0.0      # -100 (frío / neutraliza amarillo) a +100 (cálido)
    brightness: float = 0.0       # -50 a +50
    contrast: float = 0.0         # -50 a +50
    sharpness: float = 15.0       # 0 a 100 (unsharp mask suave respetuoso con la piel)
    white_bg: bool = False        # Toggle fondo blanco uniforme #FFFFFF
    edge_softness: float = 0.5    # 0.0 a 1.0 suavizado fino del borde del cabello

    def clamped(self) -> "EditParams":
        return EditParams(
            zoom=float(np.clip(self.zoom, 1.0, 4.0)),
            offset_x=float(np.clip(self.offset_x, -0.5, 0.5)),
            offset_y=float(np.clip(self.offset_y, -0.5, 0.5)),
            rotate_deg=float(np.clip(self.rotate_deg, -15.0, 15.0)),
            flip_horizontal=bool(self.flip_horizontal),
            temperature=float(np.clip(self.temperature, -100.0, 100.0)),
            brightness=float(np.clip(self.brightness, -50.0, 50.0)),
            contrast=float(np.clip(self.contrast, -50.0, 50.0)),
            sharpness=float(np.clip(self.sharpness, 0.0, 100.0)),
            white_bg=bool(self.white_bg),
            edge_softness=float(np.clip(self.edge_softness, 0.0, 1.0)),
        )


def decode_image_bytes(raw: bytes) -> np.ndarray:
    """Decodifica JPG/PNG/WebP/BMP respetando orientación EXIF y devuelve array BGR uint8."""
    if not raw:
        raise ValueError("El archivo de imagen está vacío.")
    try:
        with Image.open(io.BytesIO(raw)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                white_bg = Image.new("RGB", rgba.size, (255, 255, 255))
                white_bg.paste(rgba, mask=rgba.getchannel("A"))
                rgb = white_bg
            else:
                rgb = img.convert("RGB")
            arr = np.asarray(rgb, dtype=np.uint8)
    except Image.DecompressionBombError as exc:
        raise ValueError("La imagen supera el límite seguro de resolución.") from exc
    except Exception as exc:
        raise ValueError(f"No se pudo leer la imagen: {exc}") from exc

    if arr.ndim != 3 or arr.shape[2] != 3 or arr.shape[0] < 32 or arr.shape[1] < 32:
        raise ValueError("La imagen es demasiado pequeña o tiene un formato inválido.")

    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def encode_bgr_to_jpg(bgr: np.ndarray, quality: int = 92) -> bytes:
    """Codifica un frame BGR a JPEG en memoria para vistas previas rápidas."""
    ok, encoded = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("No se pudo codificar la vista previa JPEG.")
    return encoded.tobytes()


def analyze_frame_darkness(bgr: np.ndarray) -> dict:
    """
    Detecta frames completamente negros o muy oscuros (obturador físico de privacidad de
    ASUS Vivobook, tecla Fn+F10 o permisos de cámara bloqueados en Windows).
    """
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    mean_luma = float(np.mean(gray))
    std_luma = float(np.std(gray))
    p95_luma = float(np.percentile(gray, 95))

    is_dark = (
        mean_luma < DARK_FRAME_MEAN_THRESHOLD
        or (mean_luma < 24.0 and std_luma < DARK_FRAME_STD_THRESHOLD)
        or p95_luma < 22.0
    )

    warning = None
    if is_dark:
        warning = (
            "La cámara está entregando una imagen completamente oscura. "
            "Verifica el obturador físico de privacidad sobre la lente de tu ASUS Vivobook, "
            "la tecla de cámara (F10 / Fn+F10) o los permisos en "
            "Configuración de Windows → Privacidad y seguridad → Cámara."
        )

    return {
        "is_dark": bool(is_dark),
        "mean_luma": round(mean_luma, 1),
        "std_luma": round(std_luma, 1),
        "p95_luma": round(p95_luma, 1),
        "warning": warning,
    }


def compute_sharpness_score(bgr: np.ndarray) -> float:
    """Calcula nitidez por varianza de Laplaciano enfocada en la zona central del rostro (60%)."""
    h, w = bgr.shape[:2]
    y0, y1 = int(h * 0.15), int(h * 0.85)
    x0, x1 = int(w * 0.20), int(w * 0.80)
    roi = bgr[y0:y1, x0:x1]
    if roi.size == 0:
        roi = bgr
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def select_best_burst_frame(
    frames_bgr: List[np.ndarray],
    mode: str = "sharpest",
) -> Tuple[np.ndarray, dict]:
    """
    Evalúa ráfaga de frames (tipicamente 5):
    - 'sharpest': elige el cuadro más nítido por varianza de Laplaciano.
    - 'denoise': toma el más nítido como referencia y promedia suavemente hasta los 3 más
      nítidos alineados por correlación de fase (descartando cuadros con movimiento o parpadeo)
      para reducir ruido nocturno de la webcam sin crear fantasmas.
    """
    if not frames_bgr:
        raise ValueError("La ráfaga no contiene cuadros.")

    scores = [compute_sharpness_score(frame) for frame in frames_bgr]
    ranked_indices = sorted(range(len(frames_bgr)), key=lambda i: scores[i], reverse=True)
    best_idx = ranked_indices[0]
    ref = frames_bgr[best_idx]

    merged_indices = [best_idx]
    output = ref.copy()

    if mode == "denoise" and len(frames_bgr) >= 2:
        h, w = ref.shape[:2]
        ref_gray = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY).astype(np.float32)
        # Ventana Hann para phaseCorrelate estable
        hann = cv2.createHanningWindow((w, h), cv2.CV_32F)

        candidates = [ref.astype(np.float32)]
        weights = [0.55]

        for idx in ranked_indices[1:3]:
            cand = frames_bgr[idx]
            if cand.shape != ref.shape:
                continue
            cand_gray = cv2.cvtColor(cand, cv2.COLOR_BGR2GRAY).astype(np.float32)
            (dx, dy), response = cv2.phaseCorrelate(ref_gray, cand_gray, window=hann)
            if abs(dx) > 12.0 or abs(dy) > 12.0 or response < 0.25:
                continue

            mat = np.float32([[1.0, 0.0, -dx], [0.0, 1.0, -dy]])
            aligned = cv2.warpAffine(
                cand,
                mat,
                (w, h),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            )

            # Verificar que no hubo parpadeo ni movimiento fuerte en la zona central del rostro
            y0, y1 = int(h * 0.20), int(h * 0.80)
            x0, x1 = int(w * 0.25), int(w * 0.75)
            mad = float(
                np.mean(
                    np.abs(
                        aligned[y0:y1, x0:x1].astype(np.float32)
                        - ref[y0:y1, x0:x1].astype(np.float32)
                    )
                )
            )
            if mad <= 10.5:
                candidates.append(aligned.astype(np.float32))
                weights.append(0.25 if len(candidates) == 2 else 0.20)
                merged_indices.append(idx)

        if len(candidates) > 1:
            total_w = sum(weights)
            accum = np.zeros_like(ref, dtype=np.float32)
            for frame_f, wt in zip(candidates, weights):
                accum += frame_f * (wt / total_w)
            output = np.clip(accum, 0.0, 255.0).astype(np.uint8)

    meta = {
        "frame_count": len(frames_bgr),
        "mode": mode,
        "best_index": best_idx,
        "merged_count": len(merged_indices),
        "scores": [round(s, 1) for s in scores],
        "best_score": round(scores[best_idx], 1),
    }
    return output, meta


def estimate_auto_white_balance(bgr: np.ndarray) -> float:
    """
    Estima el ajuste ideal del deslizador 'temperature' [-100, +100] para neutralizar
    dominantes amarillas de focos cálidos de interior sin enfriar en exceso la piel.
    """
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l_chan, _, b_chan = cv2.split(lab)

    # Priorizar zonas luminosas/neutras (pared, camisa, reflejos) con luma entre 95 y 242
    neutral_mask = (l_chan >= 95.0) & (l_chan <= 242.0)
    if np.count_nonzero(neutral_mask) > 200:
        b_mean = float(np.median(b_chan[neutral_mask]))
    else:
        b_mean = float(np.median(b_chan))

    # b* neutro = 128; >128 indica dominante amarilla/cálida
    cast = b_mean - 128.0
    # Compensación conservadora (80% del desvío) mapeada al rango del slider
    suggested = -cast * 2.6
    return round(float(np.clip(suggested, -85.0, 50.0)), 1)


def crop_to_5x6(
    bgr: np.ndarray,
    zoom: float = 1.0,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    rotate_deg: float = 0.0,
    flip_horizontal: bool = False,
    output_size: Optional[Tuple[int, int]] = None,
) -> np.ndarray:
    """
    Recorta la imagen respetando exactamente la proporción 5:6 (2.5 x 3.0 cm).
    Usa la misma geometría normalizada que el visor interactivo del navegador.
    """
    work = cv2.flip(bgr, 1) if flip_horizontal else bgr.copy()
    h, w = work.shape[:2]

    if abs(rotate_deg) > 0.01:
        rot_mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), rotate_deg, 1.0)
        work = cv2.warpAffine(
            work,
            rot_mat,
            (w, h),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )

    zoom = float(np.clip(zoom, 1.0, 4.0))

    if (w / h) >= ASPECT_RATIO:
        base_h = float(h)
        base_w = base_h * ASPECT_RATIO
    else:
        base_w = float(w)
        base_h = base_w / ASPECT_RATIO

    crop_w = base_w / zoom
    crop_h = base_h / zoom

    cx = w * (0.5 + float(np.clip(offset_x, -0.5, 0.5)))
    cy = h * (0.5 + float(np.clip(offset_y, -0.5, 0.5)))

    cx = float(np.clip(cx, crop_w / 2.0, w - crop_w / 2.0))
    cy = float(np.clip(cy, crop_h / 2.0, h - crop_h / 2.0))

    x0 = cx - crop_w / 2.0
    y0 = cy - crop_h / 2.0

    # Extracción subpíxel exacta usando transformación afín directa al tamaño objetivo
    if output_size is None:
        out_w = max(PHOTO_WIDTH_PX, int(round(crop_w)))
        out_h = max(PHOTO_HEIGHT_PX, int(round(crop_h)))
    else:
        out_w, out_h = output_size

    scale_x = out_w / crop_w
    scale_y = out_h / crop_h
    mat = np.float32([[scale_x, 0.0, -x0 * scale_x], [0.0, scale_y, -y0 * scale_y]])
    interp = cv2.INTER_AREA if scale_x < 1.0 else cv2.INTER_CUBIC
    cropped = cv2.warpAffine(
        work,
        mat,
        (out_w, out_h),
        flags=interp,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return cropped


def apply_photo_adjustments(
    bgr: np.ndarray,
    temperature: float = 0.0,
    brightness: float = 0.0,
    contrast: float = 0.0,
    sharpness: float = 15.0,
) -> np.ndarray:
    """
    Aplica balance de blancos (neutraliza tono amarillo interior), brillo, contraste
    y nitidez suave en luminancia con umbral para no sobreprocesar la piel.
    """
    out = bgr.astype(np.float32)

    # 1. Balance de blancos / neutralizar amarillo en espacio CIE LAB (b*) + ajuste sutil R/B
    if abs(temperature) > 0.1:
        lab = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
        l_ch, a_ch, b_ch = cv2.split(lab)
        # Atenuar cambio en blancos extremos y negros profundos para conservar neutralidad
        mid_weight = np.clip(1.0 - np.abs((l_ch - 135.0) / 155.0) ** 2, 0.25, 1.0)
        b_ch = np.clip(b_ch + (temperature * 0.26) * mid_weight, 0.0, 255.0)
        # Compensación muy ligera en a* cuando se enfría fuerte para evitar tinte verdoso en piel
        if temperature < 0:
            a_ch = np.clip(a_ch + (abs(temperature) * 0.025) * mid_weight, 0.0, 255.0)
        lab_adj = cv2.merge([l_ch, a_ch, b_ch]).astype(np.uint8)
        out = cv2.cvtColor(lab_adj, cv2.COLOR_LAB2BGR).astype(np.float32)

    # 2. Brillo (con protección suave de altas luces) y Contraste alrededor del punto medio
    if abs(brightness) > 0.1 or abs(contrast) > 0.1:
        norm = out / 255.0
        if abs(brightness) > 0.1:
            gamma = float(np.clip(1.0 - (brightness / 120.0), 0.55, 1.65))
            norm = np.power(np.clip(norm, 0.0, 1.0), gamma)
            norm = np.clip(norm + (brightness / 255.0) * 0.45, 0.0, 1.0)
        if abs(contrast) > 0.1:
            factor = 1.0 + (contrast / 100.0) * 0.9
            norm = np.clip((norm - 0.5) * factor + 0.5, 0.0, 1.0)
        out = norm * 255.0

    out_u8 = np.clip(out, 0.0, 255.0).astype(np.uint8)

    # 3. Unsharp mask suave solo en luminancia (YCrCb) con umbral blando para proteger la piel
    if sharpness > 0.5:
        ycrcb = cv2.cvtColor(out_u8, cv2.COLOR_BGR2YCrCb)
        y_ch = ycrcb[:, :, 0].astype(np.float32)
        sigma = 1.15 if min(out_u8.shape[:2]) >= 500 else 0.85
        blurred = cv2.GaussianBlur(y_ch, (0, 0), sigmaX=sigma, sigmaY=sigma)
        detail = y_ch - blurred

        # Umbral suave: ignora micro-ruido de piel (<3.5 niveles) y realza ojos/cabello/bordes
        threshold = 3.5
        soft_detail = np.sign(detail) * np.maximum(np.abs(detail) - threshold, 0.0)
        amount = (sharpness / 100.0) * 0.85
        y_sharp = np.clip(y_ch + amount * soft_detail, 0.0, 255.0).astype(np.uint8)
        ycrcb[:, :, 0] = y_sharp
        out_u8 = cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2BGR)

    return out_u8


def render_portrait(
    source_bgr: np.ndarray,
    params: EditParams,
    final_size: Tuple[int, int] = (PHOTO_WIDTH_PX, PHOTO_HEIGHT_PX),
) -> Image.Image:
    """
    Pipeline completo de revelado infantil:
    1. Recorta a proporción exacta 5:6 a 2x resolución de trabajo (590 x 708 px) para bordes limpios.
    2. Si fondo blanco está activo: segmenta localmente con suavizado fino de cabello y
       aplica los ajustes de color/luz SOLO al sujeto antes de componer sobre #FFFFFF puro.
    3. Escala limpiamente con LANCZOS al tamaño final (295 x 354 px para impresión 300 DPI).
    """
    p = params.clamped()
    work_size = (PHOTO_WIDTH_PX * 2, PHOTO_HEIGHT_PX * 2)  # 590 x 708 px

    cropped_2x = crop_to_5x6(
        source_bgr,
        zoom=p.zoom,
        offset_x=p.offset_x,
        offset_y=p.offset_y,
        rotate_deg=p.rotate_deg,
        flip_horizontal=p.flip_horizontal,
        output_size=work_size,
    )

    if p.white_bg:
        fg_clean, alpha = segmenter.compute_matte_and_decontaminated_fg(
            cropped_2x,
            edge_softness=p.edge_softness,
        )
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
            result_bgr = np.clip(fg_adjusted * alpha_3 + white_canvas * (1.0 - alpha_3), 0.0, 255.0).astype(np.uint8)
        else:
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
    return pil_img