"""Conexión con Groq (plan gratis). API compatible con OpenAI."""
import base64
import json
import re
import time

import requests

from .config import clave_groq

URL = "https://api.groq.com/openai/v1/chat/completions"
URL_MODELOS = "https://api.groq.com/openai/v1/models"
# Preferencias; se usan solo los que tu cuenta tenga (Groq cambia sus modelos seguido)
PREF_TEXTO = ["openai/gpt-oss-120b", "moonshotai/kimi-k2-instruct", "llama-3.3-70b-versatile", "qwen/qwen3-32b",
              "openai/gpt-oss-20b", "llama-3.1-8b-instant"]
PREF_VISION = ["meta-llama/llama-4-scout-17b-16e-instruct", "meta-llama/llama-4-maverick-17b-128e-instruct"]
NO_CHAT = ("whisper", "guard", "tts", "playai", "orpheus", "distil", "compound", "prompt")
_MODELOS = None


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


def modelos_disponibles():
    """Pide a Groq la lista de modelos de tu cuenta (una vez por sesión)."""
    global _MODELOS
    if _MODELOS is None:
        r = requests.get(URL_MODELOS, headers={"Authorization": f"Bearer {clave_groq()}"}, timeout=30)
        if r.status_code >= 400:
            raise ErrorIA(f"Groq respondió {r.status_code}: {r.text[:200]}")
        _MODELOS = [m["id"] for m in r.json().get("data", []) if m.get("active", True)]
    return _MODELOS


def modelos_texto():
    hay = modelos_disponibles()
    elegidos = [m for m in PREF_TEXTO if m in hay]
    extra = [m for m in hay if m not in elegidos and not any(x in m.lower() for x in NO_CHAT) and "vision" not in m.lower()]
    return (elegidos + extra)[:4] or hay[:1]


def modelo_vision():
    hay = modelos_disponibles()
    for m in PREF_VISION:
        if m in hay:
            return m
    return next((m for m in hay if any(x in m.lower() for x in ("llama-4", "vision", "-vl", "scout", "maverick"))), None)


def olvidar_modelos():
    global _MODELOS
    _MODELOS = None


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


def chat_json(sistema, usuario, temperatura=0.4, historial=None):
    ultimo = None
    mensajes = [{"role": "system", "content": sistema}] + list(historial or []) + [{"role": "user", "content": usuario}]
    for modelo in modelos_texto():
        try:
            txt = _pedir({
                "model": modelo,
                "temperature": temperatura,
                "response_format": {"type": "json_object"},
                "messages": mensajes,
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
    modelo = modelo_vision()
    if not modelo:
        raise ErrorIA("Tu cuenta de Groq no tiene un modelo que vea imágenes. Describe tú los clips.")
    txt = _pedir({
        "model": modelo,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": contenido}],
    })
    return extraer_json(txt)


def probar_clave():
    olvidar_modelos()
    modelo = modelos_texto()[0]
    txt = _pedir({"model": modelo, "max_tokens": 200,
                  "messages": [{"role": "user", "content": "Responde solo: ok"}]})
    return f"{txt.strip()[:20]} (modelo {modelo}; visión: {modelo_vision() or 'no disponible'})"
