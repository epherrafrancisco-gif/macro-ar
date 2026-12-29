"""Arma marruecos.json para la sección Marruecos de Pulso Macro (BIS, FMI y Banco Mundial; ver scripts/pais_bis.py).
El BIS dejó de recibir la tasa y el dirham de Marruecos en 08/2026: la tasa se completa con decisiones.json y el dirham con el BCE
o, si no lo tiene, con el tipo de cambio mensual de la Comisión Europea (InforEuro)."""
import json
from datetime import date, timedelta
from pathlib import Path

from pais_bis import armar, bis, decisiones, filas, get, solo_cambios


def dirham(desde):
    base = []
    try:
        base = bis("WS_XRU", "D.MA.MAD.A", desde)
    except Exception as e:  # noqa: BLE001
        print("BIS dirham:", e)
    if base and base[-1][0] >= (date.today() - timedelta(days=30)).isoformat():
        return base
    corte = base[-1][0] if base else desde
    try:  # BCE: dirhams por euro ÷ dólares por euro, del mismo día
        u = "https://data-api.ecb.europa.eu/service/data/EXR/D.{}.EUR.SP00.A?startPeriod=" + desde + "&format=csvdata"
        mad, usd = filas(get(u.format("MAD"))), dict(filas(get(u.format("USD"))))
        nuevos = [[t, round(v / usd[t], 6)] for t, v in mad if t in usd and t > corte]
        if nuevos and nuevos[-1][0] >= (date.today() - timedelta(days=30)).isoformat():
            return base + nuevos
        print("BCE: dirham sin datos nuevos", mad[-1])
    except Exception as e:  # noqa: BLE001
        print("BCE dirham:", e)
    m = {}
    for c in ("MAD", "USD"):
        for r in json.loads(get(f"https://ec.europa.eu/budg/inforeuro/api/public/currencies/{c}", "application/json")):
            d, me, a = r["dateStart"].split("/")
            m.setdefault(f"{a}-{me}-{d}", {})[c] = float(r["amount"])
    nuevos = sorted([t, round(x["MAD"] / x["USD"], 6)] for t, x in m.items() if len(x) == 2 and corte < t <= date.today().isoformat())
    if not nuevos:
        raise ValueError("InforEuro: sin datos")
    return base + nuevos


if __name__ == "__main__":
    hoy = date.today()
    armar(Path(__file__).resolve().parent.parent / "marruecos.json", "MA", "MAD", None, "MAR",
          extra={"tasa": (lambda: solo_cambios(decisiones("MA", bis("WS_CBPOL", "D.MA", f"{hoy.year - 8}-01-01"))), 3),
                 "usd": (lambda: dirham((hoy - timedelta(days=760)).isoformat()), 2)})
