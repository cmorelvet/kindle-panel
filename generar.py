"""Genera panel.png, minimo.png y reloj.png (600x800, gris 8 bits) para el Kindle Touch."""
import calendar, json, math, sys, time, urllib.request
from html.parser import HTMLParser
from datetime import datetime
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont
import holidays

TZ = ZoneInfo("America/Santiago")
LAT, LON = -33.443, -70.654  # Santiago centro
ACCIONES = ["BSANTANDER", "CHILE", "LTM", "MALLPLAZA", "PARAUCO", "CFMITNIPSA"]
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()
FUENTE = "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf"

def f(t, negrita=False):
    return ImageFont.truetype(FUENTE % ("-Bold" if negrita else ""), t)

def bajar(url):
    for intento in range(3):
        try:
            pet = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(pet, timeout=20) as r:
                return json.load(r)
        except Exception as e:
            print("fallo", url, e, file=sys.stderr)
            time.sleep(3 * (intento + 1))
    return None

def accion(nemo):
    """(precio, variacion %, fecha del precio) o None."""
    d = bajar(f"https://query1.finance.yahoo.com/v8/finance/chart/{nemo}.SN?range=1mo&interval=1d")
    try:
        res = d["chart"]["result"][0]
        precio = res["meta"]["regularMarketPrice"]
        dia = datetime.fromtimestamp(res["meta"]["regularMarketTime"], TZ).date()
        previos = [c for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"])
                   if c is not None and datetime.fromtimestamp(t, TZ).date() < dia]
        var = (precio / previos[-1] - 1) * 100 if previos else None
        return precio, var, dia
    except Exception as e:
        print("sin dato", nemo, e, file=sys.stderr)
        return None

class Filas(HTMLParser):
    """Junta las celdas de cada fila de las tablas."""
    def __init__(self):
        super().__init__()
        self.filas, self.celda = [], None
    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.filas.append([])
        elif tag in ("td", "th"):
            self.celda = ""
    def handle_data(self, texto):
        if self.celda is not None:
            self.celda += texto
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.celda is not None and self.filas:
            self.filas[-1].append(self.celda.strip())
            self.celda = None

def uf_de_html(html, hoy):
    """La tabla anual del SII tiene filas de 13 celdas: dia y los 12 meses."""
    t = Filas()
    t.feed(html)
    for fila in t.filas:
        if len(fila) == 13 and fila[0] == str(hoy.day):
            valor = float(fila[hoy.month].replace(".", "").replace(",", "."))
            if 10000 < valor < 1000000:
                return valor
    raise ValueError("no encontre la UF en la tabla")

def uf(hoy):
    """UF de hoy segun el SII, o None."""
    url = f"https://www.sii.cl/valores_y_fechas/uf/uf{hoy.year}.htm"
    try:
        pet = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(pet, timeout=20) as r:
            crudo = r.read()
        v = uf_de_html(crudo.decode("utf-8", "replace"), hoy)
        print("UF", v)
        return v
    except Exception as e:
        print("sin UF", e, file=sys.stderr)
        return None

def titulares_de_xml(xml):
    """[(fecha, titulo)] de un RSS, del mas nuevo al mas antiguo."""
    lista = []
    for item in ET.fromstring(xml).iter("item"):
        titulo = " ".join((item.findtext("title") or "").split())
        fecha = item.findtext("pubDate")
        if titulo and fecha:
            lista.append((parsedate_to_datetime(fecha).astimezone(TZ), titulo))
    return sorted(lista, reverse=True)

