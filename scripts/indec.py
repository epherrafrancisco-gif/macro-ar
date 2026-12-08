"""Planillas oficiales del INDEC (indec.gob.ar/ftp/cuadros), leídas directo.

Para qué: la API de series de datos.gob.ar copia estas mismas planillas, pero con días o semanas de atraso, a veces con meses
vacíos, y en 12/2026 estuvo caída varios días (HTTP 521). El INDEC las publica a las 16 h del día de difusión. Los robots
(update.py, actividad.py, quimica.py, vinos.py) siguen pidiendo a datos.gob.ar y DESPUÉS pisan con lo de acá.

Cada función devuelve {clave: {"AAAA-MM": valor}} (trimestres = primer mes del trimestre) o levanta un error: quien la llama lo
anota y deja lo que había. Nunca inventa datos. Necesita xlrd. robots.txt del INDEC: permite todo (revisado 08/12/2026).
"""
import csv
import re
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone

BASE = "https://www.indec.gob.ar/ftp/cuadros/"
UA = "Mozilla/5.0 (compatible; PulsoMacro/1.0; +https://pulsomacro.com.ar; contacto@pulsomacro.com.ar)"
MESES = {m: i + 1 for i, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}
LOCAL = None  # carpeta con planillas ya bajadas (solo para probar)
_cache = {}


def bajar(ruta, tries=2, timeout=45):
    if ruta in _cache:
        return _cache[ruta]
    if LOCAL:
        with open(f"{LOCAL}/{ruta.split('/')[-1]}", "rb") as f:
            return f.read()
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + ruta, headers={"User-Agent": UA}), timeout=timeout) as r:
                b = r.read()
            if b[:1] == b"<" or b[:5].lower() == b"<!doc":  # una dirección que no existe devuelve la portada, no un 404
                raise FileNotFoundError(f"{ruta}: no existe")
            _cache[ruta] = b
            return b
        except FileNotFoundError:
            raise
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    raise last


def libro(ruta):
    import xlrd
    return xlrd.open_workbook(file_contents=bajar(ruta))


def ultima(patron, meses=7):
    """La planilla más nueva de las que llevan el mes en el nombre (..._11_26.xls)."""
    a = datetime.now(timezone(timedelta(hours=-3))).date().replace(day=1)
    for _ in range(meses):
        try:
            return libro(patron.format(f"{a.month:02d}_{a.year % 100:02d}"))
        except FileNotFoundError:
            a = (a - timedelta(days=1)).replace(day=1)
    raise FileNotFoundError(patron)


def txt(v):
    return re.sub(r"\s+", " ", str(v)).strip()


def mes_de(v):
    return MESES.get(re.sub(r"[^a-z]", "", txt(v).lower().replace("setiembre", "septiembre")))


def anio_de(v):
    m = re.search(r"\b(?:19|20)\d\d\b", txt(v).replace(".0", ""))
    return int(m.group(0)) if m else None


def es_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def por_filas(sh, cols, col_anio, col_mes, dec=4):
    """Planillas con el año (solo en enero) y el mes en columnas. cols = {clave: número de columna}."""
    out, anio = {k: {} for k in cols}, None
    for r in range(sh.nrows):
        fila = sh.row_values(r)
        m = mes_de(fila[col_mes])
        a = anio_de(fila[col_anio])
        if a and (m or col_anio == col_mes):
            anio = a
        if not m or not anio:
            continue
        for k, c in cols.items():
            if es_num(fila[c]):
                out[k][f"{anio}-{m:02d}"] = round(float(fila[c]), dec)
    return controlar(out)


def controlar(out, minimo=12):
    """Que la planilla se haya leído bien: con datos, en orden y sin meses del futuro."""
    hoy = date.today().isoformat()[:7]
    for k, s in out.items():
        if len(s) < minimo:
            raise ValueError(f"{k}: solo {len(s)} datos (¿cambió la planilla?)")
        if max(s) > hoy:
            raise ValueError(f"{k}: fecha del futuro {max(s)} (¿cambió la planilla?)")
    return out


def emae():
    sh = libro("economia/sh_emae_mensual_base2004.xls").sheet_by_index(0)
    cab = next(sh.row_values(r) for r in range(8) if "Serie Original" in " ".join(map(txt, sh.row_values(r))))
    c = lambda t: next(i for i, v in enumerate(cab) if t in txt(v) and "ndice" in txt(v))
    return por_filas(sh, {"emae": c("Original"), "emae_d": c("Desestacional")}, 0, 1)


def comercio():
    sh = libro("economia/balanmensual.xls").sheet_by_index(0)
    cab = next(sh.row_values(r) for r in range(8) if "Exportaciones" in map(txt, sh.row_values(r)))
    c = lambda t: next(i for i, v in enumerate(cab) if txt(v) == t)
    out = por_filas(sh, {"expo": c("Exportaciones"), "impo": c("Importaciones"), "saldo": c("Saldo")}, 0, 1, 1)
    u = max(out["saldo"])
    if abs(out["expo"][u] - out["impo"][u] - out["saldo"][u]) > 1:
        raise ValueError("comercio: exportaciones − importaciones no da el saldo")
    return out


