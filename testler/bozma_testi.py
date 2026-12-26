"""Denetimi sınar: doğru DXF/plan kasten bozulur, ilgili madde KALDI vermeli.
Önce testler/hepsi.sh çalışmış olmalı (cikti/testler/a ve zz_yazili_olcu kullanılır).
Kullanım: python3 testler/bozma_testi.py [dilim parça]   ör. aynı anda '0 2' ve '1 2'"""
import sys,json,pathlib
from concurrent.futures import ProcessPoolExecutor
KOK=pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0,str(KOK/'bina-elektrik-projesi/scripts'))
import ezdxf, kontrol_onizle as K
A=str(KOK/'cikti/testler/a')+'/'
def ins(d,blok,**k): return [e for e in d.modelspace().query(f'INSERT[name=="{blok}"]') if all(K.bilgi(e).get(a)==v for a,v in k.items())]
def pl(d,**k): return [e for e in d.modelspace().query('LWPOLYLINE') if all(K.bilgi(e).get(a)==v for a,v in k.items())]
def tasi(e,dx,dy): e.translate(dx,dy,0)
def sil(d,e): d.modelspace().delete_entity(e)
def ZK(m): return next(q for q in m['paftalar'] if q['tur']=='kuvvetli')
def m_dugme(d,p,m): e=ins(d,'ANAHTAR_ADI',oda='mutfak')[0]; tasi(e,-70,0)
def m_mentese(d,p,m): e=ins(d,'ANAHTAR_ADI',oda='mutfak')[0]; tasi(e,-130,0)
def m_priz_banyo(d,p,m):
    e=ins(d,'PRIZ_ETANS',oda='banyo')[0]; e.dxf.name='PRIZ_TOPRAKLI'
def m_hat_sil(d,p,m): sil(d,pl(d,linye='L4',tur='priz')[1])
def m_kolon_sil(d,p,m): sil(d,pl(d,tur='kolon')[0])
def m_sayac(d,p,m): sil(d,ins(d,'SAYAC_KWH',daire='D5')[0])
def m_ayni_hat(d,p,m):
    a,b=ins(d,'SAYAC_KWH',daire='D1')[0],ins(d,'SAYAC_KWH',daire='D3')[0]; b.dxf.insert=a.dxf.insert
def m_uzun_hat(d,p,m):
    e=pl(d,linye='L6')[0]; q=[tuple(v) for v in e.get_points('xy')]; e.set_points([q[0],(q[0][0],q[0][1]+3500),(q[0][0]+1,q[0][1]+3500),(q[0][0]+1,q[0][1])]+q[1:],format='xy')
def m_olcek(d,p,m):
    v=[v for v in d.layouts.get(ZK(m)['layout']).query('VIEWPORT') if v.dxf.id!=1][0]; v.dxf.view_height*=1.09
def m_yazi(d,p,m): next(iter(d.modelspace().query('TEXT'))).dxf.height=8
def m_yazi_cakis(d,p,m):
    t=[t for t in d.modelspace().query('TEXT') if t.dxf.text=='4. KAT'][0]; u=[t for t in d.modelspace().query('TEXT') if t.dxf.text=='3. KAT'][0]; t.dxf.insert=u.dxf.insert; t.dxf.align_point=u.dxf.align_point