def titulares():
    try:
        pet = urllib.request.Request("https://es.euronews.com/rss", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(pet, timeout=20) as r:
            lista = titulares_de_xml(r.read())
        print("titulares", len(lista))
        return lista
    except Exception as e:
        print("sin titulares", e, file=sys.stderr)
        return []

def partir(texto, fuente, ancho, maximo=3):
    lineas = [""]
    for palabra in texto.split():
        prueba = (lineas[-1] + " " + palabra).strip()
        if fuente.getlength(prueba) <= ancho or not lineas[-1]:
            lineas[-1] = prueba
        else:
            lineas.append(palabra)
    if len(lineas) > maximo:
        lineas = lineas[:maximo]
        while fuente.getlength(lineas[-1] + "…") > ancho and " " in lineas[-1]:
            lineas[-1] = lineas[-1].rsplit(" ", 1)[0]
        lineas[-1] += "…"
    return lineas

def datos():
    return {
        "clima": bajar(f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
                       "&current=temperature_2m,weather_code,is_day&daily=temperature_2m_min,temperature_2m_max"
                       "&forecast_days=3&timezone=America%2FSantiago"),
        "noticias": titulares(),
        "uf": uf(datetime.now(TZ)),
        "cambio": bajar("https://open.er-api.com/v6/latest/USD"),
        "acciones": {n: accion(n) for n in ACCIONES},
    }

def num(x):
    dec = 2 if x < 1000 else 0
    if x < 1:
        dec = 3
    return f"{x:,.{dec}f}".replace(",", "_").replace(".", ",").replace("_", ".")

def dibujar(d, ahora, nota=""):
    img = Image.new("L", (600, 800), 255)
    g = ImageDraw.Draw(img)
    der = lambda x, y, t, fu: g.text((x, y), t, font=fu, fill=0, anchor="ra")
    cen = lambda x, y, t, fu, c=0: g.text((x, y), t, font=fu, fill=c, anchor="ma")
    linea = lambda y: g.line((20, y, 580, y), fill=0, width=2)

    # Arriba a la izquierda queda libre (20,15)-(350,135): ahi el Kindle pinta la hora.
    cl = d.get("clima")
    der(580, 44, (num_t(cl["current"]["temperature_2m"]) if cl else "s/d") + " °C", f(48, True))
    g.text((20, 142), f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month-1]}", font=f(26), fill=0)
    linea(182)
    if cl:
        dia = cl["daily"]
        for i, (fe, mn, mx) in enumerate(zip(dia["time"], dia["temperature_2m_min"], dia["temperature_2m_max"])):
            x = 113 + i * 187
            cen(x, 191, f"{fe[8:]}/{fe[5:7]}", f(17))
            cen(x, 213, f"{round(mn)}° / {round(mx)}°", f(23, True))
    linea(248)

    g.text((20, 257), f"{MESES[ahora.month-1].upper()} {ahora.year}", font=f(21, True), fill=0)
    # Sabado y domingo con fondo gris (204 es uno de los 16 niveles de la tinta electronica).
    semanas = len(calendar.monthcalendar(ahora.year, ahora.month))
    g.rectangle((424, 284, 580, 314 + (semanas - 1) * 27 + 24), fill=204)
    for i, n in enumerate("Lu Ma Mi Ju Vi Sá Do".split()):
        cen(60 + i * 80, 288, n, f(17, True))
    feriados = holidays.country_holidays("CL", years=ahora.year)
    for fila, semana in enumerate(calendar.monthcalendar(ahora.year, ahora.month)):
        y = 314 + fila * 27
        for i, n in enumerate(semana):
            if not n:
                continue
            x = 60 + i * 80
            if n == ahora.day:
                g.rectangle((x - 28, y - 3, x + 28, y + 23), fill=0)
            elif i < 5 and ahora.replace(day=n).date() in feriados:
                g.rectangle((x - 28, y - 3, x + 28, y + 23), fill=204)
            cen(x, y, str(n), f(19, n == ahora.day), 255 if n == ahora.day else 0)
    linea(480)

    g.text((20, 489), "ACCIONES", font=f(19, True), fill=0)
    der(420, 491, "Precio $", f(15))
    der(580, 491, "Var. día", f(15))
    for i, nemo in enumerate(ACCIONES):
        y = 520 + i * 37
        v = d["acciones"].get(nemo)
        g.text((20, y), nemo, font=f(22), fill=0)
        if not v:
            der(420, y, "s/d", f(22))
            continue
        precio, var, fecha = v
        if fecha != ahora.date():
            g.text((215, y + 5), f"al {fecha:%d/%m}", font=f(14), fill=80)
        der(420, y, num(precio), f(22, True))
        der(580, y, "s/d" if var is None else f"{var:+.2f}%".replace(".", ","), f(22))
    linea(740)

    partes = ["UF " + ("s/d" if not d.get("uf") else
              "$" + f"{d['uf']:,.2f}".replace(",", "_").replace(".", ",").replace("_", "."))]
    ca = d.get("cambio")
    if ca:
        clp = ca["rates"]["CLP"]
        partes += [f"USD ${num(clp)}", f"EUR ${num(clp / ca['rates']['EUR'])}"]
    g.text((20, 747), "    ".join(partes), font=f(19, True), fill=0)
    g.text((20, 776), nota or f"Actualizado {ahora:%d/%m %H:%M} · Yahoo, Open-Meteo, SII, ER-API",
           font=f(14), fill=60)
    return img

