"""Actualiza data.json de Pulso Macro con los datos más recientes.

Fuentes:
  - Ámbito (históricos de dólares y riesgo país)
  - BCRA, API de estadísticas monetarias v4.0 (reservas, mayorista, base,
    tasas, depósitos, inflación, expectativas y compras de divisas del BCRA;
    estas últimas se piden siempre desde el 1 de enero para los acumulados)
  - DolarApi (cripto y tarjeta del día)
  - FRED (inflación de EE.UU., para el dólar a precios de hoy)

Uso: python scripts/update.py [--dias N] [--historia]
Revisa los últimos N días (10 por defecto), así se completan solos los días
que el BCRA publica con atraso o que una corrida anterior no pudo traer.
Nunca inventa datos: si una fuente falla, ese campo queda como estaba.
"""

import argparse
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
TZ_AR = timezone(timedelta(hours=-3))
UA = "Mozilla/5.0 (compatible; PulsoMacro/1.0; +https://pulsomacro.com.ar; contacto@pulsomacro.com.ar)"

AMBITO = {
    # campo: (ruta, tipo)  tipo "cv" = compra/venta, "v" = un solo valor
    "blue": ("dolar/informal", "cv"),
    "oficial": ("dolar/oficial", "cv"),
    "mep": ("dolarrava/mep", "v"),
    "ccl": ("dolarrava/cl", "v"),
    "riesgo": ("riesgopais", "n"),
    "merval": ("indice/.merv", "idx"),  # columnas: Fecha, Apertura, Último, ...; se pide desde el 1/1
}
# Merval: desde el 19/10/2026 lo administra MSCI ("MSCI Merval") con base 100.000 al cierre del 16/10/2026.
# Ámbito y CNBC dejaron de publicarlo el 16/10. Desde el 19/10 los cierres salen de Rava; la historia anterior
# (S&P Merval de Ámbito) se re-expresa en la base nueva (encadenada: mismas variaciones, 16/10 = 100.000).
MERVAL_BASE_FECHA = "2026-10-16"
MERVAL_FACTOR = 100000 / 2843310.56  # cierre del S&P Merval el 16/10/2026 según Ámbito
RAVA_MERVAL = "https://www.rava.com/cotizaciones/historico/merval/"

# Se piden siempre desde el 1 de diciembre del año anterior: hacen falta para el
# ranking "¿Qué le ganó a la inflación?" (rendimiento desde el último cierre del año pasado).
AMBITO_LARGO = {"merval", "blue", "oficial", "mep", "ccl", "riesgo"}
BCRA_DIARIO = {1: "reservas", 5: "mayorista", 15: "base", 7: "badlar", 44: "tamar", 12: "pf", 108: "depusd"}
BCRA_MENSUAL = {27: "infl", 28: "inflYoY", 29: "expect"}
# Series diarias que se piden desde el 1 de enero del año en curso (para los
# acumulados anuales). 78 = variación de reservas por compra de divisas en el
# MULC, en millones de USD (negativo = el BCRA vendió).
BCRA_ANUAL = {78: "compras", 158: "bopreal"}
BCRA_LARGO = {5, 12}  # mayorista y plazo fijo: también desde el 1/12 del año anterior
# Series del BCRA que se guardan por mes (desde HISTORIA): "prom" = promedio del
# mes, "fin" = último dato del mes. Sirven para los agregados en términos reales
# y en % del PBI, y para la historia de los pasivos remunerados del BCRA.
HISTORIA = "2023-01-01"
BCRA_MENSUALIZAR = {
    15: ("base", "prom"), 109: ("m2", "prom"), 197: ("m2t", "prom"), 30: ("cer", "prom"),
    155: ("leliq", "fin"), 152: ("pases", "fin"), 196: ("lefi", "fin"),
}
# API de series de datos.gob.ar (INDEC y Hacienda).
DATOSGOB_MENSUAL = {
    "452.3_RESULTADO_RIO_0_M_18_54": "prim",   # resultado primario SPN, millones $
    "452.3_RESULTADO_ERO_0_M_20_25": "fin",    # resultado financiero SPN, millones $
    "74.3_IET_0_M_16": "expo",                 # exportaciones, MUSD
    "74.3_IIT_0_M_25": "impo",                 # importaciones, MUSD
    "74.3_ISC_0_M_19": "saldo",                # saldo comercial, MUSD
}
DATOSGOB_TRIM = {"166.2_PPIB_0_0_3": "pib"}  # PBI a precios corrientes, millones $ (valor anualizado)
# Historia larga de dólares para "Dólar a precios de hoy" (clave "historico" de
# data.json, una fila por mes con promedios). Arranca en 2017 porque antes el IPC
# oficial (y por lo tanto el CER) estaba manipulado. La primera vez (o con
# --historia) se baja todo desde HIST_DOLAR; después, solo desde el mes anterior.
HIST_DOLAR = "2017-01-01"
HIST_AMBITO = {"ofi": "dolar/oficial", "blue": "dolar/informal", "mep": "dolarrava/mep", "ccl": "dolarrava/cl"}
HIST_BCRA = {5: "may", 30: "cer"}
# Inflación de EE.UU. (CPI-U sin desestacionalizar, BLS vía FRED, CSV sin clave).
FRED_CPI = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCNS&cosd=2016-12-01"
BLS_CPI = "CUUR0000SA0"  # la misma serie en la API del BLS (respaldo si FRED falla)
ESTADO = ROOT / "estado.json"  # resultado de la última corrida, para revisar fuentes caídas

