import urllib.request,os,io,zipfile,json,re
UA="Mozilla/5.0 (compatible; PulsoMacro/1.0; +https://pulsomacro.com.ar; contacto@pulsomacro.com.ar)"
def g(u,t=90): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=t).read()
os.makedirs("bajado",exist_ok=True)
for a,m in ((2026,10),(2026,"A"),(2026,"M"),(2025,"M"),(2025,"A")):
    u=f"https://comex.indec.gob.ar/files/zips/exports_{a}_M.zip" if m=="M" else f"https://comex.indec.gob.ar/files/zips/exports_{a}_{m}.zip"
    try:
        z=zipfile.ZipFile(io.BytesIO(g(u))); print(u,[(i.filename,i.file_size) for i in z.infolist()])
        for n in z.namelist():
            if n.lower().startswith("expon") and n.lower().endswith("csv") or n.lower().startswith("expom") :
                t=z.read(n).decode("latin-1").splitlines(); print(n,t[:3]); v=[l for l in t[1:] if l.split(";")[2].strip().strip('"').startswith("2204")]; print(len(v),v[:6],v[-4:]); open("bajado/vino_%s.csv"%a,"w").write("\n".join([t[0]]+v))
    except Exception as e: print("XX",u,repr(e)[:150])
for n,u in {"n1":"https://www.argentina.gob.ar/economia/noticias","n2":"https://www.argentina.gob.ar/noticias?jurisdiccion=economia","n3":"https://www.argentina.gob.ar/node/521334","r":"https://www.argentina.gob.ar/robots.txt","of":"https://www.argentina.gob.ar/economia/hacienda/ejecucion","of2":"https://www.economia.gob.ar/onp/ejecucion/"}.items():
    try:
        b=g(u).decode("utf8","replace"); print(n,len(b),re.findall(r"[^<>]{0,90}(?:uperávit|éficit)[^<>]{0,160}",b)[:4]); open("bajado/"+n+".txt","w").write(b[:300000])
    except Exception as e: print("XX",n,repr(e)[:120])