def minimo(d, ahora):
    """Pantalla minimalista. Hora y bateria las pinta el Kindle en las mismas posiciones."""
    img = Image.new("L", (600, 800), 255)
    g = ImageDraw.Draw(img)
    cen = lambda x, y, t, fu, c=0: g.text((x, y), t, font=fu, fill=c, anchor="ma")
    cl = d.get("clima")
    g.text((580, 44), (num_t(cl["current"]["temperature_2m"]) if cl else "s/d") + " °C",
           font=f(48, True), fill=0, anchor="ra")
    g.text((20, 142), f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month-1]}", font=f(26), fill=0)
    g.line((20, 182, 580, 182), fill=0, width=2)
    if cl:
        dia = cl["daily"]
        for i, (fe, mn, mx) in enumerate(zip(dia["time"], dia["temperature_2m_min"], dia["temperature_2m_max"])):
            x = 113 + i * 187
            cen(x, 191, f"{fe[8:]}/{fe[5:7]}", f(17))
            cen(x, 213, f"{round(mn)}° / {round(mx)}°", f(23, True))
    g.line((20, 248, 580, 248), fill=0, width=2)
    g.text((20, 261), "NOTICIAS INTERNACIONALES", font=f(19, True), fill=0)
    y, fuente = 297, f(22)
    for fecha, titulo in d.get("noticias") or []:
        lineas = partir(titulo, fuente, 482)
        alto = len(lineas) * 28
        if y + alto > 766:
            break
        marca = f"{fecha:%H:%M}" if fecha.date() == ahora.date() else f"{fecha:%d/%m}"
        g.text((20, y + 3), marca, font=f(17, True), fill=60)
        for i, linea in enumerate(lineas):
            g.text((94, y + i * 28), linea, font=fuente, fill=0)
        y += alto + 13
    if not d.get("noticias"):
        g.text((20, y), "Sin titulares por ahora.", font=fuente, fill=0)
    g.text((20, 778), f"Actualizado {ahora:%d/%m %H:%M} · Euronews, Open-Meteo", font=f(14), fill=60)
    return img

def estado(codigo):
    """(icono, texto) para un codigo de tiempo de Open-Meteo."""
    for codigos, icono, texto in (
            ((0,), "sol", "Despejado"), ((1,), "sol", "Mayormente despejado"),
            ((2,), "parcial", "Parcial nublado"), ((3,), "nube", "Nublado"),
            ((45, 48), "niebla", "Niebla"), ((51, 53, 55, 56, 57), "lluvia", "Llovizna"),
            ((61, 63, 65, 66, 67), "lluvia", "Lluvia"), ((80, 81, 82), "lluvia", "Chubascos"),
            ((71, 73, 75, 77, 85, 86), "nieve", "Nieve"), ((95, 96, 99), "tormenta", "Tormenta")):
        if codigo in codigos:
            return icono, texto
    return None, ""

def icono(g, x, y, tipo, de_dia):
    """Dibuja el icono del tiempo centrado en (x, y), en unos 90x90 px."""
    def astro(cx, cy, r):
        if not de_dia:
            g.ellipse((cx - r, cy - r, cx + r, cy + r), fill=0)
            g.ellipse((cx - r * .3, cy - r * 1.3, cx + r * 1.7, cy + r * .7), fill=255)
            return
        g.ellipse((cx - r, cy - r, cx + r, cy + r), outline=0, width=5)
        for k in range(8):
            a = k * math.pi / 4
            g.line((cx + r * 1.4 * math.cos(a), cy + r * 1.4 * math.sin(a),
                    cx + r * 1.95 * math.cos(a), cy + r * 1.95 * math.sin(a)), fill=0, width=5)

    def nube(cx, cy):
        formas = ((-42, -4, -6, 28), (-24, -26, 20, 20), (2, -12, 42, 28))
        for borde, color in ((5, 0), (0, 255)):
            for x0, y0, x1, y1 in formas:
                g.ellipse((cx + x0 - borde, cy + y0 - borde, cx + x1 + borde, cy + y1 + borde), fill=color)
            g.rectangle((cx - 24, cy + 4 - borde, cx + 22, cy + 28 + borde), fill=color)

    if tipo == "sol":
        astro(x, y, 22)
    elif tipo == "parcial":
        astro(x + 14, y - 16, 16)
        nube(x - 4, y + 8)
    elif tipo == "nube":
        nube(x, y)
    elif tipo == "niebla":
        for k in range(4):
            g.line((x - 40, y - 24 + k * 16, x + 40, y - 24 + k * 16), fill=0, width=6)
    elif tipo:
        nube(x, y - 12)
        for k in (-22, 0, 22):
            if tipo == "lluvia":
                g.line((x + k + 5, y + 25, x + k - 5, y + 43), fill=0, width=5)
            elif tipo == "nieve":
                g.ellipse((x + k - 5, y + 29, x + k + 5, y + 39), fill=0)
        if tipo == "tormenta":
            g.polygon(((x + 4, y + 18), (x - 14, y + 34), (x - 2, y + 34), (x - 8, y + 48),
                       (x + 14, y + 28), (x + 2, y + 28)), fill=0)

