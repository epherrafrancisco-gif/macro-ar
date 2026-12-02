# "Más alto o más bajo" de Verdadero o falso (pedido del dueño 02/12/2026: "metelo bien a fondo en verdadero o falso").
# Baja del Banco Mundial (api.worldbank.org, CC BY 4.0) el último dato de varios indicadores para ~85 países conocidos y
# lo guarda en mayormenor.json. Son datos anuales: si el archivo tiene menos de 6 días, no hace nada.
# Uso: python scripts/mayormenor.py [--forzar]
import json, os, sys, time, urllib.request, re
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
OUT = R + 'mayormenor.json'
UA = 'Mozilla/5.0 (compatible; PulsoMacro/1.0; +https://pulsomacro.com.ar; contacto@pulsomacro.com.ar)'

# solo países que la gente conoce (pedido del dueño: que se puedan saber)
ISO = ('ARG BRA CHL URY PRY BOL PER ECU COL VEN MEX CUB DOM CRI PAN GTM USA CAN GBR FRA DEU ITA ESP PRT NLD BEL CHE AUT IRL DNK '
       'NOR SWE FIN ISL POL CZE HUN GRC TUR RUS UKR ROU HRV SRB CHN JPN KOR IND IDN THA VNM PHL MYS SGP PAK BGD IRN IRQ SAU ARE '
       'ISR QAT EGY MAR DZA NGA ZAF KEN ETH GHA AUS NZL KAZ MNG NPL LKA TUN AGO COD').split()
# indicador: código del Banco Mundial (turistas, ST.INT.ARVL, se sacó: el último dato es de 2020, año de pandemia)
IND = {
  'pop': 'SP.POP.TOTL', 'pbi': 'NY.GDP.MKTP.CD', 'pbipc': 'NY.GDP.PCAP.CD', 'sup': 'AG.SRF.TOTL.K2', 'vida': 'SP.DYN.LE00.IN',
  'expo': 'NE.EXP.GNFS.CD', 'dens': 'EN.POP.DNST', 'urb': 'SP.URB.TOTL.IN.ZS', 'hijos': 'SP.DYN.TFRT.IN',
  'inet': 'IT.NET.USER.ZS', 'agro': 'NV.AGR.TOTL.ZS', 'mil': 'MS.MIL.XPND.GD.ZS', 'desemp': 'SL.UEM.TOTL.ZS',
  'infl': 'FP.CPI.TOTL.ZG', 'co2': 'EN.GHG.CO2.PC.CE.AR5',
}

def nombres():
  # los nombres en castellano salen de la lista del juego de Geografía (misma forma de escribirlos en todo el sitio)
  txt = open(R + 'geografia/paises.js', encoding='utf-8').read()
  out = {}
  for m in re.finditer(r'\["([^"]+)","([a-z]{2})","([A-Z]{3})"', txt): out[m.group(3)] = (m.group(1), m.group(2))
  return out

def main():
  if '--forzar' not in sys.argv and os.path.exists(OUT) and time.time() - os.path.getmtime(OUT) < 6 * 86400:
    try:
      j0 = json.load(open(OUT))
      if j0.get('paises') and not j0.get('errores'): print('mayormenor.json al día'); return   # con errores se vuelve a probar
    except Exception: pass
  N = nombres()
  prev = {}
  try: prev = json.load(open(OUT))
  except Exception: pass
  paises = {i: {'n': N[i][0], 'fl': N[i][1], 'v': {}} for i in ISO if i in N}
  errores = []
  for k, cod in IND.items():
    try:
      for intento in range(3):   # el Banco Mundial a veces tarda mucho: hasta 3 intentos
        try:
          url = f'https://api.worldbank.org/v2/country/{";".join(paises)}/indicator/{cod}?format=json&per_page=5000&mrnev=1'
          req = urllib.request.Request(url, headers={'user-agent': UA, 'accept': 'application/json'})
          j = json.loads(urllib.request.urlopen(req, timeout=90).read().decode()); break
        except Exception:
          if intento == 2: raise
          time.sleep(5)
      n = 0
      for r in (j[1] if isinstance(j, list) and len(j) > 1 and j[1] else []):
        i = r.get('countryiso3code')
        if i in paises and r.get('value') is not None:
          paises[i]['v'][k] = [int(r['date']), round(float(r['value']), 3)]; n += 1
      if not n: raise ValueError('sin datos')
      print(k, n, 'países')
    except Exception as e:
      errores.append(f'{k}: {e}')
      for i, o in (prev.get('paises') or {}).items():   # queda lo anterior
        if i in paises and k in o.get('v', {}): paises[i]['v'][k] = o['v'][k]
  # nada de datos viejos (más de 6 años) para preguntar
  anio = time.gmtime().tm_year
  for o in paises.values():
    o['v'] = {k: v for k, v in o['v'].items() if v[0] >= anio - 6}
  json.dump({'gen': time.strftime('%Y-%m-%d'), 'fuente': 'Banco Mundial', 'paises': paises, 'errores': errores},
            open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
  print('mayormenor.json', len(paises), 'países; errores', errores)

main()
