"""Pruebas de segmentación local offline, pureza #FFFFFF y resguardo cuando no hay rostro."""

from __future__ import annotations

from unittest.mock import patch
import numpy as np

from app.processing import EditParams, render_portrait
from app.segmentation import segmenter


def test_segmenter_is_available_offline():
    status = segmenter.status()
    assert status["available"] is True
    assert status["offline"] is True


def test_white_bg_stays_pure_ffffff_even_with_strong_color_adjustments():
    bgr = np.full((708, 590, 3), (55, 65, 80), dtype=np.uint8)
    bgr[220:700, 140:450] = (140, 165, 200)

    # Máscara realista de sujeto en el centro y fondo en las esquinas
    synthetic_alpha = np.zeros((708, 590), dtype=np.float32)
    synthetic_alpha[220:700, 140:450] = 1.0

    with patch.object(
        segmenter,
        "compute_matte_and_decontaminated_fg",
        return_value=(bgr.copy(), synthetic_alpha),
    ):
        rendered = render_portrait(
            bgr,
            EditParams(white_bg=True, temperature=-70.0, brightness=-25.0, sharpness=25.0),
        )

    assert rendered.size == (295, 354)
    arr = np.asarray(rendered)
    # Esquinas (fondo) deben permanecer blanco puro #FFFFFF (255,255,255) sin tinte azul ni gris
    assert tuple(arr[4, 4]) == (255, 255, 255)
    assert tuple(arr[4, 290]) == (255, 255, 255)
    # Sujeto central debe permanecer visible (no borrado a blanco)
    assert arr[200, 147].mean() < 230.0


def test_segmenter_runs_locally_and_guards_empty_mask():
    bgr = np.full((720, 1280, 3), (60, 80, 110), dtype=np.uint8)
    fg_clean, alpha = segmenter.compute_matte_and_decontaminated_fg(bgr, edge_softness=0.5)
    assert fg_clean.shape == bgr.shape
    assert alpha.shape == bgr.shape[:2]
    assert alpha.dtype == np.float32
    assert float(alpha.min()) >= 0.0 and float(alpha.max()) <= 1.0

    # Si no hay rostro en la imagen, no se devuelve una foto completamente en blanco
    rendered = render_portrait(bgr, EditParams(white_bg=True))
    assert np.asarray(rendered).mean() < 200.0