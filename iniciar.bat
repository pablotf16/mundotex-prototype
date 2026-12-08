@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Error: No se encontro el entorno virtual .venv.
    echo Ejecuta: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    exit /b 1
)

if not exist "data" mkdir data
if not exist ".env" if exist ".env.example" copy ".env.example" ".env" >nul

echo Iniciando MundoTex en http://127.0.0.1:5000 ...
start "MundoTex" /B ".venv\Scripts\python.exe" app.py > data\mundotex.log 2>&1
echo MundoTex iniciado. Para detenerlo ejecuta detener.bat
