"""Exportador exacto a 300 DPI para foto infantil individual y planilla 4x6" (Farmacias Guadalajara)."""

from __future__ import annotations

import io
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

from app.config import (
    CROP_MARK_COLOR,
    CROP_MARK_GAP_PX,
    CROP_MARK_LEN_PX,
    CROP_MARK_THICKNESS_PX,
    DPI,
    GRID_COLS,
    GRID_ROWS,
    INDIVIDUAL_FILENAME,
    JPEG_QUALITY,
    JPEG_SUBSAMPLING,
    MM_PER_INCH,
    PHOTO_GAP_PX,
    PHOTO_HEIGHT_PX,
    PHOTO_WIDTH_PX,
    SCALE_BAR_COLOR,
    SCALE_BAR_LABEL,
    SCALE_BAR_PX,
    SHEET_FILENAME,
    SHEET_HEIGHT_PX,
    SHEET_WIDTH_PX,
)


@dataclass(frozen=True)
class SheetLayout:
    """Geometría exacta en píxeles y milímetros de la planilla 4x6" a 300 DPI."""

    canvas_width: int
    canvas_height: int
    photo_width: int
    photo_height: int
    gap_px: int
    margin_left_px: int
    margin_right_px: int
    margin_top_px: int
    margin_bottom_px: int
    positions: Tuple[Tuple[int, int], ...]
    scale_bar_x0: int
    scale_bar_x1: int
    scale_bar_y: int

    @property
    def margin_left_mm(self) -> float:
        return round(self.margin_left_px / DPI * MM_PER_INCH, 2)

    @property
    def margin_right_mm(self) -> float:
        return round(self.margin_right_px / DPI * MM_PER_INCH, 2)

    @property
    def margin_top_mm(self) -> float:
        return round(self.margin_top_px / DPI * MM_PER_INCH, 2)

    @property
    def margin_bottom_mm(self) -> float:
        return round(self.margin_bottom_px / DPI * MM_PER_INCH, 2)

    def to_dict(self) -> dict:
        return {
            "dpi": DPI,
            "canvas_px": [self.canvas_width, self.canvas_height],
            "photo_px": [self.photo_width, self.photo_height],
            "grid": [GRID_ROWS, GRID_COLS],
            "photo_count": len(self.positions),
            "gap_px": self.gap_px,
            "gap_mm": round(self.gap_px / DPI * MM_PER_INCH, 2),
            "margins_mm": {
                "left": self.margin_left_mm,
                "right": self.margin_right_mm,
                "top": self.margin_top_mm,
                "bottom": self.margin_bottom_mm,
            },
            "scale_bar_px": self.scale_bar_x1 - self.scale_bar_x0,
            "scale_bar_cm": round((self.scale_bar_x1 - self.scale_bar_x0) / DPI * 2.54, 3),
        }


def compute_sheet_layout() -> SheetLayout:
    """Calcula la geometría centrada 2x4 con separación de 35 px y márgenes exteriores >18 mm."""
    grid_w = GRID_COLS * PHOTO_WIDTH_PX + (GRID_COLS - 1) * PHOTO_GAP_PX
    grid_h = GRID_ROWS * PHOTO_HEIGHT_PX + (GRID_ROWS - 1) * PHOTO_GAP_PX

    margin_left = (SHEET_WIDTH_PX - grid_w) // 2
    margin_right = SHEET_WIDTH_PX - grid_w - margin_left
    margin_top = (SHEET_HEIGHT_PX - grid_h) // 2
    margin_bottom = SHEET_HEIGHT_PX - grid_h - margin_top

    positions: List[Tuple[int, int]] = []
    for row in range(GRID_ROWS):
        y = margin_top + row * (PHOTO_HEIGHT_PX + PHOTO_GAP_PX)
        for col in range(GRID_COLS):
            x = margin_left + col * (PHOTO_WIDTH_PX + PHOTO_GAP_PX)
            positions.append((x, y))

    # Barra de verificación 5.0 cm exactos (591 px) ubicada en margen inferior seguro (evita bleed Kodak)
    scale_x0 = (SHEET_WIDTH_PX - SCALE_BAR_PX) // 2
    scale_x1 = scale_x0 + SCALE_BAR_PX
    bottom_of_grid = margin_top + grid_h
    scale_y = bottom_of_grid + 75  # 971 + 75 = 1046 px (13 mm sobre el borde inferior, lejos del bleed)

    return SheetLayout(
        canvas_width=SHEET_WIDTH_PX,
        canvas_height=SHEET_HEIGHT_PX,
        photo_width=PHOTO_WIDTH_PX,
        photo_height=PHOTO_HEIGHT_PX,
        gap_px=PHOTO_GAP_PX,
        margin_left_px=margin_left,
        margin_right_px=margin_right,
        margin_top_px=margin_top,
        margin_bottom_px=margin_bottom,
        positions=tuple(positions),
        scale_bar_x0=scale_x0,
        scale_bar_x1=scale_x1,
        scale_bar_y=scale_y,
    )


