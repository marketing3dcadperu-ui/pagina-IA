@echo off
chcp 65001 >nul
title Pagina IA - instalacion
cd /d "%~dp0"
echo.
echo === Pagina IA: instalacion (solo la primera vez) ===
echo.
python --version >nul 2>nul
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
echo Creando el acceso directo "Pagina IA" en tu escritorio...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut(\"$d\Pagina IA.lnk\"); $s.TargetPath='%~dp0iniciar.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0icono.ico'; $s.WindowStyle=7; $s.Save()"
echo.
echo === Listo. Abre "Pagina IA" desde tu escritorio ===
echo Si ffmpeg se acaba de instalar, reinicia la PC una vez.
pause
