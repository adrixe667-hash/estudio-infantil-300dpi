"""Pruebas exactas a nivel píxel y metadatos 300 DPI para Farmacias Guadalajara (4x6")."""

from __future__ import annotations

import io
import numpy as np
from PIL import Image

from app.config import (
    CROP_MARK_COLOR,
    CROP_MARK_GAP_PX,
    DPI,
    PHOTO_GAP_PX,
    PHOTO_HEIGHT_PX,
    PHOTO_WIDTH_PX,
    SCALE_BAR_PX,
    SHEET_HEIGHT_PX,
    SHEET_WIDTH_PX,
)
from app.exporter import (
    build_sheet_image,
    compute_sheet_layout,
    export_individual_jpg,
    export_sheet_jpg,
)


def _make_distinct_photo(color=(30, 90, 160)) -> Image.Image:
    return Image.new("RGB", (PHOTO_WIDTH_PX, PHOTO_HEIGHT_PX), color)


def test_layout_margins_exceed_18mm_and_gaps_are_35px():
    layout = compute_sheet_layout()
    assert len(layout.positions) == 8
    assert layout.canvas_width == SHEET_WIDTH_PX == 1800
    assert layout.canvas_height == SHEET_HEIGHT_PX == 1200
    assert layout.gap_px == PHOTO_GAP_PX == 35

    # Márgenes blancos amplios (>18 mm) contra recorte automático Kodak
    assert layout.margin_left_mm > 18.0
    assert layout.margin_right_mm > 18.0
    assert layout.margin_top_mm > 18.0
    assert layout.margin_bottom_mm > 18.0

    # Separación horizontal exacta de 35 px entre columnas
    row0 = layout.positions[:4]
    for i in range(3):
        gap_x = row0[i + 1][0] - (row0[i][0] + PHOTO_WIDTH_PX)
        assert gap_x == 35

    # Separación vertical exacta de 35 px entre filas
    gap_y = layout.positions[4][1] - (layout.positions[0][1] + PHOTO_HEIGHT_PX)
    assert gap_y == 35


def test_crop_marks_are_exact_cccccc_and_never_touch_photos():
    photo_color = (24, 110, 195)
    sheet, layout = build_sheet_image(_make_distinct_photo(photo_color))
    arr = np.asarray(sheet)

    for px, py in layout.positions:
        # 1. Ningún píxel dentro del área exacta de la foto fue tocado por marcas de corte
        tile_region = arr[py : py + PHOTO_HEIGHT_PX, px : px + PHOTO_WIDTH_PX]
        assert np.all(tile_region == np.array(photo_color, dtype=np.uint8))

        # 2. Buffer blanco de 5 px libre alrededor de las esquinas (sin tocar imagen)
        assert tuple(arr[py, px - 1]) == (255, 255, 255)
        assert tuple(arr[py - 1, px]) == (255, 255, 255)
        assert tuple(arr[py, px + PHOTO_WIDTH_PX]) == (255, 255, 255)
        assert tuple(arr[py + PHOTO_HEIGHT_PX, px]) == (255, 255, 255)

        # 3. Marcas presentes exactamente en #CCCCCC fuera del buffer
        mark_left_x = px - CROP_MARK_GAP_PX - 2
        mark_top_y = py - CROP_MARK_GAP_PX - 2
        assert tuple(arr[py, mark_left_x]) == CROP_MARK_COLOR
        assert tuple(arr[mark_top_y, px]) == CROP_MARK_COLOR


def test_scale_bar_is_exact_591_pixels():
    sheet, layout = build_sheet_image(_make_distinct_photo())
    arr = np.asarray(sheet)

    # En la fila horizontal principal de la barra, los píxeles no blancos miden exactamente 591 px
    row_pixels = arr[layout.scale_bar_y]
    non_white = np.where(np.any(row_pixels < 250, axis=1))[0]
    assert len(non_white) == SCALE_BAR_PX == 591
    assert (non_white[-1] - non_white[0] + 1) == 591


def test_exported_jpgs_have_exact_dimensions_and_300dpi_metadata():
    photo = _make_distinct_photo()
    ind_bytes = export_individual_jpg(photo)
    sheet_bytes, _ = export_sheet_jpg(photo)

    with Image.open(io.BytesIO(ind_bytes)) as ind_img:
        assert ind_img.format == "JPEG"
        assert ind_img.size == (295, 354)
        dpi = ind_img.info.get("dpi")
        assert dpi is not None
        assert round(dpi[0]) == DPI and round(dpi[1]) == DPI

    with Image.open(io.BytesIO(sheet_bytes)) as sheet_img:
        assert sheet_img.format == "JPEG"
        assert sheet_img.size == (1800, 1200)
        dpi = sheet_img.info.get("dpi")
        assert dpi is not None
        assert round(dpi[0]) == DPI and round(dpi[1]) == DPI