@echo off
chcp 65001 >nul
title Pagina IA - instalacion
cd /d "%~dp0"
echo.
echo === Pagina IA: instalacion (solo la primera vez) ===
echo.
where python >nul 2>nul
if errorlevel 1 (
  echo Instalando Python 3.12...
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  echo.
  echo Cierra esta ventana y vuelve a abrir instalar.bat para continuar.
  pause
  exit /b
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo Instalando ffmpeg...
  winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
)
if not exist .venv (
  echo Creando entorno de Python...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo === Listo. Ahora abre iniciar.bat ===
echo Si ffmpeg se acaba de instalar, reinicia la PC una vez.
pause