def _load_label_font(size_px: int) -> ImageFont.ImageFont:
    """Carga tipografía limpia del sistema Windows con respaldo local garantizado."""
    candidates = [
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "segoeui.ttf",
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf",
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "calibri.ttf",
    ]
    for font_path in candidates:
        if font_path.exists():
            try:
                return ImageFont.truetype(str(font_path), size=size_px)
            except OSError:
                continue
    return ImageFont.load_default()


def normalize_individual_photo(photo: Image.Image) -> Image.Image:
    """Asegura imagen RGB exacta de 295 x 354 px (2.5 x 3.0 cm a 300 DPI)."""
    rgb = photo.convert("RGB")
    if rgb.size != (PHOTO_WIDTH_PX, PHOTO_HEIGHT_PX):
        rgb = rgb.resize((PHOTO_WIDTH_PX, PHOTO_HEIGHT_PX), Image.Resampling.LANCZOS)
    return rgb


def _draw_photo_crop_marks(draw: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int) -> None:
    """Dibuja marcas de corte discretas (#CCCCCC) en las 4 esquinas SIN tocar ningún píxel de la foto."""
    gap = CROP_MARK_GAP_PX
    length = CROP_MARK_LEN_PX
    t = CROP_MARK_THICKNESS_PX - 1  # rectángulo inclusivo de grosor CROP_MARK_THICKNESS_PX

    right = x + w - 1
    bottom = y + h - 1

    # Esquina superior izquierda
    draw.rectangle([x - gap - length, y, x - gap - 1, y + t], fill=CROP_MARK_COLOR)
    draw.rectangle([x, y - gap - length, x + t, y - gap - 1], fill=CROP_MARK_COLOR)

    # Esquina superior derecha
    draw.rectangle([right + gap + 1, y, right + gap + length, y + t], fill=CROP_MARK_COLOR)
    draw.rectangle([right - t, y - gap - length, right, y - gap - 1], fill=CROP_MARK_COLOR)

    # Esquina inferior izquierda
    draw.rectangle([x - gap - length, bottom - t, x - gap - 1, bottom], fill=CROP_MARK_COLOR)
    draw.rectangle([x, bottom + gap + 1, x + t, bottom + gap + length], fill=CROP_MARK_COLOR)

    # Esquina inferior derecha
    draw.rectangle([right + gap + 1, bottom - t, right + gap + length, bottom], fill=CROP_MARK_COLOR)
    draw.rectangle([right - t, bottom + gap + 1, right, bottom + gap + length], fill=CROP_MARK_COLOR)


