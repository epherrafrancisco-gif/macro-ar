import urllib.request,os
UA="Mozilla/5.0 (compatible; PulsoMacro/1.0; +https://pulsomacro.com.ar; contacto@pulsomacro.com.ar)"
def g(u,t=60): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=t).read()
B="https://www.indec.gob.ar/ftp/cuadros/economia/"
os.makedirs("bajado",exist_ok=True)
for u in ["serie_ipc_divisiones.csv","serie_ipc_aperturas.csv","sh_ipc_11_26.xls","sh_ipc_12_26.xls"]:
    try:
        b=g(B+u); print(u,len(b),b[:200]); open("bajado/"+u,"wb").write(b[:9000000])
    except Exception as e: print("XX",u,repr(e)[:100])
