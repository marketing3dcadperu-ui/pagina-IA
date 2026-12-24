"""Subtítulos, etiquetas rojas, aviso de toma faltante y tarjeta de cierre animada."""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .config import ALTO, ANCHO, FPS, FUENTE_BLACK, FUENTE_EXTRA, FUENTE_ITALIC


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def ass_color(h):
    r, g, b = hex_rgb(h)
    return f"&H{b:02X}{g:02X}{r:02X}&"


def _t(seg):
    h, r = divmod(max(seg, 0), 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def subtitulos(palabras, marca, salida, fin_total=None, por_linea=3, hasta=None, cortes=None):
    """Palabra por palabra: texto negro con borde blanco y la palabra activa en el color de la marca."""
    activo = ass_color(marca["color_principal"])
    normal = ass_color(marca["color_texto"])
    cab = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
        "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: S,Montserrat Black,84,{normal[:-1].replace('&H', '&H00')},&H00141414,&H00FFFFFF,&H50000000,0,0,0,0,100,100,0,0,1,8,4,2,60,60,520,1\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    pals = [p for p in palabras if hasta is None or p["s"] < hasta]
    grupos, actual = [], []
    cortes = cortes or set()
    for i, p in enumerate(pals):
        actual.append(p)
        if len(actual) == por_linea or i in cortes or p["w"].rstrip().endswith((".", "?", "!", ",", ":")):
            grupos.append(actual)
            actual = []
    if actual:
        grupos.append(actual)
    lineas = []
    for gi, g in enumerate(grupos):
        sig = grupos[gi + 1][0]["s"] if gi + 1 < len(grupos) else (hasta or fin_total or g[-1]["e"] + 0.4)
        limpio = [p["w"].strip(" ,.;:¡!¿?\"«»").upper() for p in g]
        for k, p in enumerate(g):
            ini = p["s"]
            fin = g[k + 1]["s"] if k + 1 < len(g) else min(sig, p["e"] + 0.6)
            partes = []
            for j, w in enumerate(limpio):
                partes.append(f"{{\\c{activo}}}{w}{{\\c{normal}}}" if j == k else w)
            pop = "{\\fscx108\\fscy108\\t(0,90,\\fscx100\\fscy100)}" if k == 0 else ""
            lineas.append(f"Dialogue: 0,{_t(ini)},{_t(fin)},S,,0,0,0,,{pop}{' '.join(partes)}")
    Path(salida).write_text(cab + "\n".join(lineas) + "\n", encoding="utf-8")


def etiqueta(texto, marca, salida):
    f = ImageFont.truetype(str(FUENTE_ITALIC), 64)
    d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw = d0.textlength(texto, font=f)
    im = Image.new("RGBA", (int(tw + 90), 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((6, 10, im.width - 1, 119), 22, fill=(0, 0, 0, 90))
    d.rounded_rectangle((0, 0, im.width - 7, 108), 22, fill=hex_rgb(marca["color_principal"]))
    d.text((42, 16), texto, font=f, fill="white")
    im.save(salida)


def toma_faltante(texto, salida):
    """Pantalla de aviso donde falta una toma (así se ve en el borrador qué grabar)."""
    im = Image.new("RGB", (ANCHO, ALTO), (25, 25, 28))
    d = ImageDraw.Draw(im)
    f1 = ImageFont.truetype(str(FUENTE_BLACK), 80)
    f2 = ImageFont.truetype(str(FUENTE_EXTRA), 48)
    d.text((ANCHO / 2, 640), "FALTA TOMA", font=f1, fill=(255, 200, 0), anchor="mm")
    palabras, linea, y = texto.split(), "", 780
    for w in palabras:
        prueba = (linea + " " + w).strip()
        if d.textlength(prueba, font=f2) > ANCHO - 160:
            d.text((ANCHO / 2, y), linea, font=f2, fill="white", anchor="mm")
            y += 66
            linea = w
        else:
            linea = prueba
    d.text((ANCHO / 2, y), linea, font=f2, fill="white", anchor="mm")
    im.save(salida)


def _eob(x, s=1.7):
    x = min(max(x, 0), 1) - 1
    return x * x * ((s + 1) * x + s) + 1


def _eo(x):
    x = min(max(x, 0), 1)
    return 1 - (1 - x) ** 3


def tarjeta_cierre(marca, palabra, duracion, carpeta_frames):
    """Cierre animado: franjas, mascota con rebote, logo que entra, COMENTA PALABRA y datos de contacto."""
    carpeta_frames = Path(carpeta_frames)
    carpeta_frames.mkdir(parents=True, exist_ok=True)
    m = Path(marca["carpeta"])
    rojo, neg, fondo = hex_rgb(marca["color_principal"]), hex_rgb(marca["color_texto"]), hex_rgb(marca["color_fondo_cierre"])
    mascota = Image.open(m / "mascota.png").convert("RGBA") if (m / "mascota.png").exists() else None
    logo = Image.open(m / "logo.png").convert("RGBA") if (m / "logo.png").exists() else None
    decos = [Image.open(p).convert("RGBA") for p in sorted(m.glob("deco*.png"))][:4]
    if logo:
        caja = Image.new("RGBA", (logo.width + 40, logo.height + 20), (0, 0, 0, 0))
        ImageDraw.Draw(caja).rounded_rectangle((0, 0, caja.width - 1, caja.height - 1), 26, fill=neg)
        caja.alpha_composite(logo, (20, 10))
        logo = caja
    fC = ImageFont.truetype(str(FUENTE_ITALIC), 58)
    f1 = ImageFont.truetype(str(FUENTE_BLACK), 52)
    f2 = ImageFont.truetype(str(FUENTE_EXTRA), 46)
    f3 = ImageFont.truetype(str(FUENTE_EXTRA), 34)
    lineas = [(marca.get("direccion", ""), f2, (38, 40, 45)), (marca.get("whatsapp", ""), f1, rojo),
              (marca.get("redes", ""), f2, (38, 40, 45)), (marca.get("respaldo", ""), f3, (105, 108, 118))]
    alto_m = mascota.height if mascota else 0
    n = int(round(duracion * FPS))
    for fr in range(n):
        t = fr / FPS
        c = Image.new("RGBA", (ANCHO, ALTO), fondo + (255,))
        d = ImageDraw.Draw(c)
        off = int((1 - _eo(t / 0.45)) * 1400)
        d.polygon([(-200 + off, 560), (1300 + off, 180), (1300 + off, 520), (-200 + off, 900)], fill=rojo)
        d.polygon([(-200 - off, 1720), (1300 - off, 1500), (1300 - off, 1560), (-200 - off, 1780)], fill=neg)
        for i, (sp, (x, y)) in enumerate(zip(decos, [(60, 300), (860, 240), (40, 800), (880, 760)])):
            a = _eo((t - 0.5 - i * 0.08) / 0.4)
            if a > 0:
                s = sp.copy()
                s.putalpha(s.split()[3].point(lambda v, a=a: int(v * a)))
                c.alpha_composite(s, (x, y + int(10 * math.sin(t * 3 + i))))
        if mascota:
            sc = _eob((t - 0.25) / 0.5)
            if sc > 0:
                lw, lh = max(1, int(mascota.width * sc)), max(1, int(mascota.height * sc))
                c.alpha_composite(mascota.resize((lw, lh), Image.LANCZOS),
                                  ((ANCHO - lw) // 2, 150 + (alto_m - lh) + (int(6 * math.sin(t * 4)) if t > 0.8 else 0)))
        y = 150 + alto_m + 30
        if logo and t > 0.6:
            c.alpha_composite(logo, (int((ANCHO - logo.width) / 2 - (1 - _eob((t - 0.6) / 0.4, 1.2)) * 1300), y))
        y += (logo.height if logo else 0) + 50
        s2 = _eob((t - 1.05) / 0.3)
        if s2 > 0:
            tx = f'COMENTA "{palabra}"'
            tw = d.textlength(tx, font=fC)
            pill = Image.new("RGBA", (int(tw + 80), 100), (0, 0, 0, 0))
            pd = ImageDraw.Draw(pill)
            pd.rounded_rectangle((0, 0, pill.width - 1, 99), 18, fill=rojo)
            pd.text((40, 18), tx, font=fC, fill="white")
            pw, ph = max(1, int(pill.width * s2)), max(1, int(100 * s2))
            c.alpha_composite(pill.resize((pw, ph), Image.LANCZOS), ((ANCHO - pw) // 2, y + (100 - ph) // 2))
        y += 150
        for i, (tx, f, col) in enumerate(lineas):
            a = _eo((t - 1.35 - i * 0.12) / 0.3)
            if a > 0 and tx:
                tw = d.textlength(tx, font=f)
                capa = Image.new("RGBA", (ANCHO, 90), (0, 0, 0, 0))
                ImageDraw.Draw(capa).text(((ANCHO - tw) / 2, 0), tx, font=f, fill=col + (int(255 * a),))
                c.alpha_composite(capa, (0, y + int((1 - a) * 40)))
            y += 80 if i < 2 else 90
        c.convert("RGB").save(carpeta_frames / f"{fr:04d}.png")
    return n