def m_asp(d,p,m): e=ins(d,'PANO_ANA',etiket='ASP')[0]; b=p['kat_planlari'][0]['cekirdek']['bina_girisi']; o=ZK(m)['orijin']; e.dxf.insert=(o[0]+b['merkez_cm'],o[1]+20)
def m_dt_etiket(d,p,m): sil(d,[t for t in d.modelspace().query('TEXT') if t.dxf.text.startswith('L9 ')][0])
def m_cakis(d,p,m): a=ins(d,'ARMATUR_TAVAN',oda='mutfak')[0]; b=ins(d,'ARMATUR_KOMUTATOR')[0]; b.dxf.insert=a.dxf.insert
def m_serit(d,p,m): t=next(q for q in m['paftalar'] if q['tur']=='topraklama'); sil(d,[e for e in pl(d,tur='serit') if t['sinir'][0]<=e[0][0]<=t['sinir'][2]][0])
def m_cubuk(d,p,m): sil(d,ins(d,'TOPRAKLAMA_KAZIK')[1])
def L(p,i=0): return next(iter(p['sablon_tesisatlari'].values()))['linyeler'][i]
def m_ayd15(d,p,m): L(p)['kesit']=1.5
def m_sorti(d,p,m): L(p,3)['sorti']=8
def m_firin(d,p,m): next(l for l in next(iter(p['sablon_tesisatlari'].values()))['linyeler'] if l['cihaz']=='firin')['cihaz']='x'
def m_anakablo(d,p,m): p['hesap_ozeti']['ana_kablo_iz_a']=90
def m_kaks(d,p,m): p['hesap_ozeti']['mp']['kaks']='4×25A 300mA'
def m_kaks_ana(d,p,m): p['hesap_ozeti']['asp_kaks']='4×100A 30mA'
def m_icn(d,p,m): p['daireler'][0]['icn_dt_ka']=3
def m_ik1(d,p,m): p['daireler'][0]['ik1min_linye_a']=70
def m_faz(d,p,m): p['daireler'][0]['faz_sayisi']=1
def m_denge(d,p,m): p['hesap_ozeti']['asp_faz_dengesizlik_yuzde']=30
def m_hidrofor(d,p,m): p['hesap_ozeti']['hidrofor']['kesit']=4
def m_kuyu(d,p,m):
    e=pl(d,tur='kolon')[0]; o=ZK(m)['orijin']; k=p['kat_planlari'][0]['cekirdek']['asansor_kutu']; q=[tuple(v) for v in e.get_points('xy')]; mx,my=o[0]+(k[0]+k[2])/2,o[1]+(k[1]+k[3])/2; e.set_points([q[0],(mx,q[0][1]),(mx,my),(q[1][0],my)]+q[1:],format='xy')
def m_zayif(d,p,m): sil(d,pl(d,tur='zayif_ortak')[0])
def m_pafta(d,p,m): m['paftalar'][-1]['tur']='x'
def m_merdiven(d,p,m): c=p['kat_planlari'][0]['cekirdek']; k=c['kutu']; c['merdiven_kutu']=[k[0],300,k[0]+200,650]
def m_lamba_guc(d,p,m):
    for e in ins(d,'ARMATUR_TAVAN',oda='mutfak'): K_yaz(e,'guc','9')
def K_yaz(e,a,v):
    b=K.bilgi(e); b[a]=v; e.set_xdata('KBEP',[(1000,f'{k}={w}') for k,w in b.items()])
def m_lamba_sil(d,p,m): z=ZK(m); sil(d,[e for e in ins(d,'ARMATUR_SENSORLU') if z['sinir'][0]<=e.dxf.insert.x<=z['sinir'][2]][0])
def m_lux(d,p,m): next(iter(p['sablon_tesisatlari'].values()))['aydinlatma'][0]['hedef_lux']=900
def ZP(d,m,blok,**k):
    z=next(q for q in m['paftalar'] if q['tur']=='zayif'); return [e for e in ins(d,blok,**k) if z['sinir'][0]<=e.dxf.insert.x<=z['sinir'][2]]
def m_kam_sil(d,p,m): sil(d,ZP(d,m,'KAMERA',etiket='K3')[0])
def m_kam_ters(d,p,m): e=ZP(d,m,'KAMERA',etiket='K1')[0]; e.dxf.rotation+=180
def m_kam_hat(d,p,m): sil(d,pl(d,tur='kamera',etiket='K2')[0])
def m_nvr(d,p,m): sil(d,ins(d,'KAMERA_KAYIT',etiket='NVR')[0])
def m_yap(d,p,m): sil(d,ZP(d,m,'YANGIN_PANEL')[0])
def m_siren(d,p,m): sil(d,ZP(d,m,'YANGIN_SIREN')[0])
def m_ded(d,p,m): sil(d,ZP(d,m,'YANGIN_DEDEKTOR',oda='salon')[0])
def m_isi(d,p,m): sil(d,ZP(d,m,'ISI_DEDEKTOR')[0])
def cz(d,**k): return [e for e in d.modelspace().query('LINE') if all(K.bilgi(e).get(a)==v for a,v in k.items())]
def m_dusey(d,p,m): e=cz(d,tur='zayif_dikey',sistem='DATA')[0]; e.dxf.end=(e.dxf.end.x,e.dxf.end.y-80)
def m_ap_zemin(d,p,m):
    e=pl(d,tur='dt',daire='AP')[0]; z=min(l.dxf.start.y for l in cz(d,tur='kat_cizgi')); tasi(e,0,z+46-min(q[1] for q in e.get_points('xy')))
