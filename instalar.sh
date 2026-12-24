#!/usr/bin/env bash
# Mac / Linux: instalación (necesita python3 y ffmpeg: brew install python ffmpeg  /  sudo apt install python3-venv ffmpeg)
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { echo "Instala ffmpeg primero (brew install ffmpeg / sudo apt install ffmpeg)"; exit 1; }
python3 -m venv .venv && . .venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt
echo "Listo. Ahora: ./iniciar.sh"