def canasta():
    sh = libro("sociedad/serie_cba_cbt.xls").sheet_by_index(0)
    out = {"cba": {}, "cbt": {}}
    for r in range(sh.nrows):
        f = sh.row_values(r)
        if es_num(f[0]) and f[0] > 40000 and es_num(f[1]) and es_num(f[3]):
            mes = (date(1899, 12, 30) + timedelta(days=int(f[0]))).isoformat()[:7]
            out["cba"][mes], out["cbt"][mes] = round(f[1], 2), round(f[3], 2)
    return controlar(out)


def salarios():
    filas = list(csv.DictReader(bajar("sociedad/indice_salarios.csv").decode("latin-1").splitlines(), delimiter=";"))
    cols = {"sal_total": "IS_indice_total", "sal_priv": "IS_sector_privado_registrado", "sal_pub": "IS_sector_publico",
            "sal_noreg": "IS_sector_no_registrado"}
    out = {k: {} for k in cols}
    for f in filas:
        d = re.fullmatch(r"\s*1/(\d+)/(\d{4})\s*", f.get("periodo") or "")
        if not d:
            continue
        for k, c in cols.items():
            v = (f.get(c) or "").replace(".", "").replace(",", ".")
            if re.fullmatch(r"\d+(\.\d+)?", v):
                out[k][f"{d.group(2)}-{int(d.group(1)):02d}"] = float(v)
    return controlar(out)


def _precios(sh, fila_ok, col0):
    """Planilla de precios medios: años y meses en las dos filas de títulos, un producto por fila."""
    fm = next(r for r in range(8) if sum(1 for v in sh.row_values(r) if mes_de(v)) > 5)
    anio, col = None, {}
    for c in range(col0, sh.ncols):
        anio = anio_de(sh.cell_value(fm - 1, c)) or anio
        m = mes_de(sh.cell_value(fm, c))
        if m and anio:
            col[c] = f"{anio}-{m:02d}"
    if len(set(col.values())) != len(col):
        raise ValueError("precios: meses repetidos (¿cambió la planilla?)")
    out = {}
    for r in range(fm + 1, sh.nrows):
        k = fila_ok(sh.row_values(r))
        if k:
            out[k] = {f: round(float(sh.cell_value(r, c)), 2) for c, f in col.items() if es_num(sh.cell_value(r, c)) and sh.cell_value(r, c) > 0}
    return controlar(out)


def precios():
    w = libro("economia/sh_ipc_precios_promedio.xls")
    gba = {"Asado": "c_asado", "Nalga": "c_nalga", "Cuadril": "c_cuadril", "Paleta": "c_paleta", "Carne picada común": "c_picada",
           "Pollo entero": "c_pollo", "Vino común": "vino"}
    reg = {"GBA": "rp_gba", "Pampeana": "rp_pampeana", "Noroeste": "rp_noa", "Noreste": "rp_nea", "Cuyo": "rp_cuyo", "Patagonia": "rp_patagonia"}
    out = _precios(w.sheet_by_name("GBA"), lambda f: gba.get(txt(f[0])), 2)
    out.update(_precios(w.sheet_by_name("Nacional"), lambda f: reg.get(txt(f[0])) if txt(f[1]) == "Carne picada común" else None, 3))
    return out


IPI = {"IPI Manufacturero": "general", "Sustancias y productos químicos": "quimica", "Productos químicos básicos": "basicos",
       "Agroquímicos": "agro", "Productos farmacéuticos": "farma", "Detergentes, jabones y productos personales": "deterg",
       "Pinturas": "pinturas", "Gases industriales": "gases", "Otros productos químicos": "otrosq",
       "Materias primas plásticas y caucho sintético": "mpp", "Carne vacuna": "ipi_carne"}


def ipi():
    a, w = date.today().year, None
    for y in (a, a - 1):
        try:
            w = libro(f"economia/sh_ipi_manufacturero_{y}.xls")
            break
        except FileNotFoundError:
            continue
    if w is None:
        raise FileNotFoundError("IPI manufacturero")
    sh = w.sheet_by_name("Cuadro 2")
    cab = next(sh.row_values(r) for r in range(8) if "IPI Manufacturero" in map(txt, sh.row_values(r)))
    return por_filas(sh, {IPI[txt(v)]: i for i, v in enumerate(cab) if txt(v) in IPI}, 1, 2)


def capacidad():
    sh = ultima("economia/sh_capacidad_{}.xls").sheet_by_index(0)
    cab = next(sh.row_values(r) for r in range(8) if "Nivel general" in map(txt, sh.row_values(r)))
    return por_filas(sh, {"general": next(i for i, v in enumerate(cab) if txt(v) == "Nivel general"),
                          "quimica": next(i for i, v in enumerate(cab) if txt(v).startswith("Sustancias"))}, 0, 0, 1)