log_ok, log_err = [], []


def get_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/csv,text/plain,*/*"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def get_json(url):
    return json.loads(get_text(url))


def con_reintento(fn, *args, intentos=3, espera=4):
    """Para las descargas largas: si la fuente corta (límite de pedidos), espera y reintenta."""
    for i in range(intentos):
        try:
            return fn(*args)
        except Exception:  # noqa: BLE001
            if i == intentos - 1:
                raise
            time.sleep(espera * (i + 1))


def num_ar(s):
    """'1.545,12' -> 1545.12"""
    return float(str(s).strip().replace(".", "").replace(",", "."))


def fecha_ambito(s):
    s = s.replace("\\/", "/").replace("-", "/")
    d, m, y = s.split("/")
    return f"{y}-{m.zfill(2)}-{d.zfill(2)}"


# Días de semana sin rueda en BYMA (feriados nacionales y cierres especiales). El 7 y el 24/12/2026 SÍ hay rueda.
# PENDIENTE cada diciembre: cargar los del año siguiente (byma.com.ar/mercado/calendario-bursatil). Misma lista: FER_AR en index.html y /terminal/.
SIN_RUEDA = set("""2026-11-09 2026-11-10 2026-11-23 2026-12-08 2026-12-25 2027-01-01 2027-02-08 2027-02-09 2027-03-24 2027-03-26
2027-04-02 2027-05-25 2027-06-21 2027-07-09 2027-08-16 2027-10-11 2027-12-08""".split())


def hay_rueda(f):
    return date.fromisoformat(f).weekday() < 5 and f not in SIN_RUEDA


def rueda_anterior(f):
    d = date.fromisoformat(f) - timedelta(days=1)
    while not hay_rueda(d.isoformat()):
        d -= timedelta(days=1)
    return d.isoformat()


def es_habil(f):
    return date.fromisoformat(f).weekday() < 5


def ambito(desde, hasta, desde_largo):
    out = {}
    for campo, (ruta, tipo) in AMBITO.items():
        d0 = desde_largo if campo in AMBITO_LARGO else desde
        # Ámbito no incluye el día final del rango: se pide hasta mañana para tener el cierre de hoy.
        fin = (date.fromisoformat(hasta) + timedelta(days=1)).isoformat()
        url = f"https://mercados.ambito.com//{ruta}/historico-general/{d0}/{fin}"
        try:
            rows = get_json(url)
            n = 0
            for row in rows[1:]:  # la primera fila es el encabezado
                try:
                    f = fecha_ambito(row[0])
                except ValueError:
                    continue
                if f in out.get(campo, {}):
                    continue  # fecha repetida: quedarse con la primera (la más reciente)
                if tipo == "cv":
                    val = {"c": num_ar(row[1]), "v": num_ar(row[2])}
                elif tipo == "v":
                    val = {"v": num_ar(row[1])}
                elif tipo == "idx":
                    if f > MERVAL_BASE_FECHA:
                        continue  # después del cambio de base, el Merval sale de Rava
                    val = round(num_ar(row[2]) * MERVAL_FACTOR, 2)
                else:
                    val = num_ar(row[1])
                out.setdefault(campo, {})[f] = val
                n += 1
            log_ok.append(f"Ámbito {campo}: {n} días")
        except Exception as e:  # noqa: BLE001
            log_err.append(f"Ámbito {campo}: {e}")
    return out


def rava_merval(desde):
    """Cierres del MSCI Merval (base 100.000 al 16/10/2026) desde Rava. Cada página de un día trae los últimos
    10 cierres; la página del mes lista los días con dato. Solo se usan fechas posteriores al 16/10/2026."""
    out = {}
    try:
        hoy = datetime.now(TZ_AR).date()
        meses = {(hoy.year, hoy.month)}
        d0 = max(date.fromisoformat(desde), date.fromisoformat(MERVAL_BASE_FECHA) + timedelta(days=1))
        m = date(d0.year, d0.month, 1)
        while m <= hoy:
            meses.add((m.year, m.month)); m = (m + timedelta(days=32)).replace(day=1)
        dias = set()
        for y, mo in sorted(meses):
            try:
                html = get_text(f"{RAVA_MERVAL}{y}/{mo:02d}/")
            except Exception:  # noqa: BLE001
                continue
            for yy, mm, dd in re.findall(r"historico/merval/(\d{4})/(\d{2})/(\d{2})/", html):
                f = f"{yy}-{mm}-{dd}"
                if f > MERVAL_BASE_FECHA:
                    dias.add(f)
        # de la más nueva para atrás: cada página cubre 10 días hábiles
        for f in sorted(dias, reverse=True):
            if f in out:
                continue
            html = get_text(RAVA_MERVAL + f.replace("-", "/") + "/")
            txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
            i = txt.find("Ultimos dias")
            for dd, mm, yy, v in re.findall(r"(\d{2})/(\d{2})/(\d{4}) ([\d.]+(?:,\d+)?) ", txt[i:] if i >= 0 else txt):
                g = f"{yy}-{mm}-{dd}"
                if g > MERVAL_BASE_FECHA and es_habil(g):
                    out[g] = num_ar(v)
            if min(out, default=f) <= d0.isoformat():
                break
        if not out:
            raise ValueError("sin cierres posteriores al 16/10/2026")
        log_ok.append(f"Rava merval: {len(out)} días (último {max(out)})")
    except Exception as e:  # noqa: BLE001
        log_err.append(f"Rava merval: {e}")
    return {"merval": out}


def byma_merval(ahora):
    """MSCI Merval desde Open BYMADATA, el acceso gratuito y público de BYMA (dueña del dato, junto con MSCI).
    index-price trae el cierre anterior (previousClosingPrice) y, con el mercado cerrado, el del día (closingPrice o trade).
    Es la fuente principal desde el 26/10/2026; Rava queda solo de respaldo."""
    out = {}
    try:
        import http.cookiejar
        cj = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        h = {"Accept": "application/json, text/plain, */*", "Content-Type": "application/json", "User-Agent": UA,
             "Origin": "https://open.bymadata.com.ar", "Referer": "https://open.bymadata.com.ar/"}
        op.open(urllib.request.Request("https://open.bymadata.com.ar/", headers={"User-Agent": UA}), timeout=40).read()
        r = op.open(urllib.request.Request("https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free/index-price",
                                           data=b'{"Content-Type":"application/json"}', headers=h, method="POST"), timeout=40)
        d = json.loads(r.read().decode("utf-8"))
        x = next((i for i in d.get("data") or [] if i.get("symbol") == "MMSCI"), None)
        if not x:
            raise ValueError("no vino el MSCI Merval (MMSCI)")
        # BYMA no manda la fecha: se deduce de la hora. Desde el 02/11/2026 las acciones operan de 10:30 a 18:00 y el dato llega con 20
        # minutos de demora. De madrugada todavía trae la rueda ANTERIOR (GitHub corre tarde: el 08/12/2026 se guardó corrido un día).
        hoy, mins = ahora.date().isoformat(), ahora.hour * 60 + ahora.minute
        ant = rueda_anterior(hoy)
        ult, prev = float(x.get("closingPrice") or x.get("trade") or 0), float(x.get("previousClosingPrice") or 0)
        if hay_rueda(hoy) and mins >= 18 * 60 + 25:      # terminó la rueda de hoy
            pares = [(hoy, ult), (ant, prev)]
        elif hay_rueda(hoy) and mins >= 10 * 60 + 55:    # rueda en curso: solo el cierre anterior
            pares = [(ant, prev)]
        elif mins < 9 * 60:                              # madrugada: la última rueda terminada
            pares = [(ant, ult), (rueda_anterior(ant), prev)]
        else:                                            # entre medio (o feriado de día) no se sabe de qué rueda es: queda Rava
            pares = []
        out = {f: round(v, 2) for f, v in pares if v > 0}
        log_ok.append(f"BYMA merval: {out}")
    except Exception as e:  # noqa: BLE001
        log_err.append(f"BYMA merval: {e}")
    return {"merval": out} if out else {}


