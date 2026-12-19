import json,urllib.request,urllib.parse,concurrent.futures as cf,sys
B="https://services1.arcgis.com/ESMARspQHYMw9BZ9/ArcGIS/rest/services/Postcode_to_OA_(2021)_to_LSOA_to_MSOA_to_LAD_to_CTYUA_to_RGN_to_CTRY_Best_Fit_Lookup_in_EW/FeatureServer/0/query"
B=B.replace('(','%28').replace(')','%29')
n=json.load(urllib.request.urlopen(B+"?where=1%3D1&returnCountOnly=true&f=json",timeout=120))['count']
print('postcodes',n,flush=True)
def page(o):
    q=urllib.parse.urlencode({'where':'1=1','outFields':'pcd,msoa21cd','orderByFields':'ObjectId','resultOffset':o,'resultRecordCount':1000,'f':'json'})
    for t in range(5):
        try: return [(f['attributes']['pcd'],f['attributes']['msoa21cd']) for f in json.load(urllib.request.urlopen(B+"?"+q,timeout=120))['features']]
        except Exception as e: err=e
    raise err
out={}
with cf.ThreadPoolExecutor(12) as ex:
    for i,r in enumerate(ex.map(page,range(0,n,1000))):
        for p,m in r: out[p.replace(' ','')]=m
        if i%200==0: print(i,len(out),flush=True)
json.dump(out,open('pc2msoa.json','w'));print('done',len(out))
