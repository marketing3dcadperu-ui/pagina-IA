"""Descarga clips desde un link de Google Drive (carpeta o archivo compartido con "cualquier persona con el enlace")."""
import re
from pathlib import Path

from .config import PROYECTOS


def id_de_link(link):
    m = re.search(r"/folders/([\w-]+)", link) or re.search(r"/d/([\w-]+)", link) or re.search(r"[?&]id=([\w-]+)", link)
    return m.group(1) if m else None


def descargar(link, progreso=None):
    """Devuelve la carpeta local con los clips. Si ya se descargó antes, no repite."""
    import gdown
    link = link.strip()
    ident = id_de_link(link)
    if not ident:
        raise ValueError("No reconozco ese link de Google Drive. Copia el link de la carpeta (Compartir → Copiar enlace).")
    destino = PROYECTOS / "clips-drive" / ident
    destino.mkdir(parents=True, exist_ok=True)
    if progreso:
        progreso(0.05, "Descargando clips de Google Drive…")
    if "/folders/" in link:
        archivos = gdown.download_folder(url=link, output=str(destino), quiet=True, use_cookies=False, resume=True)
        if not archivos:
            raise RuntimeError("Drive no dejó descargar la carpeta. Compártela como 'Cualquier persona con el enlace' (máx. 50 archivos).")
    else:
        sal = gdown.download(id=ident, output=str(destino) + "/", quiet=True, use_cookies=False)
        if not sal:
            raise RuntimeError("Drive no dejó descargar el archivo. Compártelo como 'Cualquier persona con el enlace'.")
        _poner_extension(Path(sal), ident)
    # gdown respeta subcarpetas: si hay una sola, usar esa
    subs = [p for p in destino.iterdir() if p.is_dir() and not p.name.startswith(".")]
    sueltos = [p for p in destino.iterdir() if p.is_file()]
    return subs[0] if len(subs) == 1 and not sueltos else destino


def _poner_extension(ruta, ident):
    """A veces Drive no manda el nombre del archivo: se le pone uno con la extensión correcta."""
    if ruta.suffix.lower() in {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".jpg", ".jpeg", ".png", ".webp"}:
        return ruta
    cabecera = ruta.read_bytes()[:16]
    if cabecera[:3] == b"\xff\xd8\xff":
        ext = ".jpg"
    elif cabecera[:8] == b"\x89PNG\r\n\x1a\n":
        ext = ".png"
    elif cabecera[4:8] == b"ftyp" and b"qt" in cabecera[8:12]:
        ext = ".mov"
    else:
        ext = ".mp4"
    nueva = ruta.with_name(f"clip-{ident[:8]}{ext}")
    ruta.replace(nueva)
    return nueva
