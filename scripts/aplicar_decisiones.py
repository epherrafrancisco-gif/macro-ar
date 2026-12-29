"""Penúltimo paso de global.yml: que las decisiones de scripts/decisiones.json lleguen a TODOS los países y a global.json,
aunque el BIS esté caído o el robot del país sea de los que no las leían (Japón, Chile, Colombia, México, Reino Unido, Canadá,
Turquía, Polonia y los del euro: el 29/12/2026 mostraban la tasa vieja). Solo agrega lo que es posterior al último dato."""
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROPIOS = {"japon": "JP", "chile": "CL", "colombia": "CO", "mexico": "MX", "reinounido": "GB", "canada": "CA", "turquia": "TR", "polonia": "PL"}
EURO = {"espana", "alemania", "francia", "italia", "paisesbajos", "grecia"}


def paises():
    out = dict(PROPIOS)
    for p in (ROOT / "scripts").glob("*.py"):
        m = re.search(r'armar\(Path.*?\.json", "([A-Z]{2})"', p.read_text(encoding="utf-8"))
        if m:
            out[p.stem] = "XM" if p.stem in EURO else m.group(1)
    return out


def cambios(pts):
    out = [pts[0]]
    for p in pts[1:]:
        if p[1] != out[-1][1]:
            out.append(p)
    return out if out[-1] == pts[-1] else out + [pts[-1]]


def main():
    hoy = date.today().isoformat()
    dec = json.loads((ROOT / "scripts" / "decisiones.json").read_text(encoding="utf-8"))
    dec = {k: [[f, float(v)] for f, v in x if f <= hoy] for k, x in dec.items() if isinstance(x, list)}
    for nom, a2 in sorted(paises().items()):
        f = ROOT / f"{nom}.json"
        if not dec.get(a2) or not f.exists():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        t = d.get("tasa")
        nuevas = [p for p in dec[a2] if t and p[0] > t[-1][0]]
        if nuevas:
            d["tasa"] = cambios(t + nuevas)
            f.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(nom, "tasa", nuevas[-1])
    src = (ROOT / "scripts" / "global.py").read_text(encoding="utf-8")
    ns = {}
    for n in ("A2A3", "EURO"):  # tablas de global.py, sin correrlo
        m = re.search(rf"^{n} = (\{{.*?\}}|\[.*?\]|\(.*?\)|\".*?\"\.split\(\))", src, re.S | re.M)
        ns[n] = eval(m.group(1))  # noqa: S307 (código propio)
    g = ROOT / "global.json"
    j = json.loads(g.read_text(encoding="utf-8"))
    toco = False
    for a2, ps in dec.items():
        for iso in (ns["EURO"] if a2 == "XM" else [ns["A2A3"].get(a2)]):
            p = j.get("paises", {}).get(iso)
            for f, v in ps:
                if p and (p.get("tasa_al") or "") < f:
                    if p.get("tasa") is not None and abs(p["tasa"] - v) > 1e-9:
                        p["tasa_prev"], p["tasa_cambio"] = p["tasa"], f
                    p["tasa"], p["tasa_al"] = v, f
                    toco = True
    if toco:
        g.write_text(json.dumps(j, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("global.json: tasas al día")


if __name__ == "__main__":
    main()