def reloj(d, ahora):
    """Hora grande, clima y mes. El Kindle pinta la hora (20,12)-(580,212),
    la bateria (401,762) y el aviso sin red (430,432): esas zonas quedan libres."""
    img = Image.new("L", (600, 800), 255)
    g = ImageDraw.Draw(img)
    gris = 221
    cen = lambda x, y, t, fu, c=0, a="ma": g.text((x, y), t, font=fu, fill=c, anchor=a)
    linea = lambda y: g.line((20, y, 580, y), fill=0, width=2)
    cen(300, 216, f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month-1]}", f(30))
    linea(270)

    cl = d.get("clima")
    if cl:
        actual, dia = cl["current"], cl["daily"]
        tipo, texto = estado(actual.get("weather_code"))
        icono(g, 70, 335, tipo, actual.get("is_day", 1))
        g.text((135, 290), num_t(actual["temperature_2m"]) + "°", font=f(66, True), fill=0)
        g.text((137, 372), texto, font=f(24 if len(texto) < 17 else 18), fill=0)
        for i, (fe, mn, mx) in enumerate(zip(dia["time"], dia["temperature_2m_min"], dia["temperature_2m_max"])):
            y = 297 + i * 34
            fecha = datetime.fromisoformat(fe).date()
            nombre = "Hoy" if fecha == ahora.date() else DIAS[fecha.weekday()][:3].capitalize()
            g.text((385, y), nombre, font=f(22, i == 0), fill=0)
            g.text((580, y), f"{round(mn)}° / {round(mx)}°", font=f(22, i == 0), fill=0, anchor="ra")
    else:
        g.text((20, 310), "Sin datos del tiempo.", font=f(24), fill=0)
    linea(412)

    g.text((20, 428), f"{MESES[ahora.month-1].upper()} {ahora.year}", font=f(26, True), fill=0)
    for i, n in enumerate("Lu Ma Mi Ju Vi Sá Do".split()):
        cen(60 + i * 80, 474, n, f(20, True))
    feriados = holidays.country_holidays("CL", years=ahora.year)
    semanas = calendar.monthcalendar(ahora.year, ahora.month)
    paso = min(52, 260 // len(semanas))
    g.rectangle((424, 504, 580, 504 + paso * len(semanas) - 1), fill=gris)
    for fila, semana in enumerate(semanas):
        for i, n in enumerate(semana):
            if not n:
                continue
            x, y = 60 + i * 80, 504 + fila * paso + paso // 2
            caja = (x - 34, y - paso // 2 + 3, x + 34, y + paso // 2 - 3)
            es_hoy = n == ahora.day
            if es_hoy:
                g.rectangle(caja, fill=0)
            elif i < 5 and ahora.replace(day=n).date() in feriados:
                g.rectangle(caja, fill=gris)
            cen(x, y, str(n), f(27, es_hoy), 255 if es_hoy else 0, "mm")
    g.text((20, 770), f"Actualizado {ahora:%d/%m %H:%M} · Open-Meteo", font=f(14), fill=60)
    return img

def num_t(t):
    return f"{t:.1f}".replace(".", ",")

if __name__ == "__main__":
    d = datos()
    if not d["clima"] and not any(d["acciones"].values()):
        sys.exit("Sin datos: no se publica, el Kindle conserva la imagen anterior.")
    print({k: bool(v) for k, v in d["acciones"].items()})
    ahora = datetime.now(TZ)
    dibujar(d, ahora).save("panel.png")
    minimo(d, ahora).save("minimo.png")
    reloj(d, ahora).save("reloj.png")
