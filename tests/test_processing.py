"""Pruebas unitarias de procesamiento local: oscuridad, ráfaga Laplaciano, recorte 5:6 y balance."""

from __future__ import annotations

import cv2
import numpy as np

from app.config import PHOTO_HEIGHT_PX, PHOTO_WIDTH_PX
from app.processing import (
    analyze_frame_darkness,
    apply_photo_adjustments,
    crop_to_5x6,
    estimate_auto_white_balance,
    select_best_burst_frame,
)


def _make_textured_portrait(h: int = 720, w: int = 1280) -> np.ndarray:
    img = np.full((h, w, 3), (210, 205, 200), dtype=np.uint8)
    cv2.ellipse(img, (w // 2, int(h * 0.44)), (135, 175), 0, 0, 360, (165, 185, 215), -1)
    # Detalles finos (ojos, cejas, patrón) para varianza de Laplaciano medible
    cv2.circle(img, (w // 2 - 48, int(h * 0.40)), 14, (45, 40, 35), -1)
    cv2.circle(img, (w // 2 + 48, int(h * 0.40)), 14, (45, 40, 35), -1)
    cv2.rectangle(img, (w // 2 - 190, int(h * 0.68)), (w // 2 + 190, h), (70, 50, 40), -1)
    for y in range(int(h * 0.25), int(h * 0.70), 12):
        cv2.line(img, (w // 2 - 80, y), (w // 2 + 80, y), (95, 105, 115), 1)
    return img


def test_dark_frame_detection_flags_black_shutter_and_passes_lit_frame():
    black = np.zeros((720, 1280, 3), dtype=np.uint8)
    dark_res = analyze_frame_darkness(black)
    assert dark_res["is_dark"] is True
    assert dark_res["warning"] is not None
    assert "Vivobook" in dark_res["warning"]

    lit = _make_textured_portrait()
    lit_res = analyze_frame_darkness(lit)
    assert lit_res["is_dark"] is False
    assert lit_res["warning"] is None


def test_burst_selects_sharpest_frame_by_laplacian_variance():
    sharp = _make_textured_portrait()
    blur1 = cv2.GaussianBlur(sharp, (15, 15), 4.0)
    blur2 = cv2.GaussianBlur(sharp, (11, 11), 3.0)
    blur3 = cv2.GaussianBlur(sharp, (9, 9), 2.5)
    blur4 = cv2.GaussianBlur(sharp, (13, 13), 3.5)

    frames = [blur1, blur2, sharp, blur3, blur4]
    chosen, meta = select_best_burst_frame(frames, mode="sharpest")
    assert meta["best_index"] == 2
    assert meta["frame_count"] == 5
    assert np.array_equal(chosen, sharp)


def test_burst_denoise_reduces_sensor_noise_without_blurring():
    rng = np.random.default_rng(42)
    base = _make_textured_portrait()
    noisy_frames = []
    for _ in range(5):
        noise = rng.normal(0, 7.0, size=base.shape)
        noisy = np.clip(base.astype(np.float32) + noise, 0, 255).astype(np.uint8)
        noisy_frames.append(noisy)

    merged, meta = select_best_burst_frame(noisy_frames, mode="denoise")
    assert meta["merged_count"] >= 2

    # Error medio absoluto contra la imagen limpia debe mejorar frente a un solo cuadro ruidoso
    single_mae = float(np.mean(np.abs(noisy_frames[meta["best_index"]].astype(np.float32) - base.astype(np.float32))))
    merged_mae = float(np.mean(np.abs(merged.astype(np.float32) - base.astype(np.float32))))
    assert merged_mae < single_mae


def test_crop_5x6_aspect_ratio_flip_and_zoom():
    src = np.zeros((720, 1280, 3), dtype=np.uint8)
    src[:, :640] = (20, 20, 220)   # lado izquierdo rojo (BGR)
    src[:, 640:] = (220, 20, 20)   # lado derecho azul (BGR)

    normal = crop_to_5x6(src, zoom=1.0, flip_horizontal=False, output_size=(PHOTO_WIDTH_PX, PHOTO_HEIGHT_PX))
    flipped = crop_to_5x6(src, zoom=1.0, flip_horizontal=True, output_size=(PHOTO_WIDTH_PX, PHOTO_HEIGHT_PX))

    assert normal.shape == (354, 295, 3)
    assert flipped.shape == (354, 295, 3)
    # Normal: izquierda roja, derecha azul; Flipped: izquierda azul, derecha roja
    assert normal[100, 20, 2] > 180 and normal[100, 270, 0] > 180
    assert flipped[100, 20, 0] > 180 and flipped[100, 270, 2] > 180


def test_auto_white_balance_detects_and_neutralizes_warm_yellow_cast():
    # Imagen interior con fuerte dominante amarilla (poco azul en BGR)
    warm = np.full((354, 295, 3), (120, 195, 220), dtype=np.uint8)
    suggested_temp = estimate_auto_white_balance(warm)
    assert suggested_temp < -15.0

    before_b = float(np.mean(cv2.cvtColor(warm, cv2.COLOR_BGR2LAB)[:, :, 2]))
    cooled = apply_photo_adjustments(warm, temperature=suggested_temp, sharpness=0.0)
    after_b = float(np.mean(cv2.cvtColor(cooled, cv2.COLOR_BGR2LAB)[:, :, 2]))
    assert after_b < before_b
def test_rgba_transparent_png_composites_onto_white_not_black():
    import io
    from PIL import Image
    from app.processing import decode_image_bytes

    rgba = Image.new("RGBA", (120, 144), (0, 0, 0, 0))
    for y in range(40, 100):
        for x in range(30, 90):
            rgba.putpixel((x, y), (180, 60, 40, 255))
    buf = io.BytesIO()
    rgba.save(buf, format="PNG")

    bgr = decode_image_bytes(buf.getvalue())
    # Esquina transparente debe ser blanco (255,255,255), nunca negro (0,0,0)
    assert tuple(bgr[5, 5]) == (255, 255, 255)
    # Centro opaco conserva color (RGB 180,60,40 -> BGR 40,60,180)
    assert tuple(bgr[70, 60]) == (40, 60, 180)