def byma_bonos():
    """Bonos (plazo 24 hs) de Open BYMADATA, el acceso gratuito y público de BYMA, en el formato {symbol, c} de propios.py."""
    req = urllib.request.Request("https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free/public-bonds",
                                 data=json.dumps({"excludeZeroPxAndQty": False, "T2": False, "T1": True, "T0": False, "page_size": 3000,
                                                  "Content-Type": "application/json"}).encode(),
                                 headers={"Accept": "application/json, text/plain, */*", "Content-Type": "application/json", "User-Agent": UA,
                                          "Origin": "https://open.bymadata.com.ar", "Referer": "https://open.bymadata.com.ar/"}, method="POST")
    d = json.loads(urllib.request.urlopen(req, timeout=40).read().decode("utf-8")).get("data") or []
    out = []
    for x in d:
        c = x.get("closingPrice") or x.get("trade") or 0
        if x.get("symbol") and c > 0:
            out.append({"symbol": x["symbol"], "c": float(c)})
    if len(out) < 20:
        raise ValueError(f"Open BYMADATA devolvió {len(out)} bonos")
    return out


def propios_cierre(ahora):
    """MEP, CCL y riesgo país calculados por Pulso Macro (scripts/propios.py) con los precios de cierre de los bonos.
    Solo en la corrida de la tarde de un día hábil (después de las 17 h, con el mercado cerrado): así es el cierre del día."""
    if not hay_rueda(ahora.date().isoformat()) or ahora.hour * 60 + ahora.minute < 17 * 60 + 25:  # bonos: hasta las 17 + 20 min de demora
        return {}
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import propios
        bonos = byma_bonos()  # Open BYMADATA (acceso gratuito de BYMA); antes data912
        curva = json.loads((ROOT / "usa.json").read_text(encoding="utf-8")).get("curva") or {}
        r = propios.calcular(bonos, curva, ahora.date())
        campos = {k + "_pm": r[k] for k in ("mep", "ccl", "riesgo") if r.get(k) is not None}
        log_ok.append(f"Propios: {campos}")
        out = {}
        for k, v in campos.items():
            out.setdefault(k, {})[ahora.date().isoformat()] = v
        return out
    except Exception as e:  # noqa: BLE001
        log_err.append(f"Propios: {e}")
        return {}


