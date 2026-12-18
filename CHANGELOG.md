# Changelog

Todos los cambios relevantes de este proyecto se documentan aquí siguiendo [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [1.0.0] - 2026-12-18

### Agregado
- Aplicación web 100% local con FastAPI + interfaz HTML/CSS/JS sin dependencias externas ni CDN.
- Arranque en un clic para Windows mediante `iniciar.bat` y `run.py` (crea `.venv` con Python 3.12 e instala `requirements.txt`).
- Captura optimizada para webcam de ASUS Vivobook 14" (Windows):
  - Prioridad `1920 × 1080` con respaldo automático a `1280 × 720`.
  - Soporte dual: navegador (`getUserMedia`) y motor alterno OpenCV DirectShow (`cv2.CAP_DSHOW`).
  - Detección automática de cuadros oscuros / obturador físico de privacidad.
  - Modo **Luz de relleno** (Screen Ring-Light `#FFFFFF`, atajo `L`) con opción de pantalla completa.
  - Guía visual en vivo `5:6` (`2.5 × 3.0 cm`) con silueta de cabeza/hombros y línea de ojos.
  - Temporizador (`0 s / 3 s / 5 s`), guardado horizontalmente correcto sin espejo y ráfaga de 5 cuadros (más nítido por varianza de Laplaciano o fusión anti-ruido alineada).
  - Carga alterna de foto local (`JPG / PNG / WebP / BMP`) con rotación EXIF automática.
- Editor interactivo bloqueado a proporción `5:6` (arrastre, zoom, nivelación, volteo) con balance de blancos + botón *Auto neutralizar amarillo*, brillo, contraste, nitidez suave segura para piel y fondo blanco uniforme (`#FFFFFF`) 100% local con MediaPipe Selfie Segmentation, filtro guiado y descontaminación cromática en bordes de cabello.
- Exportador exacto a **300 DPI** (JPG calidad 96%, submuestreo 4:4:4):
  - `foto_infantil_individual.jpg` (`295 × 354 px` = `2.5 × 3.0 cm`).
  - `planilla_4x6_farmacias_guadalajara.jpg` (`1800 × 1200 px` = `6 × 4"`, 8 fotos en cuadrícula `2 × 4`, separación `35 px`, márgenes `> 19 mm`, marcas de corte `#CCCCCC` sin tocar la imagen y barra inferior exacta de `591 px` = `5.0 cm`).
- Suite de 17 pruebas automatizadas (`pytest`) cubriendo geometría píxel a píxel, metadatos 300 DPI, procesamiento, segmentación y endpoints HTTP.

### Corregido y endurecido
- Sincronización segura de hilos (`_op_lock`, `_state_lock`, `_read_lock`) en `DirectShowCameraManager` para evitar carreras entre `cap.read()` y `cap.release()` en Windows.
- Guardado atómico con nombres temporales únicos y reintentos en `exports/` ante bloqueos transitorios de OneDrive o Visor de Fotos de Windows.
- Composición automática sobre `#FFFFFF` para imágenes PNG/WebP con canal alfa transparente y resguardo ante `DecompressionBombError`.
- Cancelación de inicializaciones obsoletas al alternar rápido entre motores de cámara en el cliente (`cameraOpId`).