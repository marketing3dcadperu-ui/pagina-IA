# Página IA · editor de videos gratis

App que corre en tu PC. Le pides el video como a un editor, eliges tus clips y te devuelve un video vertical (1080×1920) listo para TikTok, Reels o Shorts.

**Costo:** S/ 0. Usa el plan gratis de Groq para el guion, edge-tts para la voz y ffmpeg en tu PC para editar.

## Cómo se usa: chat

La primera pestaña, **💬 Chat**, funciona como hablar con un editor:

1. **Le pasas los clips.** Pegas el link de tu carpeta de Google Drive o subes los clips con 📎.
2. **Le pides el video** con los datos reales.
3. **Te responde** con el guion, la toma de cada frase y las tomas que faltan.
4. **Pides cambios con tus palabras**, por ejemplo "cambia la toma 3 por la del techo" o "pon la etiqueta KOBRA X".
5. **Escribe "sí, genéralo"** y el video aparece dentro del chat, listo para descargar.

## Qué hace

1. **Revisa tus clips.** La IA mira 4 fotogramas de cada clip y escribe qué se ve. Tú puedes corregir esa descripción.
2. **Escribe el guion** al estilo de 3D CAD Perú:
   - un gancho con pregunta ("¿Sabías que…?");
   - los pasos con "lo primero, después, finalmente";
   - datos concretos;
   - la frase de contacto: "Comenta ___ y nos contactaremos por interno".
3. **Elige la toma de cada frase.** Si no tienes una toma que muestre lo que dice la voz, te lo avisa en la lista **"Tomas que faltan"**, con el plano y el ángulo que hay que grabar. No rellena el hueco con otro clip.
4. **Arma el video:**
   - gancho con zoom y sonido al inicio;
   - una transición en cada cambio de escena;
   - etiquetas rojas en los datos clave;
   - subtítulos palabra por palabra (negro con la palabra activa en rojo);
   - voz en off;
   - música;
   - efectos de sonido (swoosh, whip, pop, tecleo en "comenta", golpe al salir el logo);
   - cierre animado de la marca.
5. **Convierte los videos HDR del iPhone** para que no salgan amarillos.

## Usar en el navegador (sin instalar, gratis)

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/marketing3dcadperu-ui/pagina-IA/blob/main/PaginaIA_Colab.ipynb)

1. Pulsa el botón y luego **Entorno de ejecución → Ejecutar todo**.
2. Acepta el permiso de Google Drive.
3. Abre el link `https://….gradio.live` que aparece abajo.

En la pestaña Clips usa la carpeta de tu Drive, por ejemplo `/content/drive/MyDrive/Market3D/casita`. Los videos se guardan en `Mi unidad/PaginaIA-videos`.

## Instalar (Windows, una sola vez)

1. Descarga el repo: botón verde **Code → Download ZIP**. Descomprímelo, por ejemplo en `Documentos\pagina-IA`.
2. Doble clic en **`instalar.bat`**. En el Explorador aparece como **"instalar"** de tipo "Archivo por lotes", porque Windows oculta la extensión. Instala Python, ffmpeg y las librerías, y crea el acceso directo **"Pagina IA"** en tu escritorio.
   - Si Windows muestra "Windows protegió su PC", pulsa **Más información → Ejecutar de todas formas**.
   - Si te pide cerrar y volver a abrir, hazlo.
   - Si se instaló ffmpeg, reinicia la PC una vez.
3. Abre **"Pagina IA"** desde tu escritorio (o `iniciar.bat`). La app se abre en su propia ventana, con el león como icono. Para apagarla, cierra la ventana negra minimizada.

En Mac o Linux: `./instalar.sh` y luego `./iniciar.sh`. Antes necesitas tener `python3` y `ffmpeg`.

## Clave de Groq (gratis)

1. Entra a console.groq.com con tu cuenta. Es la misma que usa Cadi.
2. Ve a **API Keys → Create API Key**.
3. En la app, abre la pestaña **Ajustes**, pega la clave y pulsa **Guardar y probar**.

La clave se guarda solo en tu PC, en `ajustes.json`, y no se sube a GitHub.

**Sin clave**, la app también funciona:
- describes tú cada clip;
- en la pestaña Guion pulsas **"Sin IA: usar mi texto como voz en off"**.

## Uso

1. **Clips.** Escribe la carpeta donde están tus clips o súbelos. Puede ser tu carpeta de Google Drive para escritorio, por ejemplo `G:\Mi unidad\Market3D\casita`. Pulsa **Analizar clips** y corrige las descripciones si hace falta.
2. **Guion.** Escribe el pedido con los datos reales. Por ejemplo:
   > Video de la casita navideña para Market 3D. Impresa en la Kobra X, 50 g, dos colores. Mostrar cómo se arma. Que comenten CASITA.

   Pulsa **Proponer guion con IA** y revisa el guion, las tomas y las tomas que faltan. Puedes cambiar cualquier cosa en "Editar el plan a mano (JSON)".
3. **Video.** Elige la voz y pulsa **Generar video**.
   - Si quieres usar tu propia voz, graba el guion y súbelo en "usa tu propia voz grabada". Whisper saca los tiempos de cada palabra.
   - La primera vez se descarga el modelo de Whisper (~500 MB).

Los videos quedan en `proyectos/`. En cada carpeta también se guarda `plan.json`, para rehacer el video con cambios.

**Tiempo de render:** unos 2 minutos para un video de 35 s en una PC normal. La opción "Vista rápida" lo hace más rápido.

## Automatizar (sin abrir la app)

```
python crear_video.py --clips "G:\Mi unidad\casita" --pedido "Video de la casita, Kobra X, 50 g, que comenten CASITA"
python crear_video.py --clips carpeta --pedido "..." --solo-guion
python crear_video.py --clips carpeta --plan proyectos\...\plan.json
```

## Personalizar

- **Reglas de edición:** están en `motor/reglas.md`. La IA las lee antes de cada guion; edítalas cuando quieras corregir algo.
- **Otra marca** (por ejemplo, 3D CAD Perú):
  1. Copia `marcas/market3d` a `marcas/3dcadperu`.
  2. Cambia los colores, textos y voz en `marca.json`.
  3. Reemplaza `logo.png`, `mascota.png` y `deco1-4.png`.
  4. Aparecerá en el menú "Marca".
- **Sonidos y música:** pon archivos `.wav` en `biblioteca/sonidos` y `.mp3` en `biblioteca/musica`. Para usar otra música, cámbiala en `marca.json`.
- **Voces:** Alex y Camila (Perú), y voces de México, Argentina y Colombia. La lista está en `motor/config.py`.

## Límites

- **No genera videos con IA.** Hacerlo cuesta créditos en Seedance o MAGI. La app te dice qué tomas faltan; las grabas tú.
- **El modelo gratis de Groq tiene menos criterio** que un editor. Revisa el guion y las tomas antes de generar. Si te pasas del límite gratis (muchas pruebas seguidas), espera un minuto.
- **edge-tts no es un servicio oficial de Microsoft.** Si deja de funcionar, usa tu voz grabada.

## Licencias

- Fuente: Montserrat, licencia SIL OFL (`fuentes/OFL-Montserrat.txt`).
- Sonidos, música y gráficos de marca: propiedad de 3D CAD Perú / Market 3D.
