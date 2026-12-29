import urllib.request
U="Mozilla/5.0 (compatible; PulsoMacro/1.0; +https://pulsomacro.com.ar; contacto@pulsomacro.com.ar)"
for u in ["https://api.imf.org/external/sdmx/2.1/data/CPI/MAR.CPI._T.YOY_PCH_PA_PT.M?startPeriod=2026-01",
 "https://api.imf.org/external/sdmx/2.1/data/ER/MAR.XDC_USD.PA_RT.M?startPeriod=2026-01",
 "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/CPI/+/MAR.CPI._T.*.M?c%5BTIME_PERIOD%5D=ge:2026-M01",
 "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/ER/+/MAR.*.*.M?c%5BTIME_PERIOD%5D=ge:2026-M01",
 "https://api.worldbank.org/v2/country/MAR/indicator/CPTOTSAXNZGY?format=json&source=15&date=2026M01:2026M12",
 "https://api.worldbank.org/v2/country/MAR/indicator/DPANUSSPB?format=json&source=15&date=2026M01:2026M12",
 "https://www.bkam.ma/Marches/Principaux-indicateurs/Marche-des-changes/Cours-de-change/Cours-de-reference"]:
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":U,"Accept":"*/*"}),timeout=40); b=r.read().decode('utf-8','replace'); print("OK",u,len(b),b[-1500:].replace("\n"," "))
    except Exception as e: print("ERR",u,e)
