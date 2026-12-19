import zipfile,csv,io,json,collections
cur=['2025-11','2025-12']+['2026-%02d'%m for m in range(1,11)]
prv=['2024-11','2024-12']+['2025-%02d'%m for m in range(1,11)]
z=zipfile.ZipFile('police.zip'); l2m=json.load(open('lsoa2msoa.json'))
names=[n for n in z.namelist() if n.endswith('-street.csv')]
months_by_force={'cur':collections.defaultdict(set),'prv':collections.defaultdict(set)}
cnt={'cur':collections.defaultdict(collections.Counter),'prv':collections.defaultdict(collections.Counter)}  # msoa -> force -> n
types=collections.defaultdict(collections.Counter)
for n in names:
    m=n.split('/')[0]; per='cur' if m in cur else 'prv' if m in prv else None
    if not per: continue
    force=n.split('/')[1][8:-11]; months_by_force[per][force].add(m)
    with z.open(n) as f:
        for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8')):
            ms=l2m.get(r['LSOA code'])
            if not ms: continue
            cnt[per][ms][force]+=1
            if per=='cur': types[ms][r['Crime type']]+=1
GM={'Bolton','Bury','Manchester','Oldham','Rochdale','Salford','Stockport','Tameside','Trafford','Wigan'}
la={r['msoa21cd']:r['localauthorityname'] for r in csv.DictReader(open('msoa_names.csv',encoding='utf-8-sig'))}
out={}
for ms in la:
    if la[ms] in GM: out[ms]=None; continue
    c=cnt['cur'].get(ms)
    if not c: out[ms]=None; continue
    home=max((f for f in c if f!='btp'),key=c.get,default=None)
    def total(per):
        cc=cnt[per].get(ms,{}); nm=len(months_by_force[per].get(home,()))
        return round(sum(cc.values())*12/nm) if nm else None, nm
    t,nm=total('cur'); p,pm=total('prv')
    out[ms]={'crimes':t,'prev':p,'force':home,'months':nm,'types':types[ms].most_common(3)}
json.dump(out,open('crime_msoa.json','w'))
print({k:len(v) for k,v in months_by_force['prv'].items() if len(v)<12})
print('with data',sum(1 for v in out.values() if v),'none',sum(1 for v in out.values() if not v))
