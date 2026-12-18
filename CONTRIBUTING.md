# Guía de contribución

¡Gracias por contribuir a **Estudio Infantil 300 DPI**!

## Principios del proyecto
1. **100% local y privado:** no se permiten APIs externas, telemetría, CDNs ni subida automática de fotos a servidores de terceros.
2. **Precisión física a 300 DPI:** cualquier cambio en `app/exporter.py` debe conservar exactas las medidas (`295 × 354 px`, `1800 × 1200 px`, separación `35 px`, márgenes `> 18 mm`, barra de escala `591 px` y marcas `#CCCCCC` sin tocar píxeles de las fotos).
3. **Compatibilidad Windows:** mantener compatibilidad con Python 3.12, `cv2.CAP_DSHOW` y arranque con `iniciar.bat`.

## Entorno local de desarrollo

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
```

## Antes de abrir un Pull Request
- Ejecuta toda la suite de pruebas (`pytest -v`) y verifica que pase al 100%.
- Agrega pruebas de regresión para cualquier corrección de bug o nueva característica.
- Confirma con `git status` que no se incluyan archivos en `exports/`, `.venv/` ni credenciales.