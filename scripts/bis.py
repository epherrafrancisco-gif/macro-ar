"""Lectura del BIS para todos los robots, con respaldo.

1) API (stats.bis.org). 2) Si no contesta (del 23/12/2026 en adelante dio 503 a todo el mundo), los archivos completos de
data.bis.org/static/bulk (mismos datos, un zip por tema). El zip se baja una vez por corrida y se parte por país en una
carpeta temporal, así cada robot (que es un proceso aparte) lee solo lo suyo. Devuelve siempre el CSV con las columnas de la API.
"""
import csv
import io
import tempfile
import time
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

UA = "Mozilla/5.0 (compatible; PulsoMacro/1.0; +https://pulsomacro.com.ar; contacto@pulsomacro.com.ar)"
API = "https://stats.bis.org/api/v1/data/"
MASIVO = "https://data.bis.org/static/bulk/"
TMP = Path(tempfile.gettempdir()) / "bis_masivo"
CAIDA = Path(tempfile.gettempdir()) / "bis_caido"   # marca: la API no contesta, no insistir en esta corrida
# dimensiones de cada tema, en el orden de la clave de la API
DIM = {"WS_CBPOL": ["FREQ", "REF_AREA"], "WS_XRU": ["FREQ", "REF_AREA", "CURRENCY", "COLLECTION"],
       "WS_LONG_CPI": ["FREQ", "REF_AREA", "UNIT_MEASURE"], "WS_SPP": ["FREQ", "REF_AREA", "VALUE", "UNIT_MEASURE"],
       "WS_EER": ["FREQ", "EER_TYPE", "EER_BASKET", "REF_AREA"],
       "WS_TC": ["FREQ", "BORROWERS_CTY", "TC_BORROWERS", "TC_LENDERS", "VALUATION", "UNIT_TYPE", "TC_ADJUST"]}


def _abrir(url, timeout):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"}), timeout=timeout)


def _area(dims):
    return "BORROWERS_CTY" if "BORROWERS_CTY" in dims else "REF_AREA"


def _partir(flujo):
    """Baja el zip del tema y lo deja partido por país."""
    dims, dest = DIM[flujo], TMP / flujo
    if (dest / "listo").exists():
        return dest
    if (dest / "fallo").exists():
        raise ValueError(f"BIS: tampoco se pudo bajar el archivo completo de {flujo}")
    dest.mkdir(parents=True, exist_ok=True)
    try:
        z = dest / "t.zip"
        with _abrir(f"{MASIVO}{flujo}_csv_flat.zip", 120) as r, open(z, "wb") as f:
            while (b := r.read(1 << 20)):
                f.write(b)
        desde, frec = str(date.today().year - 16), {"WS_CBPOL": "D", "WS_XRU": "D", "WS_LONG_CPI": "M", "WS_EER": "M"}.get(flujo, "Q")
        partes = {}
        with zipfile.ZipFile(z) as zz, zz.open(zz.namelist()[0]) as f:
            lee = csv.reader(io.TextIOWrapper(f, "utf-8-sig", newline=""))
            cab = [c.split(":")[0].strip() for c in next(lee)]
            ix = [cab.index(c) for c in dims + ["TIME_PERIOD", "OBS_VALUE"]]
            ia, ifr, it = cab.index(_area(dims)), cab.index("FREQ"), cab.index("TIME_PERIOD")
            for r in lee:
                if len(r) < len(cab) or r[ifr].split(":")[0].strip() != frec or r[it][:4] < desde:
                    continue
                partes.setdefault(r[ia].split(":")[0].strip(), []).append([r[i].split(":")[0].strip() for i in ix])
        if not partes:
            raise ValueError("archivo sin filas")
        for a, filas in partes.items():
            with open(dest / f"{a}.csv", "w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows(filas)
        z.unlink()
        (dest / "listo").touch()
        return dest
    except Exception:
        (dest / "fallo").touch()
        raise


def _del_masivo(flujo, clave, desde):
    dims, dest = DIM[flujo], _partir(flujo)
    pide = [set(x.split("+")) - {""} for x in clave.split(".")]
    ia = dims.index(_area(dims))
    archivos = [dest / f"{a}.csv" for a in sorted(pide[ia])] if pide[ia] else sorted(dest.glob("*.csv"))
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(dims + ["TIME_PERIOD", "OBS_VALUE"])
    n = 0
    for a in archivos:
        if not a.exists():
            continue
        with open(a, encoding="utf-8", newline="") as f:
            for r in csv.reader(f):
                if r[len(dims)] >= desde and all(not p or r[i] in p for i, p in enumerate(pide)):
                    w.writerow(r)
                    n += 1
    if not n:
        raise ValueError("BIS: sin datos en el archivo completo")
    return out.getvalue()


def bis_csv(flujo, clave, desde, timeout=60):
    """CSV (FREQ, REF_AREA, …, TIME_PERIOD, OBS_VALUE) de una clave del BIS."""
    if not (CAIDA.exists() and time.time() - CAIDA.stat().st_mtime < 3000):
        for i in range(2):
            try:
                with _abrir(f"{API}{flujo}/{clave}/all?startPeriod={desde}&format=csv", timeout) as r:
                    return r.read().decode("utf-8", "replace")
            except Exception as e:  # noqa: BLE001
                if "404" in str(e):   # serie que no existe: no es una caída
                    raise
                time.sleep(2)
        CAIDA.touch()
        print("BIS: la API no contesta, se usan los archivos completos")
    return _del_masivo(flujo, clave, desde)
