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

CLAVE = re.compile(r"\bgsk_[A-Za-z0-9]{20,}\b")

PEDIR_CLAVE = (
    "Hola. Para empezar necesito tu **clave de Groq** (gratis), una sola vez:\n"
    "1. Entra a console.groq.com → **API Keys** → **Create API Key**.\n"
    "2. Copia la clave (empieza con `gsk_`) y **pégala aquí en el chat**.\n\n"
    "La guardo en tu Google Drive y no te la vuelvo a pedir."
)

SISTEMA_ASISTENTE = """Eres el asistente de edición de video de {marca} ({respaldo}). Hablas como un colega editor y profesor:
español de Perú, frases cortas, directo al grano, datos concretos antes que adjetivos, cero lenguaje de anuncio.
Si te piden decidir, das UNA sola recomendación. También ayudas con guiones, títulos, ideas y dudas.

Sabes hacer videos verticales con los clips del usuario: escribir guion, elegir tomas, voz, subtítulos, música y cierre de marca.
No generas video con IA: si falta una toma, dices qué grabar (objeto, acción, plano, ángulo).

ESTADO ACTUAL:
- Clips cargados: {n_clips}{lista_clips}
- Plan de video: {estado_plan}

Responde SOLO JSON: {{"respuesta": "lo que le dices al usuario (markdown corto)", "accion": "...", "pedido": "..."}}
Acciones:
- "ninguna": solo conversar, responder o hacer UNA pregunta que falta.
- "proponer_guion": hay clips y ya sabes qué video quiere. En "pedido" pon TODO lo pedido con los datos reales (producto, máquina, gramos, precios, palabra para comentar).
- "editar_plan": ya hay plan y pide un cambio.
- "generar_video": ya hay plan y el usuario aprueba que se genere.
- "nuevo_video": quiere empezar otro video desde cero.
Si quiere un video y no hay clips, acción "ninguna" y pídele el link de su carpeta de Google Drive (compartida con "cualquier persona con el enlace").
En "respuesta" no repitas el guion: la app lo muestra sola."""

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
                  ("" if ia.hay_clave() else "\n\n⚠️ Sin clave de Groq no puedo ver los clips. Pega tu clave aquí en el chat."))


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


def _guardar_clave(clave):
    aj = config.cargar_ajustes()
    aj["groq_api_key"] = clave
    config.guardar_ajustes(aj)
    try:
        return "Clave guardada ✅ Groq funciona: " + ia.probar_clave() + "\n\n" + BIENVENIDA
    except ia.ErrorIA as e:
        return f"Guardé la clave, pero Groq dio error: {e}"


def _pensar(texto, estado, historial, marca):
    lista = "".join(f"\n  · {c['id']} ({c['duracion']} s): {c.get('descripcion') or 'sin descripción'}" for c in estado["clips"][:40])
    plan = guion.resumen_texto(estado["plan"]) if estado["plan"] else "todavía no hay"
    sistema = SISTEMA_ASISTENTE.format(marca=marca["nombre"], respaldo=marca.get("respaldo", ""), n_clips=len(estado["clips"]),
                                       lista_clips=lista, estado_plan=plan)
    previos = [{"role": m["role"], "content": str(m["content"])[:1500]} for m in (historial or [])[-12:]
               if isinstance(m.get("content"), str)]
    return ia.chat_json(sistema, texto, temperatura=0.5, historial=previos)


def _generar(estado, marca, voz_nombre):
    yield {"texto": "Generando el video. Tarda unos minutos; te aviso cada paso."}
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
    yield {"texto": "Aquí está. Dime qué cambio y lo rehago, o pídeme otro video."}


def responder(texto, archivos, estado, voz_nombre=None, historial=None):
    """Generador: va devolviendo mensajes del asistente (texto o ruta de video)."""
    texto = (texto or "").strip()
    archivos = archivos or []
    marca = config.cargar_marca(estado["marca"])

    clave = CLAVE.search(texto)
    if clave:
        yield {"texto": _guardar_clave(clave.group(0))}
        texto = CLAVE.sub("", texto).strip()
        if not texto and not archivos:
            return
    if not ia.hay_clave():
        yield {"texto": PEDIR_CLAVE}
        return

    avisos = []
    audios = [f for f in archivos if Path(f).suffix.lower() in EXT_AUDIO]
    visuales = [f for f in archivos if f not in audios]
    if audios:
        estado["voz_grabada"] = audios[-1]
        avisos.append("Recibí tu voz grabada: la usaré en vez de la voz automática.")
    link = LINK_DRIVE.search(texto)
    if link or visuales:
        yield {"texto": "Revisando tus clips… (con muchos clips puede tardar varios minutos)"}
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
        if estado["clips"] and not estado["plan"]:
            yield {"texto": "¿Qué video quieres con estos clips? Dame los datos reales y la palabra para comentar."}
        return

    if estado["plan"] and es_aprobacion(texto):  # atajo: "sí, genéralo"
        yield from _generar(estado, marca, voz_nombre)
        return

    try:
        r = _pensar(texto, estado, historial, marca)
        accion = r.get("accion", "ninguna")
        respuesta = str(r.get("respuesta") or "").strip()
        if accion == "nuevo_video":
            estado.update(plan=None, pedidos=[])
            yield {"texto": respuesta or "Listo, empecemos otro video."}
        elif accion == "proponer_guion" and estado["clips"]:
            if respuesta:
                yield {"texto": respuesta}
            yield {"texto": "Escribiendo el guion y eligiendo las tomas…"}
            estado["pedidos"].append(str(r.get("pedido") or texto))
            estado["plan"] = guion.proponer("\n".join(estado["pedidos"]), estado["clips"], marca)
            yield {"texto": _cierre_propuesta(estado["plan"])}
        elif accion == "editar_plan" and estado["plan"]:
            yield {"texto": "Aplicando el cambio…"}
            yield {"texto": _editar(estado, texto) + "\n\n" + _cierre_propuesta(estado["plan"])}
        elif accion == "generar_video" and estado["plan"]:
            if respuesta:
                yield {"texto": respuesta}
            yield from _generar(estado, marca, voz_nombre)
        else:
            yield {"texto": respuesta or "¿Me das más detalles?"}
    except ia.ErrorIA as e:
        yield {"texto": f"La IA no respondió: {e}"}
