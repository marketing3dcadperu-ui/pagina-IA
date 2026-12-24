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
echo Abriendo Pagina IA en tu navegador (http://127.0.0.1:7860)...
echo No cierres esta ventana mientras uses la app.
python app.py
pause
