"""Conexión con Groq (plan gratis). API compatible con OpenAI."""
import base64
import json
import re
import time

import requests

from .config import clave_groq

URL = "https://api.groq.com/openai/v1/chat/completions"
MODELOS_TEXTO = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile"]
MODELO_VISION = "meta-llama/llama-4-scout-17b-16e-instruct"


class ErrorIA(RuntimeError):
    pass


def hay_clave():
    return bool(clave_groq())


def _pedir(cuerpo, intentos=4):
    clave = clave_groq()
    if not clave:
        raise ErrorIA("Falta la clave de Groq. Ponla en la pestaña Ajustes (es gratis en console.groq.com).")
    cab = {"Authorization": f"Bearer {clave}", "Content-Type": "application/json"}
    espera = 5
    for n in range(intentos):
        r = requests.post(URL, headers=cab, json=cuerpo, timeout=120)
        if r.status_code == 429 and n < intentos - 1:
            # límite del plan gratis: esperar y reintentar
            espera = float(r.headers.get("retry-after", espera))
            time.sleep(min(espera, 60))
            espera *= 2
            continue
        if r.status_code >= 400:
            raise ErrorIA(f"Groq respondió {r.status_code}: {r.text[:300]}")
        return r.json()["choices"][0]["message"]["content"]
    raise ErrorIA("Groq no respondió (límite del plan gratis). Espera un minuto y vuelve a intentar.")


def extraer_json(texto):
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?|```$", "", texto, flags=re.M).strip()
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", texto, flags=re.S)
        if m:
            return json.loads(m.group(0))
        raise ErrorIA("La IA no devolvió un JSON válido. Vuelve a intentar.")


def chat_json(sistema, usuario, temperatura=0.4):
    ultimo = None
    for modelo in MODELOS_TEXTO:
        try:
            txt = _pedir({
                "model": modelo,
                "temperature": temperatura,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
            })
            return extraer_json(txt)
        except ErrorIA as e:
            ultimo = e
    raise ultimo


def describir_imagenes(rutas_jpg, instruccion):
    """Manda hasta 5 fotogramas al modelo de visión y devuelve el JSON que responda."""
    contenido = [{"type": "text", "text": instruccion}]
    for ruta in rutas_jpg[:5]:
        b64 = base64.b64encode(open(ruta, "rb").read()).decode()
        contenido.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    txt = _pedir({
        "model": MODELO_VISION,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": contenido}],
    })
    return extraer_json(txt)


def probar_clave():
    txt = _pedir({"model": MODELOS_TEXTO[-1], "max_tokens": 5,
                  "messages": [{"role": "user", "content": "Responde solo: ok"}]})
    return txt.strip()