def _draw_scale_bar(draw: ImageDraw.ImageDraw, layout: SheetLayout) -> None:
    """Dibuja la barra de referencia exacta de 5.0 cm (591 px) etiquetada 'Verificar escala: 5 cm'."""
    x0 = layout.scale_bar_x0
    x1 = layout.scale_bar_x1
    y = layout.scale_bar_y

    # Línea principal horizontal: extremos exactos en x0 y x1 (distancia exacta = 591 px)
    # Extremo derecho inclusivo = x1 - 1 => longitud exacta = (x1 - 1) - x0 + 1 = 591 px
    x1_inc = x1 - 1
    draw.rectangle([x0, y, x1_inc, y + 1], fill=SCALE_BAR_COLOR)

    # Ticks verticales en los extremos exactos (0 cm y 5 cm)
    draw.rectangle([x0, y - 9, x0 + 1, y + 10], fill=SCALE_BAR_COLOR)
    draw.rectangle([x1_inc - 1, y - 9, x1_inc, y + 10], fill=SCALE_BAR_COLOR)

    # Tick central discreto a 2.5 cm (ancho de una foto infantil)
    mid_x = x0 + (SCALE_BAR_PX // 2)
    draw.rectangle([mid_x, y - 5, mid_x + 1, y + 6], fill=CROP_MARK_COLOR)

    # Etiqueta centrada debajo de la barra
    font = _load_label_font(22)
    bbox = draw.textbbox((0, 0), SCALE_BAR_LABEL, font=font)
    text_w = bbox[2] - bbox[0]
    text_x = (SHEET_WIDTH_PX - text_w) // 2
    text_y = y + 18
    draw.text((text_x, text_y), SCALE_BAR_LABEL, fill=SCALE_BAR_COLOR, font=font)


def build_sheet_image(photo: Image.Image) -> Tuple[Image.Image, SheetLayout]:
    """Construye la planilla 4x6" (1800 x 1200 px) lista para Farmacias Guadalajara."""
    tile = normalize_individual_photo(photo)
    layout = compute_sheet_layout()

    sheet = Image.new("RGB", (layout.canvas_width, layout.canvas_height), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)

    for px, py in layout.positions:
        sheet.paste(tile, (px, py))
        _draw_photo_crop_marks(draw, px, py, layout.photo_width, layout.photo_height)

    _draw_scale_bar(draw, layout)
    return sheet, layout


def encode_jpeg_300dpi(image: Image.Image) -> bytes:
    """Codifica una imagen RGB a JPEG calidad 96%, subsampling 4:4:4 y metadatos 300x300 DPI."""
    buf = io.BytesIO()
    image.convert("RGB").save(
        buf,
        format="JPEG",
        quality=JPEG_QUALITY,
        subsampling=JPEG_SUBSAMPLING,
        optimize=True,
        dpi=(DPI, DPI),
    )
    return buf.getvalue()


def export_individual_jpg(photo: Image.Image) -> bytes:
    """Genera bytes JPG de foto_infantil_individual.jpg (295 x 354 px @ 300 DPI)."""
    tile = normalize_individual_photo(photo)
    return encode_jpeg_300dpi(tile)


def export_sheet_jpg(photo: Image.Image) -> Tuple[bytes, SheetLayout]:
    """Genera bytes JPG de planilla_4x6_farmacias_guadalajara.jpg (1800 x 1200 px @ 300 DPI)."""
    sheet, layout = build_sheet_image(photo)
    return encode_jpeg_300dpi(sheet), layout


def save_exports_to_disk(individual_bytes: bytes, sheet_bytes: bytes, exports_dir: Path) -> dict:
    """Guarda copias atómicas en exports/ con reintento ante bloqueos temporales de OneDrive/Windows."""
    exports_dir.mkdir(parents=True, exist_ok=True)
    ind_path = exports_dir / INDIVIDUAL_FILENAME
    sheet_path = exports_dir / SHEET_FILENAME
    warnings: List[str] = []

    for path, payload in ((ind_path, individual_bytes), (sheet_path, sheet_bytes)):
        tmp_path = exports_dir / f".{path.stem}.{secrets.token_hex(4)}.tmp.jpg"
        try:
            tmp_path.write_bytes(payload)
            replaced = False
            last_err: OSError | None = None
            for attempt in range(4):
                try:
                    tmp_path.replace(path)
                    replaced = True
                    break
                except (PermissionError, OSError) as exc:
                    last_err = exc
                    time.sleep(0.1 * (attempt + 1))
            if not replaced:
                warnings.append(f"No se pudo sobrescribir {path.name} (archivo en uso): {last_err}")
        except OSError as exc:
            warnings.append(f"No se pudo guardar copia local de {path.name}: {exc}")
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    return {
        "individual_path": str(ind_path),
        "sheet_path": str(sheet_path),
        "disk_warning": "; ".join(warnings) if warnings else None,
    }