def _trimestres(sh, fila_dato, dec=1):
    """Años en una fila y '1º trimestre' en la de abajo. Devuelve {AAAA-MM del primer mes: valor}."""
    ft = next(r for r in range(10) if sum(1 for v in sh.row_values(r) if re.match(r"[1-4].{0,3}\s*trim", txt(v), re.I)) > 5)
    anio, out = None, {}
    for c in range(1, sh.ncols):
        anio = anio_de(sh.cell_value(ft - 1, c)) or anio
        q = re.match(r"([1-4]).{0,3}\s*trim", txt(sh.cell_value(ft, c)), re.I)
        v = sh.cell_value(fila_dato, c)
        if q and anio and es_num(v) and v > 0:
            out[f"{anio}-{(int(q.group(1)) - 1) * 3 + 1:02d}"] = round(float(v), dec)
    return out


def pbi():
    """PBI a precios corrientes (millones de pesos, anualizado)."""
    w = ultima("economia/sh_oferta_demanda_{}.xls")
    for sh in w.sheets():
        t = " ".join(txt(v) for r in range(min(3, sh.nrows)) for v in sh.row_values(r)[:2])
        if "Oferta y demanda globales" in t and "precios corrientes" in t and "orcentaje" not in t:
            fila = next(r for r in range(sh.nrows) if "Producto Interno Bruto" in map(txt, sh.row_values(r)[:2]))
            return controlar({"pib": _trimestres(sh, fila)})
    raise ValueError("PBI: no encontré el cuadro a precios corrientes")


def desocupacion():
    sh = ultima("sociedad/cuadros_tasas_indicadores_eph_{}.xls").sheet_by_index(0)
    fila = next(r for r in range(sh.nrows) if any(re.match(r"(Tasa de )?desocupaci", txt(v), re.I) for v in sh.row_values(r)[:3]))
    return controlar({"desoc": _trimestres(sh, fila)})


IPC = {"0": "general", "01": "alimentos", "02": "bebidas", "03": "prendas", "04": "vivienda", "05": "equipamiento", "06": "salud",
       "07": "transporte", "08": "comunicacion", "09": "recreacion", "10": "educacion", "11": "restaurantes", "12": "varios",
       "Núcleo": "nucleo", "Regulados": "regulados", "Estacional": "estacionales"}


def ipc():
    """IPC nacional (dic-2016 = 100): nivel general, 12 divisiones y categorías."""
    b = bajar("economia/serie_ipc_divisiones.csv")
    try:
        t = b.decode("utf-8-sig")
    except UnicodeDecodeError:
        t = b.decode("latin-1")
    out = {k: {} for k in IPC.values()}
    for f in csv.DictReader(t.splitlines(), delimiter=";"):
        k = IPC.get((f.get("Codigo") or "").strip())
        p, v = (f.get("Periodo") or "").strip(), (f.get("Indice_IPC") or "").strip().replace(".", "").replace(",", ".")
        if k and (f.get("Region") or "").strip() == "Nacional" and re.fullmatch(r"\d{6}", p) and re.fullmatch(r"\d+(\.\d+)?", v):
            out[k][f"{p[:4]}-{p[4:]}"] = round(float(v), 4)
    return controlar(out)


NOTICIAS_MECON = "https://www.argentina.gob.ar/economia/noticias"


def fiscal(html=None):
    """Resultado fiscal del mes, del título del comunicado del Ministerio de Economía (sale ~2 semanas antes que en datos.gob.ar):
    'En octubre el Sector Público Nacional ... superávit financiero, $1.578.627 millones, y superávit primario de $1.931.156 millones'.
    Devuelve {"fin": {mes: millones de $}, "prim": {...}}; vacío si en la primera página no hay un comunicado que se entienda entero."""
    if html is None:
        with urllib.request.urlopen(urllib.request.Request(NOTICIAS_MECON, headers={"User-Agent": UA}), timeout=45) as r:
            html = r.read().decode("utf-8", "replace")
    out = {"fin": {}, "prim": {}}
    for anio, mpub, tit in re.findall(r"<time datetime='(\d{4})-(\d\d)-[^']*'>.*?</time>\s*<h3>(.*?)</h3>", html, re.S):
        tit = txt(tit)
        m = re.search(r"\b(" + "|".join(MESES) + r")\b", tit.lower())
        if "Sector Público Nacional" not in tit or not m or re.search(r"trimestre|semestre|acumul|en el año|meses", tit, re.I):
            continue
        val = {}
        for signo, cual, n in re.findall(r"(super[aá]vit|d[eé]ficit)\s+(financiero|primario)\D{0,25}\$\s?([\d.]+)\s+millones", tit, re.I):
            val["fin" if cual.lower() == "financiero" else "prim"] = float(n.replace(".", "")) * (1 if signo.lower().startswith("s") else -1)
        mes = MESES[m.group(1)]
        a = int(anio) - (1 if mes > int(mpub) else 0)
        if len(val) == 2 and val["fin"] <= val["prim"]:
            for k, v in val.items():
                out[k][f"{a}-{mes:02d}"] = v
    return out
