"""Pruebas end-to-end del servidor FastAPI local."""

from __future__ import annotations

import io
import cv2
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

import app.main as main_mod
from app.main import app


def _make_jpg_bytes(w: int = 1280, h: int = 720, seed: int = 1) -> bytes:
    rng = np.random.default_rng(seed)
    img = np.full((h, w, 3), (170, 185, 205), dtype=np.uint8)
    cv2.ellipse(img, (w // 2, int(h * 0.45)), (130, 170), 0, 0, 360, (145, 175, 210), -1)
    noise = rng.integers(-6, 7, size=img.shape, dtype=np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    assert ok
    return buf.tobytes()


def test_full_upload_edit_and_export_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(main_mod, "EXPORTS_DIR", tmp_path)
    with TestClient(app) as client:
        r_index = client.get("/")
        assert r_index.status_code == 200
        assert "Estudio Infantil" in r_index.text

        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        health = r_health.json()
        assert health["ok"] is True
        assert health["offline"] is True
        assert health["dpi"] == 300
        assert health["segmentation"]["available"] is True

        # 1. Subir foto local
        jpg_bytes = _make_jpg_bytes()
        r_up = client.post(
            "/api/upload",
            files={"file": ("mi_retrato.jpg", jpg_bytes, "image/jpeg")},
        )
        assert r_up.status_code == 200
        sid = r_up.json()["session_id"]

        # 2. Fuente y auto balance de blancos
        r_src = client.get(f"/api/session/{sid}/source.jpg")
        assert r_src.status_code == 200
        assert r_src.headers["content-type"] == "image/jpeg"

        r_wb = client.post(f"/api/session/{sid}/auto-wb", json={})
        assert r_wb.status_code == 200
        assert -100.0 <= r_wb.json()["temperature"] <= 100.0

        # 3. Preview con ajustes y fondo blanco ON
        edit_payload = {
            "zoom": 1.25,
            "offset_x": 0.02,
            "offset_y": -0.03,
            "rotate_deg": 1.2,
            "temperature": -20.0,
            "brightness": 8.0,
            "contrast": 6.0,
            "sharpness": 20.0,
            "white_bg": True,
            "edge_softness": 0.5,
        }
        r_prev = client.post(f"/api/session/{sid}/preview", json=edit_payload)
        assert r_prev.status_code == 200
        with Image.open(io.BytesIO(r_prev.content)) as pimg:
            assert pimg.size == (590, 708)

        # 4. Preview de planilla 4x6"
        r_sprev = client.post(f"/api/session/{sid}/sheet-preview", json=edit_payload)
        assert r_sprev.status_code == 200
        with Image.open(io.BytesIO(r_sprev.content)) as spimg:
            assert spimg.size == (900, 600)

        # 5. Exportación exacta 300 DPI y descargas
        r_exp = client.post(f"/api/session/{sid}/export", json=edit_payload)
        assert r_exp.status_code == 200
        exp_data = r_exp.json()
        assert exp_data["files"]["individual"]["filename"] == "foto_infantil_individual.jpg"
        assert exp_data["files"]["sheet"]["filename"] == "planilla_4x6_farmacias_guadalajara.jpg"

        r_dl_ind = client.get(exp_data["files"]["individual"]["download_url"])
        assert r_dl_ind.status_code == 200
        assert "foto_infantil_individual.jpg" in r_dl_ind.headers["content-disposition"]
        with Image.open(io.BytesIO(r_dl_ind.content)) as img_ind:
            assert img_ind.size == (295, 354)
            assert round(img_ind.info["dpi"][0]) == 300

        r_dl_sheet = client.get(exp_data["files"]["sheet"]["download_url"])
        assert r_dl_sheet.status_code == 200
        assert "planilla_4x6_farmacias_guadalajara.jpg" in r_dl_sheet.headers["content-disposition"]
        with Image.open(io.BytesIO(r_dl_sheet.content)) as img_sheet:
            assert img_sheet.size == (1800, 1200)
            assert round(img_sheet.info["dpi"][0]) == 300


def test_burst_endpoint_handles_5_frames():
    with TestClient(app) as client:
        files = [
            ("files", (f"f{i}.jpg", _make_jpg_bytes(seed=i + 10), "image/jpeg"))
            for i in range(5)
        ]
        r = client.post(
            "/api/capture/burst",
            files=files,
            data={"mode": "denoise", "flip_horizontal": "false"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["burst"]["frame_count"] == 5
        assert len(body["burst"]["scores"]) == 5


def test_rejects_invalid_upload_extension():
    with TestClient(app) as client:
        r = client.post(
            "/api/upload",
            files={"file": ("nota.txt", b"hola mundo", "text/plain")},
        )
        assert r.status_code == 400
def test_dshow_device_index_validation():
    with TestClient(app) as client:
        r = client.post("/api/camera/dshow/start?device_index=99")
        assert r.status_code == 422