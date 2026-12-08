@echo off
setlocal
cd /d "%~dp0"

echo Deteniendo MundoTex...
wmic process where "name='python.exe' and commandline like '%%app.py%%'" call terminate >nul 2>&1
echo Listo.
