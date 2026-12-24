"""Crear un video sin abrir la interfaz (para automatizar).

Ejemplos:
  python crear_video.py --clips "G:\\Mi unidad\\casita" --pedido "Video de la casita, Kobra X, 50 g, que comenten CASITA"
  python crear_video.py --clips carpeta --plan proyectos\\...\\plan.json          (rehacer con un plan editado)
  python crear_video.py --clips carpeta --pedido "..." --solo-guion             (solo ver guion y tomas faltantes)
"""
import argparse
import json
import sys

from motor import clips as C
from motor import config, guion, render


def main():
    ap = argparse.ArgumentParser(description="Página IA: crea un video desde tus clips.")
    ap.add_argument("--clips", required=True, help="carpeta con tus videos y fotos")
    ap.add_argument("--pedido", help="qué video quieres (la IA escribe el guion)")
    ap.add_argument("--texto", help="sin IA: tu texto exacto de voz en off")
    ap.add_argument("--palabra", default="INFO", help="palabra para comentar (modo --texto)")
    ap.add_argument("--plan", help="usar un plan.json ya hecho")
    ap.add_argument("--marca", default="market3d")
    ap.add_argument("--voz", default=None, help="ej.: es-PE-CamilaNeural")
    ap.add_argument("--mi-voz", default=None, help="archivo de audio con tu voz grabada")
    ap.add_argument("--rapido", action="store_true", help="vista rápida")
    ap.add_argument("--solo-guion", action="store_true")
    a = ap.parse_args()

    marca = config.cargar_marca(a.marca)
    print("Analizando clips…")
    lista = C.analizar(a.clips, progreso=lambda p, m: print(" ", m))
    if a.plan:
        plan = guion.validar(json.load(open(a.plan, encoding="utf-8")), lista, marca)
    elif a.pedido:
        plan = guion.proponer(a.pedido, lista, marca)
    elif a.texto:
        plan = guion.plan_manual(a.texto, lista, marca, a.palabra.upper())
    else:
        sys.exit("Falta --pedido, --texto o --plan")
    print(guion.resumen_texto(plan))
    if a.solo_guion:
        return
    if plan["tomas_faltantes"]:
        print(f"\n⚠️  Faltan {len(plan['tomas_faltantes'])} toma(s). Se marcarán con 'FALTA TOMA' en el video.\n")
    carpeta = render.carpeta_proyecto(plan["titulo"])
    render.renderizar(plan, lista, marca, carpeta, voz_archivo=a.mi_voz, voz_nombre=a.voz, rapido=a.rapido)


if __name__ == "__main__":
    main()
