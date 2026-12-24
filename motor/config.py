"""Rutas y ajustes de la app."""
import json
import os
import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BIBLIOTECA = RAIZ / "biblioteca"
SONIDOS = BIBLIOTECA / "sonidos"
MUSICA = BIBLIOTECA / "musica"
TRANSICIONES = BIBLIOTECA / "transiciones"
FUENTES = RAIZ / "fuentes"
MARCAS = RAIZ / "marcas"
PROYECTOS = Path(os.environ.get("PAGINA_IA_PROYECTOS") or RAIZ / "proyectos")  # en Colab: carpeta de tu Drive
REGLAS = Path(__file__).resolve().parent / "reglas.md"
AJUSTES = Path(os.environ.get("PAGINA_IA_AJUSTES") or RAIZ / "ajustes.json")  # no se sube a GitHub; en Colab va en tu Drive

FUENTE_BLACK = FUENTES / "Montserrat-900-normal.ttf"
FUENTE_EXTRA = FUENTES / "Montserrat-800-normal.ttf"
FUENTE_ITALIC = FUENTES / "Montserrat-900-italic.ttf"

ANCHO, ALTO, FPS = 1080, 1920, 30

VOCES = {
    "Alex (Perú, hombre)": "es-PE-AlexNeural",
    "Camila (Perú, mujer)": "es-PE-CamilaNeural",
    "Jorge (México, hombre)": "es-MX-JorgeNeural",
    "Dalia (México, mujer)": "es-MX-DaliaNeural",
    "Tomás (Argentina, hombre)": "es-AR-TomasNeural",
    "Gonzalo (Colombia, hombre)": "es-CO-GonzaloNeural",
}

# Transiciones que entiende el motor (nombre en el guion -> xfade de ffmpeg, duración)
TRANSICIONES_XFADE = {
    "corte": ("fade", 0.034),
    "flash": ("fadewhite", 0.25),
    "whip_izq": ("smoothleft", 0.3),
    "whip_der": ("smoothright", 0.3),
    "whip_arriba": ("smoothup", 0.3),
    "circulo": ("circleopen", 0.35),
    "deslizar": ("slideleft", 0.3),
    "glitch": ("pixelize", 0.3),
    "desenfoque": ("hblur", 0.3),
    "fundido_negro": ("fadeblack", 0.4),
    "barrido": ("fade", 0.034),
}

# Sonido que acompaña a cada transición (nombre, adelanto en s, volumen)
SONIDO_TRANSICION = {
    "flash": ("swoosh_rapido", 0.15, 0.45),
    "whip_izq": ("whip_pan", 0.15, 0.6),
    "whip_der": ("whip_pan", 0.15, 0.6),
    "whip_arriba": ("whip_pan", 0.15, 0.6),
    "circulo": ("whoosh_largo", 0.2, 0.4),
    "deslizar": ("swoosh_rapido", 0.15, 0.45),
    "glitch": ("glitch", 0.15, 0.5),
    "desenfoque": ("whoosh_grave", 0.2, 0.5),
    "fundido_negro": ("whoosh_grave", 0.2, 0.45),
    "barrido": ("swoosh_corte", 0.15, 0.55),
    "corte": ("click", 0.0, 0.45),
}


def sonidos_disponibles():
    return sorted(p.stem for p in SONIDOS.glob("*.wav"))


def marcas_disponibles():
    return sorted(p.name for p in MARCAS.iterdir() if (p / "marca.json").exists())


def cargar_marca(nombre):
    carpeta = MARCAS / nombre
    datos = json.loads((carpeta / "marca.json").read_text(encoding="utf-8"))
    datos["carpeta"] = str(carpeta)
    return datos


def cargar_ajustes():
    if AJUSTES.exists():
        try:
            return json.loads(AJUSTES.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def guardar_ajustes(ajustes):
    AJUSTES.write_text(json.dumps(ajustes, ensure_ascii=False, indent=2), encoding="utf-8")


def clave_groq():
    return os.environ.get("GROQ_API_KEY") or cargar_ajustes().get("groq_api_key", "")


def ffmpeg_bin():
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("No encuentro ffmpeg. Ejecuta instalar.bat (Windows) o instala ffmpeg.")
    return exe


def ffprobe_bin():
    exe = shutil.which("ffprobe")
    if not exe:
        raise RuntimeError("No encuentro ffprobe. Viene con ffmpeg: ejecuta instalar.bat.")
    return exe
