import urllib.request,io,time,json
UA="Mozilla/5.0 (compatible; PulsoMacro/1.0; +https://pulsomacro.com.ar; contacto@pulsomacro.com.ar)"
def g(u,t=40):
    return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=t).read()
B="https://www.indec.gob.ar/ftp/cuadros/"
import xlrd,openpyxl
def hojas(b):
    try:
        w=xlrd.open_workbook(file_contents=b)
        return [(s.name,[[c.value for c in s.row(i)] for i in range(s.nrows)]) for s in w.sheets()]
    except Exception:
        w=openpyxl.load_workbook(io.BytesIO(b),data_only=True,read_only=True)
        return [(s.title,[list(r) for r in s.iter_rows(values_only=True)]) for s in w.worksheets]
for u in ["robots","economia/sh_emae_mensual_base2004.xls","economia/balanmensual.xls","sociedad/serie_cba_cbt.xls","economia/sh_ipc_precios_promedio.xls","economia/sh_ipi_manufacturero_2026.xls","economia/sh_capacidad_2026.xls","economia/sh_capacidad_11_26.xls","economia/sh_capacidad_instalada.xls","sociedad/indice_salarios.csv","sociedad/indice_salarios.xls","economia/sh_oferta_demanda_09_26.xls","economia/sh_oferta_demanda_12_26.xls","economia/sh_oferta_demanda_desest_09_26.xls"]:
    try:
        if u=="robots": print(g("https://www.indec.gob.ar/robots.txt")[:600]);continue
        b=g(B+u); print("\n=====",u,len(b),b[:4])
        if u.endswith("csv"): t=b.decode("latin1").splitlines();print(t[:3],t[-3:]);continue
        for n,r in hojas(b)[:8]:
            print("--",n,len(r))
            rr=[x for x in r if any(c not in("",None) for c in x)]
            for x in rr[:7]+rr[-7:]: print("  ",[str(c)[:26] for c in x[:12]])
    except Exception as e: print("XX",u,repr(e)[:120])
for u in ["https://apis.datos.gob.ar/series/api/series/?ids=74.3_IET_0_M_16,74.3_ISC_0_M_19,452.3_RESULTADO_RIO_0_M_18_54,452.3_RESULTADO_ERO_0_M_20_25&last=3&format=json",
 "https://apis.datos.gob.ar/series/api/series/?ids=166.2_PPIB_0_0_3&last=4&format=json",
 "https://apis.datos.gob.ar/series/api/series/?ids=105.1_I2VC_2016_M_19&last=6&format=json",
 "https://apis.datos.gob.ar/series/api/series/?ids=143.3_NO_PR_2004_A_21&last=3&format=json",
 "https://datos.gob.ar/api/3/action/package_show?id=agroindustria-inv---actividad-vitivinicola"]:
    try: print(u[40:120],g(u,60).decode()[:700])
    except Exception as e: print("XX",u[:90],repr(e)[:120])
