"""Çok sayıda oda programı + tohum: tasarım geometrisini bağımsız denetler (180 plan).
Kullanım: python3 testler/tasarim_tara.py <dilim> <parça>   ör. aynı anda '0 4' … '3 4'"""
import signal, sys, itertools, pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent.parent/'bina-elektrik-projesi/scripts'))
from concurrent.futures import ProcessPoolExecutor
import kroki_tasarla as T
def kes(a,b,t=1): return min(a[2],b[2])-max(a[0],b[0])>t and min(a[3],b[3])-max(a[1],b[1])>t
SAHIP={}
def denetle(d):
    h=[]
    ref=None
    for kat in d['katlar']:
        s=d['kroki_sablonlari'][kat['sablon_id']]; od={o['id']:o for o in s['odalar']}; K=kat['kat_id']
        if len(od)!=len(s['odalar']): h.append(K+' kimlik tekrar')
        for a,b in itertools.combinations(s['odalar'],2):
            if kes(a['kutu'],b['kutu']): h.append(f"{K} {a['id']}∩{b['id']}")
        c=s['cekirdek']
        for a in s['odalar']:
            if kes(a['kutu'],c['kutu']): h.append(f"{K} {a['id']}∩çekirdek")
        # doluluk: odalar daire dikdörtgenini tam kapatmalı
        W=max(o['kutu'][2] for o in s['odalar']); H=max(o['kutu'][3] for o in s['odalar'])
        if abs(sum((o['kutu'][2]-o['kutu'][0])*(o['kutu'][3]-o['kutu'][1]) for o in s['odalar'])-W*H)>W*H*0.001: h.append(K+' boşluk var')
        kapili={k['oda'] for k in s['kapilar']}|{'antre'}
        h+= [f"{K} {o} kapısız" for o in od if o not in kapili]
        for k in s['kapilar']+s['pencereler']:
            q=od[k['oda']]['kutu']; y=k['duvar'] in('alt','ust'); lo,hi=(q[0],q[2]) if y else (q[1],q[3]); g=k['genislik_cm']/2
            if k['merkez_cm']-g<lo+5 or k['merkez_cm']+g>hi-5: h.append(f"{K} {k['oda']} açıklık taşıyor {k}")
        for k in s['kapilar']:  # kapının öbür yanında tek bir oda ya da dış cephe olmalı
            q=od[k['oda']]['kutu']; g=k['genislik_cm']/2; m=k['merkez_cm']
            e={'alt':[m-g,q[1]-9,m+g,q[1]-1],'ust':[m-g,q[3]+1,m+g,q[3]+9],'sol':[q[0]-9,m-g,q[0]-1,m+g],'sag':[q[2]+1,m-g,q[2]+9,m+g]}[k['duvar']]
            kom=[o['id'] for o in s['odalar'] if kes(o['kutu'],e,2)]
            if len(kom)!=1 and not (k['oda']=='dukkan' and not kom): h.append(f"{K} {k['oda']} kapısı {kom}")
            elif kom and od[kom[0]]['tip'] in('banyo','wc','yatak') and not k['oda'].startswith('balkon'): h.append(f"{K} {k['oda']} kapısı {kom[0]} içine")
        for o in s['odalar']:
            if o['tip'] in T.ODA:
                a=(o['kutu'][2]-o['kutu'][0])*(o['kutu'][3]-o['kutu'][1])/1e4
                if a<T.ODA[o['tip']][2]: h.append(f"{K} {o['id']} {a:.1f} m² küçük")
            if o['tip'] in T.CEPHE and not any(p['oda']==o['id'] for p in s['pencereler']): h.append(f"{K} {o['id']} penceresiz")
        for o in s['odalar']:  # balkon: cephede, dar kenarı <=1.6 m, boyu >=2.4 m, salon/mutfak/yatak önünde, arkasında ıslak hacim yok
            if o['id'].startswith('balkon'):
                q=o['kutu']; en,boy=q[2]-q[0],q[3]-q[1]
                if boy>160 or en<240: h.append(f"{K} balkon ölçüsü {en}x{boy}")
                if q[1]>1 and abs(q[3]-H)>1: h.append(K+' balkon cephede değil')
                kapi=[k for k in s['kapilar'] if k['oda']==o['id']][0]; m=kapi['merkez_cm']; yy=q[1]-5 if kapi['duvar']=='alt' else q[3]+5
                sahip=[z for z in s['odalar'] if z['kutu'][0]<m<z['kutu'][2] and z['kutu'][1]<yy<z['kutu'][3]]
                if len(sahip)!=1 or sahip[0]['tip'] not in T.CEPHE or abs(sahip[0]['kutu'][0]-q[0])>1 or abs(sahip[0]['kutu'][2]-q[2])>1: h.append(f"{K} balkon sahibi {[z['id'] for z in sahip]}")
                else: SAHIP[sahip[0]['tip']]=SAHIP.get(sahip[0]['tip'],0)+1
        r=[round(c['merdiven'][i]-c['kutu'][i%2],1) for i in range(4)]
        if ref and r!=ref: h.append(K+' merdiven kayık')
        ref=r
    return h
def bir(a):
    tip,b,kat,da,t,ek=a
    def al(*q): raise TimeoutError
    signal.signal(signal.SIGALRM,al); signal.alarm(15)
    try:
        d,_=T.bina_tasarla({'daire':{'tip':tip,'banyo':b},'kat_sayisi':kat,'kat_basina_daire':da,'tohum':t,**ek})
        SAHIP.clear(); h=denetle(d); d['sahip']=dict(SAHIP); return a,h,d
    except SystemExit as e: return a,[str(e)[:80]],None
    except TimeoutError: return a,['15 sn AŞTI'],None
    finally: signal.alarm(0)
if __name__=='__main__':
    dilim,parca=int(sys.argv[1]),int(sys.argv[2]); I=[(tip,b,kat,da,t,ek) for tip,b in (('1+1',1),('2+1',1),('2+1',2),('3+1',2),('3+1',1),('4+1',2),('4+1',3),('5+1',3),('4+2',2)) for kat,da in((3,2),(6,1),(5,4),(4,3)) for t,ek in((1,{}),(2,{}),(3,{'zemin':{'tip':'dukkan'}}),(4,{'asansor':False}),(5,{'katlar_ayni':True}))]
    I=I[dilim::parca]
    with ProcessPoolExecutor(1) as ex: R=list(ex.map(bir,I,chunksize=4))
    k=[(a,h) for a,h,_ in R if h]
    print(len(R),'tasarım,',len(k),'sorunlu'); [print(a,h[:3]) for a,h in k[:25]]
    import json
    top={}
    for _,_,d in R:
        for k_,v in (d or {}).get('sahip',{}).items(): top[k_]=top.get(k_,0)+v
    print('balkon önünde:',top)
    print('farklı plan:',len({json.dumps([s['odalar'] for s in d['kroki_sablonlari'].values()]) for _,_,d in R if d}),'/',sum(1 for r in R if r[2]))