def bcra_puntos(var_id, desde, hasta):
    url = f"https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/{var_id}?desde={desde}&hasta={hasta}&limit=3000"
    j = get_json(url)
    pts = {}
    for res in j.get("results", []):
        for p in res.get("detalle", []):
            pts[p["fecha"][:10]] = float(p["valor"])
    return pts


def bcra(desde, hasta, mensual_desde, anual_desde):
    diario, mensual = {}, {}
    for vid, campo in BCRA_ANUAL.items():
        try:
            pts = bcra_puntos(vid, anual_desde, hasta)
            for f, v in pts.items():
                diario.setdefault(campo, {})[f] = round(v, 2)
            log_ok.append(f"BCRA {campo}: {len(pts)} días desde {anual_desde}")
        except Exception as e:  # noqa: BLE001
            log_err.append(f"BCRA {campo} (id {vid}): {e}")
    for vid, campo in BCRA_DIARIO.items():
        try:
            pts = bcra_puntos(vid, anual_desde if vid in BCRA_LARGO else desde, hasta)
            for f, v in pts.items():
                diario.setdefault(campo, {})[f] = {"v": round(v, 2)} if campo == "mayorista" else v
            log_ok.append(f"BCRA {campo}: {len(pts)} días")
        except Exception as e:  # noqa: BLE001
            log_err.append(f"BCRA {campo} (id {vid}): {e}")
    for vid, campo in BCRA_MENSUAL.items():
        try:
            pts = bcra_puntos(vid, mensual_desde, hasta)
            for f, v in pts.items():
                mensual.setdefault(f[:7], {})[campo] = v
            log_ok.append(f"BCRA {campo}: {len(pts)} meses")
        except Exception as e:  # noqa: BLE001
            log_err.append(f"BCRA {campo} (id {vid}): {e}")
    for vid, (campo, modo) in BCRA_MENSUALIZAR.items():
        try:
            pts = bcra_puntos(vid, HISTORIA, hasta)
            pormes = {}
            for f in sorted(pts):
                pormes.setdefault(f[:7], []).append(pts[f])
            for mes, vals in pormes.items():
                v = sum(vals) / len(vals) if modo == "prom" else vals[-1]
                mensual.setdefault(mes, {})[campo] = round(v, 4 if campo == "cer" else 1)
            log_ok.append(f"BCRA {campo} mensual: {len(pormes)} meses")
        except Exception as e:  # noqa: BLE001
            log_err.append(f"BCRA {campo} mensual (id {vid}): {e}")
    return diario, mensual


