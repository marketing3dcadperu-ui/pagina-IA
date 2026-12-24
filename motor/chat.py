"""Modo chat: hablas con la app como con un editor. Ella analiza, propone, cambia y genera."""
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

from . import clips as C
from . import config, drive, guion, ia, render

APROBAR = re.compile(r"^\s*(s[ií]|ok|okey|okay|dale|aprobado|apruebo|genera(lo)?|hazlo|listo|perfecto|adelante|va|de acuerdo)\b", re.I)
NUEVO = re.compile(r"\b(nuevo video|otro video|empecemos de nuevo|desde cero)\b", re.I)
LINK_DRIVE = re.compile(r"https?://drive\.google\.com/\S+")
EXT_AUDIO = {".mp3", ".wav", ".m4a", ".ogg", ".aac", ".opus"}

BIENVENIDA = (
    "Hola, soy tu editor. Así trabajamos:\n"
    "1. Mándame el **link de tu carpeta de Google Drive** con los clips (o súbelos con el clip 📎).\n"
    "2. Dime qué video quieres, con los datos reales (modelo, gramos, precio, palabra para comentar).\n"
    "3. Te propongo el guion, la toma de cada frase y te aviso qué tomas faltan.\n"
    "4. Me pides cambios con tus palabras. Cuando digas **«sí, genéralo»**, armo el video.\n\n"
    "Si quieres usar tu voz, sube tu audio grabado leyendo el guion."
)

SISTEMA_EDITAR = (
    "Eres el editor de video de la marca. Recibes el plan de edición actual (JSON), la lista de clips y un pedido de cambio "
    "del usuario. Aplica SOLO lo que pide, respetando estas reglas:\n{reglas}\n"
    "Si pide algo imposible con los clips que hay, no lo inventes: agrégalo a tomas_faltantes y explícalo. "
    "Devuelve SOLO JSON: {{\"respuesta\": \"qué cambiaste, en 1-3 frases cortas\", \"plan\": {{...plan completo con el mismo formato...}}}}. "
    "Si el usuario solo hace una pregunta, responde en \"respuesta\" y devuelve el plan sin cambios."
)


def es_aprobacion(texto):
    if re.search(r"\b(pero|cambia|quita|pon|agrega|añade|mueve|reemplaza|más|menos)\b", texto, re.I):
        return False
    return bool(APROBAR.search(texto)) and (len(texto.split()) <= 6 or bool(re.search(r"genera|hazlo|ármalo|arma", texto, re.I)))


def estado_nuevo(marca="market3d"):
    return {"carpeta": "", "clips": [], "plan": None, "marca": marca, "voz_grabada": None, "pedidos": []}


def _cargar_clips(estado, carpeta, avisos):
    estado["carpeta"] = str(carpeta)
    estado["clips"] = C.analizar(carpeta, usar_ia=True)
    lineas = [f"- **{c['id']}** ({c['duracion']} s{', HDR' if c.get('hdr') else ''}): {c.get('descripcion') or 'sin descripción'}"
              if c["tipo"] == "video" else f"- **{c['id']}** (foto): {c.get('descripcion') or 'sin descripción'}"
              for c in estado["clips"]]
    avisos.append(f"Recibí **{len(estado['clips'])} clips**:\n" + "\n".join(lineas[:40]) +
                  ("" if ia.hay_clave() else "\n\n⚠️ Sin clave de Groq no puedo ver los clips ni escribir el guion. Ponla en Ajustes."))


def _guardar_subidos(archivos):
    destino = config.PROYECTOS / "clips-subidos" / f"{datetime.now():%Y%m%d-%H%M%S}"
    destino.mkdir(parents=True, exist_ok=True)
    for f in archivos:
        shutil.copy(f, destino / Path(f).name)
    return destino


def _editar(estado, instruccion):
    marca = config.cargar_marca(estado["marca"])
    usuario = (f"PLAN ACTUAL:\n{json.dumps(estado['plan'], ensure_ascii=False)}\n\nCLIPS:\n{guion._lista_clips(estado['clips'])}\n\n"
               f"SONIDOS: {', '.join(config.sonidos_disponibles())}\nTRANSICIONES: {', '.join(config.TRANSICIONES_XFADE)}\n\n"
               f"PEDIDO DEL USUARIO: {instruccion}")
    r = ia.chat_json(SISTEMA_EDITAR.format(reglas=config.REGLAS.read_text(encoding="utf-8")), usuario)
    if r.get("plan"):
        estado["plan"] = guion.validar(r["plan"], estado["clips"], marca)
    return str(r.get("respuesta") or "Listo, apliqué el cambio.")


