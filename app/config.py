"""Configuración exacta (300 DPI) para foto infantil y planilla 4x6" Farmacias Guadalajara."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
MODELS_DIR = BASE_DIR / "models"
EXPORTS_DIR = BASE_DIR / "exports"

# Especificaciones físicas y de impresión (300 DPI exactos)
DPI = 300
MM_PER_INCH = 25.4
CM_PER_INCH = 2.54

# Foto infantil mexicana: 2.5 x 3.0 cm exactos a 300 DPI (proporción 5:6)
PHOTO_WIDTH_CM = 2.5
PHOTO_HEIGHT_CM = 3.0
PHOTO_WIDTH_PX = 295   # round(2.5 / 2.54 * 300) = 295 (5 * 59)
PHOTO_HEIGHT_PX = 354  # round(3.0 / 2.54 * 300) = 354 (6 * 59)
ASPECT_RATIO = PHOTO_WIDTH_PX / PHOTO_HEIGHT_PX  # 5 / 6 = 0.833333...

# Lienzo 4x6 pulgadas horizontal (6 x 4 in = 15.24 x 10.16 cm a 300 DPI)
SHEET_WIDTH_PX = 1800
SHEET_HEIGHT_PX = 1200

# Cuadrícula centrada: 2 filas x 4 columnas = 8 fotos, separación 3 mm (35 px)
GRID_ROWS = 2
GRID_COLS = 4
PHOTO_GAP_PX = 35  # 35 / 300 * 25.4 = 2.963 mm (~3 mm)

# Marcas de corte discretas (#CCCCCC) sin tocar la imagen
CROP_MARK_COLOR = (204, 204, 204)
CROP_MARK_GAP_PX = 5
CROP_MARK_LEN_PX = 11
CROP_MARK_THICKNESS_PX = 2

# Línea de referencia exacta de 5.0 cm (591 px a 300 DPI)
SCALE_BAR_CM = 5.0
SCALE_BAR_PX = 591  # round(5.0 / 2.54 * 300) = 591
SCALE_BAR_LABEL = "Verificar escala: 5 cm"
SCALE_BAR_COLOR = (122, 122, 122)

# Exportación JPEG de alta calidad con metadatos 300x300 DPI
JPEG_QUALITY = 96
JPEG_SUBSAMPLING = 0  # 4:4:4 sin submuestreo cromático

# Nombres exactos de archivos exportados
INDIVIDUAL_FILENAME = "foto_infantil_individual.jpg"
SHEET_FILENAME = "planilla_4x6_farmacias_guadalajara.jpg"

# Detección de frame oscuro / obturador físico ASUS Vivobook
DARK_FRAME_MEAN_THRESHOLD = 16.0
DARK_FRAME_STD_THRESHOLD = 7.0

# Seguridad de carga
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}