def m_kolon_kisa(d,p,m): e=cz(d,tur='kolon',daire='D9')[0]; e.dxf.end=(e.dxf.end.x,e.dxf.end.y-120)
def m_dt_kat(d,p,m): e=pl(d,tur='dt',daire='D1')[0]; tasi(e,0,340)
def m_zak(d,p,m): sil(d,pl(d,tur='zak',daire='D4')[0])
def m_intercom(d,p,m): sil(d,ins(d,'ASANSOR_INTERKOM',etiket='Kabin interkom')[0])
def m_ap_plan(d,p,m): sil(d,[e for e in ins(d,'PANO_TALI') if K.bilgi(e).get('etiket','').startswith('AP')][0])
def m_ap_sinyal(d,p,m): sil(d,[e for e in pl(d,tur='yangin') if any(q['tur']=='asansor' and q['sinir'][0]<=e[0][0]<=q['sinir'][2] for q in m['paftalar'])][0])
def m_malzeme(d,p,m): p['sembol_sayilari']['PRIZ_TOPRAKLI']-=3
def m_malz_satir(d,p,m): sil(d,[t for t in d.modelspace().query('TEXT') if t.dxf.text.startswith('Adresli yangın ihbar paneli')][0])
def m_vaziyet(d,p,m): e=pl(d,tur='parsel')[0]; q=[tuple(v) for v in e.get_points('xy')]; e.set_points([(x*1.0+(60 if i in(1,2) else 0),y) for i,(x,y) in enumerate(q)],format='xy')
def m_vaziyet_yok(d,p,m): next(q for q in m['paftalar'] if q['tur']=='vaziyet')['tur']='x'
B=str(KOK/'cikti/testler/zz_yazili_olcu')+'/'  # bina dikdörtgen değil, asansör dışa bitişik
def bosluk(p): return max(p['bodrum_plan']['bosluk'],key=lambda k:(k[2]-k[0])*(k[3]-k[1]))
def m_exit_disari(d,p,m): e=ins(d,'ARMATUR_ACIL_EXIT')[0]; z=ZK(m)['orijin']; k=bosluk(p); e.dxf.insert=(z[0]+(k[0]+k[2])/2,z[1]+(k[1]+k[3])/2)
def m_kam_bosluk(d,p,m): e=ZP(d,m,'KAMERA',etiket='K3')[0]; tasi(e,0,250)
def m_serit_disari(d,p,m):
    t=next(q for q in m['paftalar'] if q['tur']=='topraklama'); e=[e for e in pl(d,tur='serit') if t['sinir'][0]<=e[0][0]<=t['sinir'][2]][0]
    q=[tuple(v) for v in e.get_points('xy')]; X,Y=[v[0] for v in q],[v[1] for v in q]; e.set_points([(min(X),min(Y)),(max(X),min(Y)),(max(X),max(Y)),(min(X),max(Y)),(min(X),min(Y))],format='xy')
def m_pano_asansor(d,p,m): e=ins(d,'PANO_ANA',etiket='ASP')[0]; c=p['kat_planlari'][0]['cekirdek']; z=ZK(m)['orijin']; e.dxf.insert=(z[0]+c['asansor_kapi']['merkez_cm'],z[1]+c['kutu'][1]+12)
LSEKLI={m_exit_disari,m_kam_bosluk,m_serit_disari,m_pano_asansor}
def m_dt_uzak(d,p,m): e=ins(d,'PANO_TALI',birim='Birim A')[0]; tasi(e,-600 if e.dxf.insert.x-ZK(m)['orijin'][0]>650 else 600,0)
def m_yazi_komsu(d,p,m):  # bulaşık makinesi yazısı komşu odaya kayarsa cihaz yanlış odada sanılır
    t=[t for t in d.modelspace().query('TEXT') if 'Bulaşık' in t.dxf.text and t.dxf.text.startswith('L')][0]; t.dxf.align_point=(t.dxf.align_point.x-420,t.dxf.align_point.y); t.dxf.insert=(t.dxf.insert.x-420,t.dxf.insert.y)
