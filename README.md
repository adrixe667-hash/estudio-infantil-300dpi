# Estudio Infantil 300 DPI

[![CI](https://github.com/adrixe667-hash/estudio-infantil-300dpi/actions/workflows/ci.yml/badge.svg)](https://github.com/adrixe667-hash/estudio-infantil-300dpi/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-100%25%20Local-009688?logo=fastapi&logoColor=white)
![Offline](https://img.shields.io/badge/Privacidad-100%25%20Offline-2FA36B)
![License: MIT](https://img.shields.io/badge/Licencia-MIT-blue.svg)

Aplicación **100% local** (sin APIs externas, sin nube y sin CDNs) optimizada para Windows en laptops **ASUS Vivobook 14"** que permite tomarte una **foto tamaño infantil mexicana (`2.5 × 3.0 cm`)** con la webcam integrada —o cargar una foto local— y exportar automáticamente los archivos JPG a **300 DPI exactos** listos para imprimir en kioscos Kodak de **Farmacias Guadalajara** (4×6 pulgadas) o centros de impresión digital como **Impresto**.

---

## Características principales

### 1. Captura optimizada para ASUS Vivobook 14" (Windows)
- **Resolución inteligente:** intenta `1920 × 1080` primero y cae automáticamente a `1280 × 720` en sensores HD 720p.
- **Doble motor de cámara:** captura en navegador (`getUserMedia`) y motor alterno **OpenCV DirectShow (`cv2.CAP_DSHOW`)** para evitar bloqueos de Media Foundation en Windows.
- **Detector de imagen oscura / obturador físico:** analiza luminancia en vivo y muestra diagnóstico específico (obturador físico sobre la lente, tecla `F10 / Fn+F10` y permisos de cámara en Windows).
- **Modo Luz de relleno (Screen Ring-Light):** atajo `L` — convierte la pantalla en blanco puro (`#FFFFFF`) con soporte de pantalla completa para iluminar el rostro de frente sin sombras duras de noche.
- **Guía visual en vivo `5:6`:** marco proporcional `2.5 × 3.0 cm`, silueta de cabeza/hombros y línea guía horizontal de ojos.
- **Temporizador (`0 s / 3 s / 5 s`):** 3 segundos por defecto para alejarte 50–70 cm y evitar distorsión gran angular.
- **Orientación real sin efecto espejo:** vista previa tipo espejo opcional para alinearte cómodamente, guardando la foto final horizontalmente correcta por defecto.
- **Ráfaga de 5 cuadros:** evalúa nitidez por **varianza de Laplaciano** para elegir el cuadro más nítido o fusiona los 3 mejores cuadros alineados (correlación de fase) para reducir ruido nocturno sin fantasmas.
- **Subida de foto local:** soporta `JPG`, `PNG` (incluye transparencia `RGBA` sobre blanco), `WebP` y `BMP` con corrección automática de orientación EXIF.

### 2. Encuadre y revelado en tiempo real (`2.5 × 3.0 cm`)
- **Recorte manual interactivo bloqueado a `5:6`:** arrastre con mouse/touch, rueda para zoom (`1.0×` – `4.0×`), nivelación de inclinación (`-10°` a `+10°`) y volteo horizontal.
- **Ajustes rápidos:**
  - **Balance de blancos** con botón **Auto neutralizar amarillo** (corrige focos cálidos de interior en espacio CIE LAB).
  - **Brillo**, **Contraste** y **Nitidez suave** (Unsharp Mask solo en luminancia con umbral blando que protege la piel).
- **Fondo blanco uniforme (`#FFFFFF`) opcional (ON/OFF):** segmentación local ligera con **MediaPipe Selfie Segmentation**, refinamiento por **Guided Filter** y descontaminación de halo cromático en los bordes del cabello. Apagado conserva tu pared real; encendido garantiza fondo `#FFFFFF` puro incluso tras ajustar balance de blancos o brillo.

### 3. Exportación exacta a 300 DPI (calidad 96%, submuestreo 4:4:4)

| Archivo generado | Dimensiones | Tamaño físico (300 DPI) | Especificaciones clave |
|---|---|---|---|
| `foto_infantil_individual.jpg` | `295 × 354 px` | `2.50 × 3.00 cm` | Relación exacta `5:6`, metadatos `300 × 300 DPI` |
| `planilla_4x6_farmacias_guadalajara.jpg` | `1800 × 1200 px` | `15.24 × 10.16 cm` (`6 × 4"`) | 8 fotos (`2 × 4`), separación `35 px` (`~3.0 mm`), márgenes blancos `21.8 mm` lat / `19.3 mm` vert (`> 18 mm` contra bleed Kodak), marcas de corte `#CCCCCC` sin tocar la foto y barra inferior exacta de **`591 px` (`5.0 cm`)** etiquetada `"Verificar escala: 5 cm"` |

Los archivos se descargan desde el navegador y además se guardan atómicamente en `exports/` (ignorada por Git para proteger tu privacidad).

---

## Arranque rápido en Windows (1 clic)

### Requisitos
- **Windows 10 / 11 (64-bit)**
- **Python 3.12** instalado (`py -3.12` o `python` en PATH)

### Opción A — Doble clic en `iniciar.bat`
Haz doble clic en **`iniciar.bat`**. El script:
1. Crea `.venv` automáticamente con Python 3.12 si no existe.
2. Instala las dependencias de `requirements.txt` la primera vez.
3. Arranca el servidor local en `http://127.0.0.1:8000` y abre el navegador.

### Opción B — Terminal (PowerShell)
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

---

## Cómo imprimir con escala exacta

### Farmacias Guadalajara (kiosco Kodak 4×6")
1. Lleva `planilla_4x6_farmacias_guadalajara.jpg` en memoria USB o celular.
2. Selecciona impresión **4×6 pulgadas (10×15 cm)** en modo **Sin recorte / Tamaño real**.
3. Al recibirla, mide con una regla la barra inferior **"Verificar escala: 5 cm"**: si mide `5.0 cm` exactos, cada foto mide exactamente `2.5 × 3.0 cm`.

### Centros de impresión digital (ej. Impresto)
1. Envía `planilla_4x6_farmacias_guadalajara.jpg` (300 DPI).
2. Pide impresión en **papel fotográfico** o **couché brillante 250 g** al **100% de tamaño real (sin ajustar a la página)**.
3. Verifica la barra de `5.0 cm` con regla antes de recortar por las marcas grises `#CCCCCC`.

---

## Atajos de teclado
- `L`: activar / desactivar **Luz de relleno (`#FFFFFF`)**
- `Espacio`: disparar temporizador y ráfaga de 5 cuadros (en paso Captura)
- `Esc`: salir del modo Luz de relleno

---

## Estructura del proyecto

```text
estudio-infantil-300dpi/
├── iniciar.bat               # Lanzador de 1 clic para Windows
├── run.py                    # Arranque local en 127.0.0.1 con apertura automática del navegador
├── requirements.txt          # Dependencias locales (FastAPI, OpenCV, MediaPipe, Pillow)
├── pyproject.toml            # Configuración de pytest
├── app/
│   ├── config.py             # Constantes exactas a 300 DPI y límites de seguridad
│   ├── camera.py             # Gestor DirectShow (cv2.CAP_DSHOW) thread-safe 1080p -> 720p
│   ├── processing.py         # Oscuridad, ráfaga Laplaciano/anti-ruido, recorte 5:6 y ajustes
│   ├── segmentation.py       # MediaPipe Selfie Segmentation + Guided Filter + descontaminación
│   ├── exporter.py           # Generador JPG 96% 300 DPI individual y planilla 4x6"
│   └── main.py               # API FastAPI local y sesiones acotadas LRU en memoria
├── static/
│   ├── index.html            # Interfaz offline sin CDNs
│   ├── styles.css            # Tema cuarto oscuro + modo Luz de relleno #FFFFFF
│   └── app.js                # Controlador getUserMedia/DirectShow y editor 5:6 interactivo
├── tests/                    # 17 pruebas unitarias e integración (geometría, DPI, API)
└── .github/workflows/ci.yml  # Integración continua con pytest en Python 3.12
```

## Endpoints locales principales

| Método | Ruta | Función |
|---|---|---|
| `GET` | `/api/health` | Estado offline, geometría 300 DPI y estado de segmentación |
| `POST` | `/api/camera/dshow/start` / `stop` | Abre/cierra webcam por DirectShow (`cv2.CAP_DSHOW`) |
| `GET` | `/api/camera/dshow/stream` | Vista previa MJPEG DirectShow |
| `POST` | `/api/camera/dshow/burst` | Ráfaga de 5 cuadros desde DirectShow |
| `POST` | `/api/capture/burst` | Procesa ráfaga de 5 cuadros enviados desde `getUserMedia` |
| `POST` | `/api/upload` | Sube foto local (`JPG/PNG/WebP/BMP`, máx. 25 MB) |
| `POST` | `/api/session/{id}/preview` | Vista previa en tiempo real (`590 × 708 px`) |
| `POST` | `/api/session/{id}/export` | Genera y guarda ambos JPG exactos a `300 DPI` |
| `GET` | `/api/session/{id}/download/{individual\|sheet}` | Descarga directa con metadatos `300 × 300 DPI` |

---

## Pruebas automatizadas

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Verifica píxel por píxel: dimensiones exactas `295 × 354` y `1800 × 1200`, metadatos `300 × 300 DPI`, márgenes `> 18 mm`, separación `35 px`, marcas `#CCCCCC` sin tocar ninguna foto, barra exacta de `591 px`, selección de ráfaga Laplaciano, reducción de ruido, detección de obturador oscuro, transparencia `RGBA` y pureza `#FFFFFF`.

## Privacidad y licencia
- El servidor escucha únicamente en `127.0.0.1` (localhost) y no envía ningún dato ni imagen a internet.
- Publicado bajo licencia [MIT](LICENSE).