def datosgob(series, desde):
    """Devuelve {fecha: {campo: valor}} para varias series de la misma frecuencia."""
    ids = list(series)
    url = (f"https://apis.datos.gob.ar/series/api/series/?ids={','.join(ids)}"
           f"&start_date={desde}&limit=1000&format=json")
    j = get_json(url)
    out = {}
    for row in j.get("data", []):
        f = row[0][:10]
        for i, sid in enumerate(ids, start=1):
            if i < len(row) and row[i] is not None:
                out.setdefault(f, {})[series[sid]] = round(float(row[i]), 1)
    return out


def datos_gob_ar():
    mensual, trimestral = {}, {}
    try:
        for f, campos in datosgob(DATOSGOB_MENSUAL, HISTORIA).items():
            mensual.setdefault(f[:7], {}).update(campos)
        log_ok.append(f"datos.gob.ar fiscal y comercio: {len(mensual)} meses")
    except Exception as e:  # noqa: BLE001
        log_err.append(f"datos.gob.ar fiscal y comercio: {e}")
    try:
        for f, campos in datosgob(DATOSGOB_TRIM, "2022-01-01").items():
            trimestral.setdefault(f[:7], {}).update(campos)
        log_ok.append(f"datos.gob.ar PBI: {len(trimestral)} trimestres")
    except Exception as e:  # noqa: BLE001
        log_err.append(f"datos.gob.ar PBI: {e}")
    return mensual, trimestral


