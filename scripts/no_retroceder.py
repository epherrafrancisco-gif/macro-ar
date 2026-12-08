"""Último paso de global.yml antes de guardar: que ninguna serie de país vuelva para atrás.

La OCDE a veces contesta desde una copia vieja (08/12/2026: desempleo de Chile y Corea y PBI de Colombia y Reino Unido perdieron su último
dato, que ya estaba publicado). Se compara cada JSON con el que está en git: si la serie nueva termina antes, se le agregan los puntos
más nuevos que ya teníamos. Las que se sacaron enteras por atrasadas no se tocan.
Uso: python scripts/no_retroceder.py [commit]   (por defecto HEAD)
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
PAISES = sorted(p.stem for p in (ROOT / "scripts").glob("*.py") if (ROOT / f"{p.stem}.json").exists()
                and p.stem not in {"global", "actividad", "autos", "espacio", "ganaderia", "geopolitica", "geovivo", "historia", "insumos", "mayormenor",
                                   "noticias", "noticias_paises", "paises_extra", "quimica", "surtidores", "usa", "vinos"})


def serie(v):
    return isinstance(v, list) and bool(v) and all(isinstance(p, list) and len(p) == 2 and isinstance(p[0], str) for p in v)


def main():
    for k in PAISES:
        f = ROOT / f"{k}.json"
        try:
            viejo = json.loads(subprocess.run(["git", "show", f"{REF}:{k}.json"], cwd=ROOT, capture_output=True, check=True).stdout)
            nuevo = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            print(k, "no se pudo comparar:", e)
            continue
        cambio = False
        for c, a in viejo.items():
            b = nuevo.get(c)
            if serie(a) and serie(b) and b[-1][0] < a[-1][0]:
                extra = [p for p in a if p[0] > b[-1][0]]
                nuevo[c] = b + extra
                cambio = True
                print(f"{k}.{c}: volvía a {b[-1][0]}, se conserva hasta {a[-1][0]}")
        if cambio:
            f.write_text(json.dumps(nuevo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
