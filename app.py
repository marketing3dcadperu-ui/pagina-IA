"""Página IA — editor de videos gratis. Ejecuta: python app.py  (o doble clic en iniciar.bat)"""
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr

from motor import clips as C
from motor import chat, config, drive, guion, ia, render

TITULO = "Página IA · editor de videos"
CSS = ".message video, .bot video { object-fit: contain !important; max-height: 560px; background: #000; }"
EN_LA_WEB = bool(os.environ.get("SPACE_ID"))  # corriendo en Hugging Face Spaces


# ---------- acciones ----------

def analizar_clips(link_drive, carpeta, subidos, progress=gr.Progress()):
    if link_drive and link_drive.strip():
        try:
            carpeta = str(drive.descargar(link_drive, progreso=lambda p, m: progress(p, desc=m)))
        except Exception as e:
            raise gr.Error(str(e))
    elif subidos:
        destino = config.PROYECTOS / "clips-subidos" / f"{datetime.now():%Y%m%d-%H%M}"
        destino.mkdir(parents=True, exist_ok=True)
        for f in subidos:
            shutil.copy(f, destino / Path(f).name)
        carpeta = str(destino)
    if not carpeta:
        raise gr.Error("Pega el link de tu carpeta de Drive, escribe la carpeta o sube los clips.")
    carpeta = carpeta.strip().strip('"')
    aviso = "" if ia.hay_clave() else " (sin clave de Groq: escribe tú la descripción de cada clip)"
    lista = C.analizar(carpeta, usar_ia=True, progreso=lambda p, m: progress(p, desc=m))
    filas = [[Path(c["archivo"]).name, c["duracion"] if c["tipo"] == "video" else "foto",
              "sí" if c.get("hdr") else "", c.get("descripcion", "")] for c in lista]
    errores = [c["error_ia"] for c in lista if c.get("error_ia")]
    msg = f"{len(lista)} clips en {carpeta}{aviso}." + (f" Error IA: {errores[0]}" if errores else "")
    return carpeta, lista, filas, msg


def guardar_descripciones(carpeta, filas):
    if not carpeta:
        raise gr.Error("Primero analiza una carpeta.")
    filas = filas.values.tolist() if hasattr(filas, "values") else filas
    lista = C.actualizar_descripciones(carpeta, filas)
    return lista, "Descripciones guardadas."


def proponer_guion(pedido, marca_nombre, lista):
    if not lista:
        raise gr.Error("Primero analiza tus clips (pestaña 1).")
    if not pedido.strip():
        raise gr.Error("Escribe qué video quieres.")
    marca = config.cargar_marca(marca_nombre)
    try:
        plan = guion.proponer(pedido, lista, marca)
    except ia.ErrorIA as e:
        raise gr.Error(str(e))
    return plan, json.dumps(plan, ensure_ascii=False, indent=2), guion.resumen_texto(plan)


def guion_manual(pedido, marca_nombre, lista, palabra):
    if not pedido.strip():
        raise gr.Error("Escribe el texto de la voz en off en el cuadro del pedido.")
    marca = config.cargar_marca(marca_nombre)
    plan = guion.plan_manual(pedido, lista or [], marca, (palabra or "INFO").upper())
    return plan, json.dumps(plan, ensure_ascii=False, indent=2), guion.resumen_texto(plan)


def aplicar_json(texto, marca_nombre, lista):
    try:
        plan = guion.validar(json.loads(texto), lista or [], config.cargar_marca(marca_nombre))
    except json.JSONDecodeError as e:
        raise gr.Error(f"El JSON tiene un error en la línea {e.lineno}: {e.msg}")
    return plan, json.dumps(plan, ensure_ascii=False, indent=2), guion.resumen_texto(plan)


def generar_video(plan, lista, marca_nombre, voz_nombre, voz_grabada, rapido, progress=gr.Progress()):
    if not plan:
        raise gr.Error("Primero crea el guion (pestaña 2).")
    marca = config.cargar_marca(marca_nombre)
    log = []

    def avisar(m):
        log.append(m)
        progress(min(len(log) / 6, 0.95), desc=m)

    carpeta = render.carpeta_proyecto(plan.get("titulo", "video"))
    try:
        salida = render.renderizar(plan, lista, marca, carpeta, voz_archivo=voz_grabada or None,
                                   voz_nombre=config.VOCES.get(voz_nombre), rapido=rapido, avisar=avisar)
    except Exception as e:  # mostrar el error en la app
        raise gr.Error(f"No se pudo generar: {e}")
    faltan = len(plan.get("tomas_faltantes") or [])
    if faltan:
        log.append(f"⚠️ Este video tiene {faltan} toma(s) faltante(s), marcadas con 'FALTA TOMA'. Grábalas y vuelve a generar.")
    return str(salida), "\n".join(log)


