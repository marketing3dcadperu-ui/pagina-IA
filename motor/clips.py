"""Lee una carpeta de clips: duración, HDR, fotogramas y descripción con IA."""
import json
import subprocess
from pathlib import Path

from . import ia
from .config import ffmpeg_bin, ffprobe_bin

EXT_VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
EXT_FOTO = {".jpg", ".jpeg", ".png", ".webp"}
HDR = {"arib-std-b67", "smpte2084"}

INSTRUCCION_VISION = (
    "Eres asistente de edición de video. Estos fotogramas son de un mismo clip de una tienda de "
    "impresión 3D y papelería en Perú. Los tiempos de cada fotograma son: {tiempos}. "
    "Responde SOLO un JSON en español: {{\"descripcion\": \"qué se ve en el clip en una frase concreta "
    "(objeto, acción, plano: cerrado/medio/general)\", \"momentos\": [{{\"t\": segundos, \"ve\": \"qué se ve\"}}]}}. "
    "Sé concreto: nombra objetos, colores y acciones. No inventes marcas ni textos que no se lean."
)


def _probe(ruta):
    out = subprocess.run([ffprobe_bin(), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(ruta)],
                         capture_output=True, text=True)
    return json.loads(out.stdout or "{}")


def info_archivo(ruta):
    ruta = Path(ruta)
    datos = _probe(ruta)
    v = next((s for s in datos.get("streams", []) if s.get("codec_type") == "video"), {})
    es_foto = ruta.suffix.lower() in EXT_FOTO
    dur = 0.0 if es_foto else float(datos.get("format", {}).get("duration") or v.get("duration") or 0)
    return {
        "id": ruta.stem,
        "archivo": str(ruta),
        "tipo": "foto" if es_foto else "video",
        "duracion": round(dur, 2),
        "hdr": v.get("color_transfer") in HDR,
        "tiene_audio": any(s.get("codec_type") == "audio" for s in datos.get("streams", [])),
        "ancho": v.get("width"),
        "alto": v.get("height"),
    }


def listar(carpeta):
    carpeta = Path(carpeta).expanduser().resolve()
    if not carpeta.is_dir():
        raise FileNotFoundError(f"No existe la carpeta: {carpeta}")
    return sorted(p for p in carpeta.iterdir() if p.suffix.lower() in EXT_VIDEO | EXT_FOTO and not p.name.startswith("."))


def fotogramas(info, destino, n=4):
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    if info["tipo"] == "foto":
        tiempos = [0.0]
    else:
        d = info["duracion"]
        tiempos = [round(d * f, 2) for f in ([0.1, 0.37, 0.63, 0.9][:n])]
    rutas = []
    for t in tiempos:
        sal = destino / f"{info['id']}_{t:.2f}.jpg"
        if not sal.exists():
            cmd = [ffmpeg_bin(), "-loglevel", "error", "-y"]
            if info["tipo"] == "video":
                cmd += ["-ss", str(t)]
            cmd += ["-i", info["archivo"], "-frames:v", "1", "-vf", "scale=512:-2", "-q:v", "4", str(sal)]
            subprocess.run(cmd, check=True)
        rutas.append(str(sal))
    return tiempos, rutas


def _cache_ruta(carpeta):
    return Path(carpeta) / ".pagina-ia" / "clips.json"


def cargar_cache(carpeta):
    r = _cache_ruta(carpeta)
    return json.loads(r.read_text(encoding="utf-8")) if r.exists() else {}


def guardar_cache(carpeta, cache):
    r = _cache_ruta(carpeta)
    r.parent.mkdir(parents=True, exist_ok=True)
    r.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def analizar(carpeta, usar_ia=True, progreso=None):
    """Devuelve la lista de clips con descripción. Guarda caché para no repetir el análisis."""
    cache = cargar_cache(carpeta)
    archivos = listar(carpeta)
    clips = []
    for i, ruta in enumerate(archivos):
        if progreso:
            progreso(i / max(len(archivos), 1), f"Analizando {ruta.name}")
        firma = f"{ruta.stat().st_size}-{int(ruta.stat().st_mtime)}"
        previo = cache.get(ruta.name, {})
        if previo.get("firma") == firma:
            info = previo
        else:
            info = info_archivo(ruta)
            info["firma"] = firma
            info["descripcion"] = ""
            info["momentos"] = []
        if usar_ia and not info.get("descripcion") and ia.hay_clave():
            tiempos, rutas = fotogramas(info, Path(carpeta) / ".pagina-ia" / "fotogramas")
            try:
                r = ia.describir_imagenes(rutas, INSTRUCCION_VISION.format(tiempos=", ".join(f"{t}s" for t in tiempos)))
                info["descripcion"] = str(r.get("descripcion", "")).strip()
                info["momentos"] = r.get("momentos", [])
            except ia.ErrorIA as e:
                info["descripcion"] = ""
                info["error_ia"] = str(e)[:200]
        info["archivo"] = str(ruta.resolve())  # ruta real, aunque muevas la carpeta
        info["id"] = ruta.stem
        cache[ruta.name] = info
        clips.append(info)
    guardar_cache(carpeta, cache)
    return clips


def actualizar_descripciones(carpeta, filas):
    """filas: lista de [archivo, duracion, hdr, descripcion] editada por el usuario."""
    cache = cargar_cache(carpeta)
    for fila in filas:
        nombre, desc = fila[0], fila[3]
        if nombre in cache:
            cache[nombre]["descripcion"] = str(desc or "").strip()
    guardar_cache(carpeta, cache)
    return list(cache.values())
