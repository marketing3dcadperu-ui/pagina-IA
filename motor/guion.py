"""Escribe el guion y el plan de edición (qué clip va con cada frase)."""
import json
import re

from . import ia
from .config import REGLAS, TRANSICIONES_XFADE, sonidos_disponibles

ESQUEMA = """{
  "titulo": "título corto del video",
  "palabra_cta": "PALABRA que la gente debe comentar, en mayúsculas",
  "escenas": [
    {
      "texto": "frase exacta que dice la voz en off",
      "tomas": [{"clip": "id del clip", "desde": segundo_de_inicio_dentro_del_clip}],
      "etiqueta": "TEXTO ROJO CORTO o vacío",
      "sonido": "nombre de un sonido de la lista o vacío",
      "transicion": "transición hacia la escena siguiente"
    }
  ],
  "tomas_faltantes": [{"frase": "frase sin toma", "toma": "qué grabar: objeto, acción, plano y ángulo"}]
}"""


def _lista_clips(clips):
    lineas = []
    for c in clips:
        momentos = "; ".join(f"{m.get('t')}s: {m.get('ve')}" for m in c.get("momentos", [])[:4])
        dur = "foto" if c["tipo"] == "foto" else f"{c['duracion']} s"
        lineas.append(f"- id: {c['id']} | {dur} | {c.get('descripcion') or 'sin descripción'}" + (f" | {momentos}" if momentos else ""))
    return "\n".join(lineas)


def proponer(pedido, clips, marca):
    reglas = REGLAS.read_text(encoding="utf-8")
    cta = marca["frase_cta"]
    sistema = (
        "Eres el editor de video y guionista de una marca peruana. Escribes en español de Perú, frases cortas, "
        "datos concretos, cero lenguaje de anuncio. Devuelves SOLO JSON válido.\n\n" + reglas
    )
    usuario = f"""PEDIDO DEL USUARIO:
{pedido}

MARCA: {marca['nombre']} ({marca.get('respaldo', '')})
NEGOCIO: {marca.get('descripcion_negocio', '')}
FRASE DE CONTACTO OBLIGATORIA (última escena): "{cta}" (reemplaza {{PALABRA}} por palabra_cta)

CLIPS DISPONIBLES (usa solo estos ids):
{_lista_clips(clips)}

SONIDOS DISPONIBLES: {', '.join(sonidos_disponibles())}
TRANSICIONES DISPONIBLES: {', '.join(TRANSICIONES_XFADE)}

INSTRUCCIONES:
- Escribe el guion completo dividido en escenas (una frase o media frase por escena).
- En cada escena elige la(s) toma(s) que muestran exactamente lo que dice la frase. "desde" es el segundo del clip donde empieza la acción.
- Si ningún clip muestra lo que dice la frase, deja "tomas": [] y añade esa frase en "tomas_faltantes" diciendo qué grabar.
- La última escena es la frase de contacto con "tomas": [{{"clip": "CIERRE"}}] (tarjeta animada de la marca).
- La transición de la penúltima escena es "barrido".

Devuelve este JSON:
{ESQUEMA}"""
    plan = ia.chat_json(sistema, usuario)
    return validar(plan, clips, marca)


def validar(plan, clips, marca):
    """Corrige lo que la IA haya puesto mal y calcula las tomas faltantes."""
    if isinstance(plan, str):
        plan = json.loads(plan)
    ids = {c["id"]: c for c in clips}
    sonidos = set(sonidos_disponibles())
    faltan = list(plan.get("tomas_faltantes") or [])
    escenas = []
    for e in plan.get("escenas") or []:
        texto = str(e.get("texto", "")).strip()
        if not texto:
            continue
        tomas = []
        for t in e.get("tomas") or []:
            cid = str(t.get("clip", "")).strip()
            if cid == "CIERRE":
                tomas = [{"clip": "CIERRE"}]
                break
            if cid not in ids:
                continue
            c = ids[cid]
            desde = float(t.get("desde") or 0)
            if c["tipo"] == "video":
                desde = max(0.0, min(desde, max(c["duracion"] - 0.5, 0)))
            tomas.append({"clip": cid, "desde": round(desde, 2)})
        if not tomas and not any(f.get("frase") == texto for f in faltan):
            faltan.append({"frase": texto, "toma": "Falta una toma que muestre esta frase."})
        trans = e.get("transicion") if e.get("transicion") in TRANSICIONES_XFADE else "corte"
        sonido = e.get("sonido") if e.get("sonido") in sonidos else ""
        escenas.append({"texto": texto, "tomas": tomas, "etiqueta": str(e.get("etiqueta") or "").upper()[:28],
                        "sonido": sonido, "transicion": trans})
    palabra = re.sub(r"[^A-ZÁÉÍÓÚÑ0-9 ]", "", str(plan.get("palabra_cta") or marca["nombre"]).upper()).strip() or "INFO"
    cta = marca["frase_cta"].replace("{PALABRA}", palabra)
    if not escenas or escenas[-1]["tomas"] != [{"clip": "CIERRE"}]:
        escenas.append({"texto": cta, "tomas": [{"clip": "CIERRE"}], "etiqueta": "", "sonido": "", "transicion": "corte"})
    if len(escenas) > 1:
        escenas[-2]["transicion"] = "barrido"
    return {"titulo": str(plan.get("titulo") or "video"), "palabra_cta": palabra, "escenas": escenas, "tomas_faltantes": faltan}


def plan_manual(texto, clips, marca, palabra="INFO"):
    """Sin IA: una escena por frase y los clips en orden. Sirve para empezar y editar a mano."""
    frases = [f.strip() for f in re.split(r"(?<=[.?!:])\s+", texto.strip()) if f.strip()]
    escenas = []
    usables = [c for c in clips]
    for i, f in enumerate(frases):
        tomas = [{"clip": usables[i % len(usables)]["id"], "desde": 0}] if usables else []
        escenas.append({"texto": f, "tomas": tomas, "etiqueta": "", "sonido": "", "transicion": "whip_izq" if i % 2 else "flash"})
    return validar({"titulo": "video", "palabra_cta": palabra, "escenas": escenas}, clips, marca)


def resumen_texto(plan):
    lineas = [f"**{plan['titulo']}** · comenta **{plan['palabra_cta']}**", ""]
    for i, e in enumerate(plan["escenas"], 1):
        tomas = ", ".join(t["clip"] + (f" @{t['desde']}s" if "desde" in t else "") for t in e["tomas"]) or "⚠️ SIN TOMA"
        extra = " · ".join(x for x in [e["etiqueta"] and f"etiqueta «{e['etiqueta']}»", e["sonido"] and f"sonido {e['sonido']}", f"→ {e['transicion']}"] if x)
        lineas.append(f"{i}. {e['texto']}  \n   _{tomas}_ · {extra}")
    if plan["tomas_faltantes"]:
        lineas += ["", "### Tomas que faltan (grábalas antes de generar)"]
        lineas += [f"- «{f['frase']}» → {f['toma']}" for f in plan["tomas_faltantes"]]
    return "\n".join(lineas)