def guardar_clave(clave):
    aj = config.cargar_ajustes()
    aj["groq_api_key"] = clave.strip()
    config.guardar_ajustes(aj)
    try:
        r = ia.probar_clave()
        return f"Clave guardada. Groq responde: {r}"
    except ia.ErrorIA as e:
        return f"Clave guardada, pero falló la prueba: {e}"


def saludo():
    return [{"role": "assistant", "content": chat.BIENVENIDA if ia.hay_clave() else chat.PEDIR_CLAVE}]


def chat_enviar(msg, historial, estado, voz_nombre, marca_nombre):
    msg = msg or {}
    texto, archivos = (msg.get("text") or "").strip(), list(msg.get("files") or [])
    historial = list(historial or [])
    if not texto and not archivos:
        yield historial, gr.MultimodalTextbox(value=None), estado
        return
    estado["marca"] = marca_nombre
    previo = list(historial)
    visible = chat.CLAVE.sub("gsk_•••• (clave oculta)", texto)
    visible += ("\n📎 " + ", ".join(Path(f).name for f in archivos) if archivos else "")
    historial.append({"role": "user", "content": visible.strip()})
    yield historial, gr.MultimodalTextbox(value=None, interactive=False), estado
    for r in chat.responder(texto, archivos, estado, config.VOCES.get(voz_nombre), historial=previo):
        if "video" in r:
            historial.append({"role": "assistant", "content": gr.Video(r["video"], height=560, width=315)})
        else:
            historial.append({"role": "assistant", "content": r["texto"]})
        yield historial, gr.MultimodalTextbox(value=None, interactive=False), estado
    yield historial, gr.MultimodalTextbox(value=None, interactive=True), estado


# ---------- interfaz ----------

with gr.Blocks(title=TITULO) as app:
    carpeta_st = gr.State("")
    clips_st = gr.State([])
    plan_st = gr.State(None)

    gr.Markdown(f"### {TITULO}")
    chat_st = gr.State(chat.estado_nuevo())
    conversacion = gr.Chatbot(height="72vh", show_label=False, elem_id="conversacion")
    entrada = gr.MultimodalTextbox(placeholder="Escríbeme como a un editor… (pega el link de Drive, pide el video o los cambios)",
                                   file_count="multiple", show_label=False, autofocus=True)
    with gr.Accordion("⚙️ Opciones", open=False):
        with gr.Row():
            chat_voz = gr.Dropdown(list(config.VOCES), value=list(config.VOCES)[0], label="Voz en off")
            chat_marca = gr.Dropdown(config.marcas_disponibles(), value="market3d", label="Marca")
    entrada.submit(chat_enviar, [entrada, conversacion, chat_st, chat_voz, chat_marca], [conversacion, entrada, chat_st])
    app.load(saludo, None, conversacion)

    with gr.Accordion("🛠️ Modo paso a paso (avanzado)", open=False), gr.Tabs():
        with gr.Tab("1. Clips"):
            drive_in = gr.Textbox(label="Link de tu carpeta de Google Drive",
                                  placeholder="https://drive.google.com/drive/folders/…  (compartida: 'Cualquier persona con el enlace'; mejor una carpeta por video)")
            with gr.Row():
                carpeta_in = gr.Textbox(label="…o carpeta en esta PC", visible=not EN_LA_WEB, scale=4,
                                        placeholder=r"Ej.: G:\Mi unidad\Market3D\casita")
                subir = gr.File(label="…o súbelos aquí", file_count="multiple", type="filepath", scale=2)
            btn_analizar = gr.Button("Analizar clips", variant="primary")
            estado_clips = gr.Markdown()
            tabla = gr.Dataframe(headers=["archivo", "duración (s)", "HDR", "qué se ve (puedes corregirlo)"],
                                 datatype=["str", "str", "str", "str"], interactive=True, wrap=True)
            btn_desc = gr.Button("Guardar descripciones corregidas")

        with gr.Tab("2. Guion"):
            with gr.Row():
                marca_in = gr.Dropdown(config.marcas_disponibles(), value="market3d", label="Marca")
                palabra_in = gr.Textbox(label="Palabra para comentar (solo modo sin IA)", value="INFO")
            pedido_in = gr.Textbox(label="¿Qué video quieres?", lines=5,
                                   placeholder="Ej.: Video de la casita navideña para Market 3D. Se imprimió en la Kobra X, gastó 50 g, "
                                               "en dos colores. Que muestre cómo se arma. Que comenten CASITA.")
            with gr.Row():
                btn_ia = gr.Button("Proponer guion con IA", variant="primary")
                btn_manual = gr.Button("Sin IA: usar mi texto como voz en off")
            resumen = gr.Markdown()
            with gr.Accordion("Editar el plan a mano (JSON)", open=False):
                plan_json = gr.Code(language="json", label="Plan de edición")
                btn_json = gr.Button("Aplicar cambios")

        with gr.Tab("3. Video"):
            with gr.Row():
                voz_in = gr.Dropdown(list(config.VOCES), value=list(config.VOCES)[0], label="Voz en off (gratis)")
                rapido_in = gr.Checkbox(label="Vista rápida (renderiza más rápido, menos calidad)", value=False)
            voz_grabada_in = gr.Audio(label="…o usa tu propia voz grabada (lee el guion de la pestaña 2)", type="filepath")
            btn_video = gr.Button("Generar video", variant="primary")
            video_out = gr.Video(label="Resultado", height=640)
            log_out = gr.Textbox(label="Proceso", lines=6)

        with gr.Tab("Ajustes"):
            if EN_LA_WEB:
                gr.Markdown("**Clave de Groq:** en la web se guarda como secreto `GROQ_API_KEY` del Space "
                            "(Settings → Variables and secrets). " + ("✅ Configurada." if config.clave_groq() else "⚠️ Falta configurarla."))
            gr.Markdown("**Clave de Groq (gratis):** entra a console.groq.com → API Keys → Create API Key y pégala aquí. "
                        "Se guarda solo en este equipo (ajustes.json).")
            clave_in = gr.Textbox(label="GROQ_API_KEY", type="password", value=config.clave_groq())
            btn_clave = gr.Button("Guardar y probar")
            clave_out = gr.Markdown()
            gr.Markdown(f"Reglas de edición que lee la IA: `{config.REGLAS}` (puedes editarlas).  \n"
                        f"Marcas: `{config.MARCAS}` · Sonidos: `{config.SONIDOS}` · Videos: `{config.PROYECTOS}`")

    btn_analizar.click(analizar_clips, [drive_in, carpeta_in, subir], [carpeta_st, clips_st, tabla, estado_clips])
    btn_desc.click(guardar_descripciones, [carpeta_st, tabla], [clips_st, estado_clips])
    btn_ia.click(proponer_guion, [pedido_in, marca_in, clips_st], [plan_st, plan_json, resumen])
    btn_manual.click(guion_manual, [pedido_in, marca_in, clips_st, palabra_in], [plan_st, plan_json, resumen])
    btn_json.click(aplicar_json, [plan_json, marca_in, clips_st], [plan_st, plan_json, resumen])
    btn_video.click(generar_video, [plan_st, clips_st, marca_in, voz_in, voz_grabada_in, rapido_in], [video_out, log_out])
    btn_clave.click(guardar_clave, clave_in, clave_out)

