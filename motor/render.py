"""Arma el video final con ffmpeg: tomas, transiciones, etiquetas, subtítulos, voz, música y efectos."""
import json
import re
import shutil
import subprocess
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

from . import graficos, voz
from .config import (ALTO, ANCHO, FPS, FUENTES, MUSICA, PROYECTOS, SONIDO_TRANSICION, SONIDOS, TRANSICIONES,
                     TRANSICIONES_XFADE, ffmpeg_bin, ffprobe_bin)

COLA = 0.5          # segundos extra de cada toma para que entren las transiciones
CIERRE_EXTRA = 1.8  # segundos de tarjeta después de que termina la voz
SR = 48000


def _ff(args, cwd=None):
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y"] + args, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg falló:\n" + r.stderr[-2000:])


def _duracion(ruta):
    out = subprocess.run([ffprobe_bin(), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


_ZSCALE = None


def _hay_zscale():
    global _ZSCALE
    if _ZSCALE is None:
        out = subprocess.run([ffmpeg_bin(), "-hide_banner", "-filters"], capture_output=True, text=True).stdout
        _ZSCALE = " zscale " in out
    return _ZSCALE


def _filtro_hdr():
    if _hay_zscale():
        return ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
                "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")
    return "colorspace=all=bt709:iall=bt2020:fast=1,format=yuv420p,"


def carpeta_proyecto(titulo):
    nombre = re.sub(r"[^a-z0-9]+", "-", titulo.lower()).strip("-")[:40] or "video"
    c = PROYECTOS / f"{datetime.now():%Y%m%d-%H%M}-{nombre}"
    c.mkdir(parents=True, exist_ok=True)
    return c


# ---------- tomas ----------

def _toma_video(clip, desde, dur, salida, gancho, rapido):
    total = dur + COLA
    disponible = max(clip["duracion"] - desde, 0.3)
    factor = 1.0 if disponible >= total else min(total / disponible, 2.5)  # cámara lenta si el clip es corto
    hdr = _filtro_hdr() if clip.get("hdr") else ""
    if gancho:
        # golpe de zoom con temblor al inicio (gancho)
        vf = (f"{hdr}setpts={factor:.4f}*PTS,scale=1458:2592:force_original_aspect_ratio=increase,crop=1458:2592,fps={FPS},"
              "zoompan=z='if(lt(on,15),1.4-0.4*(1-pow(1-on/15,3)),1+0.04*(on-15)/177)':"
              "x='iw/2-(iw/zoom/2)+if(lt(on,10),14*sin(on*2.2),0)':y='ih/2-(ih/zoom/2)+if(lt(on,10),10*cos(on*2.6),0)':"
              f"d=1:s={ANCHO}x{ALTO}:fps={FPS},tpad=stop_mode=clone:stop_duration=3")
    else:
        vf = (f"{hdr}setpts={factor:.4f}*PTS,scale={ANCHO}:{ALTO}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={ANCHO}:{ALTO},fps={FPS},tpad=stop_mode=clone:stop_duration=3")
    _ff(["-ss", f"{desde:.3f}", "-i", clip["archivo"], "-vf", vf,
         "-frames:v", str(round(total * FPS)), "-c:v", "libx264", "-preset", "ultrafast" if rapido else "veryfast",
         "-crf", "18", "-pix_fmt", "yuv420p", "-an", str(salida)])
    # sonido ambiente de la toma (solo si no se ralentizó)
    amb = Path(str(salida).replace(".mp4", "_amb.wav"))
    if clip.get("tiene_audio") and factor == 1.0:
        _ff(["-ss", f"{desde:.3f}", "-i", clip["archivo"], "-t", f"{dur:.3f}", "-vn", "-ac", "2", "-ar", str(SR),
             "-af", f"apad=whole_dur={dur:.3f}", str(amb)])
    else:
        _ff(["-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=stereo", "-t", f"{dur:.3f}", str(amb)])
    return amb


def _toma_imagen(imagen, dur, salida, zoom, rapido):
    total = dur + COLA
    n = round(total * FPS)
    if zoom:
        vf = (f"scale=1296:2304:force_original_aspect_ratio=increase,crop=1296:2304,"
              f"zoompan=z='1+0.10*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={ANCHO}x{ALTO}:fps={FPS}")
    else:
        vf = f"scale={ANCHO}:{ALTO}:force_original_aspect_ratio=increase,crop={ANCHO}:{ALTO},fps={FPS}"
    _ff(["-loop", "1", "-i", str(imagen), "-vf", vf, "-frames:v", str(n), "-c:v", "libx264",
         "-preset", "ultrafast" if rapido else "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(salida)])
    amb = Path(str(salida).replace(".mp4", "_amb.wav"))
    _ff(["-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=stereo", "-t", f"{dur:.3f}", str(amb)])
    return amb


# ---------- efectos de sonido (mezcla en numpy: un solo archivo) ----------

def _leer_wav(ruta):
    pcm = subprocess.run([ffmpeg_bin(), "-loglevel", "error", "-i", str(ruta), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.float32).reshape(-1, 2)


def _mezclar_sfx(eventos, duracion, salida):
    pista = np.zeros((int(duracion * SR) + SR, 2), np.float32)
    cache = {}
    for nombre, t, vol in eventos:
        ruta = SONIDOS / f"{nombre}.wav"
        if not ruta.exists() or t >= duracion:
            continue
        if nombre not in cache:
            cache[nombre] = _leer_wav(ruta)
        s = cache[nombre] * vol
        i = max(int(t * SR), 0)
        j = min(i + len(s), len(pista))
        pista[i:j] += s[: j - i]
    pista = np.clip(pista[: int(duracion * SR)], -1, 1)
    with wave.open(str(salida), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((pista * 32767).astype(np.int16).tobytes())


# ---------- render principal ----------

def renderizar(plan, clips, marca, carpeta, voz_archivo=None, voz_nombre=None, rapido=False, avisar=print):
    carpeta = Path(carpeta)
    tmp = carpeta / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    (carpeta / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    ids = {c["id"]: c for c in clips}
    escenas = plan["escenas"]

    # 1. voz
    texto = " ".join(e["texto"] for e in escenas)
    if voz_archivo:
        avisar("Transcribiendo tu voz con Whisper…")
        mp3, palabras = voz.usar_grabacion(voz_archivo, carpeta)
    else:
        avisar("Generando la voz en off…")
        mp3, palabras = voz.generar(texto, voz_nombre or marca.get("voz", "es-PE-AlexNeural"), marca.get("velocidad_voz", "+0%"), carpeta)
    dur_voz = _duracion(mp3)
    tiempos = voz.tiempos_escenas(escenas, palabras, dur_voz)
    inicio_cierre = tiempos[-1][0]
    total = round(dur_voz + CIERRE_EXTRA, 3)
    tiempos[-1] = (inicio_cierre, total)

    # 2. tomas -> segmentos
    avisar("Preparando las tomas…")
    segs = []   # (archivo_mp4, duracion, transicion_al_salir, amb_wav)
    k = 0
    for ei, (e, (a, b)) in enumerate(zip(escenas, tiempos)):
        d_esc = max(b - a, 0.4)
        if e["tomas"] == [{"clip": "CIERRE"}]:
            frames = tmp / "cierre"
            avisar("Animando el cierre…")
            graficos.tarjeta_cierre(marca, plan["palabra_cta"], d_esc + COLA, frames)
            sal = tmp / f"m{k:02d}.mp4"
            _ff(["-framerate", str(FPS), "-i", str(frames / "%04d.png"), "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "18", "-pix_fmt", "yuv420p", str(sal)])
            amb = tmp / f"m{k:02d}_amb.wav"
            _ff(["-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=stereo", "-t", f"{d_esc:.3f}", str(amb)])
            segs.append((sal, d_esc, None, amb))
            k += 1
            continue
        tomas = e["tomas"] or [None]
        partes = len(tomas)
        for ti, toma in enumerate(tomas):
            d = round(d_esc / partes, 3)
            if ti == partes - 1:
                d = round(d_esc - d * (partes - 1), 3)
            sal = tmp / f"m{k:02d}.mp4"
            if toma is None:
                img = tmp / f"falta{k:02d}.png"
                que = next((f.get("toma", "") for f in plan.get("tomas_faltantes", []) if f.get("frase") == e["texto"]), "")
                graficos.toma_faltante(f"«{e['texto']}»  Grabar: {que}" if que else e["texto"], img)
                amb = _toma_imagen(img, d, sal, False, rapido)
            else:
                c = ids[toma["clip"]]
                if c["tipo"] == "foto":
                    amb = _toma_imagen(c["archivo"], d, sal, True, rapido)
                else:
                    amb = _toma_video(c, float(toma.get("desde", 0)), d, sal, gancho=(k == 0), rapido=rapido)
            trans = e["transicion"] if ti == partes - 1 else "corte_interno"
            segs.append((sal, d, trans, amb))
            k += 1

    T = [0.0]
    for s in segs:
        T.append(round(T[-1] + s[1], 3))

    # 3. etiquetas
    etiquetas = []
    for ei, (e, (a, b)) in enumerate(zip(escenas, tiempos)):
        if e.get("etiqueta"):
            png = tmp / f"etq{ei:02d}.png"
            graficos.etiqueta(e["etiqueta"], marca, png)
            etiquetas.append((png, round(a + 0.1, 3), round(max(b, a + 1.1), 3)))

    # 4. subtítulos (se ocultan en la tarjeta de cierre)
    shutil.copytree(FUENTES, carpeta / "fuentes", dirs_exist_ok=True)
    graficos.subtitulos(palabras, marca, carpeta / "subs.ass", fin_total=total, hasta=inicio_cierre,
                        cortes=voz.cortes_de_frase(escenas, palabras))

    # 5. efectos de sonido con criterio
    ev = [("hook_destello", 0.0, 0.8)]
    for i in range(1, len(segs)):
        tr = segs[i - 1][2]
        if tr in SONIDO_TRANSICION and tr != "corte":
            n, adel, vol = SONIDO_TRANSICION[tr]
            ev.append((n, T[i] - adel, vol))
    for e, (a, b) in zip(escenas, tiempos):
        if e.get("sonido"):
            ev.append((e["sonido"], a + 0.05, 0.55))
    for _, a, _ in etiquetas:
        ev.append(("pop", a, 0.5))
    for p in palabras:
        if p["w"].lower().strip(" ,.") in ("comenta", "comentá", "escribe"):
            ev.append(("tipeo_celular", p["s"], 0.55))
            break
    ev += [("logo_impacto", inicio_cierre + 0.31, 0.9), ("pop", inicio_cierre + 1.1, 0.55), ("notificacion", inicio_cierre + 2.4, 0.5)]
    _mezclar_sfx(ev, total, tmp / "sfx.wav")

    # 6. ambiente concatenado
    lista = tmp / "amb.txt"
    lista.write_text("".join(f"file '{s[3].name}'\n" for s in segs), encoding="utf-8")
    _ff(["-f", "concat", "-safe", "0", "-i", "amb.txt", "-c", "copy", "amb.wav"], cwd=tmp)

    # 7. ensamblado final
    avisar("Uniendo todo (transiciones, subtítulos, audio)…")
    inp, fc = [], []
    for s in segs:
        inp += ["-i", str(s[0].relative_to(carpeta))]
    prev, post = "[0:v]", []
    for i in range(1, len(segs)):
        tr = segs[i - 1][2]
        nombre, d = TRANSICIONES_XFADE.get(tr, ("fade", 0.034))
        off = T[i] - d / 2 if tr not in ("corte", "barrido", "corte_interno") else T[i] - 0.034
        fc.append(f"{prev}[{i}:v]xfade=transition={nombre}:duration={d}:offset={off:.3f}[x{i}]")
        prev = f"[x{i}]"
        if tr in ("whip_izq", "whip_der", "whip_arriba"):
            post.append(f"gblur=sigma=10:enable='between(t,{T[i] - 0.15:.3f},{T[i] + 0.15:.3f})'")
        if tr == "glitch":
            post.append(f"rgbashift=rh=-20:bh=20:enable='between(t,{T[i] - 0.15:.3f},{T[i] + 0.2:.3f})'")
            post.append(f"noise=alls=30:allf=t:enable='between(t,{T[i] - 0.15:.3f},{T[i] + 0.2:.3f})'")
    fc.append(f"{prev}{','.join(post) or 'null'}[pp]")
    n_in = len(segs)
    cur = "[pp]"
    barrido = TRANSICIONES / "barrido_market.mov"
    for i in range(1, len(segs)):
        if segs[i - 1][2] == "barrido" and barrido.exists():
            inp += ["-i", str(barrido)]
            fc.append(f"[{n_in}:v]setpts=PTS+{T[i] - 0.25:.3f}/TB[b{n_in}];{cur}[b{n_in}]overlay=eof_action=pass[pb{n_in}]")
            cur = f"[pb{n_in}]"
            n_in += 1
    for png, a, b in etiquetas:
        inp += ["-i", str(png.relative_to(carpeta))]
        fc.append(f"{cur}[{n_in}:v]overlay=x=(W-w)/2:y='250-max(0,40*(1-(t-{a})/0.15))':enable='between(t,{a},{b})':eval=frame[q{n_in}]")
        cur = f"[q{n_in}]"
        n_in += 1
    fc.append(f"{cur}subtitles=subs.ass:fontsdir=fuentes,trim=0:{total}[vout]")
    musica = MUSICA / marca.get("musica", "")
    i_voz = n_in
    inp += ["-i", "voz.mp3", "-i", "tmp/sfx.wav", "-i", "tmp/amb.wav"]
    fc.append(f"[{i_voz}:a]loudnorm=I=-14:TP=-1.5,aresample={SR},pan=stereo|c0=c0|c1=c0,apad[vo]")
    fc.append(f"[{i_voz + 1}:a]aresample={SR}[sx]")
    fc.append(f"[{i_voz + 2}:a]aresample={SR},volume=0.07,apad[am]")
    mezcla = "[vo][sx][am]"
    if musica.is_file():
        inp += ["-stream_loop", "-1", "-i", str(musica)]
        fc.append(f"[{i_voz + 3}:a]aresample={SR},aformat=channel_layouts=stereo,"
                  f"volume='if(lt(t,{inicio_cierre - 0.2:.2f}),0.14,0.42)':eval=frame,afade=t=out:st={total - 1.3:.2f}:d=1.3[mu]")
        mezcla += "[mu]"
    n_mix = mezcla.count("[")
    fc.append(f"{mezcla}amix=inputs={n_mix}:duration=first:normalize=0,alimiter=limit=0.95,atrim=0:{total}[aout]")
    (tmp / "filtro.txt").write_text(";\n".join(fc), encoding="utf-8")
    salida = carpeta / f"{carpeta.name}.mp4"
    _ff(inp + ["-filter_complex_script", "tmp/filtro.txt", "-map", "[vout]", "-map", "[aout]", "-t", f"{total}",
               "-c:v", "libx264", "-preset", "veryfast" if rapido else "medium", "-crf", "23" if rapido else "19",
               "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", salida.name],
        cwd=carpeta)
    avisar(f"Listo: {salida}")
    return salida
