@echo off
setlocal
cd /d "%~dp0"

echo =========================================================
echo   Estudio Infantil 300 DPI (100%% local - ASUS Vivobook)
echo =========================================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creando entorno virtual local (.venv)...
    where py >nul 2>&1
    if %errorlevel%==0 (
        py -3.12 -m venv .venv 2>nul
        if not exist ".venv\Scripts\python.exe" (
            py -m venv .venv
        )
    ) else (
        python -m venv .venv
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: No se encontro Python 3.12 instalado en Windows.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import fastapi, cv2, PIL, mediapipe" >nul 2>&1
if not %errorlevel%==0 (
    echo [2/3] Instalando dependencias locales (solo la primera vez)...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if not %errorlevel%==0 (
        echo ERROR: Fallo la instalacion de dependencias.
        pause
        exit /b 1
    )
)

echo [3/3] Iniciando aplicacion en http://127.0.0.1:8000 ...
".venv\Scripts\python.exe" run.py
pause