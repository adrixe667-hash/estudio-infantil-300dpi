"""Segmentación local ligera (MediaPipe Selfie Segmentation) con suavizado fino de cabello."""

from __future__ import annotations

import threading
from typing import Optional, Tuple

import cv2
import numpy as np


def _guided_filter_gray(guide: np.ndarray, src: np.ndarray, radius: int, eps: float) -> np.ndarray:
    """Filtro guiado preservador de bordes (He et al.) en OpenCV puro — sin dependencias extra."""
    ksize = (2 * radius + 1, 2 * radius + 1)
    mean_i = cv2.boxFilter(guide, cv2.CV_32F, ksize)
    mean_p = cv2.boxFilter(src, cv2.CV_32F, ksize)
    corr_i = cv2.boxFilter(guide * guide, cv2.CV_32F, ksize)
    corr_ip = cv2.boxFilter(guide * src, cv2.CV_32F, ksize)

    var_i = corr_i - mean_i * mean_i
    cov_ip = corr_ip - mean_i * mean_p

    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i

    mean_a = cv2.boxFilter(a, cv2.CV_32F, ksize)
    mean_b = cv2.boxFilter(b, cv2.CV_32F, ksize)
    return np.clip(mean_a * guide + mean_b, 0.0, 1.0)


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    """Transición cúbica suave en el rango [edge0, edge1]."""
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class LocalPortraitSegmenter:
    """Segmentador 100% local basado en MediaPipe Selfie Segmentation (modelo incluido en el paquete)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._segmenter = None
        self._backend_name = "mediapipe_selfie"
        self._init_error: Optional[str] = None

    def _ensure_loaded(self) -> None:
        if self._segmenter is not None or self._init_error is not None:
            return
        try:
            import mediapipe as mp  # noqa: PLC0415

            self._segmenter = mp.solutions.selfie_segmentation.SelfieSegmentation(
                model_selection=0  # Modelo general de retrato (mayor detalle de cabeza y hombros)
            )
        except Exception as exc:  # pragma: no cover - fallback defensivo
            self._init_error = str(exc)

    def status(self) -> dict:
        with self._lock:
            self._ensure_loaded()
            return {
                "available": self._segmenter is not None,
                "backend": self._backend_name,
                "offline": True,
                "error": self._init_error,
            }

    def compute_matte_and_decontaminated_fg(
        self,
        bgr: np.ndarray,
        edge_softness: float = 0.5,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Devuelve (fg_bgr_decontaminated, alpha_float32) listos para componer sobre #FFFFFF.
        - Aplica Guided Filter usando el retrato en alta resolución para alinear el borde con el cabello.
        - Descontamina el halo del color de la pared en los píxeles semitransparentes del cabello.
        """
        softness = float(np.clip(edge_softness, 0.0, 1.0))

        with self._lock:
            self._ensure_loaded()
            if self._segmenter is None:
                raise RuntimeError(
                    f"No se pudo iniciar la segmentación local: {self._init_error or 'error desconocido'}"
                )
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            result = self._segmenter.process(rgb)

        raw_mask = result.segmentation_mask
        if raw_mask is None:
            alpha = np.ones(bgr.shape[:2], dtype=np.float32)
            return bgr.copy(), alpha

        alpha = raw_mask.astype(np.float32)

        # 1. Alinear el borde suave a los contornos finos del cabello con Guided Filter
        gray_guide = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        radius = max(4, int(round(min(bgr.shape[:2]) * (0.010 + 0.012 * softness))))
        eps = 0.0008 + 0.0018 * softness
        refined = _guided_filter_gray(gray_guide, alpha, radius=radius, eps=eps)

        # 2. Curva suave para eliminar manchas residuales en el fondo y mantener sólido el torso/rostro
        low_cut = 0.14 + 0.08 * (1.0 - softness)
        high_cut = 0.86 - 0.08 * (1.0 - softness)
        refined = _smoothstep(low_cut, high_cut, refined)

        # Micro-suavizado final para evitar borde de recorte duro en el cabello
        feather_sigma = 0.55 + 0.95 * softness
        if feather_sigma > 0.1:
            refined = cv2.GaussianBlur(refined, (0, 0), sigmaX=feather_sigma, sigmaY=feather_sigma)
            # Preservar núcleo 100% opaco del sujeto y fondo 100% limpio
            refined = np.where(refined < 0.015, 0.0, refined)
            refined = np.where(refined > 0.985, 1.0, refined)

        # 3. Descontaminación cromática de halo en la franja semitransparente del cabello
        bgr_f = bgr.astype(np.float32)
        solid_weight = np.clip((refined - 0.72) / 0.28, 0.0, 1.0)
        blur_sigma = max(3.0, min(bgr.shape[:2]) * 0.012)
        weighted_num = cv2.GaussianBlur(bgr_f * solid_weight[..., None], (0, 0), sigmaX=blur_sigma)
        weighted_den = cv2.GaussianBlur(solid_weight, (0, 0), sigmaX=blur_sigma)[..., None]

        fg_est = np.where(weighted_den > 1e-3, weighted_num / np.maximum(weighted_den, 1e-3), bgr_f)
        # Reemplazar suavemente el color contaminado solo en el halo exterior (0.02 < alpha < 0.88)
        edge_band = np.clip((0.88 - refined) / 0.86, 0.0, 1.0) * (refined > 0.02).astype(np.float32)
        mix = (edge_band * 0.72)[..., None]
        fg_clean = np.clip(bgr_f * (1.0 - mix) + fg_est * mix, 0.0, 255.0).astype(np.uint8)

        return fg_clean, refined.astype(np.float32)

    def close(self) -> None:
        with self._lock:
            if self._segmenter is not None:
                try:
                    self._segmenter.close()
                except Exception:
                    pass
                self._segmenter = None


segmenter = LocalPortraitSegmenter()