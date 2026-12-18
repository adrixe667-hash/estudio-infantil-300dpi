"""Gestor de cámara Windows DirectShow (cv2.CAP_DSHOW) optimizado para ASUS Vivobook 14"."""

from __future__ import annotations

import os
import threading
import time
from typing import Generator, List, Optional, Tuple

import cv2
import numpy as np

from app.processing import analyze_frame_darkness, encode_bgr_to_jpg


class DirectShowCameraManager:
    """
    Maneja la webcam integrada usando cv2.CAP_DSHOW en Windows para evitar bloqueos de
    Media Foundation. Prioriza 1920x1080 y cae automáticamente a 1280x720 si el sensor es HD 720p.
    Protegido contra carreras de apertura/cierre y lectura simultánea con cap.release().
    """

    def __init__(self, idle_timeout_sec: float = 90.0) -> None:
        self._op_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._read_lock = threading.Lock()
        self._cap: Optional[cv2.VideoCapture] = None
        self._device_index: int = 0
        self._width: int = 0
        self._height: int = 0
        self._backend: str = "CAP_DSHOW" if os.name == "nt" else "CAP_ANY"
        self._latest_frame: Optional[np.ndarray] = None
        self._frame_seq: int = 0
        self._last_access: float = 0.0
        self._idle_timeout_sec = idle_timeout_sec
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def _try_open_resolution(
        self,
        cap: cv2.VideoCapture,
        req_w: int,
        req_h: int,
    ) -> Optional[np.ndarray]:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, float(req_w))
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, float(req_h))
        cap.set(cv2.CAP_PROP_FPS, 30.0)

        frame = None
        for _ in range(5):
            ok, candidate = cap.read()
            if ok and candidate is not None and candidate.size > 0:
                frame = candidate
                break
            time.sleep(0.04)
        return frame

    def open(self, device_index: int = 0) -> dict:
        """Abre la cámara intentando 1920x1080 primero y cayendo a 1280x720 automáticamente."""
        with self._op_lock:
            with self._state_lock:
                self._last_access = time.monotonic()
                if (
                    self._running
                    and self._cap is not None
                    and self._cap.isOpened()
                    and self._device_index == device_index
                ):
                    frame_copy = self._latest_frame.copy() if self._latest_frame is not None else None
                    w, h = self._width, self._height
                else:
                    frame_copy = None
                    w, h = 0, 0

            if frame_copy is not None:
                return {
                    "active": True,
                    "device_index": device_index,
                    "width": w,
                    "height": h,
                    "backend": self._backend,
                    "darkness": analyze_frame_darkness(frame_copy),
                }

            self._close_locked()

            api_pref = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
            cap = cv2.VideoCapture(device_index, api_pref)
            if not cap.isOpened():
                cap.release()
                raise RuntimeError(
                    "No se pudo abrir la cámara vía DirectShow. Verifica que ninguna otra app "
                    "(Teams, Zoom, navegador) la esté bloqueando y revisa los permisos de Windows."
                )

            frame = self._try_open_resolution(cap, 1920, 1080)
            if frame is not None:
                actual_h, actual_w = frame.shape[:2]
                if actual_w < 1920:
                    fallback = self._try_open_resolution(cap, 1280, 720)
                    if fallback is not None:
                        frame = fallback
            else:
                frame = self._try_open_resolution(cap, 1280, 720)

            if frame is None:
                ok, default_frame = cap.read()
                if ok and default_frame is not None and default_frame.size > 0:
                    frame = default_frame

            if frame is None:
                cap.release()
                raise RuntimeError(
                    "La cámara abrió pero no entregó ningún cuadro. "
                    "Revisa el obturador físico de la ASUS Vivobook o los permisos de cámara de Windows."
                )

            actual_h, actual_w = frame.shape[:2]
            darkness = analyze_frame_darkness(frame)

            with self._state_lock:
                self._cap = cap
                self._device_index = device_index
                self._width = int(actual_w)
                self._height = int(actual_h)
                self._latest_frame = frame
                self._frame_seq = 1
                self._last_access = time.monotonic()
                self._running = True
                self._thread = threading.Thread(target=self._reader_loop, daemon=True)
                self._thread.start()

            return {
                "active": True,
                "device_index": device_index,
                "width": int(actual_w),
                "height": int(actual_h),
                "backend": self._backend,
                "darkness": darkness,
            }

    def _reader_loop(self) -> None:
        consecutive_failures = 0
        while True:
            with self._state_lock:
                if not self._running or self._cap is None:
                    break
                if (time.monotonic() - self._last_access) > self._idle_timeout_sec:
                    self._running = False
                    break
                cap = self._cap

            with self._read_lock:
                if not self._running or self._cap is not cap:
                    break
                ok, frame = cap.read()

            if ok and frame is not None and frame.size > 0:
                consecutive_failures = 0
                with self._state_lock:
                    self._latest_frame = frame
                    self._frame_seq += 1
                    self._height, self._width = frame.shape[:2]
            else:
                consecutive_failures += 1
                if consecutive_failures >= 30:
                    break
                time.sleep(0.04)

            time.sleep(0.015)

        self.close()

    def _close_locked(self) -> None:
        with self._state_lock:
            self._running = False
            thread_to_join = self._thread
            self._thread = None

        if thread_to_join is not None and thread_to_join is not threading.current_thread():
            thread_to_join.join(timeout=2.0)

        with self._read_lock:
            with self._state_lock:
                cap = self._cap
                self._cap = None
                self._latest_frame = None
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass

    def close(self) -> None:
        if threading.current_thread() is self._thread:
            # Evita deadlock si el cierre viene del propio hilo lector por inactividad
            with self._read_lock:
                with self._state_lock:
                    self._running = False
                    cap = self._cap
                    self._cap = None
                    self._latest_frame = None
                    self._thread = None
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
            return

        with self._op_lock:
            self._close_locked()

    def status(self) -> dict:
        with self._state_lock:
            active = self._running and self._cap is not None
            frame = self._latest_frame.copy() if self._latest_frame is not None else None
            w, h = self._width, self._height
            if active:
                self._last_access = time.monotonic()

        if not active or frame is None:
            return {
                "active": False,
                "width": 0,
                "height": 0,
                "backend": self._backend,
                "darkness": {"is_dark": False, "mean_luma": 0.0, "std_luma": 0.0, "warning": None},
            }

        return {
            "active": True,
            "width": w,
            "height": h,
            "backend": self._backend,
            "darkness": analyze_frame_darkness(frame),
        }

    def get_frame(self) -> Tuple[np.ndarray, int]:
        with self._state_lock:
            if not self._running or self._latest_frame is None:
                raise RuntimeError("La cámara DirectShow no está activa.")
            self._last_access = time.monotonic()
            return self._latest_frame.copy(), self._frame_seq

    def capture_burst(self, count: int = 5, interval_sec: float = 0.11) -> List[np.ndarray]:
        """Captura 5 cuadros distintos consecutivos directo desde DirectShow."""
        frames: List[np.ndarray] = []
        last_seq = -1

        for i in range(max(1, min(count, 8))):
            deadline = time.monotonic() + 1.2
            captured = None
            while time.monotonic() < deadline:
                frame, seq = self.get_frame()
                if seq != last_seq or len(frames) == 0:
                    captured = frame
                    last_seq = seq
                    break
                time.sleep(0.02)

            if captured is None:
                frame, _ = self.get_frame()
                captured = frame

            frames.append(captured)
            if i < count - 1:
                time.sleep(interval_sec)

        return frames

    def mjpeg_stream(self) -> Generator[bytes, None, None]:
        """Generador MJPEG limpio para vista previa en navegador cuando se usa DirectShow."""
        last_seq = -1
        while True:
            try:
                frame, seq = self.get_frame()
            except RuntimeError:
                break

            if seq == last_seq:
                time.sleep(0.02)
                continue

            last_seq = seq
            jpg = encode_bgr_to_jpg(frame, quality=84)
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                b"Content-Length: " + str(len(jpg)).encode("ascii") + b"\r\n\r\n" + jpg + b"\r\n"
            )
            time.sleep(0.03)


dshow_camera = DirectShowCameraManager()