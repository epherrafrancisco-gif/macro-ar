import urllib.request,os
UA="Mozilla/5.0 (compatible; PulsoMacro/1.0; +https://pulsomacro.com.ar; contacto@pulsomacro.com.ar)"
def g(u,t=60): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=t).read()
B="https://www.indec.gob.ar/ftp/cuadros/"
os.makedirs("bajado",exist_ok=True)
for u in ["economia/sh_emae_mensual_base2004.xls","economia/balanmensual.xls","sociedad/serie_cba_cbt.xls","economia/sh_ipc_precios_promedio.xls","economia/sh_ipi_manufacturero_2026.xls","economia/sh_capacidad_11_26.xls","sociedad/indice_salarios.csv","economia/sh_oferta_demanda_09_26.xls","sociedad/cuadros_tasas_indicadores_eph_09_26.xls","sociedad/cuadros_eph_informe_09_26.xls"]:
    try:
        b=g(B+u); print(u,len(b),b[:4]); open("bajado/"+u.split("/")[1],"wb").write(b)
    except Exception as e: print("XX",u,repr(e)[:100])
for n,u in {"bis_kr":"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/D.KR?startPeriod=2026-10-01&format=csv","bis_in":"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/D.IN?startPeriod=2026-09-01&format=csv","bis_ma":"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/D.MA+M.MA?startPeriod=2026-06-01&format=csv",
 "magyp":"https://datos.magyp.gob.ar/api/3/action/package_list","magyp2":"https://datos.magyp.gob.ar/api/3/action/package_search?q=vitivinicola","dgob":"https://datos.gob.ar/api/3/action/package_search?q=vitivinicola&rows=20","dgob2":"https://www.datos.gob.ar/api/3/action/package_search?q=vitivinicola&rows=20",
 "fiscal":"https://www.argentina.gob.ar/economia/sechacienda/resultadosfiscales"}.items():
    try: b=g(u); print(n,len(b),b[:200]); open("bajado/"+n+".txt","wb").write(b[:400000])
    except Exception as e: print("XX",n,repr(e)[:140])