def indec_directo(mensual, trimestral):
    """Comercio y PBI de las planillas del INDEC y resultado fiscal del comunicado de Economía (scripts/indec.py).
    datos.gob.ar los copia con semanas de atraso (y en 12/2026 estuvo caído)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import indec
    for nombre, fn, destino, desde in (("comercio", indec.comercio, mensual, HISTORIA[:7]), ("PBI", indec.pbi, trimestral, "2022-01"),
                                       ("fiscal (Economía)", indec.fiscal, mensual, HISTORIA[:7])):
        try:
            res, ult = fn(), ""
            for campo, serie in res.items():
                for mes, v in serie.items():
                    if mes < desde or (campo in ("prim", "fin") and campo in mensual.get(mes, {})):  # fiscal: si Hacienda ya cargó la serie, manda esa
                        continue
                    destino.setdefault(mes, {})[campo] = v
                    ult = max(ult, mes)
            log_ok.append(f"INDEC {nombre}: hasta {ult or 'sin novedades'}")
        except Exception as e:  # noqa: BLE001
            log_err.append(f"INDEC {nombre}: {e}")


def tramos(desde, hasta):
    """Parte [desde, hasta] en tramos de a un año (las APIs cortan las respuestas largas)."""
    d0, fin = date.fromisoformat(desde), date.fromisoformat(hasta)
    while d0 <= fin:
        d1 = min(date(d0.year, 12, 31), fin)
        yield d0, d1
        d0 = d1 + timedelta(days=1)


def historico(previo, hoy, forzar=False):
    """Promedios mensuales de dólares, CER y CPI de EE.UU. desde HIST_DOLAR.

    Devuelve la lista nueva para data["historico"]. Si una fuente falla, sus
    campos quedan como estaban."""
    meses = {h["mes"]: dict(h) for h in previo}
    hasta = hoy.isoformat()
    hoy = date.fromisoformat(hasta)
    # Desde el 1° del mes anterior: así se recalculan enteros este mes y el anterior.
    reciente = (hoy.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()

    def ventanas(campo):
        """Tramos a bajar para un campo: todo desde HIST_DOLAR la primera vez; después,
        los años con meses faltantes (huecos de una corrida que falló) más lo reciente.
        El MEP y el CCL de Ámbito arrancan en 2019: no se exige tener 2017."""
        presentes = sorted(m for m, h in meses.items() if campo in h)
        if forzar or not any(m < "2021-01" for m in presentes):
            return list(tramos(HIST_DOLAR, hasta))
        mes, huecos = presentes[0], set()
        while mes < reciente[:7]:
            if mes not in meses or campo not in meses[mes]:
                huecos.add(int(mes[:4]))
            y, m = int(mes[:4]), int(mes[5:]) + 1
            mes = f"{y + (m > 12)}-{(m - 1) % 12 + 1:02d}"
        return [(date(y, 1, 1), date(y, 12, 31)) for y in sorted(huecos)] + \
            [(date.fromisoformat(reciente), hoy)]

    def ambito_tramo(ruta, d0, d1, **kw):
        # Ámbito no incluye el día final del rango: se pide hasta d1 + 1.
        url = f"https://mercados.ambito.com//{ruta}/historico-general/{d0.isoformat()}/{(d1 + timedelta(days=1)).isoformat()}"
        return con_reintento(get_json, url, **kw)

    diario, vent = {}, {}
    for campo, ruta in HIST_AMBITO.items():
        vent[campo] = ventanas(campo)
        pts, fallas = {}, []
        for d0, d1 in vent[campo]:
            try:
                partes = [ambito_tramo(ruta, d0, d1)]
            except Exception:  # noqa: BLE001  si falla el año entero, probar mes por mes
                partes = []
                m0 = d0
                while m0 <= d1:
                    m1 = min((m0.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1), d1)
                    try:
                        partes.append(ambito_tramo(ruta, m0, m1))
                    except Exception:  # noqa: BLE001  y si falla el mes, día por día (Ámbito
                        malos = []     # devuelve error 500 cuando tiene un día roto en el rango)
                        dd = m0
                        while dd <= m1:
                            if dd.weekday() < 5:
                                try:
                                    partes.append(ambito_tramo(ruta, dd, dd, intentos=2, espera=1))
                                except Exception:  # noqa: BLE001
                                    malos.append(dd.isoformat())
                            dd += timedelta(days=1)
                        if malos:
                            fallas.append(f"días sin dato: {', '.join(malos)}")
                    m0 = m1 + timedelta(days=1)
            for rows in partes:
                for row in rows[1:]:
                    try:
                        f = fecha_ambito(row[0])
                        v = num_ar(row[2] if campo in ("ofi", "blue") else row[1])
                    except (ValueError, IndexError):
                        continue
                    if es_habil(f) and f not in pts and v > 0 and d0.isoformat() <= f <= d1.isoformat():
                        pts[f] = v
            if len(vent[campo]) > 2:
                time.sleep(1)  # no saturar a Ámbito con la descarga larga
        if pts:
            diario[campo] = pts
            log_ok.append(f"Historia {campo}: {len(pts)} días en {len(vent[campo])} tramos")
        if fallas:
            log_err.append(f"Historia {campo}, meses con error: {'; '.join(fallas)}")
    for vid, campo in HIST_BCRA.items():
        v = ventanas(campo)
        if campo == "may":  # el mayorista marca los días hábiles: tiene que cubrir lo que se bajó de Ámbito
            v = sorted(set(v).union(*[vent[c] for c in ("mep", "ccl", "blue") if c in vent]))
        vent[campo] = v
        try:
            pts = {}
            for d0, d1 in v:
                pts.update(con_reintento(bcra_puntos, vid, d0.isoformat(), d1.isoformat()))
            if campo == "may":
                pts = {f: x for f, x in pts.items() if es_habil(f)}
            diario[campo] = pts
            log_ok.append(f"Historia {campo}: {len(pts)} días en {len(v)} tramos")
        except Exception as e:  # noqa: BLE001
            log_err.append(f"Historia {campo} (id {vid}): {e}")
    # Feriados: Ámbito repite el último valor del MEP, CCL y blue; quedarse con
    # los días en que hubo oficial o mayorista.
    habiles = set(diario.get("ofi", {})) | set(diario.get("may", {}))
    for campo in ("mep", "ccl", "blue"):
        if campo in diario and habiles:
            diario[campo] = {f: v for f, v in diario[campo].items() if f in habiles}
    for campo, pts in diario.items():
        pormes = {}
        for f, v in pts.items():
            pormes.setdefault(f[:7], []).append(v)
        for mes, vals in pormes.items():
            meses.setdefault(mes, {"mes": mes})[campo] = round(sum(vals) / len(vals), 4 if campo == "cer" else 2)
    cpi, errores = {}, []
    for nombre, fuente in (("FRED", cpi_fred), ("BLS", cpi_bls)):
        try:
            cpi = fuente()
            if cpi:
                log_ok.append(f"CPI EE.UU. ({nombre}): {len(cpi)} meses")
                break
            errores.append(f"{nombre}: sin datos")
        except Exception as e:  # noqa: BLE001
            errores.append(f"{nombre}: {e}")
    if errores:
        (log_err if not cpi else log_ok).append("CPI EE.UU., fuentes con error: " + "; ".join(errores))
    for mes, v in cpi.items():
        if HIST_DOLAR[:7] <= mes <= hasta[:7]:
            meses.setdefault(mes, {"mes": mes})["cpi"] = v
    return [meses[k] for k in sorted(meses) if k <= hasta[:7]]


def cpi_fred():
    out = {}
    for linea in get_text(FRED_CPI).strip().splitlines()[1:]:
        partes = linea.strip().split(",")
        try:
            out[partes[0][:7]] = round(float(partes[1]), 3)
        except (ValueError, IndexError):  # FRED marca con "." los meses sin dato
            continue
    return out


def cpi_bls():
    """API pública del BLS (v1, sin clave: hasta 10 años por pedido)."""
    out = {}
    for anio0 in (int(HIST_DOLAR[:4]), int(HIST_DOLAR[:4]) + 10):
        cuerpo = json.dumps({"seriesid": [BLS_CPI], "startyear": str(anio0), "endyear": str(anio0 + 9)}).encode()
        req = urllib.request.Request("https://api.bls.gov/publicAPI/v1/timeseries/data/", data=cuerpo,
                                     headers={"User-Agent": UA, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.loads(r.read().decode("utf-8"))
        if j.get("status") != "REQUEST_SUCCEEDED":
            raise ValueError(f"{j.get('status')}: {j.get('message')}")
        for serie in j.get("Results", {}).get("series", []):
            for p in serie.get("data", []):
                if p.get("period", "").startswith("M") and p["period"] != "M13":
                    try:
                        out[f"{p['year']}-{p['period'][1:]}"] = round(float(p["value"]), 3)
                    except ValueError:
                        continue
        if anio0 + 9 >= date.today().year:
            break
    return out


def dolarapi():
    out = {}
    try:
        for d in get_json("https://dolarapi.com/v1/dolares"):
            if d.get("casa") not in ("cripto", "tarjeta"):
                continue
            ts = datetime.fromisoformat(d["fechaActualizacion"].replace("Z", "+00:00")).astimezone(TZ_AR)
            f = ts.date().isoformat()
            if not es_habil(f):
                continue
            out.setdefault(d["casa"], {})[f] = {"c": float(d["compra"]), "v": float(d["venta"])}
        log_ok.append(f"DolarApi: {', '.join(f'{k} {list(v)}' for k, v in out.items()) or 'sin datos de día hábil'}")
    except Exception as e:  # noqa: BLE001
        log_err.append(f"DolarApi: {e}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=10)
    ap.add_argument("--historia", action="store_true", help="volver a bajar toda la historia de dólares desde 2017")
    args = ap.parse_args()

    hoy = datetime.now(TZ_AR).date()
    desde = (hoy - timedelta(days=args.dias)).isoformat()
    hasta = hoy.isoformat()
    mensual_desde = (hoy - timedelta(days=120)).isoformat()
    anual_desde = min(date(hoy.year - 1, 12, 1), hoy - timedelta(days=args.dias)).isoformat()
    print(f"Ventana: {desde} a {hasta}")

    nuevos = {}  # fecha -> {campo: valor}
    amb = ambito(desde, hasta, anual_desde)
    rava = rava_merval(desde)
    prop = propios_cierre(datetime.now(TZ_AR))
    bym = byma_merval(datetime.now(TZ_AR))
    bd, bm = bcra(desde, hasta, mensual_desde, anual_desde)
    dapi = dolarapi()
    gm, gt = datos_gob_ar()
    indec_directo(gm, gt)  # pisa a datos.gob.ar: es el original y sale antes
    for mes, campos in gm.items():
        bm.setdefault(mes, {}).update(campos)

    # Días hábiles con dato oficial: sirven para descartar valores que Ámbito
    # repite en feriados para el MEP y el CCL.
    dias_mercado = set(amb.get("oficial", {})) | set(bd.get("mayorista", {}))

    for fuente in (amb, rava, bym, prop, bd, dapi):  # el orden importa: lo de BYMA pisa a Rava
        for campo, porfecha in fuente.items():
            for f, val in porfecha.items():
                if not es_habil(f):
                    continue
                if campo in ("mep", "ccl") and dias_mercado and f not in dias_mercado:
                    continue
                nuevos.setdefault(f, {})[campo] = val

    if not log_ok:
        print("Todas las fuentes fallaron:\n  " + "\n  ".join(log_err))
        sys.exit(1)

    data = json.loads(DATA.read_text(encoding="utf-8"))
    hist = historico(data.get("historico", []), hoy, args.historia)
    diario = {d["fecha"]: d for d in data.get("diario", [])}
    mensual = {m["mes"]: m for m in data.get("mensual", [])}

    # Merval guardado en la base vieja (S&P, millones de puntos): se pasa a la base nueva una sola vez
    for f, d in diario.items():
        if f <= MERVAL_BASE_FECHA and isinstance(d.get("merval"), (int, float)) and d["merval"] > 500000:
            d["merval"] = round(d["merval"] * MERVAL_FACTOR, 2)

    agregados, actualizados = [], []
    for f, campos in sorted(nuevos.items()):
        if f in diario:
            antes = dict(diario[f])
            diario[f].update(campos)
            if diario[f] != antes:
                actualizados.append(f)
        else:
            diario[f] = {"fecha": f, **campos}
            agregados.append(f)
    for mes, campos in bm.items():
        if mes in mensual:
            mensual[mes].update(campos)
        else:
            mensual[mes] = {"mes": mes, **campos}

    trimestral = {t["trim"]: t for t in data.get("trimestral", [])}
    for trim, campos in gt.items():
        trimestral.setdefault(trim, {"trim": trim}).update(campos)

    # limpieza: precios de la bolsa local guardados en un día sin rueda o del futuro (corridas de madrugada)
    for f in [k for k in diario if (k in SIN_RUEDA or k > hoy.isoformat())]:
        for campo in ("merval", "mep_pm", "ccl_pm", "riesgo_pm"):
            diario[f].pop(campo, None)
        if len(diario[f]) == 1:
            del diario[f]
    data["diario"] = [diario[k] for k in sorted(diario)]
    data["mensual"] = [mensual[k] for k in sorted(mensual)]
    data["trimestral"] = [trimestral[k] for k in sorted(trimestral)]
    data["historico"] = hist
    data["actualizado"] = data["diario"][-1]["fecha"]
    DATA.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    json.loads(DATA.read_text(encoding="utf-8"))  # verificar que quedó un JSON válido

    estado = {"actualizado": data["actualizado"], "ok": log_ok, "errores": log_err}
    ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Fuentes OK:\n  " + "\n  ".join(log_ok))
    if log_err:
        print("Fuentes con error:\n  " + "\n  ".join(log_err))
    resumen = lambda l: (f"{len(l)} ({l[0]} a {l[-1]})" if len(l) > 5 else str(l)) if l else "ninguno"
    print(f"Días agregados: {resumen(agregados)}")
    print(f"Días actualizados: {resumen(actualizados)}")
    print(f"Último dato: {data['actualizado']}")


if __name__ == "__main__":
    main()
