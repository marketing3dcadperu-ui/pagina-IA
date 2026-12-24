"""Voz en off gratis (edge-tts) o voz grabada por ti, con el tiempo de cada palabra."""
import asyncio
import json
import os
import re
import subprocess
from pathlib import Path

from .config import ffmpeg_bin


def palabras_de(texto):
    return re.findall(r"[\wáéíóúüñÁÉÍÓÚÜÑ]+(?:[.,][0-9]+)?", texto)


async def _edge(texto, voz, velocidad, salida_mp3):
    import edge_tts
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None
    try:
        com = edge_tts.Communicate(texto, voz, rate=velocidad, boundary="WordBoundary", proxy=proxy)
    except TypeError:  # versiones antiguas de edge-tts
        com = edge_tts.Communicate(texto, voz, rate=velocidad, proxy=proxy)
    palabras = []
    with open(salida_mp3, "wb") as f:
        async for trozo in com.stream():
            if trozo["type"] == "audio":
                f.write(trozo["data"])
            elif trozo["type"] == "WordBoundary":
                ini = trozo["offset"] / 1e7
                palabras.append({"w": trozo["text"], "s": round(ini, 3), "e": round(ini + trozo["duration"] / 1e7, 3)})
    return palabras


def generar(texto, voz, velocidad, carpeta):
    """Crea voz.mp3 y palabras.json en la carpeta del proyecto."""
    carpeta = Path(carpeta)
    mp3 = carpeta / "voz.mp3"
    palabras = asyncio.run(_edge(texto, voz, velocidad, str(mp3)))
    if not palabras:  # el servicio no mandó tiempos: los saco con Whisper
        palabras = transcribir(mp3)
    (carpeta / "palabras.json").write_text(json.dumps(palabras, ensure_ascii=False), encoding="utf-8")
    return mp3, palabras


def transcribir(audio):
    """Tiempos por palabra con Whisper (corre en tu PC, gratis). Se descarga una vez (~500 MB)."""
    import numpy as np
    try:
        from faster_whisper import WhisperModel
    except ImportError:  # en Colab se instala solo cuando usas tu propia voz
        import sys
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper"], check=True)
        from faster_whisper import WhisperModel
    pcm = subprocess.run([ffmpeg_bin(), "-loglevel", "error", "-i", str(audio), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    datos = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    modelo = WhisperModel("small", device="cpu", compute_type="int8")
    segs, _ = modelo.transcribe(datos, language="es", word_timestamps=True)
    return [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)} for s in segs for w in s.words]


def usar_grabacion(archivo, carpeta):
    """Usa tu propia voz grabada: la convierte y saca los tiempos con Whisper."""
    carpeta = Path(carpeta)
    mp3 = carpeta / "voz.mp3"
    subprocess.run([ffmpeg_bin(), "-loglevel", "error", "-y", "-i", str(archivo), "-ac", "1", "-ar", "48000", "-b:a", "192k", str(mp3)], check=True)
    palabras = transcribir(mp3)
    (carpeta / "palabras.json").write_text(json.dumps(palabras, ensure_ascii=False), encoding="utf-8")
    return mp3, palabras


def tiempos_escenas(escenas, palabras, duracion_audio):
    """Reparte las palabras de la voz entre las escenas del guion. Devuelve [(inicio, fin)] por escena."""
    cuentas = [max(len(palabras_de(e["texto"])), 1) for e in escenas]
    total = sum(cuentas)
    if not palabras:
        # sin tiempos: reparto proporcional al número de palabras
        cortes, acum = [], 0.0
        for c in cuentas:
            ini = acum
            acum += duracion_audio * c / total
            cortes.append((ini, acum))
        return cortes
    escala = len(palabras) / total  # por si la voz partió o juntó palabras (números, siglas)
    limites, acum = [], 0
    for c in cuentas:
        acum += c
        limites.append(min(round(acum * escala), len(palabras)))
    tiempos, previo = [], 0
    for i, lim in enumerate(limites):
        lim = max(lim, previo + 1) if previo < len(palabras) else previo
        ini = palabras[previo]["s"] if previo < len(palabras) else palabras[-1]["e"]
        tiempos.append([ini, None])
        previo = lim
    # cada escena empieza donde empieza su primera palabra y termina donde empieza la siguiente
    for i in range(len(tiempos)):
        tiempos[i][0] = 0.0 if i == 0 else tiempos[i][0]
        tiempos[i][1] = tiempos[i + 1][0] if i + 1 < len(tiempos) else duracion_audio
    return [(round(a, 3), round(b, 3)) for a, b in tiempos]


def cortes_de_frase(escenas, palabras):
    """Índices de palabra donde termina una frase o una escena (para no mezclar frases en un subtítulo)."""
    cortes, idx = set(), 0
    for e in escenas:
        for token in e["texto"].split():
            n = len(palabras_de(token))
            idx += n
            if n and token.endswith((".", "?", "!", ",", ":", ";")):
                cortes.add(idx - 1)
        cortes.add(idx - 1)
    if idx != len(palabras):  # la voz partió distinto las palabras: escalar
        f = len(palabras) / max(idx, 1)
        cortes = {round((c + 1) * f) - 1 for c in cortes}
    return cortes