def abrir_ventana(url):
    """Abre la app en su propia ventana (modo aplicación de Edge o Chrome); si no hay, en el navegador."""
    import shutil as sh
    import subprocess
    import sys
    import webbrowser
    candidatos = []
    if sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), os.environ.get("LOCALAPPDATA", "")):
            candidatos += [Path(base) / "Microsoft/Edge/Application/msedge.exe", Path(base) / "Google/Chrome/Application/chrome.exe"]
    else:
        candidatos += [Path(p) for p in (sh.which("google-chrome") or "", sh.which("chromium") or "", sh.which("microsoft-edge") or "") if p]
    for exe in candidatos:
        if exe.is_file():
            subprocess.Popen([str(exe), f"--app={url}", "--window-size=1280,900"])
            return
    webbrowser.open(url)


if __name__ == "__main__":
    config.PROYECTOS.mkdir(exist_ok=True)
    if EN_LA_WEB:
        app.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=7860,
                                                       allowed_paths=[str(config.PROYECTOS)], favicon_path=str(config.RAIZ / "icono.png"), css=CSS)
        raise SystemExit
    compartir = os.environ.get("PAGINA_IA_COMPARTIR") == "1"  # Google Colab: link público temporal
    clave = os.environ.get("PAGINA_IA_CLAVE", "")
    acceso = ("market3d", clave) if compartir and clave else None  # con link público, siempre con contraseña
    app.queue().launch(inbrowser=False, prevent_thread_lock=True, server_name="127.0.0.1", server_port=7860, share=compartir,
                       auth=acceso, auth_message="Página IA · usuario: market3d",
                       allowed_paths=[str(config.PROYECTOS)], favicon_path=str(config.RAIZ / "icono.png"), css=CSS)
    if os.environ.get("PAGINA_IA_SIN_VENTANA") != "1":
        abrir_ventana("http://127.0.0.1:7860")
    app.block_thread()
