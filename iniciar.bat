@echo off
chcp 65001 >nul
title Pagina IA
cd /d "%~dp0"
if not exist .venv (
  echo Primero ejecuta instalar.bat
  pause
  exit /b
)
call .venv\Scripts\activate.bat
echo Abriendo Pagina IA... (cierra esta ventana para apagar la app)
python app.py
pause