# EİTY sınırları: kolon kesicisi 10 kA, asgari priz, Çizelge-13 ve 16 A priz, talep gücü
def m_icn_kolon(d,p,m): p['hesap_ozeti']['kisa_devre']['icn_asp_ka']=6
def m_priz_az(d,p,m):
    e=[e for e in ins(d,'PRIZ_TOPRAKLI',oda='mutfak') if K.bilgi(e).get('birim')==p['kat_planlari'][0]['birimler'][0]['birim_adi']]
    for q in e[1:]: sil(d,q)
def m_priz20(d,p,m): next(l for l in L_hepsi(p) if l['cihaz']=='firin').update(kesit=4,sigorta=20)
def L_hepsi(p): return next(iter(p['sablon_tesisatlari'].values()))['linyeler']
def m_ciz13(d,p,m): p['daireler'][0].update(ana_sigorta_a=40,kolon_kesit=4,kolon_iz_a=99)
def m_talep(d,p,m): next(iter(p['sablon_tesisatlari'].values()))['hesap']['talep_w']=2000
YENI=[(m_icn_kolon,18),(m_priz_az,14),(m_priz20,15),(m_ciz13,15),(m_talep,16),(m_dt_uzak,8),(m_yazi_komsu,10),(m_exit_disari,10),(m_kam_bosluk,21),(m_serit_disari,10),(m_pano_asansor,8),(m_lamba_guc,20),(m_lamba_sil,20),(m_lux,20),(m_kam_sil,21),(m_kam_ters,21),(m_kam_hat,21),(m_nvr,21),(m_yap,22),(m_siren,22),(m_ded,22),(m_isi,22),(m_dusey,23),(m_ap_zemin,23),(m_kolon_kisa,23),(m_dt_kat,23),(m_zak,23),(m_intercom,24),(m_ap_plan,24),(m_ap_sinyal,24),(m_malzeme,25),(m_malz_satir,25),(m_vaziyet,26),(m_vaziyet_yok,26)]
T=[(m_dugme,5),(m_mentese,6),(m_priz_banyo,7),(m_hat_sil,9),(m_kolon_sil,12),(m_sayac,12),(m_ayni_hat,12),(m_uzun_hat,13),(m_kuyu,11),(m_zayif,9),(m_olcek,2),(m_yazi,3),(m_yazi_cakis,4),(m_asp,5),(m_asp,8),(m_dt_etiket,10),(m_cakis,10),(m_serit,19),(m_cubuk,19),(m_ayd15,14),(m_sorti,14),(m_firin,14),(m_anakablo,15),(m_kaks,17),(m_kaks_ana,17),(m_icn,18),(m_ik1,18),(m_faz,16),(m_denge,16),(m_hidrofor,15),(m_pafta,26),(m_merdiven,5)]+YENI
def bir(i):
    f,no=T[i]; Y=B if f in LSEKLI else A; d=ezdxf.readfile(Y+'proje.dxf'); p=json.load(open(Y+'plan.json')); m=json.load(open(Y+'proje_paftalar.json'))
    f(d,p,m); s=K.denetim_yap(d,p,m); k=[int(x['kod']) for x in s if x['durum']=='KALDI']
    return f"{'OK  ' if no in k else 'KAÇTI'} {f.__name__:15s} beklenen {no} kalan {k}"
if __name__=='__main__':
    DILIM,PARCA=(int(sys.argv[1]),int(sys.argv[2])) if len(sys.argv)>2 else (0,1)
    with ProcessPoolExecutor(2) as ex: S=list(ex.map(bir,range(DILIM,len(T),PARCA)))
    print('\n'.join(S)); print(sum(q.startswith('OK') for q in S),'/',len(S),'yakalandı'); sys.exit(any(not q.startswith('OK') for q in S))