def _cierre_propuesta(plan):
    faltan = len(plan["tomas_faltantes"])
    pie = (f"\n\n⚠️ Faltan **{faltan} toma(s)**. Puedes grabarlas y mandarme el link otra vez, o decirme «genéralo así» "
           "(saldrán marcadas como FALTA TOMA)." if faltan else "")
    return guion.resumen_texto(plan) + pie + "\n\n¿Lo genero o cambio algo?"


def responder(texto, archivos, estado, voz_nombre=None):
    """Generador: va devolviendo mensajes del asistente (texto o ruta de video)."""
    texto = (texto or "").strip()
    archivos = archivos or []
    marca = config.cargar_marca(estado["marca"])
    avisos = []

    audios = [f for f in archivos if Path(f).suffix.lower() in EXT_AUDIO]
    visuales = [f for f in archivos if f not in audios]
    if audios:
        estado["voz_grabada"] = audios[-1]
        avisos.append("Recibí tu voz grabada: la usaré en vez de la voz automática.")

    if NUEVO.search(texto):
        estado.update(plan=None, pedidos=[])

    link = LINK_DRIVE.search(texto)
    if link or visuales:
        yield {"texto": "Revisando tus clips… (puede tardar unos minutos)"}
        try:
            carpeta = drive.descargar(link.group(0)) if link else _guardar_subidos(visuales)
            _cargar_clips(estado, carpeta, avisos)
        except Exception as e:
            yield {"texto": f"No pude abrir los clips: {e}"}
            return
        texto = LINK_DRIVE.sub("", texto).strip()
    for a in avisos:
        yield {"texto": a}

    if not texto:
        if not estado["clips"]:
            yield {"texto": BIENVENIDA}
        elif not estado["plan"]:
            yield {"texto": "¿Qué video quieres con estos clips? Dame los datos reales y la palabra para comentar."}
        return

    # aprobar -> generar
    if estado["plan"] and es_aprobacion(texto):
        yield {"texto": "Generando el video. Esto tarda unos minutos; te aviso cada paso."}
        pasos = []
        try:
            carpeta = render.carpeta_proyecto(estado["plan"].get("titulo", "video"))
            salida = render.renderizar(estado["plan"], estado["clips"], marca, carpeta, voz_archivo=estado.get("voz_grabada"),
                                       voz_nombre=voz_nombre, avisar=pasos.append)
        except Exception as e:
            yield {"texto": f"Falló el render: {e}"}
            return
        yield {"texto": "\n".join(pasos)}
        yield {"video": str(salida)}
        yield {"texto": "Aquí está. Dime qué cambio y lo rehago, o «nuevo video» para empezar otro."}
        return

    if not estado["clips"]:
        yield {"texto": "Primero mándame el link de tu carpeta de Google Drive con los clips (compartida con «cualquier persona con el enlace»)."}
        return

    if not ia.hay_clave():
        estado["plan"] = guion.plan_manual(texto, estado["clips"], marca)
        yield {"texto": "Sin clave de Groq uso tu texto tal cual como voz en off y pongo los clips en orden.\n\n" + _cierre_propuesta(estado["plan"])}
        return

    try:
        if not estado["plan"]:
            estado["pedidos"].append(texto)
            yield {"texto": "Escribiendo el guion y eligiendo las tomas…"}
            estado["plan"] = guion.proponer("\n".join(estado["pedidos"]), estado["clips"], marca)
            yield {"texto": _cierre_propuesta(estado["plan"])}
        else:
            yield {"texto": "Aplicando el cambio…"}
            resp = _editar(estado, texto)
            yield {"texto": resp + "\n\n" + _cierre_propuesta(estado["plan"])}
    except ia.ErrorIA as e:
        yield {"texto": f"La IA no respondió: {e}"}
