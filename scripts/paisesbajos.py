"""Arma paisesbajos.json para la sección Países Bajos de Pulso Macro (BIS, OCDE y Banco Mundial; ver scripts/pais_bis.py).
Países Bajos no tiene tasa propia: usa la del Banco Central Europeo (BIS, zona euro "XM"). Mismo armado que España."""
from datetime import date
from pathlib import Path

from pais_bis import armar, bis, decisiones, solo_cambios

if __name__ == "__main__":
    hoy = date.today()
    armar(Path(__file__).resolve().parent.parent / "paisesbajos.json", "NL", "EUR", "NLD", "NLD",
          extra={"tasa": (lambda: solo_cambios(decisiones("XM", bis("WS_CBPOL", "D.XM", f"{hoy.year - 8}-01-01"))), 1)})
