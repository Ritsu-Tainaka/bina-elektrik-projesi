#!/usr/bin/env python3
"""
bina_hesap_yerlesim.py
Normalize edilmiş bina_olculu.json dosyasını okur;
- Her kroki şablonu için kuvvetli/zayıf akım sembollerini ve dik açılı linye
  rotalarını üretir. Gerilim düşümü ÇİZİLEN hat uzunluğu ve yük momentiyle hesaplanır.
- Merdiven, asansör, şaft ve bina girişini krokideki 'cekirdek' alanından alır;
  krokide yoksa şematik çekirdek üretir ve bunu paftada açıkça işaretler.
- Katta 1-4 daireyi çekirdeğe göre döndürerek/aynalayarak yerleştirir.
- LED aydınlatma hesabı, yangın ihbar, kamera ve asansör zayıf akım yerleşimini yapar.
- Talep gücü, Ib <= In <= Iz, gerilim düşümü, kısa devre, TT/TN koruma ve temel
  topraklama hesaplarını yapıp hesap_plan.json, hesap_raporu.md ve malzeme_listesi.csv yazar.

Kullanım:
  python3 bina_hesap_yerlesim.py <bina_olculu.json> <hesap_plan.json> <hesap_raporu.md>
"""

import argparse
import json
import math
import os
from typing import Dict, List, Optional, Tuple

from aydinlatma_metraj import LED_LM_W, LED_W, armatur_noktalari, armatur_sec, dosya_kontrol_listesi, malzeme_csv_yaz, malzeme_listesi

# ---------------------------------------------------------------------------
# Yönetmelik Sabitleri (EİTY, EMO, TEDAŞ, TS HD 60364)
# ---------------------------------------------------------------------------
K_BAKIR = 56.0  # m / (ohm * mm²)
E_SINIR_DAIRE = 1.5  # % — aydınlatma ve priz (EİTY Md. 57/a.3)
E_SINIR_MOTOR = 3.0  # % — motor (EİTY Md. 57/a.3)
AYD_LINYE_KESIT = 2.5  # mm² — aydınlatma LİNYESİ en az 2,5 (EİTY Md. 52/d-ix)
AYD_SORTI_KESIT = 1.5  # mm² — aydınlatma SORTİSİ en az 1,5 (EİTY Md. 52/d-ix)
MAKS_AYD_SORTI = 9  # EİTY Md. 52/d-xiii
MAKS_PRIZ_SORTI = 7  # EİTY Md. 52/d-xiii
KONUT_ASGARI_TALEP_W = 3000.0  # EİTY Md. 57/a.2; RG 25.10.1996/22798 ile 2 kW'tan 3 kW'a çıkarıldı
KOLON_ASGARI_ICN_KA = 10.0  # EİTY Md. 52/d-viii: kolon hattı kesicisi en az 10 kA (linyede en az 3 kA)
DIKEY_PAY_M = 3.0  # pano çıkışı + prize/anahtara iniş
E_LINYE_HEDEF = [0.95, 0.80, 0.65, 0.50]  # linyeye ayrılan %e payı; bina çözülmezse sırayla kısılır
ACIL_ARMATUR_W, BODRUM_ARMATUR_W, KUYU_ARMATUR_W = 8, 36, 18  # LED
SAHANLIK_LUX, SAHANLIK_AZAMI_W = 100.0, 36
DEDEKTOR_ODALARI = {"salon", "oturma", "ebeveyn_yatak", "yatak", "antre", "koridor", "dukkan"}  # duman; mutfakta ısı

STANDART_KESITLER = [1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240]


def _tablo(degerler: List[float]) -> Dict[float, float]:
    return dict(zip(STANDART_KESITLER, degerler))


# TS HD 60364-5-52 (PVC, bakır, 30 °C hava / 20 °C toprak) akım taşıma kapasiteleri
IZ_B1_2 = _tablo([17.5, 24, 32, 41, 57, 76, 101, 125, 151, 192, 232, 269, 300, 341, 400])  # sıva altı boru, 1 faz
IZ_E_3 = _tablo([18.5, 25, 34, 43, 60, 80, 101, 126, 153, 196, 238, 276, 319, 364, 430])  # şaftta kablo tavası, 3 faz
IZ_D1_3 = _tablo([18, 24, 30, 38, 50, 64, 82, 98, 116, 143, 169, 192, 217, 243, 278])  # toprakta boru içi, 3 faz
SAFT_GRUP_KATSAYISI = 0.72  # tek sıra delikli tavada çok sayıda kablo

STANDART_KESICILER = [10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000]
STANDART_RCD = [25, 40, 63, 80, 100, 125]
STANDART_ICU = [6, 10, 16, 25, 36, 50, 70, 100]

# Cihaz prizi en az 16 A (EİTY Md. 52/c-i); kesici, prizin anma akımını geçemez (Md. 57/c.1)
OZEL_CIHAZ_BILGI = {
    "camasir_makinesi": {"ad": "Çamaşır Makinesi", "guc_w": 2500, "kesit": 2.5, "sigorta": 16, "etans": True},
    "bulasik_makinesi": {"ad": "Bulaşık Makinesi", "guc_w": 2500, "kesit": 2.5, "sigorta": 16, "etans": False},
    "firin": {"ad": "Fırın", "guc_w": 2000, "kesit": 2.5, "sigorta": 16, "etans": False},
    "ankastre_set": {"ad": "Ankastre Ocak+Fırın", "guc_w": 3500, "kesit": 4.0, "sigorta": 16, "etans": False},
    "klima": {"ad": "Klima", "guc_w": 2500, "kesit": 2.5, "sigorta": 16, "etans": False},
    "kombi": {"ad": "Kombi", "guc_w": 1000, "kesit": 2.5, "sigorta": 16, "etans": False},
    "termosifon": {"ad": "Termosifon", "guc_w": 3000, "kesit": 2.5, "sigorta": 16, "etans": True},
    "kurutma_makinesi": {"ad": "Kurutma Makinesi", "guc_w": 2500, "kesit": 2.5, "sigorta": 16, "etans": True},
}

ISLAK_TIPLER = {"banyo", "wc", "balkon"}
# Lokal blok konvansiyonu: taban (0,0) duvara yapışık, sembol +Y yönüne bakar.
DUVAR_ACI = {"alt": 0, "sag": 90, "ust": 180, "sol": 270}
DUVAR_IC_NORMAL = {"alt": (0, 1), "ust": (0, -1), "sol": (1, 0), "sag": (-1, 0)}


def bina_eszamanlilik_katsayisi(konut_sayisi: int) -> float:
    # EİTY Md. 57/a.2 tablosu 3 daireden başlar; 1-2 dairede indirim uygulanmaz.
    if konut_sayisi <= 2:
        return 1.00
    tablo = [
        (5, 0.45),
        (10, 0.43),
        (15, 0.41),
        (20, 0.39),
        (25, 0.36),
        (30, 0.34),
        (35, 0.31),
        (40, 0.29),
        (45, 0.28),
        (50, 0.26),
        (55, 0.25),
        (61, 0.24),
    ]
    for ust_sinir, katsayi in tablo:
        if konut_sayisi <= ust_sinir:
            return katsayi
    return 0.23  # 62 ve daha fazla daire


def asgari_priz(tip: str, alan_m2: float) -> int:
    """Konutta oda başına en az priz (EİTY Md. 52/c-viii): 20 m² üstü salon ve mutfak 2, odalar ve banyo 1."""
    if tip == "mutfak" or (tip == "salon" and alan_m2 > 20.0):
        return 2
    return 1 if tip in ("salon", "oturma", "ebeveyn_yatak", "yatak", "banyo") else 0


def yangin_zorunlulugu(bina_m: float, yapi_m: float, kat_m2: float) -> dict:
    """Konutta dedektör ve butonun zorunlu olduğu sınırlar. Skill ikisini de her binada çizer; bu yalnız bilgi verir.
    2007/12937 Md. 4, 75 ve Ek-7; 1.1.2028'den sonra RG 27.11.2026/33443 Md. 76 ve Ek-8."""
    return {"yuksek_bina": bina_m > 21.5 or yapi_m > 30.5, "dedektor": yapi_m > 51.5, "buton": bina_m > 21.5 or yapi_m > 30.5,
            "dedektor_2028": yapi_m > 30.5, "buton_2028": yapi_m > 12.5 or kat_m2 > 400.0}


def talep_gucu_w(bolum_turu: str, linyeler: List[dict]) -> float:
    """Bağımsız bölümün eşzamanlı gücü (EİTY Md. 57/a.2)."""
    kurulu = sum(l["guc_w"] for l in linyeler)
    if bolum_turu == "konut":  # ilk 8 kW %60, kalanı %40; en az 3 kW
        return max(KONUT_ASGARI_TALEP_W, round(min(kurulu, 8000.0) * 0.60 + max(0.0, kurulu - 8000.0) * 0.40))
    # İşyeri: aydınlatma %100; priz ilk 10 kVA %100, kalanı %50; cihazlar (klima vb.) %100. 3 kW alt sınır skill'in kabulüdür.
    priz = sum(l["guc_w"] for l in linyeler if l["tur"] == "priz")
    return max(3000.0, round(kurulu - max(0.0, priz - 10000.0) * 0.50))


def standart_sec(deger: float, dizi: List[float], ad: str) -> float:
    for s in dizi:
        if s >= deger - 1e-9:
            return s
    raise SystemExit(
        f"HATA: {ad} için gereken değer ({deger:.0f}) standart diziyi aşıyor. "
        f"Bu büyüklükte bina için özel trafo / birden fazla ana besleme tasarlanmalıdır."
    )


def kesici_sec(akim_a: float) -> int:
    return standart_sec(akim_a, STANDART_KESICILER, "kesici anma akımı")


def rcd_metni(faz: int, ana_sigorta: float) -> str:
    kutup = 4 if faz == 3 else 2
    return f"{kutup}×{max(40, standart_sec(ana_sigorta, STANDART_RCD, 'KAKŞ anma akımı'))}A 30mA"


def kesit_sec(kesici_a: float, tablo: Dict[float, float], min_kesit: float = 1.5, katsayi: float = 1.0) -> Tuple[float, int]:
    """In <= Iz sağlayan en küçük kesiti ve paralel kablo sayısını döner."""
    for n in (1, 2, 3, 4):
        for k in STANDART_KESITLER:
            if k < min_kesit or (n > 1 and k < 95):
                continue
            if tablo[k] * katsayi * n * (1.0 if n == 1 else 0.85) >= kesici_a:
                return k, n
    raise SystemExit(f"HATA: {kesici_a} A kesici için uygun kablo kesiti bulunamadı.")


def ust_kesit(k: float) -> float:
    i = STANDART_KESITLER.index(k)
    return STANDART_KESITLER[min(i + 1, len(STANDART_KESITLER) - 1)]


def tr(deger, basamak: Optional[int] = None) -> str:
    """Türkçe ondalık virgüllü sayı metni."""
    if basamak is not None:
        return f"{deger:.{basamak}f}".replace(".", ",")
    return f"{deger:g}".replace(".", ",")


def gerilim_dusumu_yuzde(uzunluk_m: float, guc_w: float, kesit_mm2: float, faz: int) -> float:
    if kesit_mm2 <= 0 or uzunluk_m <= 0 or guc_w <= 0:
        return 0.0
    if faz == 1:
        return (200.0 * uzunluk_m * guc_w) / (K_BAKIR * kesit_mm2 * (230.0 ** 2))
    return (100.0 * uzunluk_m * guc_w) / (K_BAKIR * kesit_mm2 * (400.0 ** 2))


def manhattan_uzunluk_cm(noktalar: List[List[float]]) -> float:
    toplam = 0.0
    for a, b in zip(noktalar, noktalar[1:]):
        toplam += abs(b[0] - a[0]) + abs(b[1] - a[1])
    return toplam


def dik_acili_rota(
    p1: List[float],
    p2: List[float],
    kanal_y: Optional[float] = None,
    kanal_x: Optional[float] = None,
) -> List[List[float]]:
    """İki nokta arasında yalnızca 0°/90° dik açılı polyline üretir."""
    x1, y1 = round(p1[0], 1), round(p1[1], 1)
    x2, y2 = round(p2[0], 1), round(p2[1], 1)
    pts = [[x1, y1]]
    if abs(x1 - x2) < 1.0 or abs(y1 - y2) < 1.0:
        pts.append([x2, y2])
        return pts
    if kanal_y is not None:
        ky = round(kanal_y, 1)
        pts.extend([[x1, ky], [x2, ky], [x2, y2]])
    elif kanal_x is not None:
        kx = round(kanal_x, 1)
        pts.extend([[kx, y1], [kx, y2], [x2, y2]])
    else:
        pts.extend([[x2, y1], [x2, y2]])
    # Ardışık tekrarlı noktaları temizle
    temiz = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - temiz[-1][0]) > 0.5 or abs(p[1] - temiz[-1][1]) > 0.5:
            temiz.append(p)
    return temiz


def aralik_cikar(araliklar: List[Tuple[float, float]], yasak: Tuple[float, float]) -> List[Tuple[float, float]]:
    y0, y1 = yasak
    if y1 <= y0:
        return araliklar
    sonuc = []
    for a0, a1 in araliklar:
        if y1 <= a0 or y0 >= a1:
            sonuc.append((a0, a1))
        else:
            if y0 > a0:
                sonuc.append((a0, y0))
            if y1 < a1:
                sonuc.append((y1, a1))
    return sonuc


def temiz_duvar_segmentleri(
    oda: dict,
    duvar: str,
    yasak_bolgeler: List[Tuple[float, float]],
    kose_payi: float = 28.0,
) -> List[Tuple[float, float]]:
    x0, y0, x1, y1 = oda["kutu"]
    if duvar in ("alt", "ust"):
        seg = [(x0 + kose_payi, x1 - kose_payi)]
    else:
        seg = [(y0 + kose_payi, y1 - kose_payi)]
    seg = [(a, b) for a, b in seg if b > a]
    for yb in yasak_bolgeler:
        seg = aralik_cikar(seg, yb)
    return [(a, b) for a, b in seg if (b - a) >= 24.0]


def duvar_noktasi(oda: dict, duvar: str, koordinat: float, ic_ofset: float = 0.0) -> List[float]:
    x0, y0, x1, y1 = oda["kutu"]
    nx, ny = DUVAR_IC_NORMAL[duvar]
    if duvar == "alt":
        return [round(koordinat, 1), round(y0 + ny * ic_ofset, 1)]
    if duvar == "ust":
        return [round(koordinat, 1), round(y1 + ny * ic_ofset, 1)]
    if duvar == "sol":
        return [round(x0 + nx * ic_ofset, 1), round(koordinat, 1)]
    return [round(x1 + nx * ic_ofset, 1), round(koordinat, 1)]


def kapi_kolu_noktasi(oda: dict, kapi: dict, disari: bool = False, ofset_cm: float = 20.0) -> Tuple[List[float], int]:
    """Kapı açılış menteşesine göre kapı kolu tarafındaki anahtar/zil konumunu ve açısını verir."""
    duvar = kapi["duvar"]
    mc = float(kapi["merkez_cm"])
    g = float(kapi.get("genislik_cm", 90.0))
    mentese = kapi.get("mentese", "sol")
    x0, y0, x1, y1 = oda["kutu"]
    # Menteşenin karşı tarafına koy
    if mentese == "sol":
        k_coord = mc + g / 2.0 + ofset_cm
    else:
        k_coord = mc - g / 2.0 - ofset_cm

    if duvar in ("alt", "ust"):
        k_coord = max(x0 + 18.0, min(x1 - 18.0, k_coord))
    else:
        k_coord = max(y0 + 18.0, min(y1 - 18.0, k_coord))

    duvar_ofset = -11.0 if disari else 11.0
    konum = duvar_noktasi(oda, duvar, k_coord, duvar_ofset)
    aci = DUVAR_ACI[duvar]
    if disari:
        aci = (aci + 180) % 360
    return konum, aci


def aciklik_listesi(odalar: List[dict], kapilar: List[dict], pencereler: List[dict], gk: dict, giris_oda: dict) -> List[tuple]:
    """Tüm kapı/pencere açıklıkları: ('y'|'d', duvar koordinatı, başlangıç, bitiş)."""
    oda_map = {o["id"]: o for o in odalar}
    sonuc = []
    for a in list(kapilar) + list(pencereler) + [dict(gk, oda=giris_oda["id"])]:
        o = oda_map.get(a.get("oda"))
        if not o:
            continue
        x0, y0, x1, y1 = o["kutu"]
        g, mc = float(a.get("genislik_cm", 90.0)) / 2.0, float(a["merkez_cm"])
        k = {"alt": y0, "ust": y1, "sol": x0, "sag": x1}[a["duvar"]]
        sonuc.append(("y" if a["duvar"] in ("alt", "ust") else "d", k, mc - g, mc + g))
    return sonuc


def anahtar_yeri(oda: dict, kapi: dict, acikliklar: List[tuple], dolu: List[List[float]], disari: bool = False) -> Tuple[List[float], int]:
    """Kapı kolu tarafında, hiçbir kapı/pencere açıklığına veya başka elemana binmeyen anahtar yeri."""
    x0, y0, x1, y1 = oda["kutu"]
    duvar, mc = kapi["duvar"], float(kapi["merkez_cm"])
    g = float(kapi.get("genislik_cm", 90.0)) / 2.0
    yon = 1.0 if kapi.get("mentese", "sol") == "sol" else -1.0
    yatay = duvar in ("alt", "ust")
    lo, hi = (x0, x1) if yatay else (y0, y1)
    duvar_k = {"alt": y0, "ust": y1, "sol": x0, "sag": x1}[duvar]

    def uygun(tur: str, k: float, c: float, pt: List[float]) -> bool:
        if any(t == tur and abs(kk - k) < 8.0 and a - 8.0 < c < b + 8.0 for t, kk, a, b in acikliklar):
            return False
        return all(math.hypot(pt[0] - d[0], pt[1] - d[1]) >= (d[2] if len(d) > 2 else 26.0) for d in dolu)

    kose = 10.0 if disari else 18.0  # oda içinde köşeye yapışmasın, dik duvara geçsin
    for ofs in (20.0, 24.0, 28.0, 34.0, 42.0, 50.0):
        c = mc + yon * (g + ofs)
        if not (lo + kose <= c <= hi - kose):
            continue
        pt = duvar_noktasi(oda, duvar, c, -11.0 if disari else 11.0)
        if uygun("y" if yatay else "d", duvar_k, c, pt):
            aci = DUVAR_ACI[duvar]
            return pt, (aci + 180) % 360 if disari else aci
    if not disari:
        # Kapı köşeye dayalı: kol tarafındaki dik duvara al
        yan = ({1.0: "sag", -1.0: "sol"} if yatay else {1.0: "ust", -1.0: "alt"})[yon]
        yan_k = {"alt": y0, "ust": y1, "sol": x0, "sag": x1}[yan]
        icy = {"alt": 1.0, "ust": -1.0, "sol": 1.0, "sag": -1.0}[duvar]
        for ofs in (38.0, 46.0, 55.0, 65.0, 80.0):
            c = duvar_k + icy * ofs
            pt = duvar_noktasi(oda, yan, c, 11.0)
            if uygun("y" if yan in ("alt", "ust") else "d", yan_k, c, pt):
                return pt, DUVAR_ACI[yan]
        for ofs in (20.0, 24.0, 28.0, 34.0, 42.0, 50.0, 16.0, 14.0):  # kol tarafında dar duvar parçası
            c = mc + yon * (g + ofs)
            pt = duvar_noktasi(oda, duvar, c, 11.0)
            if lo + 10.0 <= c <= hi - 10.0 and uygun("y" if yatay else "d", duvar_k, c, pt):
                return pt, DUVAR_ACI[duvar]
    return kapi_kolu_noktasi(oda, kapi, disari=disari)


def zincir_uzunluk(bas: List[float], sirali: List[List[float]]) -> float:
    t, on = 0.0, bas
    for p in sirali:
        t += abs(p[0] - on[0]) + abs(p[1] - on[1])
        on = p
    return t


def zincir_moment(bas: List[float], sirali: List[List[float]]) -> float:
    t, m, on = 0.0, 0.0, bas
    for p in sirali:
        t += abs(p[0] - on[0]) + abs(p[1] - on[1])
        m += t
        on = p
    return m


def en_yakin_sirala(bas: List[float], sortiler: List[dict], konum) -> List[dict]:
    """Yük momentini küçülten sıra: en yakın komşu + 2-opt."""
    kalan, sira, on = list(sortiler), [], bas
    while kalan:
        s = min(kalan, key=lambda q: abs(konum(q)[0] - on[0]) + abs(konum(q)[1] - on[1]))
        kalan.remove(s)
        sira.append(s)
        on = konum(s)
    iyi = zincir_moment(bas, [konum(q) for q in sira])
    degisti = True
    while degisti:
        degisti = False
        for i in range(len(sira) - 1):
            for j in range(i + 1, len(sira)):
                aday = sira[:i] + sira[i:j + 1][::-1] + sira[j + 1:]
                m = zincir_moment(bas, [konum(q) for q in aday])
                if m < iyi - 1e-6:
                    sira, iyi, degisti = aday, m, True
    return sira


def sorti_grupla(bas: List[float], sortiler: List[dict], konum, azami: int, asgari_grup: int = 1) -> List[List[dict]]:
    """Sortileri, en ağır linyenin yük momenti en küçük olacak biçimde gruplara böler."""
    n = len(sortiler)
    if n == 0:
        return []
    k = min(n, max(asgari_grup, math.ceil(n / azami)))
    boylar = [n // k + (1 if i < n % k else 0) for i in range(k)]
    aci = lambda q: math.atan2(konum(q)[1] - bas[1], konum(q)[0] - bas[0])
    siralar = [sorted(sortiler, key=lambda q: konum(q)[0]), sorted(sortiler, key=lambda q: konum(q)[1])]
    acili = sorted(sortiler, key=aci)
    siralar += [acili[i:] + acili[:i] for i in range(n)]
    en_iyi, en_skor = None, None
    for sr in siralar:
        gruplar, i = [], 0
        for b in boylar:
            gruplar.append(en_yakin_sirala(bas, sr[i:i + b], konum))
            i += b
        skor = max(zincir_moment(bas, [konum(q) for q in g]) for g in gruplar)
        if en_skor is None or skor < en_skor:
            en_iyi, en_skor = gruplar, skor
    return en_iyi


def karsi_duvar(duvar: str) -> str:
    return {"alt": "ust", "ust": "alt", "sol": "sag", "sag": "sol"}[duvar]


def faz_dengeli_dagit(kalemler: List[dict]) -> Dict[str, float]:
    """
    Ağırlığa göre sıralayıp en az yüklü faza (R, S, T) atar.
    Her kalemde 'guc_w' alanı bulunur; 'faz' alanı doldurulur.
    """
    toplam = {"R": 0.0, "S": 0.0, "T": 0.0}
    sirali = sorted(kalemler, key=lambda x: x["guc_w"], reverse=True)
    for k in sirali:
        secilen = min(toplam, key=lambda f: toplam[f])
        k["faz"] = secilen
        toplam[secilen] += k["guc_w"]
    return toplam


def faz_dengesizlik_yuzde(faz_yuk: Dict[str, float]) -> float:
    degerler = list(faz_yuk.values())
    ort = sum(degerler) / 3.0
    if ort <= 1e-6:
        return 0.0
    return ((max(degerler) - min(degerler)) / ort) * 100.0


# ---------------------------------------------------------------------------
# Şablon İçi Kuvvetli ve Zayıf Akım Tesisatı Yerleşimi
# ---------------------------------------------------------------------------
def tavan_noktasi(kutu: List[float], dolu: List[List[float]], hedef: List[float], uzaklik: float = 58.0) -> List[float]:
    """Oda tavanında, armatürlerden uzak ve hedefe en yakın nokta."""
    x0, y0, x1, y1 = kutu
    px, py = min(50.0, (x1 - x0) * 0.35), min(50.0, (y1 - y0) * 0.35)
    en_iyi = None
    for i in range(int((x1 - x0 - 2 * px) // 8) + 1):
        for j in range(int((y1 - y0 - 2 * py) // 8) + 1):
            x, y = x0 + px + 8.0 * i, y0 + py + 8.0 * j
            acik = min([math.hypot(x - q[0], y - q[1]) for q in dolu] or [999.0])
            skor = max(0.0, uzaklik - acik) * 50.0 + abs(x - hedef[0]) + abs(y - hedef[1])
            if en_iyi is None or skor < en_iyi[0]:
                en_iyi = (skor, [round(x, 1), round(y, 1)])
    return en_iyi[1]


def sablon_tesisat_olustur(sablon_id: str, sablon: dict, net_h: float = 2.8, lm_w: float = LED_LM_W, daire_dedektoru: bool = True) -> dict:
    w_cm, h_cm = sablon["sinirlar_cm"][2], sablon["sinirlar_cm"][3]
    odalar = sablon["odalar"]
    oda_map = {o["id"]: o for o in odalar}
    bolum_turu = sablon.get("bolum_turu", "konut")
    gk = sablon["giris_kapisi"]
    kapilar = sablon.get("kapilar", [])
    pencereler = sablon.get("pencereler", [])

    # Giriş odasını bul
    giris_oda = oda_map.get(gk.get("oda"))
    if giris_oda is None:
        # Kapı duvarına en yakın antre/koridor/ilk oda
        giris_oda = next((o for o in odalar if o["tip"] in ("antre", "koridor", "dukkan")), odalar[0])

    # Her oda için yasak aralıklar (kapı + pencere + komşu açılışlar)
    yasaklar: Dict[str, Dict[str, List[Tuple[float, float]]]] = {
        o["id"]: {"alt": [], "ust": [], "sol": [], "sag": []} for o in odalar
    }

    for k in kapilar:
        o = oda_map.get(k["oda"])
        if not o:
            continue
        mc = float(k["merkez_cm"])
        g = float(k.get("genislik_cm", 90.0))
        yasaklar[o["id"]][k["duvar"]].append((mc - g / 2.0 - 32.0, mc + g / 2.0 + 32.0))
        # Komşu odada da aynı duvar ekseninde kapı boşluğu bırak
        ox0, oy0, ox1, oy1 = o["kutu"]
        kd = k["duvar"]
        for diger in odalar:
            if diger["id"] == o["id"]:
                continue
            dx0, dy0, dx1, dy1 = diger["kutu"]
            if kd == "alt" and abs(dy1 - oy0) < 5 and min(dx1, ox1) > max(dx0, ox0):
                yasaklar[diger["id"]]["ust"].append((mc - g / 2.0 - 28.0, mc + g / 2.0 + 28.0))
            elif kd == "ust" and abs(dy0 - oy1) < 5 and min(dx1, ox1) > max(dx0, ox0):
                yasaklar[diger["id"]]["alt"].append((mc - g / 2.0 - 28.0, mc + g / 2.0 + 28.0))
            elif kd == "sol" and abs(dx1 - ox0) < 5 and min(dy1, oy1) > max(dy0, oy0):
                yasaklar[diger["id"]]["sag"].append((mc - g / 2.0 - 28.0, mc + g / 2.0 + 28.0))
            elif kd == "sag" and abs(dx0 - ox1) < 5 and min(dy1, oy1) > max(dy0, oy0):
                yasaklar[diger["id"]]["sol"].append((mc - g / 2.0 - 28.0, mc + g / 2.0 + 28.0))

    # Banyo/WC anahtarı dışarıda, kapı kolu tarafındadır: o duvar parçası panolara kapalı
    kenar_no = {"sol": 0, "alt": 1, "sag": 2, "ust": 3}
    for k in kapilar:
        o = oda_map.get(k["oda"])
        if o and o["tip"] in ("banyo", "wc"):
            g, mc = float(k.get("genislik_cm", 90.0)) / 2.0, float(k["merkez_cm"])
            kd, eksen = k["duvar"], o["kutu"][kenar_no[k["duvar"]]]
            aralik = (mc + g, mc + g + 58.0) if k.get("mentese", "sol") == "sol" else (mc - g - 58.0, mc - g)
            for kom in odalar:
                kars = karsi_duvar(kd)
                if kom["id"] != o["id"] and abs(kom["kutu"][kenar_no[kars]] - eksen) < 5:
                    yasaklar[kom["id"]][kars].append(aralik)

    # Giriş kapısı yasağı
    gmc = float(gk["merkez_cm"])
    gg = float(gk.get("genislik_cm", 100.0))
    yasaklar[giris_oda["id"]][gk["duvar"]].append((gmc - gg / 2.0 - 30.0, gmc + gg / 2.0 + 30.0))

    for p in pencereler:
        o = oda_map.get(p["oda"])
        if not o:
            continue
        mc = float(p["merkez_cm"])
        g = float(p.get("genislik_cm", 150.0))
        yasaklar[o["id"]][p["duvar"]].append((mc - g / 2.0 - 15.0, mc + g / 2.0 + 15.0))

    # Daire Tali Panosu (DT) ve Zayıf Akım Kutusu (ZAK) yerleşimi
    def pano_yerlestir() -> Tuple[List[float], int, List[float], int, str]:
        g_duvar = gk["duvar"]
        # Kapıya en yakın temiz duvar parçası; açılan kapı kanadının süpürdüğü alan son çare
        kapi_xy = duvar_noktasi(giris_oda, g_duvar, gmc, 0.0)
        a_, b_ = duvar_noktasi(giris_oda, g_duvar, gmc - gg / 2.0, 0.0), duvar_noktasi(giris_oda, g_duvar, gmc + gg / 2.0, gg)
        kanat = [min(a_[0], b_[0]) - 14.0, min(a_[1], b_[1]) - 14.0, max(a_[0], b_[0]) + 14.0, max(a_[1], b_[1]) + 14.0]
        en_iyi = None
        for d in [g_duvar] + [d for d in ("ust", "alt", "sol", "sag") if d != g_duvar]:
            for a0, a1 in temiz_duvar_segmentleri(giris_oda, d, yasaklar[giris_oda["id"]][d], kose_payi=22.0):
                if a1 - a0 < 75.0:
                    continue
                for i in range(int((a1 - a0 - 52.0) // 4.0) + 1):
                    dt_c = a0 + 26.0 + 4.0 * i
                    for zak_c in (min(a1 - 18.0, dt_c + 44.0), max(a0 + 18.0, dt_c - 44.0)):
                        if abs(zak_c - dt_c) < 30.0:
                            continue
                        dt_, zak_ = duvar_noktasi(giris_oda, d, dt_c, 12.0), duvar_noktasi(giris_oda, d, zak_c, 12.0)
                        skor = abs(dt_[0] - kapi_xy[0]) + abs(dt_[1] - kapi_xy[1]) + 0.1 * (abs(zak_[0] - kapi_xy[0]) + abs(zak_[1] - kapi_xy[1]))
                        # pano (±22) ve ZAK (±18) kanadın alanına girmesin
                        yat = d in ("alt", "ust")
                        for q, g in ((dt_, 22.0), (zak_, 18.0)):
                            k_ = [q[0] - (g if yat else 12.0), q[1] - (12.0 if yat else g), q[0] + (g if yat else 12.0), q[1] + (12.0 if yat else g)]
                            skor += 200.0 if kutu_kesisir(k_, kanat, 0.0) else 0.0
                        if en_iyi is None or skor < en_iyi[0] - 0.01:
                            en_iyi = (skor, d, dt_c, zak_c, dt_, zak_)
        if en_iyi:
            _, d, dt_c, zak_c, dt_xy, zak_xy = en_iyi
            yasaklar[giris_oda["id"]][d].append((min(dt_c - 26.0, zak_c - 24.0), max(dt_c + 26.0, zak_c + 24.0)))
            return dt_xy, DUVAR_ACI[d], zak_xy, DUVAR_ACI[d], d
        # Kısa oda durumu: iki farklı duvar
        dt_xy = duvar_noktasi(giris_oda, g_duvar, gmc - gg / 2.0 - 18.0 if g_duvar in ("alt", "ust") else gmc - gg / 2.0 - 18.0, 12.0)
        ox0, oy0, ox1, oy1 = giris_oda["kutu"]
        dt_xy = [max(ox0 + 16.0, min(ox1 - 16.0, dt_xy[0])), max(oy0 + 16.0, min(oy1 - 16.0, dt_xy[1]))]
        zak_d = "ust" if g_duvar in ("sol", "sag") else "sol"
        zak_xy = duvar_noktasi(giris_oda, zak_d, (ox0 + ox1) / 2.0 if zak_d in ("alt", "ust") else (oy0 + oy1) / 2.0, 12.0)
        return dt_xy, DUVAR_ACI[g_duvar], zak_xy, DUVAR_ACI[zak_d], g_duvar

    dt_xy, dt_aci, zak_xy, zak_aci, dt_duvar = pano_yerlestir()

    semboller: List[dict] = [
        {"blok": "PANO_TALI", "x": dt_xy[0], "y": dt_xy[1], "aci": dt_aci, "katman": "PANO", "etiket": "DT"},
        {"blok": "ZAYIF_KUTU", "x": zak_xy[0], "y": zak_xy[1], "aci": zak_aci, "katman": "ZAYIF_AKIM", "etiket": "ZAK"},
    ]

    # Oda bazlı aydınlatma, anahtar, priz ve zayıf akım üretimi
    ayd_sortiler: List[dict] = []
    priz_sortiler: List[dict] = []
    ozel_sortiler: List[dict] = []
    zayif_elemanlar: List[dict] = []
    yangin_elemanlar: List[dict] = []
    aydinlatma: List[dict] = []
    priz_konumlari_oda: Dict[str, List[List[float]]] = {o["id"]: [] for o in odalar}

    # Eğer şablonda hiçbir odada özel cihaz belirtilmemişse ve konut ise standart cihazları ekle
    ozel_var = any(o.get("ozel_cihazlar") for o in odalar)
    if not ozel_var and bolum_turu == "konut":
        mutfak = next((o for o in odalar if o["tip"] == "mutfak"), None)
        banyo = next((o for o in odalar if o["tip"] == "banyo"), None)
        salon = next((o for o in odalar if o["tip"] == "salon"), None)
        if mutfak is not None:
            mutfak["ozel_cihazlar"] = ["bulasik_makinesi", "firin", "kombi"]
        if banyo is not None:
            banyo["ozel_cihazlar"] = ["camasir_makinesi"]
        if salon is not None:
            salon["ozel_cihazlar"] = ["klima"]

    # EİTY Md. 52/c-viii: konutta çamaşır, bulaşık ve fırın/ocak için 3 ayrı linye zorunlu
    eklenen_cihazlar: List[str] = []
    artan_prizler: List[str] = []
    if bolum_turu == "konut":
        mevcut = {c for o in odalar for c in o.get("ozel_cihazlar", [])}
        mutfak = next((o for o in odalar if o["tip"] == "mutfak"), None)
        banyo = next((o for o in odalar if o["tip"] == "banyo"), None) or mutfak
        for cihaz, yer, karsilik in (
            ("bulasik_makinesi", mutfak or banyo, {"bulasik_makinesi"}),
            ("firin", mutfak or banyo, {"firin", "ankastre_set"}),
            ("camasir_makinesi", banyo, {"camasir_makinesi"}),
        ):
            if yer is not None and not (mevcut & karsilik):
                yer.setdefault("ozel_cihazlar", []).append(cihaz)
                eklenen_cihazlar.append(OZEL_CIHAZ_BILGI[cihaz]["ad"])

    acikliklar = aciklik_listesi(odalar, kapilar, pencereler, gk, giris_oda)
    dolu_noktalar: List[List[float]] = [[*dt_xy, 38.0], [*zak_xy, 34.0]]  # x, y, gereken uzaklık

    # Kapı eşleştirme
    oda_kapilari: Dict[str, List[dict]] = {o["id"]: [] for o in odalar}
    for k in kapilar:
        if k["oda"] in oda_kapilari:
            oda_kapilari[k["oda"]].append(k)
    for o in odalar:  # kapısı komşu odaya yazılmış oda (ör. salona açılan balkon kapısı)
        if oda_kapilari[o["id"]] or o["tip"] in ("antre", "koridor"):
            continue
        for k in kapilar:
            km = next((q["kutu"] for q in odalar if q["id"] == k["oda"]), None)
            e = 0 if k["duvar"] in ("alt", "ust") else 1
            i, j = {"alt": (1, 3), "ust": (3, 1), "sol": (0, 2), "sag": (2, 0)}[k["duvar"]]
            if km and k["oda"] != o["id"] and abs(km[i] - o["kutu"][j]) < 8.0 and o["kutu"][e] < float(k["merkez_cm"]) < o["kutu"][e + 2]:
                oda_kapilari[o["id"]].append(dict(k, oda=o["id"], duvar=karsi_duvar(k["duvar"])))

    # Diafon ve Zil Butonu
    zil_c = gmc + (gg / 2.0 + 26.0) * (1.0 if gk.get("mentese", "sol") == "sol" else -1.0)
    zil_xy, zil_aci = duvar_noktasi(giris_oda, gk["duvar"], zil_c, -11.0), (DUVAR_ACI[gk["duvar"]] + 180) % 360
    # Diafon: girişe yakın, pano/ZAK/açıklıklardan uzak temiz duvar parçası
    gkx, gky = duvar_noktasi(giris_oda, gk["duvar"], gmc, 0.0)
    dia_aday = []
    for d in ("alt", "ust", "sol", "sag"):
        for a, b in temiz_duvar_segmentleri(giris_oda, d, yasaklar[giris_oda["id"]][d], kose_payi=20.0):
            for c in {a + 12.0, b - 12.0, (a + b) / 2.0}:
                pt = duvar_noktasi(giris_oda, d, c, 12.0)
                if min(math.hypot(pt[0] - q[0], pt[1] - q[1]) for q in (dt_xy, zak_xy)) >= 40.0:
                    # Açılan kapı kanadının arkasına koyma
                    boyuna, dik = (pt[0], abs(pt[1] - gky)) if gk["duvar"] in ("alt", "ust") else (pt[1], abs(pt[0] - gkx))
                    arka = (gmc - gg / 2.0 - 60.0 < boyuna < gmc + gg / 2.0) if gk.get("mentese", "sol") == "sol" else (gmc - gg / 2.0 < boyuna < gmc + gg / 2.0 + 60.0)
                    dia_aday.append((abs(pt[0] - gkx) + abs(pt[1] - gky) + (1000.0 if arka and dik < gg + 12.0 else 0.0), pt, d, c))
    if dia_aday:
        _, dia_xy, dia_d, dia_c = min(dia_aday, key=lambda t: t[0])
        dia_aci = DUVAR_ACI[dia_d]
        yasaklar[giris_oda["id"]][dia_d].append((dia_c - 20.0, dia_c + 20.0))
    else:
        dia_xy, dia_aci = kapi_kolu_noktasi(giris_oda, gk, disari=False, ofset_cm=45.0)

    zayif_elemanlar.append({"blok": "ZIL_BUTONU", "x": zil_xy[0], "y": zil_xy[1], "aci": zil_aci, "oda": giris_oda["id"], "tip": "zil", "etiket": "Zil"})
    zayif_elemanlar.append({"blok": "DIAFON_UNITE", "x": dia_xy[0], "y": dia_xy[1], "aci": dia_aci, "oda": giris_oda["id"], "tip": "diafon", "etiket": "Diafon"})

    def oda_temiz_priz_noktalari(oda: dict, adet: int, ek_mesafe: float = 0.0) -> List[Tuple[List[float], int, str]]:
        """Odanın 4 duvarındaki temiz segmentlere eşit dağıtılmış priz konumları döner."""
        if adet <= 0:
            return []
        uygun_duvarlar = []
        for d in ("alt", "ust", "sol", "sag"):
            segs = temiz_duvar_segmentleri(oda, d, yasaklar[oda["id"]][d], kose_payi=28.0)
            for a, b in segs:
                uygun_duvarlar.append((b - a, d, a, b))
        uygun_duvarlar.sort(key=lambda t: t[0], reverse=True)
        secilenler: List[Tuple[List[float], int, str]] = []
        if not uygun_duvarlar:
            cx, cy = (oda["kutu"][0] + oda["kutu"][2]) / 2.0, oda["kutu"][1] + 12.0
            return [([cx, cy], 0, "alt")] * adet

        # Önce farklı duvarlara dağıt, sonra uzun duvarlara ikinci prizi ekle
        kalan = adet
        tur = 0
        while kalan > 0 and tur < 5:
            for uzunluk, d, a, b in uygun_duvarlar:
                if kalan <= 0:
                    break
                if tur == 0:
                    pos = (a + b) / 2.0
                    # Oda ekseninden kaydır: priz hattı aydınlatma hattının üstüne binmesin
                    k4 = oda["kutu"]
                    eksen = (k4[0] + k4[2]) / 2.0 if d in ("alt", "ust") else (k4[1] + k4[3]) / 2.0
                    if abs(pos - eksen) < 18.0 and uzunluk >= 110.0:
                        pos += 34.0
                elif uzunluk >= 140.0 and tur == 1:
                    pos = a + (b - a) * 0.25
                elif uzunluk >= 140.0 and tur == 2:
                    pos = a + (b - a) * 0.75
                else:
                    pos = a + (b - a) * (0.2 + 0.15 * tur)
                    pos = max(a + 12.0, min(b - 12.0, pos))
                pt = duvar_noktasi(oda, d, pos, 12.0)
                if any(math.hypot(pt[0] - s[0][0], pt[1] - s[0][1]) < 35.0 + ek_mesafe for s in secilenler):
                    continue
                if any(math.hypot(pt[0] - pp[0], pt[1] - pp[1]) < 35.0 for pp in priz_konumlari_oda[oda["id"]]):
                    continue
                secilenler.append((pt, DUVAR_ACI[d], d))
                priz_konumlari_oda[oda["id"]].append(pt)
                yasaklar[oda["id"]][d].append((pos - 22.0, pos + 22.0))
                kalan -= 1
            tur += 1
        return secilenler

    for oda in odalar:
        oid = oda["id"]
        tip = oda["tip"]
        x0, y0, x1, y1 = oda["kutu"]
        ow, oh = x1 - x0, y1 - y0
        alan = (ow * oh) / 10000.0
        cx, cy = round((x0 + x1) / 2.0, 1), round((y0 + y1) / 2.0, 1)

        # --- LED armatür(ler): lümen yöntemi ---
        ah = armatur_sec(tip, ow, oh, net_h, float(oda.get("lux", 0)), lm_w)
        arm_blok = "ARMATUR_KOMUTATOR" if tip == "salon" and alan >= 20.0 else "ARMATUR_ETANS" if tip in ISLAK_TIPLER else "ARMATUR_TAVAN"
        arm_guc = ah["guc_w"]
        arm_noktalar = armatur_noktalari(oda["kutu"], ah["n"], ah["satir"])
        aydinlatma.append({"oda": oid, "ad": oda["ad"], "tip": tip, **ah})

        # --- Yangın dedektörü ---
        if daire_dedektoru and (tip in DEDEKTOR_ODALARI or tip == "mutfak"):
            adet = max(1, math.ceil(alan / 60.0))
            for hedef in armatur_noktalari(oda["kutu"], adet, 1):
                yd = tavan_noktasi(oda["kutu"], arm_noktalar, hedef)
                isi = tip == "mutfak"
                yangin_elemanlar.append({"blok": "ISI_DEDEKTOR" if isi else "YANGIN_DEDEKTOR", "x": yd[0], "y": yd[1], "aci": 0, "oda": oid, "tip": "yangin", "etiket": "ID" if isi else "YD"})

        # --- Anahtar(lar) ---
        anahtarlar = []
        kapi_list = oda_kapilari.get(oid, [])
        islak_mi = tip in ("banyo", "wc")
        if tip == "salon" and alan >= 20.0:
            anh_blok = "ANAHTAR_KOMUTATOR"
        elif (tip in ("koridor", "antre") and max(ow, oh) > 450.0) or tip == "ebeveyn_yatak":
            anh_blok = "ANAHTAR_VAVIYEN"
        else:
            anh_blok = "ANAHTAR_ADI"

        if kapi_list or oid == giris_oda["id"]:  # antre veya giriş kapılı dükkânda giriş kapısı esas alınır
            k = kapi_list[0] if kapi_list else gk
            axy, aaci = anahtar_yeri(oda, k, acikliklar, dolu_noktalar, disari=islak_mi)
            dolu_noktalar.append(axy)
            anahtarlar.append({"blok": anh_blok, "x": axy[0], "y": axy[1], "aci": aaci, "disarida": islak_mi})
            # İkinci vaviyen anahtar (koridor uzak ucu veya ebeveyn yatak karşı duvarı)
            if anh_blok == "ANAHTAR_VAVIYEN":
                # Pencere/kapı açıklığına gelmeyen temiz duvar parçası ara (önce karşı duvar)
                kd2 = karsi_duvar(k["duvar"])
                yanlar = [d for d in ("alt", "ust", "sol", "sag") if d not in (kd2, k["duvar"])]
                orta_k = {"alt": cx, "ust": cx, "sol": cy, "sag": cy}
                adaylar = []
                for tercih, d in enumerate([kd2] + yanlar):
                    for a, b in temiz_duvar_segmentleri(oda, d, yasaklar[oid][d], kose_payi=16.0):
                        c = max(a + 6.0, min(b - 6.0, orta_k[d]))
                        pt = duvar_noktasi(oda, d, c, 11.0)
                        uzak = abs(pt[0] - axy[0]) + abs(pt[1] - axy[1])
                        if uzak >= 120.0 and all(math.hypot(pt[0] - q[0], pt[1] - q[1]) >= 26.0 for q in dolu_noktalar):
                            adaylar.append((tercih > 0, -uzak, pt, d, c))
                if adaylar:
                    _, _, ax2, d2, c2 = min(adaylar, key=lambda t: (t[0], t[1]))
                    dolu_noktalar.append(ax2)
                    yasaklar[oid][d2].append((c2 - 22.0, c2 + 22.0))
                    anahtarlar.append({"blok": "ANAHTAR_VAVIYEN", "x": ax2[0], "y": ax2[1], "aci": DUVAR_ACI[d2], "disarida": False})
                else:
                    anahtarlar[0]["blok"] = "ANAHTAR_ADI"  # ikinci uç için uygun duvar yok

        for idx_a, arm_pt in enumerate(arm_noktalar):
            ayd_sortiler.append({
                "id": f"A_{oid}_{idx_a + 1}",
                "oda": oid,
                "oda_ad": oda["ad"],
                "tip": tip,
                "armatur_blok": arm_blok,
                "armatur_xy": arm_pt,
                "guc_w": arm_guc,
                "anahtarlar": anahtarlar if idx_a == 0 else [],
            })

        # --- Özel (Müstakil) Cihaz Prizleri ---
        cihaz_list = oda.get("ozel_cihazlar", [])
        if cihaz_list:
            ozel_pts = oda_temiz_priz_noktalari(oda, len(cihaz_list))
            for cname, (pt, aci, duvar) in zip(cihaz_list, ozel_pts):
                cb = OZEL_CIHAZ_BILGI.get(cname, {"ad": cname.title(), "guc_w": 2000, "kesit": 2.5, "sigorta": 16, "etans": tip in ISLAK_TIPLER})
                blok = "PRIZ_ETANS" if (cb["etans"] or tip in ISLAK_TIPLER) else "PRIZ_OZEL"
                ozel_sortiler.append({
                    "id": f"O_{oid}_{cname}",
                    "oda": oid,
                    "oda_ad": oda["ad"],
                    "cihaz": cname,
                    "ad": cb["ad"],
                    "guc_w": cb["guc_w"],
                    "kesit": cb["kesit"],
                    "sigorta": cb["sigorta"],
                    "blok": blok,
                    "xy": pt,
                    "aci": aci,
                })

        # --- Genel Prizler ---
        varsayilan_priz = {
            "salon": 4,
            "oturma": 3,
            "ebeveyn_yatak": 3,
            "yatak": 2,
            "mutfak": 3,
            "antre": 1,
            "koridor": 1,
            "banyo": 1,
            "balkon": 1,
            "wc": 0,
            "depo": 1,
            "dukkan": max(4, min(6, int(alan // 8))),
        }
        priz_say = int(oda.get("priz_sayisi", varsayilan_priz.get(tip, 2)))
        if bolum_turu == "konut" and priz_say < asgari_priz(tip, alan):
            priz_say = asgari_priz(tip, alan)
            artan_prizler.append(f"{oda['ad']} {priz_say}")
        genel_pts = oda_temiz_priz_noktalari(oda, priz_say)
        for idx_p, (pt, aci, duvar) in enumerate(genel_pts):
            p_blok = "PRIZ_ETANS" if tip in ISLAK_TIPLER else "PRIZ_TOPRAKLI"
            priz_sortiler.append({
                "id": f"P_{oid}_{idx_p + 1}",
                "oda": oid,
                "oda_ad": oda["ad"],
                "tip": tip,
                "blok": p_blok,
                "guc_w": 300,
                "xy": pt,
                "aci": aci,
            })

        # --- Zayıf Akım (TV / Uydu & Data) ---
        if tip in ("salon", "oturma", "ebeveyn_yatak", "dukkan"):
            tv_pts = oda_temiz_priz_noktalari(oda, 1, ek_mesafe=20.0)
            if tv_pts:
                pt, aci, d = tv_pts[0]
                zayif_elemanlar.append({"blok": "PRIZ_TV", "x": pt[0], "y": pt[1], "aci": aci, "oda": oid, "tip": "tv", "etiket": "TV"})
        if tip in ("salon", "oturma", "dukkan"):
            data_pts = oda_temiz_priz_noktalari(oda, 1, ek_mesafe=15.0)
            if data_pts:
                pt, aci, d = data_pts[0]
                zayif_elemanlar.append({"blok": "PRIZ_DATA", "x": pt[0], "y": pt[1], "aci": aci, "oda": oid, "tip": "data", "etiket": "DATA"})

    # -----------------------------------------------------------------------
    # Linyeler: sorti sınırı + en küçük yük momenti; uzunluk ÇİZİLEN rotadan ölçülür
    # -----------------------------------------------------------------------
    linyeler: List[dict] = []
    hatlar: List[dict] = []
    buatlar: List[dict] = []
    cikis_sira = [0]

    def ilk_rota(hedef: List[float]) -> List[List[float]]:
        """DT çıkışlarını üst üste bindirmeyen, geri dönüş yapmayan kademeli kanal."""
        ofs = 16.0 + (cikis_sira[0] % 7) * 9.0
        cikis_sira[0] += 1
        dy = hedef[1] - dt_xy[1]
        yon = (1.0 if dy > 0 else -1.0) if abs(dy) > ofs + 6.0 else (1.0 if dt_xy[1] < h_cm / 2 else -1.0)
        return dik_acili_rota(dt_xy, hedef, kanal_y=max(16.0, min(h_cm - 16.0, dt_xy[1] + yon * ofs)))

    def linye_ekle(tur: str, grup: List[dict], konum, temel: dict) -> None:
        lname = f"L{len(linyeler) + 1}"
        onceki, yol_m, moment, e_sorti = None, DIKEY_PAY_M, 0.0, 0.0
        for i, s in enumerate(grup):
            pt = konum(s)
            rota = ilk_rota(pt) if i == 0 else dik_acili_rota(onceki, pt)
            hatlar.append({"linye": lname, "tur": tur, "katman": "AYDINLATMA" if tur == "ayd" else "PRIZ", "noktalar": rota})
            yol_m += manhattan_uzunluk_cm(rota) / 100.0
            moment += yol_m * s["guc_w"]
            onceki = pt
            if tur == "ayd":
                buatlar.append({"x": pt[0], "y": pt[1], "katman": "AYDINLATMA", "linye": lname})
                semboller.append({"blok": s["armatur_blok"], "x": pt[0], "y": pt[1], "aci": 0, "katman": "AYDINLATMA", "etiket": f"{lname} {s['guc_w']}W", "linye": lname, "oda": s["oda"], "oda_tip": s["tip"], "guc_w": s["guc_w"]})
                for anh in s["anahtarlar"]:
                    arota = dik_acili_rota(pt, [anh["x"], anh["y"]])
                    hatlar.append({"linye": lname, "tur": "ayd_anahtar", "katman": "AYDINLATMA", "noktalar": arota})
                    e_sorti = max(e_sorti, gerilim_dusumu_yuzde(manhattan_uzunluk_cm(arota) / 100.0 + 1.5, s["guc_w"], AYD_SORTI_KESIT, 1))
                    semboller.append({"blok": anh["blok"], "x": anh["x"], "y": anh["y"], "aci": anh["aci"], "katman": "AYDINLATMA", "etiket": "", "linye": lname, "disarida": anh["disarida"], "oda": s["oda"], "oda_tip": s["tip"]})
            else:
                etiket = f"{lname} {s['ad']}" if tur == "ozel" else (lname if i == 0 else "")
                semboller.append({"blok": s["blok"], "x": pt[0], "y": pt[1], "aci": s["aci"], "katman": "PRIZ", "etiket": etiket, "linye": lname, "oda": s["oda"], "oda_tip": oda_map[s["oda"]]["tip"], "guc_w": s["guc_w"], "ozel_cihaz": s.get("cihaz", "")})
        guc = sum(s["guc_w"] for s in grup)
        linyeler.append({
            "linye": lname, "tur": temel["tur"], "sorti": len(grup),
            "isik_w": guc if tur == "ayd" else 0, "priz_w": 0 if tur == "ayd" else guc, "guc_w": guc,
            "min_kesit": temel["kesit"], "kesit": temel["kesit"], "sorti_kesit": AYD_SORTI_KESIT if tur == "ayd" else temel["kesit"],
            "sigorta": temel["sigorta"], "tip": "B", "uzunluk_m": round(yol_m, 1), "moment_wm": round(moment, 1),
            "e_sorti_yuzde": round(e_sorti, 4), "akim_a": round(guc / 230.0, 2), "aciklama": temel["aciklama"], "cihaz": temel.get("cihaz", ""),
        })

    arm_konum = lambda q: q["armatur_xy"]
    priz_konum = lambda q: q["xy"]
    for grup in sorti_grupla(dt_xy, ayd_sortiler, arm_konum, MAKS_AYD_SORTI, 2):
        adlar = []
        for s in grup:
            if s["oda_ad"] not in adlar:
                adlar.append(s["oda_ad"])
        linye_ekle("ayd", grup, arm_konum, {"tur": "aydinlatma", "kesit": AYD_LINYE_KESIT, "sigorta": 10, "aciklama": "LED aydınlatma: " + ", ".join(adlar)})
    for i_g, grup in enumerate(sorti_grupla(dt_xy, priz_sortiler, priz_konum, MAKS_PRIZ_SORTI)):
        linye_ekle("priz", grup, priz_konum, {"tur": "priz", "kesit": 2.5, "sigorta": 16, "aciklama": f"Genel priz grubu {i_g + 1}"})
    for s in ozel_sortiler:
        linye_ekle("ozel", [s], priz_konum, {"tur": "ozel", "kesit": s["kesit"], "sigorta": s["sigorta"], "aciklama": f"{s['ad']} (müstakil)", "cihaz": s["cihaz"]})
    linye_kesitlerini_ayarla(linyeler, E_LINYE_HEDEF[0])

    # Zayıf akım hatları (ayrı paftada çizilir)
    zayif_hatlar: List[dict] = []
    for idx_z, ze in enumerate(zayif_elemanlar):
        ky = max(20.0, min(h_cm - 20.0, zak_xy[1] + (22.0 + idx_z * 7.0) * (1 if zak_xy[1] < h_cm / 2 else -1)))
        zayif_hatlar.append({"tur": ze["tip"], "katman": "ZAYIF_AKIM", "noktalar": dik_acili_rota(zak_xy, [ze["x"], ze["y"]], kanal_y=ky), "etiket": ze["etiket"]})
    # Yangın ihbar: ZAK'tan dedektörden dedektöre giden adresli çevrim
    on = zak_xy
    for ze in en_yakin_sirala(zak_xy, yangin_elemanlar, lambda q: [q["x"], q["y"]]):
        zayif_hatlar.append({"tur": "yangin", "katman": "ZAYIF_AKIM", "noktalar": dik_acili_rota(on, [ze["x"], ze["y"]]), "etiket": ze["etiket"]})
        on = [ze["x"], ze["y"]]
    zayif_elemanlar += yangin_elemanlar

    # Talep gücü (EİTY Md. 57/a.2), faz sayısı (Md. 22) ve daire ana kesicisi
    kurulu_w = sum(l["guc_w"] for l in linyeler)
    talep_w = talep_gucu_w(bolum_turu, linyeler)
    faz_sayisi = 3 if talep_w > 5000.0 else 1
    if faz_sayisi == 3:
        faz_dag = faz_dengeli_dagit(linyeler)
        # En yüklü fazın talebi dengeli değerden büyük olabilir
        akim_a = max(talep_w / (math.sqrt(3) * 400.0 * 0.90), max(faz_dag.values()) * talep_w / max(kurulu_w, 1.0) / (230.0 * 0.90))
    else:
        for l in linyeler:
            l["faz"] = "R"
        faz_dag = {"R": kurulu_w, "S": 0.0, "T": 0.0}
        akim_a = talep_w / (230.0 * 0.90)
    ana_sigorta = max(25, kesici_sec(akim_a * 1.10))

    return {
        "sablon_id": sablon_id,
        "aciklama": sablon["aciklama"],
        "bolum_turu": bolum_turu,
        "genislik_cm": w_cm,
        "yukseklik_cm": h_cm,
        "cekirdek": sablon.get("cekirdek"),
        "kaydirma_cm": sablon.get("kaydirma_cm", [0.0, 0.0]),
        "eklenen_cihazlar": eklenen_cihazlar,
        "artan_prizler": artan_prizler,
        "odalar": odalar,
        "kapilar": kapilar,
        "pencereler": pencereler,
        "giris_kapisi": dict(gk, oda=giris_oda["id"]),
        "dt_xy": dt_xy,
        "zak_xy": zak_xy,
        "semboller": semboller,
        "buatlar": buatlar,
        "hatlar": hatlar,
        "zayif_elemanlar": zayif_elemanlar,
        "zayif_hatlar": zayif_hatlar,
        "linyeler": linyeler,
        "aydinlatma": aydinlatma,
        "hesap": {
            "kurulu_w": kurulu_w,
            "isik_w": sum(l["isik_w"] for l in linyeler),
            "priz_w": sum(l["priz_w"] for l in linyeler),
            "talep_w": talep_w,
            "faz_sayisi": faz_sayisi,
            "faz_yukleri_w": faz_dag,
            "faz_dengesizlik_yuzde": round(faz_dengesizlik_yuzde(faz_dag), 2),
            "akim_a": round(akim_a, 2),
            "ana_sigorta_a": ana_sigorta,
            "kaks": rcd_metni(faz_sayisi, ana_sigorta),
        },
    }


# ---------------------------------------------------------------------------
# Düzlem dönüşümleri: p' = (a*x + b*y + tx, c*x + d*y + ty)
# Yalnız 90° katı dönüş ve aynalama; yazılar asla aynalanmaz.
# ---------------------------------------------------------------------------
BIRIM_D = (1, 0, 0, 1, 0.0, 0.0)
AYNA_X = (-1, 0, 0, 1, 0.0, 0.0)
AYNA_Y = (1, 0, 0, -1, 0.0, 0.0)
# Daire giriş kapısının duvarını "sag" yönüne getiren dönüşler
KAPIYI_SAGA = {"sag": BIRIM_D, "ust": (0, 1, -1, 0, 0.0, 0.0), "sol": (-1, 0, 0, -1, 0.0, 0.0), "alt": (0, -1, 1, 0, 0.0, 0.0)}
SAGDAN_GERI = {"sag": BIRIM_D, "ust": (0, -1, 1, 0, 0.0, 0.0), "sol": (-1, 0, 0, -1, 0.0, 0.0), "alt": (0, 1, -1, 0, 0.0, 0.0)}


def d_nokta(D: tuple, x: float, y: float) -> List[float]:
    a, b, c, d, tx, ty = D
    return [round(a * x + b * y + tx, 1), round(c * x + d * y + ty, 1)]


def d_kutu(D: tuple, k: List[float]) -> List[float]:
    p, q = d_nokta(D, k[0], k[1]), d_nokta(D, k[2], k[3])
    return [min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])]


def d_carp(D2: tuple, D1: tuple) -> tuple:
    """Önce D1, sonra D2."""
    a, b, c, d, tx, ty = D1
    A, B, C, E, TX, TY = D2
    return (A * a + B * c, A * b + B * d, C * a + E * c, C * b + E * d, A * tx + B * ty + TX, C * tx + E * ty + TY)


def d_otele(D: tuple, dx: float, dy: float) -> tuple:
    return d_carp((1, 0, 0, 1, dx, dy), D)


def d_duvar(D: tuple, duvar: str) -> str:
    nx, ny = DUVAR_IC_NORMAL[duvar]
    v = (D[0] * nx + D[1] * ny, D[2] * nx + D[3] * ny)
    return next(k for k, n in DUVAR_IC_NORMAL.items() if n == v)


def d_aci(D: tuple, aci: int) -> int:
    dx, dy = -math.sin(math.radians(aci)), math.cos(math.radians(aci))
    return int(round(math.degrees(math.atan2(-(D[0] * dx + D[1] * dy), D[2] * dx + D[3] * dy)))) % 360


def aciklik_donustur(D: tuple, k: dict, kutu: List[float]) -> dict:
    """Kapı/pencereyi dönüştürür; menteşe, nokta olarak taşındığı için her aynalamada doğru kalır."""
    yatay = k["duvar"] in ("alt", "ust")
    sabit = {"alt": kutu[1], "ust": kutu[3], "sol": kutu[0], "sag": kutu[2]}[k["duvar"]]
    mc = float(k["merkez_cm"])
    kk = dict(k, duvar=d_duvar(D, k["duvar"]))
    i = 0 if kk["duvar"] in ("alt", "ust") else 1
    m = d_nokta(D, *((mc, sabit) if yatay else (sabit, mc)))
    kk["merkez_cm"] = m[i]
    if "mentese" in k:
        hc = mc - 10.0 if k["mentese"] == "sol" else mc + 10.0
        kk["mentese"] = "sol" if d_nokta(D, *((hc, sabit) if yatay else (sabit, hc)))[i] < m[i] else "sag"
    return kk


def birim_yerlestir(st: dict, D: tuple, birim_adi: str) -> dict:
    oda_kutu = {o["id"]: o["kutu"] for o in st["odalar"]}

    def sembol(s: dict) -> dict:
        p = d_nokta(D, s["x"], s["y"])
        return {**s, "x": p[0], "y": p[1], "aci": 0 if s["blok"].startswith("ARMATUR") or s["blok"].endswith("DEDEKTOR") else d_aci(D, s["aci"])}

    def hat(h: dict) -> dict:
        return {**h, "noktalar": [d_nokta(D, x, y) for x, y in h["noktalar"]]}

    gk = st["giris_kapisi"]
    return {
        "birim_adi": birim_adi,
        "sablon_id": st["sablon_id"],
        "aciklama": st["aciklama"],
        "bolum_turu": st["bolum_turu"],
        "donusum": list(D),
        "kutu": d_kutu(D, [0.0, 0.0, st["genislik_cm"], st["yukseklik_cm"]]),
        "odalar": [{"id": o["id"], "ad": o["ad"], "tip": o["tip"], "kutu": d_kutu(D, o["kutu"])} for o in st["odalar"]],
        "kapilar": [aciklik_donustur(D, k, oda_kutu[k["oda"]]) for k in st["kapilar"] if k["oda"] in oda_kutu],
        "pencereler": [aciklik_donustur(D, p, oda_kutu[p["oda"]]) for p in st["pencereler"] if p["oda"] in oda_kutu],
        "giris_kapisi": aciklik_donustur(D, gk, oda_kutu[gk["oda"]]),
        "dt_xy": d_nokta(D, *st["dt_xy"]),
        "zak_xy": d_nokta(D, *st["zak_xy"]),
        "semboller": [sembol(s) for s in st["semboller"]],
        "buatlar": [sembol(dict(b, blok="BUAT", aci=0)) for b in st["buatlar"]],
        "hatlar": [hat(h) for h in st["hatlar"]],
        "zayif_elemanlar": [sembol(z) for z in st["zayif_elemanlar"]],
        "zayif_hatlar": [hat(h) for h in st["zayif_hatlar"]],
    }


def kutu_kesisir(a: List[float], b: List[float], tol: float = 0.0) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[1], b[1]) > tol


# Bina her zaman dikdörtgen değildir: dış çevre, oda ve çekirdek kutularının birleşimidir
def _izgara(dolu: List[List[float]], bos: List[List[float]]) -> Tuple[List[float], List[float], set]:
    xs = sorted({round(v, 1) for k in dolu + bos for v in (k[0], k[2])})
    ys = sorted({round(v, 1) for k in dolu + bos for v in (k[1], k[3])})
    ic = lambda x, y, ks: any(k[0] < x < k[2] and k[1] < y < k[3] for k in ks)
    return xs, ys, {(i, j) for i in range(len(xs) - 1) for j in range(len(ys) - 1)
                    if ic((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2, dolu) and not ic((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2, bos)}


def _parcalar(hucre: set) -> List[set]:
    kalan, sonuc = set(hucre), []
    while kalan:
        yigin, parca = [min(kalan)], set()
        while yigin:
            i, j = yigin.pop()
            if (i, j) in kalan:
                kalan.discard((i, j))
                parca.add((i, j))
                yigin += [(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)]
        sonuc.append(parca)
    return sonuc


def _cevre(xs: List[float], ys: List[float], hucre: set) -> List[List[float]]:
    """Dolu hücrelerin en büyük parçasının dış çevresi (saat yönünün tersine köşe listesi)."""
    alan = lambda q: sum((xs[i + 1] - xs[i]) * (ys[j + 1] - ys[j]) for i, j in q)
    p = max(_parcalar(hucre), key=alan)
    git: Dict[tuple, List[tuple]] = {}
    for i, j in p:
        for komsu, a, b in (((i, j - 1), (i, j), (i + 1, j)), ((i + 1, j), (i + 1, j), (i + 1, j + 1)), ((i, j + 1), (i + 1, j + 1), (i, j + 1)), ((i - 1, j), (i, j + 1), (i, j))):
            if komsu not in p:
                git.setdefault(a, []).append(b)
    bas = min(git)  # en soldaki, en alttaki köşe dış çevrededir
    yol, yon, n = [bas], (0, -1), bas
    while True:
        # iki parçanın köşeden değdiği yerde sola dön: aynı parçada kal
        n2 = max(git[n], key=lambda b: yon[0] * (b[1] - n[1]) - yon[1] * (b[0] - n[0]))
        yon, n = (n2[0] - n[0], n2[1] - n[1]), n2
        if n == bas:
            break
        yol.append(n)
    kose = [q for k, q in enumerate(yol) if (yol[k - 1][0] == q[0]) != (yol[(k + 1) % len(yol)][0] == q[0])]
    return [[xs[i], ys[j]] for i, j in kose]


def bina_kutulari(birimler: List[dict], cek: dict) -> List[List[float]]:
    """Bina zeminini kaplayan kutular: odalar, çekirdek, dışa bitişik asansör. Cepheden taşan balkon sayılmaz."""
    sonuc = [cek["kutu"]] + ([cek["asansor_kutu"]] if cek.get("asansor_kapi") and cek.get("asansor_kutu") else [])
    for b in birimler:
        ic = [o["kutu"] for o in b["odalar"] if o["tip"] != "balkon"]
        z = [min(k[0] for k in ic), min(k[1] for k in ic), max(k[2] for k in ic), max(k[3] for k in ic)]
        for o in b["odalar"]:
            k = o["kutu"]
            if o["tip"] == "balkon":
                k = [max(k[0], z[0]), max(k[1], z[1]), min(k[2], z[2]), min(k[3], z[3])]
            if k[2] - k[0] > 5 and k[3] - k[1] > 5:
                sonuc.append(k)
    return sonuc


def bina_konturu(kutular: List[List[float]], w: float, h: float) -> Tuple[List[List[float]], List[List[float]]]:
    """(dış çevre köşeleri, zarfın içinde olup bina dışında kalan boşluklar). 60 cm'den dar girinti bina sayılır."""
    xs, ys, dolu = _izgara(kutular + [[0.0, 0.0, w, h]], [])
    orta = lambda i, j: ((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2)
    ic = {c for c in dolu if any(k[0] < orta(*c)[0] < k[2] and k[1] < orta(*c)[1] < k[3] for k in kutular)}
    for p in _parcalar(dolu - ic):
        if min(xs[max(i for i, _ in p) + 1] - xs[min(i for i, _ in p)], ys[max(j for _, j in p) + 1] - ys[min(j for _, j in p)]) < 60.0:
            ic |= p
    return _cevre(xs, ys, ic), [[xs[i], ys[j], xs[i + 1], ys[j + 1]] for i, j in sorted(dolu - ic)]


def iceri_al(bosluk: List[List[float]], w: float, h: float, pay: float) -> List[List[float]]:
    """Dış çevrenin 'pay' cm içindeki paraleli (temel şeridi)."""
    g = 1e5
    bos = [[k[0] - pay, k[1] - pay, k[2] + pay, k[3] + pay] for k in bosluk]
    bos += [[-g, -g, g, pay], [-g, h - pay, g, g], [-g, -g, pay, g], [w - pay, -g, g, g]]
    return _cevre(*_izgara([[0.0, 0.0, w, h]], bos))


def kacan_rota(p: List[float], q: List[float], cek: dict, sinir: Optional[List[float]] = None, bosluk: Optional[List[List[float]]] = None) -> List[List[float]]:
    """Asansör kuyusundan ve bina dışından geçmeyen, mümkünse merdiveni de kesmeyen en kısa dik açılı yol."""
    p, q = [round(v, 1) for v in p], [round(v, 1) for v in q]
    ic = lambda n, k: k[0] - 1 < n[0] < k[2] + 1 and k[1] - 1 < n[1] < k[3] + 1
    engel = [(k, ceza) for k, ceza in ((cek.get("asansor_kutu"), 1e6), (cek["merdiven_kutu"], 400.0)) if k and not ic(p, k) and not ic(q, k)]
    engel += [(k, 1e5) for k in (cek.get("bosluk", []) if bosluk is None else bosluk)]
    xs, ys = {p[0], q[0]}, {p[1], q[1]}
    for k, _ in engel:
        xs |= {k[0] - 12.0, k[2] + 12.0}
        ys |= {k[1] - 12.0, k[3] + 12.0}
    s = sinir or cek["kutu"]
    xs = {x for x in xs if s[0] + 4 <= x <= s[2] - 4} | {p[0], q[0]}
    ys = {y for y in ys if s[1] + 4 <= y <= s[3] - 4} | {p[1], q[1]}
    adaylar = []
    for x in sorted(xs):
        for y in sorted(ys):
            adaylar += [[p, [x, p[1]], [x, y], [q[0], y], q], [p, [p[0], y], [x, y], [x, q[1]], q]]
    en_iyi = None
    for yol in adaylar:
        t = [yol[0]]
        for n in yol[1:]:
            if n != t[-1]:
                t.append(n)
        i = 1
        while i < len(t) - 1:  # aynı doğrultudaki ara noktaları sil
            if (t[i - 1][0] == t[i][0] == t[i + 1][0]) or (t[i - 1][1] == t[i][1] == t[i + 1][1]):
                del t[i]
            else:
                i += 1
        skor = manhattan_uzunluk_cm(t) + 15.0 * len(t)
        for a, b in zip(t, t[1:]):
            kutu = [min(a[0], b[0]) - 1, min(a[1], b[1]) - 1, max(a[0], b[0]) + 1, max(a[1], b[1]) + 1]
            skor += sum(ceza for k, ceza in engel if kutu_kesisir(kutu, k, 0.5))
        if en_iyi is None or skor < en_iyi[0]:
            en_iyi = (skor, t)
    return en_iyi[1] if len(en_iyi[1]) > 1 else [p, q]


# ---------------------------------------------------------------------------
# Çekirdek (merdiven, asansör, şaft, bina girişi)
# ---------------------------------------------------------------------------
CEK_KOLON_W, CEK_KORIDOR_W = 250.0, 150.0
MERDIVEN_BOY, ASANSOR_BOY, SAFT_BOY = 380.0, 170.0, 50.0


def sematik_cekirdek(cx0: float, sol_kapilar: List[float], bina_h: float, asansor_var: bool) -> dict:
    """
    Krokide çekirdek yoksa: solda merdiven/asansör/şaft kolonu, sağda 150 cm koridor.
    Soldaki dairelerin kapı hizaları tüm genişlikte sahanlık olarak boş bırakılır;
    böylece hiçbir daire kapısı merdivene, asansöre veya şafta açılmaz.
    """
    cx1 = cx0 + CEK_KOLON_W + CEK_KORIDOR_W
    kx1 = cx0 + CEK_KOLON_W
    bantlar: List[List[float]] = []
    for y in sorted(sol_kapilar):
        a, b = max(0.0, y - 85.0), y + 85.0
        if bantlar and a - bantlar[-1][1] < 60.0:
            bantlar[-1][1] = max(bantlar[-1][1], b)
        else:
            bantlar.append([a, b])
    bosluk, alt = [], 0.0
    for a, b in bantlar:
        if a > alt:
            bosluk.append([alt, a, "ust"])  # sahanlık boşluğun üstünde
        alt = b
    bosluk.append([alt, max(bina_h, alt), "alt"])
    cy1 = bina_h

    def yerlestir(boy: float, sahanliga_bitisik: bool) -> Tuple[float, float]:
        nonlocal cy1
        for g in bosluk:
            son = g is bosluk[-1]
            if g[1] - g[0] < boy + 8.0 and not son:
                continue
            if g[1] - g[0] < boy + 8.0:
                g[1] = g[0] + boy + 8.0
                cy1 = max(cy1, g[1])
            if g[2] == "ust":
                y1 = g[1]
                g[1] = y1 - boy - 8.0
                return y1 - boy, y1
            y0 = g[0]
            g[0] = y0 + boy + 8.0
            return y0, y0 + boy
        raise SystemExit("HATA: şematik çekirdek yerleştirilemedi.")

    m0, m1 = yerlestir(MERDIVEN_BOY, True)
    asansor = None
    if asansor_var:
        a0, a1 = yerlestir(ASANSOR_BOY, False)
        asansor = [kx1 - 170.0, a0, kx1, a1]
    s0, s1 = yerlestir(SAFT_BOY, False)
    return {
        "kutu": [cx0, 0.0, cx1, cy1],
        "merdiven_kutu": [cx0, m0, kx1, m1],
        "asansor_kutu": asansor,
        "saft_kutu": [kx1 - 90.0, s0, kx1, s1],
        "hidrofor_kutu": None,
        "bina_girisi": {"duvar": "alt", "merkez_cm": kx1 + CEK_KORIDOR_W / 2.0, "genislik_cm": 110.0},
        "sematik": True,
    }


def kroki_cekirdek(cek: dict, asansor_var: bool) -> dict:
    return {
        "kutu": cek["kutu"],
        "merdiven_kutu": cek["merdiven"],
        "asansor_kutu": cek.get("asansor") if asansor_var else None,
        "saft_kutu": cek["saft"],
        "hidrofor_kutu": cek.get("hidrofor"),
        "bina_girisi": cek.get("bina_girisi"),
        "asansor_kapi": cek.get("asansor_kapi") if asansor_var else None,  # yalnız kutunun dışına bitişik asansörde
        "asansor_ic_kapi": cek.get("asansor_ic_kapi") if asansor_var else None,  # kuyu çekirdeğin içindeyse, kuyunun duvarında
        "pencereler": cek.get("pencereler", []),
        "saft_varsayim": bool(cek.get("saft_varsayim")),
        "merdiven_yon": cek.get("merdiven_yon"),
        "sematik": False,
    }


def cekirdek_donustur(D: tuple, c: dict) -> dict:
    y = dict(c)
    for ad in ("kutu", "merdiven_kutu", "asansor_kutu", "saft_kutu", "hidrofor_kutu"):
        y[ad] = d_kutu(D, c[ad]) if c.get(ad) else None
    if c.get("bina_girisi"):
        y["bina_girisi"] = aciklik_donustur(D, c["bina_girisi"], c["kutu"])
    if c.get("asansor_kapi"):
        y["asansor_kapi"] = aciklik_donustur(D, c["asansor_kapi"], c["kutu"])
        k = [y["kutu"], y["asansor_kutu"]]
        x0, y0 = min(q[0] for q in k), min(q[1] for q in k)
        y["bosluk"] = [[a + x0, b + y0, d + x0, e + y0] for a, b, d, e in
                       bina_konturu([[q[0] - x0, q[1] - y0, q[2] - x0, q[3] - y0] for q in k], max(q[2] for q in k) - x0, max(q[3] for q in k) - y0)[1]]
    if c.get("asansor_ic_kapi"):
        y["asansor_ic_kapi"] = aciklik_donustur(D, c["asansor_ic_kapi"], c["asansor_kutu"])
    y["pencereler"] = [aciklik_donustur(D, p, c["kutu"]) for p in c.get("pencereler", [])]
    return y


def cekirdek_engelleri(cek: dict) -> List[List[float]]:
    return [cek[a] for a in ("merdiven_kutu", "asansor_kutu", "saft_kutu", "hidrofor_kutu") if cek.get(a)]


def kapi_onu(kutu: List[float], k: dict, derinlik: float = 90.0) -> List[float]:
    """Kapı açıklığının oda DIŞINDA (sahanlıkta) boş kalması gereken alanı."""
    g, mc = float(k["genislik_cm"]) / 2.0, float(k["merkez_cm"])
    x0, y0, x1, y1 = kutu
    return {
        "sag": [x1, mc - g, x1 + derinlik, mc + g], "sol": [x0 - derinlik, mc - g, x0, mc + g],
        "ust": [mc - g, y1, mc + g, y1 + derinlik], "alt": [mc - g, y0 - derinlik, mc + g, y0],
    }[k["duvar"]]


def giris_onu(cek: dict, derinlik: float = 90.0) -> Optional[List[float]]:
    bg = cek.get("bina_girisi")
    if not bg:
        return None
    x0, y0, x1, y1 = cek["kutu"]
    g, mc = float(bg["genislik_cm"]) / 2.0, float(bg["merkez_cm"])
    return {
        "alt": [mc - g, y0, mc + g, y0 + derinlik], "ust": [mc - g, y1 - derinlik, mc + g, y1],
        "sol": [x0, mc - g, x0 + derinlik, mc + g], "sag": [x1 - derinlik, mc - g, x1, mc + g],
    }[bg["duvar"]]


def cekirdek_duvar_yeri(cek: dict, yasak: List[List[float]], genislik: float, hedef: List[float], derinlik: float = 24.0, bosluk: float = 45.0) -> Optional[dict]:
    """Çekirdek duvarında; kapı, merdiven, asansör, şaft ve diğer panolardan uzak en yakın yer."""
    x0, y0, x1, y1 = cek["kutu"]
    en_iyi = None
    for duvar in ("alt", "ust", "sol", "sag"):
        lo, hi = (x0, x1) if duvar in ("alt", "ust") else (y0, y1)
        c = lo + genislik / 2.0 + 6.0
        while c <= hi - genislik / 2.0 - 6.0:
            a, b, dr = c - genislik / 2.0 - 5.0, c + genislik / 2.0 + 5.0, derinlik + bosluk
            kutu = {"alt": [a, y0, b, y0 + dr], "ust": [a, y1 - dr, b, y1], "sol": [x0, a, x0 + dr, b], "sag": [x1 - dr, a, x1, b]}[duvar]
            if not any(kutu_kesisir(kutu, e, 0.5) for e in yasak):
                pt = duvar_noktasi({"kutu": cek["kutu"]}, duvar, c, 4.0)
                skor = abs(pt[0] - hedef[0]) + abs(pt[1] - hedef[1])
                if en_iyi is None or skor < en_iyi[0]:
                    en_iyi = (skor, pt, DUVAR_ACI[duvar], kutu)
            c += 5.0
    if en_iyi is None:
        return None
    return {"x": en_iyi[1][0], "y": en_iyi[1][1], "aci": en_iyi[2], "kutu": en_iyi[3]}


def dis_kenarlar(kutu: List[float], digerleri: List[List[float]], pay: float = 10.0) -> List[Tuple[Tuple[float, float], Tuple[float, float]]]:
    """Balkonun açık kenarları için korkuluk çizgileri: dış çizgi ve 'pay' cm içindeki paraleli."""
    x0, y0, x1, y1 = kutu
    cizgiler = []
    kenar = {"alt": [x0 + 5, y0 - 8, x1 - 5, y0 - 2], "ust": [x0 + 5, y1 + 2, x1 - 5, y1 + 8], "sol": [x0 - 8, y0 + 5, x0 - 2, y1 - 5], "sag": [x1 + 2, y0 + 5, x1 + 8, y1 - 5]}
    acik = {d for d, k in kenar.items() if not any(kutu_kesisir(k, z, 0.5) for z in digerleri)}
    for d in ("alt", "ust", "sol", "sag"):
        if d not in acik:
            continue
        for p in (0.0, pay):
            a, b = x0 + (p if "sol" in acik else 0.0), x1 - (p if "sag" in acik else 0.0)
            c, e = y0 + (p if "alt" in acik else 0.0), y1 - (p if "ust" in acik else 0.0)
            cizgiler.append({"alt": ((a, y0 + p), (b, y0 + p)), "ust": ((a, y1 - p), (b, y1 - p)), "sol": ((x0 + p, c), (x0 + p, e)), "sag": ((x1 - p, c), (x1 - p, e))}[d])
    return cizgiler


def cekirdek_ic_nokta(cek: dict, yasak: List[List[float]], hedef: List[float], r: float) -> List[float]:
    """Çekirdek içinde engellere binmeyen, hedefe en yakın tavan noktası."""
    x0, y0, x1, y1 = cek["kutu"]
    en_iyi, y = None, y0 + r + 4.0
    while y <= y1 - r - 4.0:
        x = x0 + r + 4.0
        while x <= x1 - r - 4.0:
            if not any(kutu_kesisir([x - r, y - r, x + r, y + r], e, 0.5) for e in yasak):
                skor = abs(x - hedef[0]) + abs(y - hedef[1])
                if en_iyi is None or skor < en_iyi[0]:
                    en_iyi = (skor, [round(x, 1), round(y, 1)])
            x += 10.0
        y += 10.0
    return en_iyi[1] if en_iyi else [round(min(max(hedef[0], x0 + r), x1 - r), 1), round(min(max(hedef[1], y0 + r), y1 - r), 1)]


def kat_dizilimi(birim_st: List[dict], cek_x: Tuple[float, float], orta_y: float) -> List[tuple]:
    """Şematik çekirdekte daire dönüşümleri: A sol, B sağ, C sol-alt, D sağ-alt."""
    sonuc = []
    n = len(birim_st)
    for i, st in enumerate(birim_st):
        D = KAPIYI_SAGA[st["giris_kapisi"]["duvar"]]
        if i in (1, 3):
            D = d_carp(AYNA_X, D)
        if i in (2, 3):
            D = d_carp(AYNA_Y, D)
        k = d_kutu(D, [0.0, 0.0, st["genislik_cm"], st["yukseklik_cm"]])
        dx = cek_x[1] - k[0] if i in (1, 3) else cek_x[0] - k[2]
        dy = (orta_y - k[3] if i in (2, 3) else orta_y - k[1]) if n > 2 else -k[1]
        sonuc.append(d_otele(D, dx, dy))
    return sonuc


def kati_kur(birim_st: List[dict], krokiden: bool, cek_ref: Optional[dict], cek_x: Tuple[float, float], orta_y: float, asansor_var: bool, kat_adi: str) -> Tuple[List[dict], Optional[dict]]:
    """Bir katın dairelerini yerleştirir; (birimler, krokiden okunan çekirdek) döner."""
    harf = "ABCDEFGH"
    if krokiden:  # Her daire kendi kroki koordinatında
        donusumler = [(1, 0, 0, 1, st["kaydirma_cm"][0], st["kaydirma_cm"][1]) for st in birim_st]
        kaynak = next((i for i, st in enumerate(birim_st) if st.get("cekirdek")), None)
        if kaynak is None:
            raise SystemExit(f"HATA: {kat_adi}: yerlesim='kroki' için dairelerden birinde 'cekirdek' tanımlı olmalı.")
        cek = cekirdek_donustur(donusumler[kaynak], kroki_cekirdek(birim_st[kaynak]["cekirdek"], asansor_var))
    elif birim_st[0].get("cekirdek"):
        cek = kroki_cekirdek(birim_st[0]["cekirdek"], asansor_var)
        x0, y0, x1, y1 = cek["kutu"]
        ax, ay = (-1, 0, 0, 1, x0 + x1, 0.0), (1, 0, 0, -1, 0.0, y0 + y1)
        yan = birim_st[0]["giris_kapisi"]["duvar"] in ("sol", "sag")
        ilk, ikinci = (ax, ay) if yan else (ay, ax)
        donusumler = [BIRIM_D, ilk, ikinci, d_carp(ilk, ikinci)][:len(birim_st)]
        for i in range(1, len(birim_st)):  # Farklı şablonsa A'nın kapı hizasına oturt
            if birim_st[i]["sablon_id"] != birim_st[0]["sablon_id"]:
                raise SystemExit(f"HATA: {kat_adi}: krokide çekirdek varken farklı daireleri aynı kata koymak için her dairenin kendi kroki koordinatıyla yerlesim='kroki' kullanın.")
    else:
        donusumler, cek = kat_dizilimi(birim_st, cek_x, orta_y), None
    birimler = [birim_yerlestir(st, D, f"Birim {harf[i]}") for i, (st, D) in enumerate(zip(birim_st, donusumler))]
    for i in range(len(birimler)):
        for j in range(i + 1, len(birimler)):
            for oa in birimler[i]["odalar"]:
                for ob in birimler[j]["odalar"]:
                    if kutu_kesisir(oa["kutu"], ob["kutu"], 5.0):
                        raise SystemExit(f"HATA: {kat_adi}: {birimler[i]['birim_adi']} ile {birimler[j]['birim_adi']} üst üste biniyor. Her daireyi krokiden ayrı şablon olarak tanımlayıp yerlesim='kroki' kullanın.")
    return birimler, cek


def linye_e(l: dict, kesit: Optional[float] = None) -> float:
    """Linye gerilim düşümü: çizilen rotanın yük momenti + aydınlatma sortisi."""
    if l["guc_w"] <= 0:
        return 0.0
    return gerilim_dusumu_yuzde(l["moment_wm"] / l["guc_w"], l["guc_w"], kesit or l["kesit"], 1) + l.get("e_sorti_yuzde", 0.0)


def linye_kesitlerini_ayarla(linyeler: List[dict], hedef: float) -> float:
    for l in linyeler:
        l["kesit"] = max(l["min_kesit"], kesit_sec(l["sigorta"], IZ_B1_2, l["min_kesit"])[0])
        while linye_e(l) > hedef and l["kesit"] < 10:
            l["kesit"] = ust_kesit(l["kesit"])
        l["e_yuzde"] = round(linye_e(l), 3)
        l["iz_a"] = IZ_B1_2[l["kesit"]]
    return max(linye_e(l) for l in linyeler)


# ---------------------------------------------------------------------------
# Kısa devre: empedans yöntemi (ohm). Rmin 20 °C (Ikmax), Rmax 70 °C (Ikmin)
# ---------------------------------------------------------------------------
RO_CU, RO_AL, X_KABLO = 1.0 / 56.0, 1.0 / 35.0, 0.08e-3
ISI_KATSAYI = 1.20


class Empedans:
    def __init__(self, r: float = 0.0, x: float = 0.0):
        self.r, self.x = r, x

    def kablo(self, uzunluk_m: float, kesit: float, paralel: int = 1, malzeme: str = "Cu") -> "Empedans":
        ro = RO_CU if malzeme == "Cu" else RO_AL
        return Empedans(self.r + ro * uzunluk_m / (kesit * paralel), self.x + X_KABLO * uzunluk_m / paralel)

    def ik3_max(self) -> float:
        return 1.10 * 400.0 / (math.sqrt(3) * math.hypot(self.r, self.x))

    def ik1_min(self) -> float:
        """Faz-nötr (TT) veya faz-PE (TN) çevrimi; dönüş iletkeni faz kesitinde."""
        return 0.95 * 230.0 / (2.0 * math.hypot(self.r * ISI_KATSAYI, self.x))

    def zs(self) -> float:
        return 2.0 * math.hypot(self.r * ISI_KATSAYI, self.x)


def l_max_m(kesit: float, i_manyetik: float, onceki: Empedans) -> float:
    """Manyetik açmanın hâlâ sağlandığı en uzun linye boyu."""
    kalan = 0.95 * 230.0 / i_manyetik - onceki.zs()
    return max(0.0, kalan * kesit / (2.0 * RO_CU * ISI_KATSAYI))


def kat_adlari_yap(gruplar: List[dict]) -> Dict[int, str]:
    """Kat numarası -> şemalarda yazılacak gerçek ad (çatı katı dahil)."""
    adlar = {}
    for g in gruplar:
        kd = g["girdi"]
        cati = kd.get("kat_tipi") == "cati" or "ÇATI" in str(kd.get("kat_adi", "")).upper()
        for n in g["nolar"]:
            ad = "ZEMİN KAT" if n == 0 else (f"{n}. KAT" if n > 0 else f"{-n}. BODRUM")
            adlar[n] = "ÇATI KATI" if cati and n == g["nolar"][-1] else ad
    return adlar


def diafon_yeri(cek: dict) -> float:
    """Dış diafon panelinin giriş duvarı boyunca yeri: kapının solu, sığmazsa sağı."""
    bg, e = cek["bina_girisi"], 0 if cek["bina_girisi"]["duvar"] in ("alt", "ust") else 1
    ofs = float(bg["genislik_cm"]) / 2.0 + 32.0
    return bg["merkez_cm"] - ofs if bg["merkez_cm"] - ofs - 20.0 >= cek["kutu"][e] else bg["merkez_cm"] + ofs


def kamera_yerlesimi(kutular: List[List[float]], dis: List[List[float]], cek: dict, kkc: List[float]) -> Tuple[List[dict], List[dict]]:
    """
    Binanın dört dış köşesine birer kamera; kablolar bina girişinin yanından çıkıp
    cephe boyunca (binanın dışından) köşeye gider, hiçbir dairenin içinden geçmez.
    kutular: bina gövdesi; dis: cepheden taşan balkonlar.
    """
    x0, y0 = min(k[0] for k in kutular), min(k[1] for k in kutular)
    x1, y1 = max(k[2] for k in kutular), max(k[3] for k in kutular)
    bg = cek.get("bina_girisi") or {"duvar": "alt", "merkez_cm": (cek["kutu"][0] + cek["kutu"][2]) / 2.0, "genislik_cm": 100.0}
    # Giriş cephesini 'alt' yapan yerel koordinat (kendi tersidir)
    f = {"alt": lambda p: [p[0], p[1]], "ust": lambda p: [p[0], -p[1]], "sol": lambda p: [p[1], p[0]], "sag": lambda p: [-p[1], -p[0]]}[bg["duvar"]]
    yk = lambda k: (lambda a, b: [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])])(f([k[0], k[1]]), f([k[2], k[3]]))
    zarf, ck = yk([min([x0] + [k[0] for k in dis]), min([y0] + [k[1] for k in dis]), max([x1] + [k[2] for k in dis]), max([y1] + [k[3] for k in dis])]), yk(cek["kutu"])
    kapi = f([bg["merkez_cm"], cek["kutu"][1]] if bg["duvar"] in ("alt", "ust") else [cek["kutu"][0], bg["merkez_cm"]])[0]
    d_ = diafon_yeri(dict(cek, bina_girisi=bg))
    diafon = f([d_, 0.0] if bg["duvar"] in ("alt", "ust") else [0.0, d_])[0]
    yon = 1.0 if kapi > diafon else -1.0  # kablo çıkışı dış diafon panelinin öbür yanında
    kameralar, hatlar = [], []
    acilar = {(-1, -1): 135, (1, -1): 225, (1, 1): 315, (-1, 1): 45}
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        hedef = (x0 if sx < 0 else x1, y0 if sy < 0 else y1)
        kose = min(((k[0] if sx < 0 else k[2], k[1] if sy < 0 else k[3]) for k in kutular), key=lambda p: abs(p[0] - hedef[0]) + abs(p[1] - hedef[1]))
        cx, cy = round(kose[0] + sx * 14.0, 1), round(kose[1] + sy * 14.0, 1)
        kameralar.append({"blok": "KAMERA", "x": cx, "y": cy, "aci": acilar[(sx, sy)], "etiket": f"K{i + 1}"})
        o = 50.0 + 4.0 * i
        cik = kapi + yon * (float(bg["genislik_cm"]) / 2.0 + 10.0 + 5.0 * i)
        cik = max(ck[0] + 5.0, min(ck[2] - 5.0, cik))
        if cek.get("asansor_kapi"):  # çıkış, aynı duvara bitişik asansör kuyusuna gelmesin
            ka = yk(cek["asansor_kutu"])
            if ka[1] < ck[1] and ka[0] - 10.0 < cik < ka[2] + 10.0:
                cik = ka[2] + 12.0 + 5.0 * i if ck[2] - ka[2] > ka[0] - ck[0] else ka[0] - 12.0 - 5.0 * i
        lx, ly = f([cx, cy])
        ic = f([cik, ck[1] + 8.0])
        yol = [[cik, zarf[1] - o]]
        if ly < (zarf[1] + zarf[3]) / 2.0:
            yol += [[lx, zarf[1] - o]]
        else:
            yan = zarf[0] - o if lx < (zarf[0] + zarf[2]) / 2.0 else zarf[2] + o
            yol += [[yan, zarf[1] - o], [yan, ly]]
        rota = kacan_rota(kkc, ic, cek) + [f(p) for p in yol] + [[cx, cy]]
        rota = [[round(p[0], 1), round(p[1], 1)] for p in rota]
        hatlar.append({"katman": "ZAYIF_AKIM", "tur": "kamera", "etiket": f"K{i + 1}", "noktalar": [p for j, p in enumerate(rota) if j == 0 or p != rota[j - 1]]})
    return kameralar, hatlar


def vaziyet_yap(v: Optional[dict], kutular: List[List[float]], giris_duvar: str) -> dict:
    """Vaziyet planı verisi (m). Parsel verilmezse çekme mesafesi varsayılır ve öyle işaretlenir."""
    en, boy = max(k[2] for k in kutular) / 100.0, max(k[3] for k in kutular) / 100.0
    v = dict(v or {})
    yol = v.get("yol", giris_duvar)
    if v.get("parsel_en_m") and v.get("parsel_boy_m"):
        pw, ph = float(v["parsel_en_m"]), float(v["parsel_boy_m"])
        bx, by_ = (float(q) for q in v.get("bina_konum_m", [(pw - en) / 2.0, (ph - boy) / 2.0]))
        if bx < 0 or by_ < 0 or bx + en > pw + 0.01 or by_ + boy > ph + 0.01:
            raise SystemExit(f"HATA: bina ({en:.1f} × {boy:.1f} m) verilen parsele ({pw:g} × {ph:g} m) sığmıyor; 'vaziyet' ölçülerini kontrol edin.")
        varsayim = False
    else:
        pay = {q: (5.0 if q == yol else 3.0) for q in ("alt", "ust", "sol", "sag")}
        bx, by_ = pay["sol"], pay["alt"]
        pw, ph = round(en + pay["sol"] + pay["sag"], 2), round(boy + pay["alt"] + pay["ust"], 2)
        varsayim = True
    return {"parsel_m": [pw, ph], "bina_m": [round(bx, 2), round(by_, 2)], "yol": yol, "yol_adi": v.get("yol_adi", "YOL"), "kuzey_derece": float(v.get("kuzey_derece", 0.0)),
            "ada_parsel": v.get("ada_parsel", ""), "varsayim": varsayim, "kuzey_varsayim": "kuzey_derece" not in v}


def motor_hatti(guc_w: float, uzunluk_m: float, e_ana: float, kalkis: float, min_kesit: float, taban_a: int) -> dict:
    """Asansör ve hidrofor için tek hesap noktası (EİTY Md. 26-27: 3 kW üstü üç faz)."""
    faz = 3 if guc_w > 3000.0 else 1
    akim = guc_w / ((math.sqrt(3) * 400.0 if faz == 3 else 230.0) * 0.85)
    sigorta = max(taban_a, kesici_sec(akim * kalkis))
    kesit, _ = kesit_sec(sigorta, IZ_E_3, min_kesit, SAFT_GRUP_KATSAYISI)
    while gerilim_dusumu_yuzde(uzunluk_m, guc_w, kesit, faz) + e_ana > E_SINIR_MOTOR and kesit < 95:
        kesit = ust_kesit(kesit)
    e = gerilim_dusumu_yuzde(uzunluk_m, guc_w, kesit, faz)
    return {"guc_w": guc_w, "faz": faz, "uzunluk_m": round(uzunluk_m, 1), "akim_a": round(akim, 2), "sigorta_a": sigorta, "tip": "C",
            "kesit": kesit, "iz_a": round(IZ_E_3[kesit] * SAFT_GRUP_KATSAYISI, 1), "e_yuzde": round(e, 3), "toplam_e_yuzde": round(e + e_ana, 3)}


# ---------------------------------------------------------------------------
# Ana Bina Kurgu ve Mühendislik Hesap Motoru
# ---------------------------------------------------------------------------
def bina_projesi_olustur(data: dict) -> dict:
    by = data.get("bina_yapisi", {})
    kat_yuk = float(by.get("kat_yuksekligi_m", 3.0))
    bodrum_var = bool(by.get("bodrum_var", True))
    asansor_var = bool(by.get("asansor_var", True))
    asansor_guc_w = float(by.get("asansor_guc_w", 7500.0)) if asansor_var else 0.0
    hidrofor_guc_w = float(by.get("hidrofor_guc_w", 2200.0))
    kofra_m = float(by.get("kofra_mesafesi_m", 12.0))
    ozdirenc = float(by.get("toprak_ozdirenci_ohm_m", 100.0))
    dis_yildirimlik = bool(by.get("dis_yildirimlik", False))
    sebeke = {"sistem": "TT", "trafo_kva": 630.0, "trafo_uk_yuzde": 4.0, "trafo_mesafe_m": 150.0, "ag_kablo_mm2": 150.0,
              "ag_kablo_malzeme": "Al", "isletme_topragi_ohm": 2.0, **by.get("sebeke", {})}
    sebeke["varsayim"] = "sebeke" not in by
    if sebeke["sistem"] not in ("TT", "TN"):
        raise SystemExit("HATA: bina_yapisi.sebeke.sistem 'TT' veya 'TN' olmalı.")
    uyarilar: List[str] = []

    lm_w = float(by.get("led_lm_w", LED_LM_W))
    net_h = float(by.get("net_kat_yuksekligi_m", kat_yuk - 0.20))
    daire_dedektoru = by.get("yangin_algilama", "tam") != "ortak"
    if by.get("kroki_tasarim"):
        uyarilar.append("Kat planı bu araçla oda bilgisinden tasarlandı; mimari ve statik proje, imar durumu ve engelli erişimi kontrol edilmeden uygulanamaz.")
        uyarilar += by["kroki_tasarim"].get("notlar", [])
    for s in data["kroki_sablonlari"].values():
        uyarilar += s.get("olcu_notlari", [])
        if (s.get("cekirdek") or {}).get("saft_varsayim"):
            uyarilar.append("Krokide elektrik şaftı yoktu; yeri VARSAYIMLA seçildi. Mimariyle kesinleştirilmeden uygulanamaz.")
    uyarilar = list(dict.fromkeys(uyarilar))
    sablon_tesisat = {sid: sablon_tesisat_olustur(sid, s, net_h, lm_w, daire_dedektoru) for sid, s in data["kroki_sablonlari"].items()}
    for sid, st in sablon_tesisat.items():
        if st["eklenen_cihazlar"]:
            uyarilar.append(f"{sid}: krokide yazmayan ama EİTY Md. 52/c-viii gereği zorunlu müstakil linyeler eklendi: {', '.join(st['eklenen_cihazlar'])}.")

        if st["artan_prizler"]:
            uyarilar.append(f"{sid}: istenen priz sayısı EİTY Md. 52/c-viii alt sınırının altındaydı, yükseltildi: {', '.join(st['artan_prizler'])}.")

    # ------------------ Kat yerleşimi ------------------
    gruplar = []
    for g in data["katlar"]:
        specs = g.get("birimler") or [{"sablon_id": g["sablon_id"]}] * int(g.get("kat_basina_birim", 2))
        krokiden = g.get("yerlesim") == "kroki"
        if not specs or (len(specs) > 4 and not krokiden) or len(specs) > 8:
            raise SystemExit(f"HATA: {g.get('kat_adi')}: katta 1-4 daire desteklenir (yerlesim='kroki' ile en çok 8); verilen: {len(specs)}.")
        bas, tekrar = int(g.get("kat_no", 1)), int(g.get("tekrar_kat_sayisi", 1))
        gruplar.append({"girdi": g, "st": [sablon_tesisat[s["sablon_id"]] for s in specs], "krokiden": krokiden, "nolar": [bas + t for t in range(tekrar)]})
    giris_i = next((i for i, g in enumerate(gruplar) if g["girdi"].get("kat_tipi") == "zemin"), None)
    if giris_i is None:
        giris_i = next((i for i, g in enumerate(gruplar) if 0 in g["nolar"]), 0)

    cekli = [any(st.get("cekirdek") for st in g["st"]) for g in gruplar]
    if any(cekli) and not all(cekli):
        eksik = ", ".join(g["girdi"]["kat_adi"] for g, c in zip(gruplar, cekli) if not c)
        raise SystemExit(f"HATA: 'cekirdek' bazı katlarda var, bazılarında yok ({eksik}). Merdiven/şaft tüm katlarda aynı düşeyde olmalı; hepsinde tanımlayın.")

    kat_adlari = kat_adlari_yap(gruplar)
    G = BIRIM_D
    if not any(cekli):
        orta_y, cek_x = 0.0, 0.0
        for g in gruplar:
            for i, st in enumerate(g["st"]):
                k = d_kutu(KAPIYI_SAGA[st["giris_kapisi"]["duvar"]], [0.0, 0.0, st["genislik_cm"], st["yukseklik_cm"]])
                if i in (0, 2):
                    cek_x = max(cek_x, k[2] - k[0])
                if len(g["st"]) > 2 and i in (2, 3):
                    orta_y = max(orta_y, k[3] - k[1])
        cek_aralik = (cek_x, cek_x + CEK_KOLON_W + CEK_KORIDOR_W)
        G = SAGDAN_GERI[gruplar[0]["st"][0]["giris_kapisi"]["duvar"]]
    else:
        cek_aralik, orta_y = (0.0, 0.0), 0.0

    ilk = [kati_kur(g["st"], g["krokiden"], None, cek_aralik, orta_y, asansor_var, g["girdi"]["kat_adi"]) for g in gruplar]
    if any(cekli):
        ref = ilk[giris_i][1]
        otele = []
        for (birimler, c), g in zip(ilk, gruplar):
            otele.append((ref["kutu"][0] - c["kutu"][0], ref["kutu"][1] - c["kutu"][1]))
            for ad, etiket in (("merdiven_kutu", "merdiven"), ("asansor_kutu", "asansör"), ("saft_kutu", "şaft")):
                if c.get(ad) and ref.get(ad) and max(abs(c[ad][q] + otele[-1][q % 2] - ref[ad][q]) for q in range(4)) > 30.0:
                    uyarilar.append(f"{g['girdi']['kat_adi']}: {etiket} yeri giriş katındakiyle aynı düşeyde değil; krokileri kontrol edin.")
        cek_genel = ref
    else:
        otele = [(0.0, 0.0)] * len(gruplar)
        sol_kapi = [b["giris_kapisi"]["merkez_cm"] for birimler, _ in ilk for i, b in enumerate(birimler) if i in (0, 2)]
        bina_h = max(b["kutu"][3] for birimler, _ in ilk for b in birimler)
        cek_genel = sematik_cekirdek(cek_aralik[0], sol_kapi, bina_h, asansor_var)
        uyarilar.append("Merdiven, asansör, şaft ve bina girişi krokide tanımlı değil; paftadaki çekirdek ŞEMATİKTİR. Mimari projedeki gerçek yer 'cekirdek' alanına girilmeden uygulamaya verilemez.")

    # Dönüş + (0,0)'a öteleme
    kutular = [d_kutu(G, cek_genel["kutu"])] + ([d_kutu(G, cek_genel["asansor_kutu"])] if cek_genel.get("asansor_kapi") else [])
    for (birimler, _), o in zip(ilk, otele):
        kutular += [d_kutu(d_carp(G, (1, 0, 0, 1, o[0], o[1])), b["kutu"]) for b in birimler]
    ex, ey = min(k[0] for k in kutular), min(k[1] for k in kutular)
    zarf_w, zarf_h = round(max(k[2] for k in kutular) - ex, 1), round(max(k[3] for k in kutular) - ey, 1)
    G = d_otele(G, -ex, -ey)
    cek = cekirdek_donustur(G, cek_genel)
    saft = [round((cek["saft_kutu"][0] + cek["saft_kutu"][2]) / 2.0, 1), round((cek["saft_kutu"][1] + cek["saft_kutu"][3]) / 2.0, 1)]
    engeller = cekirdek_engelleri(cek)

    kat_planlari: List[dict] = []
    tum_daireler: List[dict] = []
    for gi, ((birimler, _), g, o) in enumerate(zip(ilk, gruplar, otele)):
        kd = g["girdi"]
        giris_kati = gi == giris_i
        Dk = d_carp(G, (1, 0, 0, 1, o[0], o[1]))
        birimler = [birim_yerlestir(st, d_carp(Dk, tuple(b["donusum"])), b["birim_adi"]) for b, st in zip(birimler, g["st"])]
        kc = dict(cek, bina_girisi=cek.get("bina_girisi") if giris_kati else None)
        if giris_kati and not kc["bina_girisi"]:
            uyarilar.append("Bina giriş kapısı krokide tanımlı değil ('cekirdek.bina_girisi'); giriş çizilmedi.")
        if kc["bina_girisi"]:  # girişin yerine geçtiği pencere giriş katında çizilmez
            g_ = kc["bina_girisi"]
            kc["pencereler"] = [p for p in cek.get("pencereler", []) if p["duvar"] != g_["duvar"] or abs(p["merkez_cm"] - g_["merkez_cm"]) > (p["genislik_cm"] + g_["genislik_cm"]) / 2.0]

        yasak = list(engeller) + [giris_onu(dict(cek, bina_girisi=p), 30.0) for p in kc.get("pencereler", [])]
        if cek.get("asansor_kapi"):
            yasak.append(giris_onu(dict(cek, bina_girisi=cek["asansor_kapi"])))
        if cek.get("asansor_ic_kapi"):
            yasak.append(kapi_onu(cek["asansor_kutu"], cek["asansor_ic_kapi"]))
        kapi_noktalari = []
        for b in birimler:
            gk = b["giris_kapisi"]
            ok = next(od["kutu"] for od in b["odalar"] if od["id"] == gk["oda"])
            on = kapi_onu(ok, gk)
            for ad, e in (("merdivene", cek["merdiven_kutu"]), ("asansör kuyusuna", cek.get("asansor_kutu")), ("şafta", cek["saft_kutu"])):
                if e and kutu_kesisir(on, e, 3.0):
                    uyarilar.append(f"{kd['kat_adi']} {b['birim_adi']}: daire kapısı {ad} açılıyor. Bu daireyi krokiden ayrı şablonla tanımlayın (yerlesim='kroki').")
            yasak.append(on)
            kapi_noktalari.append([(on[0] + on[2]) / 2.0, (on[1] + on[3]) / 2.0])
            yasak += [[q["x"] - 16.0, q["y"] - 16.0, q["x"] + 16.0, q["y"] + 16.0] for q in b["zayif_elemanlar"] if q["blok"] == "ZIL_BUTONU"]
        if giris_kati and kc["bina_girisi"]:
            yasak.append(giris_onu(kc))
        kor = set()
        for b in birimler:
            od = {o["id"]: o["kutu"] for o in b["odalar"]}
            for q in b["pencereler"]:
                p_ = kapi_onu(od[q["oda"]], q, 30.0)
                kor |= {(b["birim_adi"], x["birim_adi"]) for x in birimler if x is not b and any(kutu_kesisir(p_, o["kutu"], 5.0) for o in x["odalar"])}
                if kutu_kesisir(p_, cek["kutu"], 5.0) or (cek.get("asansor_kapi") and kutu_kesisir(p_, cek["asansor_kutu"], 5.0)):
                    kor.add((b["birim_adi"], "çekirdek"))
        for a_, b_ in sorted(kor):
            uyarilar.append(f"{kd['kat_adi']}: {a_} penceresi {b_} duvarına geliyor. Daire dizilimi gerçek kat planıyla uyuşmuyor; daireleri krokiden ayrı şablonla ve yerlesim='kroki' ile verin.")

        semboller, zayif, cek_hatlar, zayif_hatlar = [], [], [], []

        def pano(blok: str, etiket: str, genislik: float, hedef: List[float], katman: str, liste: List[dict], bosluk: float = 45.0) -> Optional[dict]:
            yer = cekirdek_duvar_yeri(cek, yasak, genislik, hedef, bosluk=bosluk)
            if yer is None and katman == "ZAYIF_AKIM":  # duvar tipi küçük cihaz: önünde servis alanı aranmadan
                yer = cekirdek_duvar_yeri(cek, yasak, genislik, hedef, bosluk=4.0)
            if yer is None:
                uyarilar.append(f"{kd['kat_adi']}: {etiket} için çekirdek duvarında kapı/merdiven dışında yer bulunamadı; elektrik odası ayırın.")
                return None
            yasak.append(yer["kutu"])
            s = {"blok": blok, "x": yer["x"], "y": yer["y"], "aci": yer["aci"], "katman": katman, "etiket": etiket}
            liste.append(s)
            return s

        asp = mp = yap = kkc = None
        beslenen: List[tuple] = []  # MP'den beslenen zayıf akım panoları
        if giris_kati:
            asp = pano("PANO_ANA", "ASP", 64.0, saft, "PANO", semboller)
            mp = pano("PANO_TALI", "MP", 44.0, saft, "PANO", semboller)
            pano("ZAYIF_KUTU", "TT/TV", 36.0, saft, "ZAYIF_AKIM", zayif)
            yap = pano("YANGIN_PANEL", "YAP", 36.0, saft, "ZAYIF_AKIM", zayif)
            kkc = pano("KAMERA_KAYIT", "NVR", 36.0, saft, "ZAYIF_AKIM", zayif)
            for q, ad in ((yap, "YAP"), (kkc, "NVR")):
                if q and mp:
                    s_ = {"blok": "PRIZ_OZEL", "x": q["x"], "y": q["y"], "aci": q["aci"], "katman": "ORTAK_ALAN", "etiket": ad}
                    semboller.append(s_)
                    rota = kacan_rota([mp["x"], mp["y"]], [q["x"], q["y"]], cek)
                    cek_hatlar.append({"katman": "ORTAK_ALAN", "tur": "zayif_besleme", "noktalar": rota})
                    beslenen.append((s_, ad, DIKEY_PAY_M + manhattan_uzunluk_cm(rota) / 100.0))
            if not bodrum_var and hidrofor_guc_w > 0:
                h = pano("MOTOR", "Hidrofor (yeri şematik)", 40.0, saft, "ORTAK_ALAN", semboller)
                if h and mp:
                    cek_hatlar.append({"katman": "ORTAK_ALAN", "tur": "hidrofor", "noktalar": kacan_rota([mp["x"], mp["y"]], [h["x"], h["y"]], cek)})
        kdk = pano("ZAYIF_KUTU", "KDK", 36.0, saft, "ZAYIF_AKIM", zayif)
        ap = None
        if asansor_var and max(g["nolar"]) == max(max(q["nolar"]) for q in gruplar):
            ak = cek.get("asansor_kutu") or cek["saft_kutu"]
            ak_m = [(ak[0] + ak[2]) / 2.0, (ak[1] + ak[3]) / 2.0]
            ap = pano("PANO_TALI", "AP (son kat)", 44.0, ak_m, "ORTAK_ALAN", semboller)
            if ap:
                cek_hatlar.append({"katman": "ORTAK_ALAN", "tur": "ap_kolon", "noktalar": kacan_rota(saft, [ap["x"], ap["y"]], cek)})
                if cek.get("asansor_kutu"):
                    cek_hatlar.append({"katman": "ORTAK_ALAN", "tur": "ap_motor", "noktalar": kacan_rota([ap["x"], ap["y"]], ak_m, cek)})

        # Ortak aydınlatma: her kapı grubuna bir sahanlık armatürü + merdiven armatürü
        lambalar: List[List[float]] = []
        for p in kapi_noktalari:
            if all(abs(p[0] - q[0]) + abs(p[1] - q[1]) > 260.0 for q in lambalar):
                lambalar.append(cekirdek_ic_nokta(cek, engeller + [[q[0] - 25, q[1] - 25, q[0] + 25, q[1] + 25] for q in lambalar], p, 26.0))
        mk = cek["merdiven_kutu"]
        lambalar.append([round((mk[0] + mk[2]) / 2.0, 1), round(mk[1] + (mk[3] - mk[1]) * 0.30, 1)])
        # Sahanlık aydınlatma hesabı: 100 lüks için eksikse en karanlık noktaya armatür eklenir
        ck = cek["kutu"]
        ck_alan = ((ck[2] - ck[0]) * (ck[3] - ck[1]) - sum((e[2] - e[0]) * (e[3] - e[1]) for e in (None if cek.get("asansor_kapi") else cek.get("asansor_kutu"), cek["saft_kutu"]) if e)) / 1e4
        sh = armatur_sec("sahanlik", ck[2] - ck[0], ck_alan * 1e4 / (ck[2] - ck[0]), net_h, SAHANLIK_LUX, lm_w)
        sahanlik_lux = lambda n, w: n * w * lm_w * sh["verim"] / (ck_alan * 1.25)
        while sahanlik_lux(len(lambalar), SAHANLIK_AZAMI_W) < SAHANLIK_LUX and len(lambalar) < 12:
            en_iyi = None
            for i in range(int((ck[2] - ck[0] - 60) // 20) + 1):
                for j in range(int((ck[3] - ck[1] - 60) // 20) + 1):
                    p = [ck[0] + 30.0 + 20.0 * i, ck[1] + 30.0 + 20.0 * j]
                    if any(kutu_kesisir([p[0] - 27, p[1] - 27, p[0] + 27, p[1] + 27], e, 0.5) for e in engeller) or any(abs(p[0] - s["x"]) < 60 and abs(p[1] - s["y"]) < 60 for s in semboller + zayif):
                        continue
                    u = min(math.hypot(p[0] - q[0], p[1] - q[1]) for q in lambalar)
                    if en_iyi is None or u > en_iyi[0]:
                        en_iyi = (u, p)
            if en_iyi is None or en_iyi[0] < 60.0:
                break
            lambalar.append([round(v, 1) for v in en_iyi[1]])
        tavan = [[q[0] - 45, q[1] - 45, q[0] + 45, q[1] + 45] for q in lambalar]
        for p in lambalar:
            semboller.append({"blok": "ARMATUR_SENSORLU", "x": p[0], "y": p[1], "aci": 0, "katman": "ORTAK_ALAN", "etiket": "", "grup": "ayd"})
        cikis = giris_onu(kc) if kc.get("bina_girisi") else mk
        cikis_m = [(cikis[0] + cikis[2]) / 2.0, (cikis[1] + cikis[3]) / 2.0]
        exit_xy = cekirdek_ic_nokta(cek, engeller + tavan, cikis_m, 27.0)
        tavan.append([exit_xy[0] - 40, exit_xy[1] - 40, exit_xy[0] + 40, exit_xy[1] + 40])
        acil_xy = cekirdek_ic_nokta(cek, engeller + tavan, lambalar[0], 24.0)
        tavan.append([acil_xy[0] - 40, acil_xy[1] - 40, acil_xy[0] + 40, acil_xy[1] + 40])
        semboller.append({"blok": "ARMATUR_ACIL_EXIT", "x": exit_xy[0], "y": exit_xy[1], "aci": 0, "katman": "ORTAK_ALAN", "etiket": "", "grup": "acil"})
        semboller.append({"blok": "ARMATUR_ACIL", "x": acil_xy[0], "y": acil_xy[1], "aci": 0, "katman": "ORTAK_ALAN", "etiket": "", "grup": "acil"})
        yd = cekirdek_ic_nokta(cek, engeller + tavan, lambalar[0], 20.0)
        zayif.append({"blok": "YANGIN_DEDEKTOR", "x": yd[0], "y": yd[1], "aci": 0, "etiket": "YD"})
        pano("YANGIN_BUTON", "YB", 22.0, cikis_m, "ZAYIF_AKIM", zayif)
        pano("YANGIN_SIREN", "Siren", 24.0, lambalar[0], "ZAYIF_AKIM", zayif, bosluk=4.0)
        ak = cek.get("asansor_kutu") if asansor_var else None
        son_kat = max(g["nolar"]) == max(max(q["nolar"]) for q in gruplar)
        if ak and giris_kati:
            pano("ASANSOR_INTERKOM", "Asansör interkom", 24.0, [(ak[0] + ak[2]) / 2.0, (ak[1] + ak[3]) / 2.0], "ZAYIF_AKIM", zayif, bosluk=4.0)
            kabin = {"blok": "ASANSOR_INTERKOM", "x": round((ak[0] + ak[2]) / 2.0, 1), "y": round(ak[1] + (ak[3] - ak[1]) * 0.30, 1), "aci": 0, "etiket": "Kabin interkom", "kuyu": True}
            zayif.append(kabin)
        if ak and son_kat:
            pano("ASANSOR_INTERKOM", "AP interkom", 24.0, [ap["x"], ap["y"]] if ap else saft, "ZAYIF_AKIM", zayif, bosluk=4.0)
        kamera_hat = []
        if giris_kati and kkc:
            kameralar, kamera_hat = kamera_yerlesimi(bina_kutulari(birimler, cek), [b["kutu"] for b in birimler], kc, [kkc["x"], kkc["y"]])
            kg = cekirdek_ic_nokta(cek, engeller + tavan + [[yd[0] - 40, yd[1] - 40, yd[0] + 40, yd[1] + 40]], cikis_m, 20.0)
            kameralar.append({"blok": "KAMERA", "x": kg[0], "y": kg[1], "aci": 0, "etiket": "K5 giriş"})
            kamera_hat.append({"katman": "ZAYIF_AKIM", "tur": "kamera", "etiket": "K5", "noktalar": kacan_rota([kkc["x"], kkc["y"]], kg, cek)})
            zayif += kameralar

        # Dış diafon paneli: giriş kapısının yanında, dış yüzde. Ortak zayıf akım elemanları KDK'ya, KDK şafta bağlanır
        bg = kc.get("bina_girisi")
        if bg:
            (kx0, ky0, kx1, ky1), o_ = cek["kutu"], diafon_yeri(kc)
            px, py, aci = {"alt": (o_, ky0 - 3, 180), "ust": (o_, ky1 + 3, 0), "sol": (kx0 - 3, o_, 90), "sag": (kx1 + 3, o_, 270)}[bg["duvar"]]
            zayif.append({"blok": "DIAFON_PANEL", "x": px, "y": py, "aci": aci, "etiket": "Dış diafon"})
        ana_z = next((z for z in zayif if z["etiket"] == "TT/TV"), None)
        zayif_hatlar += kamera_hat
        # Yangın ihbar çevrimi: şaft -> buton -> siren -> dedektör, kendi kablosuyla
        on = saft
        for z in en_yakin_sirala(saft, [z for z in zayif if z["blok"] in ("YANGIN_DEDEKTOR", "YANGIN_BUTON", "YANGIN_SIREN")], lambda q: [q["x"], q["y"]]):
            zayif_hatlar.append({"katman": "ZAYIF_AKIM", "tur": "yangin", "noktalar": kacan_rota(on, [z["x"], z["y"]], cek)})
            on = [z["x"], z["y"]]
        for z in zayif:
            if z["blok"] in ("YANGIN_DEDEKTOR", "YANGIN_BUTON", "YANGIN_SIREN", "KAMERA"):
                continue
            if z["blok"] == "ASANSOR_INTERKOM":
                rota = dik_acili_rota(saft, [z["x"], z["y"]]) if z.get("kuyu") and not cek.get("asansor_kapi") else kacan_rota(saft, [z["x"], z["y"]], cek)
                zayif_hatlar.append({"katman": "ZAYIF_AKIM", "tur": "asansor_zayif", "noktalar": rota})
                continue
            if z is yap:
                zayif_hatlar.append({"katman": "ZAYIF_AKIM", "tur": "yangin", "noktalar": kacan_rota([z["x"], z["y"]], saft, cek)})
                continue
            if z is kdk:
                a_, b_ = saft, [z["x"], z["y"]]
            elif z is ana_z or z is kkc:
                a_, b_ = [z["x"], z["y"]], saft
            else:
                k_ = (ana_z if z["blok"] == "DIAFON_PANEL" and ana_z else kdk)
                a_, b_ = [k_["x"], k_["y"]] if k_ else saft, [z["x"], z["y"]]
            zayif_hatlar.append({"katman": "ZAYIF_AKIM", "tur": "zayif_ortak", "noktalar": kacan_rota(a_, b_, cek)})

        # Ortak alan hatları: MP (giriş katı) veya şaft -> armatür zinciri
        kaynak = [mp["x"], mp["y"]] if mp else saft
        boylar = {}
        for grup in ("ayd", "acil"):
            on, yol = kaynak, 0.0
            sirali = en_yakin_sirala(kaynak, [s for s in semboller if s.get("grup") == grup], lambda q: [q["x"], q["y"]])
            boylar[grup] = []
            for s in sirali:
                rota = kacan_rota(on, [s["x"], s["y"]], cek)
                cek_hatlar.append({"katman": "ORTAK_ALAN", "tur": "ortak_" + grup, "noktalar": rota})
                yol += manhattan_uzunluk_cm(rota) / 100.0
                boylar[grup].append(yol)
                on = [s["x"], s["y"]]
        if asp:
            cek_hatlar.append({"katman": "KOLON_HATTI", "tur": "ana_kolon", "noktalar": kacan_rota([asp["x"], asp["y"]], saft, cek)})
        if mp:
            cek_hatlar.append({"katman": "ORTAK_ALAN", "tur": "mp_cikis", "noktalar": kacan_rota([mp["x"], mp["y"]], saft, cek)})

        # Şaft -> her dairenin DT ve ZAK'ına, daire kapısı hizasından geçen kolon hattı
        kolon_boy = []
        for i_b, b in enumerate(birimler):
            gk = b["giris_kapisi"]
            yatay = gk["duvar"] in ("alt", "ust")
            for tur, basla, hedef, ofs, liste, katman in (
                ("kolon", saft, b["dt_xy"], 12.0 + 7.0 * (i_b % 3), cek_hatlar, "KOLON_HATTI"),
                ("zayif", [kdk["x"], kdk["y"]] if kdk else saft, b["zak_xy"], -12.0 - 7.0 * (i_b % 3), zayif_hatlar, "ZAYIF_AKIM"),
            ):
                kn = gk["merkez_cm"] + ofs
                # Kapı hizasında, duvarın 25 cm çekirdek tarafına kadar kuyudan kaçarak gelir
                ok = next(od["kutu"] for od in b["odalar"] if od["id"] == gk["oda"])
                onu = {"sag": [ok[2] + 25, kn], "sol": [ok[0] - 25, kn], "ust": [kn, ok[3] + 25], "alt": [kn, ok[1] - 25]}[gk["duvar"]]
                rota = kacan_rota(basla, onu, cek)
                rota += [[round(kn, 1), hedef[1]]] if yatay else [[hedef[0], round(kn, 1)]]
                rota.append(list(hedef))
                rota = [p for i, p in enumerate(rota) if i == 0 or p != rota[i - 1]]
                liste.append({"katman": katman, "tur": tur, "birim": b["birim_adi"], "noktalar": rota})
                if tur == "kolon":
                    kolon_boy.append(manhattan_uzunluk_cm(rota) / 100.0)

        for k_no in g["nolar"]:
            for i_b, (b, st) in enumerate(zip(birimler, g["st"])):
                h = st["hesap"]
                tum_daireler.append({
                    "kod": f"{'D' if st['bolum_turu'] == 'konut' else 'DK'}{len(tum_daireler) + 1}",
                    "kat_no": k_no, "kat_adi": kat_adlari[k_no], "kat_id": kd["kat_id"], "birim_adi": b["birim_adi"],
                    "sablon_id": st["sablon_id"], "bolum_turu": st["bolum_turu"],
                    "kurulu_w": h["kurulu_w"], "talep_w": h["talep_w"], "faz_sayisi": h["faz_sayisi"], "akim_a": h["akim_a"],
                    "yatay_m": round(kolon_boy[i_b], 1), "ana_sigorta_a": h["ana_sigorta_a"], "kaks": h["kaks"],
                })
        kat_planlari.append({
            "kat_id": kd["kat_id"], "kat_adi": kd["kat_adi"], "kat_tipi": "zemin" if giris_kati else kd.get("kat_tipi", "normal"),
            "kat_numaralari": g["nolar"], "plan_w": zarf_w, "plan_h": zarf_h, "cekirdek": kc, "birimler": birimler,
            "ortak_semboller": semboller, "ortak_zayif": zayif, "cekirdek_hatlar": cek_hatlar, "zayif_cekirdek_hatlar": zayif_hatlar,
            "ortak_boylar": boylar, "zayif_besleme": beslenen,
            "sahanlik": {"alan_m2": round(ck_alan, 1), "n": len(lambalar), "k": sh["k"], "verim": sh["verim"]},
        })

    tum_katlar = sorted(n for k in kat_planlari for n in k["kat_numaralari"])
    if len(tum_katlar) != len(set(tum_katlar)):
        raise SystemExit(f"HATA: aynı kat numarası iki grupta geçiyor: {tum_katlar}")
    asp_saft_m = next((manhattan_uzunluk_cm(h["noktalar"]) / 100.0 for h in kat_planlari[giris_i]["cekirdek_hatlar"] if h["tur"] == "ana_kolon"), 2.0)
    for d in tum_daireler:
        # düşey + ASP->şaft + şaft->DT (çizilen) + pano iniş/çıkış payı
        d["kolon_uzunluk_m"] = round(abs(d["kat_no"]) * kat_yuk + asp_saft_m + d["yatay_m"] + DIKEY_PAY_M, 1)

    # Sahanlık armatür gücü: bütün katlarda 100 lüksü sağlayan en küçük LED
    e_sahanlik = lambda k, w: k["sahanlik"]["n"] * w * lm_w * k["sahanlik"]["verim"] / (k["sahanlik"]["alan_m2"] * 1.25)
    ortak_w = next((w for w in LED_W if all(e_sahanlik(k, w) >= SAHANLIK_LUX for k in kat_planlari)), LED_W[-1])
    for k in kat_planlari:
        k["sahanlik"].update(guc_w=ortak_w, lux=round(e_sahanlik(k, ortak_w)), hedef_lux=SAHANLIK_LUX)
        for s in k["ortak_semboller"]:
            if s.get("grup"):
                s["guc_w"] = ortak_w if s["grup"] == "ayd" else ACIL_ARMATUR_W

    # ------------------ Müşterek pano (MP) linyeleri ------------------
    mp_linyeler: List[dict] = []

    def mp_ekle(tur: str, noktalar: List[Tuple[float, float]], kesit: float, sigorta: int, tip: str, faz: str, aciklama: str, priz: bool = False) -> dict:
        guc = sum(w for _, w in noktalar)
        l = {"linye": f"M{len(mp_linyeler) + 1}", "tur": tur, "sorti": len(noktalar), "isik_w": 0 if priz else guc, "priz_w": guc if priz else 0, "guc_w": guc,
             "min_kesit": kesit, "kesit": kesit, "sorti_kesit": kesit if priz else AYD_SORTI_KESIT, "sigorta": sigorta, "tip": tip, "faz": faz,
             "uzunluk_m": round(max(b for b, _ in noktalar), 1), "moment_wm": round(sum(b * w for b, w in noktalar), 1), "aciklama": aciklama}
        mp_linyeler.append(l)
        return l

    ortak_kat_linye: Dict[Tuple[str, int], List[str]] = {}
    fazlar = ["R", "S", "T"]
    for grup, watt, ad in (("ayd", ortak_w, "Merdiven/sahanlık LED aydınlatması (sensörlü)"), ("acil", ACIL_ARMATUR_W, "Acil aydınlatma ve EXIT (kesintisiz faz)")):
        sortiler = []
        for k in kat_planlari:
            for n in k["kat_numaralari"]:
                sortiler += [(DIKEY_PAY_M + abs(n) * kat_yuk + b, watt, n) for b in k["ortak_boylar"][grup]]
        sortiler.sort(key=lambda t: (t[2], t[0]))
        adet = math.ceil(len(sortiler) / MAKS_AYD_SORTI)
        boy = [len(sortiler) // adet + (1 if i < len(sortiler) % adet else 0) for i in range(adet)]
        i0 = 0
        for b in boy:
            parca = sortiler[i0:i0 + b]
            i0 += b
            k0, k1 = parca[0][2], parca[-1][2]
            l = mp_ekle(grup, [(p[0], p[1]) for p in parca], AYD_LINYE_KESIT, 10, "B", fazlar[len(mp_linyeler) % 3], f"{ad}: {kat_adlari[k0]}" + (f" – {kat_adlari[k1]}" if k1 != k0 else ""))
            for p in parca:
                ortak_kat_linye.setdefault((grup, p[2]), [])
                if l["linye"] not in ortak_kat_linye[(grup, p[2])]:
                    ortak_kat_linye[(grup, p[2])].append(l["linye"])
    for k in kat_planlari:
        for s in k["ortak_semboller"]:
            if s.get("grup"):
                adlar = []
                for n in k["kat_numaralari"]:
                    adlar += [a for a in ortak_kat_linye[(s["grup"], n)] if a not in adlar]
                s["etiket"] = "/".join(adlar) if len(adlar) <= 2 else f"{adlar[0]}…{adlar[-1]}"

    # Temel / bodrum planı (her binada üretilir)
    ek_boy = max(tum_katlar) * kat_yuk + 6.0
    if asansor_var:
        l = mp_ekle("ayd", [(ek_boy, KUYU_ARMATUR_W), (ek_boy + 3.0, KUYU_ARMATUR_W)], AYD_LINYE_KESIT, 10, "B", fazlar[len(mp_linyeler) % 3], "Asansör kuyu dibi ve kuyu üstü aydınlatması (etanş)")
        kuyu_ayd = l["linye"]
        l = mp_ekle("priz", [(ek_boy, 300.0), (ek_boy + 3.0, 300.0)], 2.5, 16, "B", fazlar[len(mp_linyeler) % 3], "Asansör kuyu/makine prizi (etanş)", priz=True)
        kuyu_priz = l["linye"]
        mp_ekle("ayd", [(ek_boy, 60.0)], AYD_LINYE_KESIT, 10, "B", fazlar[len(mp_linyeler) % 3], "Asansör kabin aydınlatması, havalandırma ve alarm (ana şalterden bağımsız)")
    for s_, ad, boy_ in kat_planlari[giris_i]["zayif_besleme"]:
        metin, w = {"YAP": ("Yangın ihbar paneli (YAP), müstakil", 150.0), "NVR": ("Kamera kayıt cihazı, diafon ve TV/data santrali", 400.0)}[ad]
        l = mp_ekle("priz", [(boy_, w)], 2.5, 16, "B", fazlar[len(mp_linyeler) % 3], metin, priz=True)
        s_["etiket"] = f"{l['linye']} {ad}"

    ada = [0.0, 0.0, zarf_w, zarf_h]
    kontur, bosluk = bina_konturu(bina_kutulari(kat_planlari[giris_i]["birimler"], cek), zarf_w, zarf_h)
    serit = iceri_al(bosluk, zarf_w, zarf_h, 50.0)

    def bos_alan(w: float, h: float, yakin: List[float], yasakli: List[List[float]]) -> Optional[List[float]]:
        en_iyi, y = None, 90.0
        while y + h <= zarf_h - 90.0:
            x = 90.0
            while x + w <= zarf_w - 90.0:
                k = [x, y, x + w, y + h]
                if not any(kutu_kesisir(k, e) for e in yasakli + bosluk):
                    skor = abs(x + w / 2 - yakin[0]) + abs(y + h / 2 - yakin[1])
                    if en_iyi is None or skor < en_iyi[0]:
                        en_iyi = (skor, k)
                x += 20.0
            y += 20.0
        return en_iyi[1] if en_iyi else None

    temel_semb: List[dict] = []
    temel_hat: List[dict] = []
    temel_zayif: List[dict] = []
    aeb = cekirdek_ic_nokta(cek, engeller, saft, 30.0)
    hidrofor_kutu = None
    hid_boy = 6.0
    if bodrum_var:
        bina_cek = [cek["kutu"]] + ([cek["asansor_kutu"]] if cek.get("asansor_kapi") else [])
        hidrofor_kutu = (cek.get("hidrofor_kutu") or bos_alan(240.0, 220.0, saft, bina_cek)) if hidrofor_guc_w > 0 else None
        bod_yasak = bina_cek + ([hidrofor_kutu] if hidrofor_kutu else [])
        bod_lamba = [cekirdek_ic_nokta(cek, engeller + [[aeb[0] - 35, aeb[1] - 35, aeb[0] + 35, aeb[1] + 35]], [(cek["kutu"][0] + cek["kutu"][2]) / 2.0, (cek["kutu"][1] + cek["kutu"][3]) / 2.0], 26.0)]
        for fx in (0.25, 0.75):
            for fy in ((0.5,) if zarf_h < 1200.0 else (0.25, 0.75)):
                k = bos_alan(60.0, 60.0, [zarf_w * fx, zarf_h * fy], bod_yasak + [[p[0] - 60, p[1] - 60, p[0] + 60, p[1] + 60] for p in bod_lamba])
                if k:
                    bod_lamba.append([k[0] + 30.0, k[1] + 30.0])
        if hidrofor_kutu:
            bod_lamba.append([round((hidrofor_kutu[0] + hidrofor_kutu[2]) / 2.0, 1), round(hidrofor_kutu[3] - 60.0, 1)])
        sirali = en_yakin_sirala(saft, [{"p": p} for p in bod_lamba], lambda q: q["p"])
        on, yol, nk = saft, DIKEY_PAY_M + kat_yuk + asp_saft_m, []
        for q in sirali:
            rota = kacan_rota(on, q["p"], cek, ada, bosluk)
            yol += manhattan_uzunluk_cm(rota) / 100.0
            nk.append((yol, BODRUM_ARMATUR_W))
            on = q["p"]
            temel_hat.append({"katman": "ORTAK_ALAN", "tur": "bodrum_ayd", "noktalar": rota})
        l = mp_ekle("ayd", nk, AYD_LINYE_KESIT, 10, "B", fazlar[len(mp_linyeler) % 3], "Bodrum aydınlatması (etanş, sensörlü)")
        temel_semb += [{"blok": "ARMATUR_ETANS", "x": q["p"][0], "y": q["p"][1], "aci": 0, "katman": "ORTAK_ALAN", "etiket": l["linye"], "guc_w": BODRUM_ARMATUR_W} for q in sirali]
        acil_p = cekirdek_ic_nokta(cek, engeller + [[aeb[0] - 35, aeb[1] - 35, aeb[0] + 35, aeb[1] + 35]] + [[p[0] - 26, p[1] - 26, p[0] + 26, p[1] + 26] for p in bod_lamba], saft, 26.0)
        rota = kacan_rota(saft, acil_p, cek)
        temel_hat.append({"katman": "ORTAK_ALAN", "tur": "bodrum_acil", "noktalar": rota})
        l = mp_ekle("acil", [(DIKEY_PAY_M + kat_yuk + manhattan_uzunluk_cm(rota) / 100.0, ACIL_ARMATUR_W)], AYD_LINYE_KESIT, 10, "B", fazlar[len(mp_linyeler) % 3], "Bodrum acil aydınlatma")
        temel_semb.append({"blok": "ARMATUR_ACIL", "x": acil_p[0], "y": acil_p[1], "aci": 0, "katman": "ORTAK_ALAN", "etiket": l["linye"]})
        yd = bos_alan(50.0, 50.0, [zarf_w * 0.32, zarf_h * 0.5], bod_yasak + [[p[0] - 35, p[1] - 35, p[0] + 35, p[1] + 35] for p in bod_lamba])
        if yd:
            temel_zayif.append({"blok": "YANGIN_DEDEKTOR", "x": yd[0] + 25.0, "y": yd[1] + 25.0, "aci": 0, "etiket": "YD"})
            temel_hat.append({"katman": "ZAYIF_AKIM", "tur": "yangin", "noktalar": kacan_rota(saft, [yd[0] + 25.0, yd[1] + 25.0], cek, ada, bosluk)})
        if hidrofor_kutu:
            mx, my = round((hidrofor_kutu[0] + hidrofor_kutu[2]) / 2.0, 1), hidrofor_kutu[1] + 30.0
            rota = kacan_rota(saft, [mx, my], cek, ada, bosluk)
            temel_hat.append({"katman": "ORTAK_ALAN", "tur": "hidrofor", "noktalar": rota})
            hid_boy = DIKEY_PAY_M + kat_yuk + asp_saft_m + manhattan_uzunluk_cm(rota) / 100.0
            temel_semb.append({"blok": "MOTOR", "x": mx, "y": my, "aci": 0, "katman": "ORTAK_ALAN", "etiket": "Hidrofor"})
    if asansor_var:
        ak = cek.get("asansor_kutu")
        if ak:
            temel_semb.append({"blok": "ARMATUR_ETANS", "x": round((ak[0] + ak[2]) / 2.0, 1), "y": round(ak[3] - 40.0, 1), "aci": 0, "katman": "ORTAK_ALAN", "etiket": kuyu_ayd, "kuyu": True, "guc_w": KUYU_ARMATUR_W})
            temel_semb.append({"blok": "PRIZ_ETANS", "x": round(ak[0] + 26.0, 1), "y": round(ak[1] + 8.0, 1), "aci": 0, "katman": "ORTAK_ALAN", "etiket": kuyu_priz, "kuyu": True})
            for z in temel_semb[-2:]:
                rota = kacan_rota(saft, [z["x"], z["y"]], cek) if cek.get("asansor_kapi") else dik_acili_rota(saft, [z["x"], z["y"]])
                temel_hat.append({"katman": "ORTAK_ALAN", "tur": "kuyu", "noktalar": rota})
        else:
            uyarilar.append("Asansör var denmiş ama krokideki 'cekirdek.asansor' boş; kuyu tesisatı çizilmedi.")

    # ------------------ Güçler ve ana pano ------------------
    hidrofor_w = hidrofor_guc_w if hidrofor_guc_w > 0 else 0.0
    mp_kurulu_w = sum(l["guc_w"] for l in mp_linyeler) + hidrofor_w
    mp_talep_w = round(sum(l["guc_w"] for l in mp_linyeler) * 0.80 + hidrofor_w)
    konutlar = [d for d in tum_daireler if d["bolum_turu"] == "konut"]
    dukkanlar = [d for d in tum_daireler if d["bolum_turu"] != "konut"]
    k_bina = bina_eszamanlilik_katsayisi(len(konutlar))
    konut_talep = sum(d["talep_w"] for d in konutlar)
    konut_es = round(konut_talep * k_bina)
    if konutlar:  # Eşzamanlılık, tek dairenin talebinin altına düşüremez
        konut_es = max(konut_es, max(d["talep_w"] for d in konutlar))
    dukkan_talep = round(sum(d["talep_w"] for d in dukkanlar))
    asp_kurulu_w = sum(d["kurulu_w"] for d in tum_daireler) + mp_kurulu_w + asansor_guc_w
    asp_talep_w = round(konut_es + dukkan_talep + mp_talep_w + asansor_guc_w)

    # Önce sabit müşterek yükler, sonra daireler. Üç fazlı dairede DT'nin gerçek faz
    # yükleri alınır ve faz sırası (RST/STR/TRS) bina dengesine göre döndürülür.
    faz_yuk = {f: asansor_guc_w / 3.0 + (hidrofor_w / 3.0 if hidrofor_w > 3000 else 0.0) for f in "RST"}
    for l in mp_linyeler:
        faz_yuk[l["faz"]] += l["guc_w"] * 0.80
    hid_faz = "RST"
    if 0 < hidrofor_w <= 3000:
        hid_faz = min(faz_yuk, key=lambda f: faz_yuk[f])
        faz_yuk[hid_faz] += hidrofor_w
    k_etkin = konut_es / konut_talep if konut_talep else 1.0
    ekler: Dict[str, Dict[str, Dict[str, float]]] = {}  # daire → faz seçeneği → bina fazlarına eklediği yük
    for d in tum_daireler:
        etkin = d["talep_w"] * (k_etkin if d["bolum_turu"] == "konut" else 1.0)
        if d["faz_sayisi"] == 3:
            dt_faz = sablon_tesisat[d["sablon_id"]]["hesap"]["faz_yukleri_w"]
            ekler[d["kod"]] = {sira: {dis: etkin * dt_faz[ic] / sum(dt_faz.values()) for ic, dis in zip("RST", sira)} for sira in ("RST", "STR", "TRS")}
        else:
            ekler[d["kod"]] = {f: {f: etkin} for f in "RST"}

    def fazlar_ile(d: dict, secenek: str, isaret: int = 1) -> Dict[str, float]:
        return {f: faz_yuk[f] + isaret * ekler[d["kod"]][secenek].get(f, 0.0) for f in "RST"}

    # Önce dengeyi en çok bozan daire yerleşir; sonra iyileşme bitene kadar her dairenin fazı yeniden denenir.
    bozma = lambda d: max(max(e.get(f, 0.0) for f in "RST") - min(e.get(f, 0.0) for f in "RST") for e in ekler[d["kod"]].values())
    sirali = sorted(tum_daireler, key=lambda q: -bozma(q))
    for d in sirali:
        d["ana_faz"] = min(ekler[d["kod"]], key=lambda q: faz_dengesizlik_yuzde(fazlar_ile(d, q)))
        faz_yuk = fazlar_ile(d, d["ana_faz"])
    for _ in range(6):
        onceki = faz_dengesizlik_yuzde(faz_yuk)
        for d in sirali:
            faz_yuk = fazlar_ile(d, d["ana_faz"], -1)
            d["ana_faz"] = min(ekler[d["kod"]], key=lambda q: faz_dengesizlik_yuzde(fazlar_ile(d, q)))
            faz_yuk = fazlar_ile(d, d["ana_faz"])
        if faz_dengesizlik_yuzde(faz_yuk) > onceki - 0.01:
            break
    faz_yuk = {f: round(v, 1) for f, v in faz_yuk.items()}

    asp_akim = max(asp_talep_w / (math.sqrt(3) * 400.0 * 0.90), max(faz_yuk.values()) / (230.0 * 0.90))
    asp_sigorta = max(40, kesici_sec(asp_akim * 1.10))
    ana_kesit, ana_n = kesit_sec(asp_sigorta, IZ_D1_3, 10.0)

    # ------------------ Kesitler: ana + kolon + en kötü linye <= %1,5 ------------------
    def e_ana_hesap(k: float, n: int) -> float:
        return gerilim_dusumu_yuzde(kofra_m, asp_talep_w, k * n, 3)

    def dene(k: float, n: int) -> bool:
        e_ana, tamam = e_ana_hesap(k, n), True
        for d in tum_daireler:
            e_lin = max(l["e_yuzde"] for l in sablon_tesisat[d["sablon_id"]]["linyeler"])
            kes, _ = kesit_sec(d["ana_sigorta_a"], IZ_E_3, 6.0, SAFT_GRUP_KATSAYISI)
            while True:
                e_kol = gerilim_dusumu_yuzde(d["kolon_uzunluk_m"], d["talep_w"], kes, d["faz_sayisi"])
                if e_ana + e_kol + e_lin <= E_SINIR_DAIRE - 0.005 or kes >= 35:
                    break
                kes = ust_kesit(kes)
            d.update(kolon_kesit=kes, kolon_iz_a=round(IZ_E_3[kes] * SAFT_GRUP_KATSAYISI, 1), kolon_e_yuzde=round(e_kol, 3), linye_e_yuzde=e_lin, toplam_e_yuzde=round(e_ana + e_kol + e_lin, 3))
            tamam = tamam and d["toplam_e_yuzde"] <= E_SINIR_DAIRE
        return tamam

    cozuldu = False
    taban = (ana_kesit, ana_n)
    for hedef in E_LINYE_HEDEF:
        for st in sablon_tesisat.values():
            linye_kesitlerini_ayarla(st["linyeler"], hedef)
        ana_kesit, ana_n = taban
        for _ in range(6):
            cozuldu = dene(ana_kesit, ana_n)
            if cozuldu or ana_kesit >= 240:
                break
            ana_kesit = ust_kesit(ana_kesit)
        if cozuldu:
            break
    if not cozuldu:
        uyarilar.append(f"Gerilim düşümü %1,5 sınırı sağlanamadı; kofra mesafesini ({kofra_m:g} m) azaltın veya panoyu yük merkezine alın.")
    e_ana = e_ana_hesap(ana_kesit, ana_n)
    kritik = max(tum_daireler, key=lambda d: d["toplam_e_yuzde"])

    for l in mp_linyeler:
        while linye_e(l) + e_ana > E_SINIR_DAIRE and l["kesit"] < 10:
            l["kesit"] = ust_kesit(l["kesit"])
        l.update(e_yuzde=round(linye_e(l), 3), toplam_e_yuzde=round(linye_e(l) + e_ana, 3), iz_a=IZ_B1_2[l["kesit"]], akim_a=round(l["guc_w"] / 230.0, 2))

    # Motorlar (tek hesap; cetvel ve şema aynı sonucu kullanır)
    asansor = motor_hatti(asansor_guc_w, (max(tum_katlar) + 1) * kat_yuk + 5.0 + asp_saft_m, e_ana, 1.6, 6.0, 25) if asansor_var else None
    hidrofor = None
    if hidrofor_w:
        hidrofor = motor_hatti(hidrofor_w, hid_boy, e_ana, 1.4, 2.5, 16)
        hidrofor["linye"] = f"M{len(mp_linyeler) + 1}"
        mp_linyeler.append({"linye": hidrofor["linye"], "tur": "motor", "sorti": 1, "isik_w": 0, "priz_w": hidrofor_w, "guc_w": hidrofor_w, "min_kesit": 2.5,
                            "kesit": hidrofor["kesit"], "sorti_kesit": hidrofor["kesit"], "sigorta": hidrofor["sigorta_a"], "tip": "C", "faz": hid_faz,
                            "uzunluk_m": hidrofor["uzunluk_m"], "moment_wm": hidrofor["uzunluk_m"] * hidrofor_w, "e_yuzde": hidrofor["e_yuzde"], "toplam_e_yuzde": hidrofor["toplam_e_yuzde"],
                            "iz_a": hidrofor["iz_a"], "akim_a": hidrofor["akim_a"], "aciklama": f"Hidrofor motoru ({hidrofor['faz']} faz, müstakil hat)"})
    mp_akim = max(mp_talep_w / (math.sqrt(3) * 400.0 * 0.90), hidrofor["akim_a"] if hidrofor else 0.0)
    mp_sigorta = max([25, kesici_sec(mp_akim * 1.10)] + [next(s for s in STANDART_KESICILER if s > l["sigorta"]) for l in mp_linyeler])
    mp_kesit, _ = kesit_sec(mp_sigorta, IZ_E_3, 6.0, SAFT_GRUP_KATSAYISI)
    mp_bilgi = {"kurulu_w": mp_kurulu_w, "talep_w": mp_talep_w, "akim_a": round(mp_akim, 2), "ana_sigorta_a": mp_sigorta, "kesit": mp_kesit,
                "iz_a": round(IZ_E_3[mp_kesit] * SAFT_GRUP_KATSAYISI, 1), "kaks": rcd_metni(3, mp_sigorta)}

    # ------------------ Temel topraklama ------------------
    kenarlar = list(zip(serit, serit[1:] + serit[:1]))
    sx0, sy0, sx1, sy1 = min(p[0] for p in serit), min(p[1] for p in serit), max(p[0] for p in serit), max(p[1] for p in serit)
    cevre_m = max(16.0, sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in kenarlar) / 100.0)
    ara_baglar = []
    for boyut, a0, a1, dikey in ((sx1 - sx0, sx0, sx1, True), (sy1 - sy0, sy0, sy1, False)):
        n = math.ceil(boyut / 2000.0)  # göz genişliği en çok 20 m
        for i in range(1, n):
            c = round(a0 + (a1 - a0) * i / n, 1)
            e = 0 if dikey else 1  # şeridin çevresiyle kesişen parçalar
            kes = sorted(a[1 - e] for a, b in kenarlar if a[1 - e] == b[1 - e] and min(a[e], b[e]) < c < max(a[e], b[e]))
            ara_baglar += [[[c, u], [c, v]] if dikey else [[u, c], [v, c]] for u, v in zip(kes[::2], kes[1::2])]
    r_serit = 2.0 * ozdirenc / cevre_m
    r_tek = (ozdirenc / (2.0 * math.pi * 2.0)) * math.log(4.0 * 2.0 / 0.02)
    # Çubuklar: dış köşeler (en az 2,5 m arayla) + kalanı çevre boyunca eşit aralık
    disbukey = [q for p, q, r in zip(serit[-1:] + serit[:-1], serit, serit[1:] + serit[:1]) if (q[0] - p[0]) * (r[1] - q[1]) - (q[1] - p[1]) * (r[0] - q[0]) > 0]
    kaziklar = [disbukey[0]]
    while True:
        u, p = max((min(math.hypot(p[0] - k[0], p[1] - k[1]) for k in kaziklar), p) for p in disbukey)
        if u < 250.0 and len(kaziklar) >= min(4, len(disbukey)):
            break
        if u <= 0.0:
            break
        kaziklar.append(p)
    cubuk = max(4, len(kaziklar) + len(kaziklar) % 2)
    while True:
        r_cubuk = r_tek / (cubuk * 0.75)
        r_t = r_serit * r_cubuk / (r_serit + r_cubuk)
        if r_t <= 5.0 or cubuk >= 20:
            break
        cubuk += 2
    if r_t > 5.0:
        uyarilar.append(f"Rt = {tr(r_t, 2)} Ω; hedef 5 Ω sağlanmadı. Derin elektrot veya zemin iyileştirme tasarlanmalı.")
    kaziklar = [[round(v, 1) for v in p] for p in kaziklar]
    adetler = [0] * len(kenarlar)
    for _ in range(cubuk - len(kaziklar)):
        i = max(range(len(kenarlar)), key=lambda q: math.hypot(kenarlar[q][1][0] - kenarlar[q][0][0], kenarlar[q][1][1] - kenarlar[q][0][1]) / (adetler[q] + 1))
        adetler[i] += 1
    for (p, q), n in zip(kenarlar, adetler):
        kaziklar += [[round(p[0] + (q[0] - p[0]) * j / (n + 1), 1), round(p[1] + (q[1] - p[1]) * j / (n + 1), 1)] for j in range(1, n + 1)]
    topraklama = {
        "ozdirenc_ohm_m": ozdirenc, "serit_boyu_m": round(cevre_m, 1), "serit_malzeme": "30×3,5 mm galvaniz şerit", "r_serit_ohm": round(r_serit, 2),
        "cubuk_sayisi": cubuk, "cubuk_malzeme": "20 mm çaplı, 2 m bakır kaplı çelik topraklama çubuğu", "r_cubuk_top_ohm": round(r_cubuk, 2), "r_esdeger_ohm": round(r_t, 2), "hedef_ohm": 5.0,
    }

    # ------------------ Kısa devre ve dolaylı dokunma ------------------
    zt = sebeke["trafo_uk_yuzde"] / 100.0 * 400.0 ** 2 / (sebeke["trafo_kva"] * 1000.0)
    rt_ = 0.25 * zt
    z_kofra = Empedans(rt_, math.sqrt(zt ** 2 - rt_ ** 2)).kablo(sebeke["trafo_mesafe_m"], sebeke["ag_kablo_mm2"], 1, sebeke["ag_kablo_malzeme"])
    z_asp = z_kofra.kablo(kofra_m, ana_kesit, ana_n)
    icu = standart_sec(max(25.0, z_kofra.ik3_max() / 1000.0), STANDART_ICU, "ana kesici kesme kapasitesi (kA)")
    icn_asp = standart_sec(max(KOLON_ASGARI_ICN_KA, z_asp.ik3_max() / 1000.0), STANDART_ICU, "kolon kesici kesme kapasitesi (kA)")
    for d in tum_daireler:
        z_dt = z_asp.kablo(d["kolon_uzunluk_m"], d["kolon_kesit"])
        d["ik3_dt_ka"] = round(z_dt.ik3_max() / 1000.0, 2)
        d["icn_dt_ka"] = standart_sec(max(6.0, z_dt.ik3_max() / 1000.0), STANDART_ICU, "linye kesici kesme kapasitesi (kA)")
        d["ik1min_dt_a"] = round(z_dt.ik1_min())
        d["kolon_manyetik_a"] = 10 * d["ana_sigorta_a"]
        en_kotu = None
        for l in sablon_tesisat[d["sablon_id"]]["linyeler"]:
            i_m = 5 * l["sigorta"]  # B tipi
            ik = z_dt.kablo(l["uzunluk_m"], l["kesit"]).ik1_min()
            lm = l_max_m(l["kesit"], i_m, z_dt)
            if en_kotu is None or ik / i_m < en_kotu[0]:
                en_kotu = (ik / i_m, l["linye"], ik, i_m, lm, l["uzunluk_m"], z_dt.kablo(l["uzunluk_m"], l["kesit"]).zs())
        d.update(kritik_linye=en_kotu[1], ik1min_linye_a=round(en_kotu[2]), linye_manyetik_a=en_kotu[3], l_max_m=round(en_kotu[4], 1), kritik_linye_m=en_kotu[5], zs_ohm=round(en_kotu[6], 3))
    ra = topraklama["r_esdeger_ohm"]
    kisa_devre = {
        **sebeke, "ik3_kofra_ka": round(z_kofra.ik3_max() / 1000.0, 2), "ik3_asp_ka": round(z_asp.ik3_max() / 1000.0, 2), "ik1min_asp_a": round(z_asp.ik1_min()),
        "icu_ana_ka": icu, "icn_asp_ka": icn_asp, "ra_ohm": ra, "ra_idn_300_v": round(ra * 0.3, 2), "ra_idn_30_v": round(ra * 0.03, 2),
        "ik1_toprak_a": round(230.0 / (ra + sebeke["isletme_topragi_ohm"]), 1),
    }
    if sebeke["varsayim"]:
        uyarilar.append(f"Kısa devre hesabı VARSAYIM şebeke verisiyle yapıldı ({sebeke['trafo_kva']:g} kVA, uk %{sebeke['trafo_uk_yuzde']:g}, {sebeke['trafo_mesafe_m']:g} m, {sebeke['sistem']}). Gerçek değerleri dağıtım şirketinden alıp 'bina_yapisi.sebeke' alanına girin.")

    # ------------------ Yapı yüksekliği / yangın / yıldırım notları ------------------
    bina_m = (max(tum_katlar) + 1) * kat_yuk
    yukseklik = bina_m + (kat_yuk if bodrum_var else 0.0)  # yapı yüksekliği bodrumu da sayar (2007/12937 Md. 4-bbb)
    kat_m2 = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(kontur, kontur[1:] + kontur[:1]))) / 2e4
    yz = yangin_zorunlulugu(bina_m, yukseklik, kat_m2)
    if yz["yuksek_bina"]:
        uyarilar.append(f"Bina yüksekliği yaklaşık {tr(bina_m, 1)} m, yapı yüksekliği {tr(yukseklik, 1)} m: yüksek bina (sınır 21,50 / 30,50 m). İtfaiye/acil asansör, jeneratör, merdiven basınçlandırma ve halojensiz kablo ayrıca projelendirilmeli.")
    gerek = lambda v: "zorunlu" if v else "zorunlu değil"
    uyarilar.append(f"Yangın ihbar her binada çizilir. Konut için bugün: dedektör {gerek(yz['dedektor'])}, buton {gerek(yz['buton'])}; 1.1.2028'den sonra ruhsata başvurulursa: dedektör {gerek(yz['dedektor_2028'])}, buton {gerek(yz['buton_2028'])}."
                    + (" Ticari bölümün sınırları daha düşüktür, ayrıca kontrol edilmeli." if dukkanlar else ""))
    if len(tum_daireler) == 1:
        uyarilar.append("Yapıda tek sayaç olacaksa kofre tesis edilemez (EİTY Md. 18); müşterek sayaç kaldırılırsa yapı bağlantı kutusunu dağıtım şirketiyle düzelt.")
    uyarilar.append("Dış yıldırımlık gereği TS EN 62305-2 risk analiziyle ayrıca belirlenmeli; bu skill risk analizi yapmaz.")

    kablo_metni = (f"{ana_n}×(4×{ana_kesit:g})" if ana_n > 1 else f"4×{ana_kesit:g}") + " mm² NYY"
    ana_kaks = f"4×{standart_sec(asp_sigorta, STANDART_RCD, 'KAKŞ')}A 300mA S tipi" if asp_sigorta <= 125 else "TMŞ + toroidli kaçak akım rölesi 300mA (gecikmeli)"
    abone = len(tum_daireler)
    port = math.ceil(abone * 1.20)

    bodrum_plan = {
        "bodrum_var": bodrum_var, "kat_adi": "BODRUM KAT VE TEMEL TOPRAKLAMA PLANI" if bodrum_var else "TEMEL TOPRAKLAMA PLANI",
        "plan_w": zarf_w, "plan_h": zarf_h, "serit_kutu": [sx0, sy0, sx1, sy1], "serit": serit, "kontur": kontur, "bosluk": bosluk, "ara_baglar": ara_baglar, "kaziklar": kaziklar, "aeb_xy": aeb,
        "cekirdek": dict(cek, bina_girisi=None, pencereler=[], hidrofor_kutu=hidrofor_kutu), "semboller": temel_semb, "zayif_semboller": temel_zayif, "hatlar": temel_hat,
    }
    hesap_ozeti = {
        "toplam_bagimsiz_bolum": abone, "konut_sayisi": len(konutlar), "dukkan_sayisi": len(dukkanlar), "eszamanlilik_katsayisi_bina": k_bina,
        "konut_eszamanli_w": konut_es, "dukkan_talep_w": dukkan_talep, "mp": mp_bilgi, "asp_kurulu_w": asp_kurulu_w, "asp_talep_w": asp_talep_w,
        "asp_akim_a": round(asp_akim, 2), "asp_ana_kesici_a": asp_sigorta, "asp_kesici_tipi": f"TMŞ {icu} kA", "asp_kaks": ana_kaks,
        "ana_kablo_kesit": ana_kesit, "ana_kablo_paralel": ana_n, "ana_kablo_metni": kablo_metni, "ana_kablo_iz_a": round(IZ_D1_3[ana_kesit] * ana_n * (1.0 if ana_n == 1 else 0.85), 1),
        "kofra_mesafesi_m": kofra_m, "ana_kablo_e_yuzde": round(e_ana, 3), "asp_faz_yukleri_w": faz_yuk, "asp_faz_dengesizlik_yuzde": round(faz_dengesizlik_yuzde(faz_yuk), 2),
        "kritik_daire": kritik["kod"], "kritik_daire_toplam_e_yuzde": kritik["toplam_e_yuzde"], "asansor": asansor, "hidrofor": hidrofor, "mp_linyeler": mp_linyeler,
        "topraklama": topraklama, "kisa_devre": kisa_devre,
        "parafudr": {"tip": "Tip 1+2" if dis_yildirimlik else "Tip 2", "deger": "Iimp ≥ 12,5 kA, Up ≤ 1,5 kV" if dis_yildirimlik else "In ≥ 20 kA (8/20 µs), Up ≤ 1,5 kV", "baglanti": "3+1 (L-N varistör, N-PE ayırıcı)" if sebeke["sistem"] == "TT" else "4 kutup"},
        "zayif_akim": {"abone_sayisi": abone, "tv_uydu_multiswitch_cikis": port, "telefon_data_kutu_port": port, "diafon_daire_unitesi": abone,
                       **zayif_say(kat_planlari, temel_zayif)},
        "led_lm_w": lm_w, "net_kat_yuksekligi_m": round(net_h, 2),
    }
    plan = {
        "proje_bilgileri": data.get("proje_bilgileri", {}),
        "bina_yapisi": {"kat_yuksekligi_m": kat_yuk, "bodrum_var": bodrum_var, "asansor_var": asansor_var, "her_kat_ayni": bool(by.get("her_kat_ayni", False)),
                        "bina_zarf_cm": [zarf_w, zarf_h], "bina_yuksekligi_m": round(bina_m, 1), "yapi_yuksekligi_m": round(yukseklik, 1), "yangin_zorunlulugu": yz, "cekirdek_sematik": cek["sematik"], "yangin_algilama": "tam" if daire_dedektoru else "ortak"},
        "uyarilar": uyarilar,
        "sablon_tesisatlari": sablon_tesisat,
        "bodrum_plan": bodrum_plan,
        "kat_planlari": kat_planlari,
        "kat_adlari": {str(n): ad for n, ad in kat_adlari.items()},
        "vaziyet": vaziyet_yap(data.get("vaziyet"), [ada], (cek.get("bina_girisi") or {}).get("duvar", "alt")),
        "daireler": tum_daireler,
        "hesap_ozeti": hesap_ozeti,
    }
    if plan["vaziyet"]["varsayim"]:
        uyarilar.append("Vaziyet planı parsel ölçüsü verilmediği için VARSAYIMLA çizildi (yoldan 5 m, komşudan 3 m). Gerçek ölçüleri 'vaziyet' alanına girin.")
    plan["malzeme_listesi"], plan["sembol_sayilari"] = malzeme_listesi(plan)
    plan["dosya_kontrol_listesi"] = dosya_kontrol_listesi(plan)
    return plan


def zayif_say(kat_planlari: List[dict], temel_zayif: List[dict]) -> Dict[str, float]:
    """Bütün katlardaki yangın ihbar ve kamera elemanlarının sayısı."""
    say: Dict[str, int] = {}
    for k in kat_planlari:
        for q in k["ortak_zayif"] + [z for b in k["birimler"] for z in b["zayif_elemanlar"]]:
            say[q["blok"]] = say.get(q["blok"], 0) + len(k["kat_numaralari"])
    for q in temel_zayif:
        say[q["blok"]] = say.get(q["blok"], 0) + 1
    kam = say.get("KAMERA", 0)
    adresli = sum(say.get(b, 0) for b in ("YANGIN_DEDEKTOR", "ISI_DEDEKTOR", "YANGIN_BUTON", "YANGIN_SIREN"))
    return {"yangin_dedektor_sayisi": say.get("YANGIN_DEDEKTOR", 0), "isi_dedektor_sayisi": say.get("ISI_DEDEKTOR", 0), "yangin_buton_sayisi": say.get("YANGIN_BUTON", 0),
            "yangin_siren_sayisi": say.get("YANGIN_SIREN", 0), "yangin_cevrim_sayisi": max(1, math.ceil(adresli / 100.0)), "kamera_sayisi": kam,
            "kamera_gun": 15, "kamera_mbit": 4, "kamera_disk_tb": math.ceil(kam * 4 / 8.0 * 86400 * 15 / 1e6)}


def binlik(w: float) -> str:
    return f"{w:,.0f}".replace(",", ".")


def hesap_raporu_yaz(plan: dict, cikti_md: str) -> None:
    pb, ho, byp = plan["proje_bilgileri"], plan["hesap_ozeti"], plan["bina_yapisi"]
    tp, za, kd, mp = ho["topraklama"], ho["zayif_akim"], ho["kisa_devre"], ho["mp"]
    s = [
        f"# Elektrik İç Tesisat Hesap Raporu — {pb.get('proje_adi', 'Apartman Projesi')}", "",
        "> Bu rapor ön proje taslağıdır. Yetkili elektrik mühendisi kontrol edip imzalamadan uygulamaya veya onaya verilemez.", "",
        "## Dikkat Edilecekler", *[f"- {u}" for u in plan["uyarilar"]], "",
        "## 1. Bina ve Ana Pano (ASP)",
        f"- Bağımsız bölüm: {ho['toplam_bagimsiz_bolum']} ({ho['konut_sayisi']} konut, {ho['dukkan_sayisi']} ticari); bina yüksekliği ≈ {tr(byp['bina_yuksekligi_m'])} m, bodrumla yapı yüksekliği ≈ {tr(byp['yapi_yuksekligi_m'])} m",
        f"- Eşzamanlılık katsayısı (EİTY Md. 57/a.2): %{ho['eszamanlilik_katsayisi_bina'] * 100:.0f}",
        f"- Kurulu güç {binlik(ho['asp_kurulu_w'])} W, talep gücü **{binlik(ho['asp_talep_w'])} W**, akım {tr(ho['asp_akim_a'])} A",
        f"- Ana kesici {ho['asp_ana_kesici_a']} A {ho['asp_kesici_tipi']}; yangın koruma: {ho['asp_kaks']}",
        f"- Ana besleme {ho['ana_kablo_metni']}, {tr(ho['kofra_mesafesi_m'])} m, Iz = {tr(ho['ana_kablo_iz_a'])} A, %e = {tr(ho['ana_kablo_e_yuzde'], 3)}",
        "- Faz yükleri: " + ", ".join(f"{f} = {binlik(v)} W" for f, v in ho["asp_faz_yukleri_w"].items()) + f" (dengesizlik %{tr(ho['asp_faz_dengesizlik_yuzde'], 1)})",
        f"- Parafudr: {ho['parafudr']['tip']}, {ho['parafudr']['deger']}, bağlantı {ho['parafudr']['baglanti']}", "",
        "## 2. Daire / Bölüm Yükleme Cetvelleri",
        "Uzunluk ve %e, paftada çizilen hattın boyundan ve sorti sorti yük momentinden hesaplanır.",
    ]
    for sid, st in plan["sablon_tesisatlari"].items():
        h = st["hesap"]
        s += [f"### {sid} — {st['aciklama']}", f"Kurulu {binlik(h['kurulu_w'])} W, talep **{binlik(h['talep_w'])} W**, {h['faz_sayisi']} faz, Ib = {tr(h['akim_a'])} A, ana sigorta {h['ana_sigorta_a']} A, KAKŞ {h['kaks']}", "",
              "| Linye | Sorti | Güç (W) | Faz | Linye/Sorti (mm²) | Sigorta | Iz (A) | Boy (m) | %e linye | Açıklama |", "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |"]
        s += [f"| {l['linye']} | {l['sorti']} | {l['guc_w']:.0f} | {l['faz']} | {tr(l['kesit'])} / {tr(l['sorti_kesit'])} | {l['tip']}{l['sigorta']} | {tr(l['iz_a'])} | {tr(l['uzunluk_m'])} | {tr(l['e_yuzde'], 3)} | {l['aciklama']} |" for l in st["linyeler"]]
        s.append("")
    s += ["## 3. Aydınlatma Hesabı (LED)",
          f"Lümen yöntemi: Φ = E·A·d / η, d = 1,25; k = a·b / (h·(a+b)); net kat yüksekliği {tr(ho['net_kat_yuksekligi_m'])} m, armatür {tr(ho['led_lm_w'])} lm/W. "
          "Verim değerleri tavan/duvar/zemin yansıtması 0,80/0,50/0,30 kabulüyledir; seçilen armatürün katalog tablosuyla doğrulanmalıdır.", "",
          "| Şablon | Oda | Alan (m²) | Hedef (lüks) | k | η | Gereken (lm) | Armatür | Sağlanan (lüks) | W/m² |", "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"]
    s += [f"| {sid} | {a['ad']} | {tr(a['alan_m2'])} | {a['hedef_lux']:.0f} | {tr(a['k'])} | {tr(a['verim'])} | {binlik(a['gereken_lm'])} | {a['n']}×{a['guc_w']} W | {a['lux']} | {tr(a['w_m2'])} |" for sid, st in plan["sablon_tesisatlari"].items() for a in st["aydinlatma"]]
    s += [f"| Müşterek | {k['kat_adi']} sahanlık ve merdiven | {tr(k['sahanlik']['alan_m2'])} | 100 | {tr(k['sahanlik']['k'])} | {tr(k['sahanlik']['verim'])} | - | {k['sahanlik']['n']}×{k['sahanlik']['guc_w']} W | {k['sahanlik']['lux']} | - |" for k in plan["kat_planlari"]]
    s += ["", "## 4. Kolon, Gerilim Düşümü ve Kısa Devre", "| Bölüm | Kat | Talep (W) | Faz | Sigorta | Kolon | Boy (m) | %e toplam (≤1,5) | Ik3 DT (kA) | Ik1min linye sonu (A) | Açma eşiği (A) | L_max (m) |", "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"]
    s += [f"| {d['kod']} | {d['kat_adi']} | {binlik(d['talep_w'])} | {d['ana_faz']} | {d['ana_sigorta_a']} A | {5 if d['faz_sayisi'] == 3 else 3}×{tr(d['kolon_kesit'])} | {tr(d['kolon_uzunluk_m'])} | {tr(d['toplam_e_yuzde'], 3)} | {tr(d['ik3_dt_ka'])} | {d['ik1min_linye_a']} ({d['kritik_linye']}) | {d['linye_manyetik_a']} | {tr(d['l_max_m'])} |" for d in plan["daireler"]]
    s += ["", "## 5. Müşterek Pano (MP) ve Motorlar", f"Talep {binlik(mp['talep_w'])} W, ana sigorta {mp['ana_sigorta_a']} A, 5×{tr(mp['kesit'])} mm², KAKŞ {mp['kaks']}", "",
          "| Linye | Sorti | Güç (W) | Faz | Kesit | Sigorta | Boy (m) | %e toplam | Açıklama |", "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |"]
    s += [f"| {l['linye']} | {l['sorti']} | {l['guc_w']:.0f} | {l['faz']} | {tr(l['kesit'])} | {l['tip']}{l['sigorta']} | {tr(l['uzunluk_m'])} | {tr(l['toplam_e_yuzde'], 3)} | {l['aciklama']} |" for l in ho["mp_linyeler"]]
    if ho["asansor"]:
        a = ho["asansor"]
        s += ["", f"- Asansör (AP): {binlik(a['guc_w'])} W, {tr(a['uzunluk_m'])} m, {5 if a['faz'] == 3 else 3}×{tr(a['kesit'])} mm², C{a['sigorta_a']}, %e = {tr(a['toplam_e_yuzde'], 3)} (≤ 3)"]
    s += ["", "## 6. Kısa Devre ve Dolaylı Dokunma Koruması",
          f"- Şebeke{' (VARSAYIM)' if kd['varsayim'] else ''}: {kd['sistem']}, {kd['trafo_kva']:g} kVA, uk %{tr(kd['trafo_uk_yuzde'])}, {tr(kd['trafo_mesafe_m'])} m {kd['ag_kablo_mm2']:g} mm² {kd['ag_kablo_malzeme']}",
          f"- I\"k3max: yapı bağlantı kutusu {tr(kd['ik3_kofra_ka'])} kA, ASP {tr(kd['ik3_asp_ka'])} kA → ana kesici Icu {kd['icu_ana_ka']} kA, kolon kesicileri Icn {kd['icn_asp_ka']} kA"]
    if kd["sistem"] == "TT":
        s.append(f"- TT: Ra = {tr(kd['ra_ohm'])} Ω, I\"k1 (toprak) = {tr(kd['ik1_toprak_a'])} A; Ra × 0,3 A = {tr(kd['ra_idn_300_v'])} V ve Ra × 0,03 A = {tr(kd['ra_idn_30_v'])} V ≤ 50 V")
    else:
        s.append(f"- TN: en yüksek Zs = {tr(max(d['zs_ohm'] for d in plan['daireler']))} Ω; Ik1min ve L_max yukarıdaki tabloda")
    s += ["", "## 7. Temel Topraklama",
          f"- {tp['serit_malzeme']}, {tr(tp['serit_boyu_m'])} m (Rs = {tr(tp['r_serit_ohm'])} Ω) + {tp['cubuk_sayisi']} adet {tp['cubuk_malzeme']} (Rç = {tr(tp['r_cubuk_top_ohm'])} Ω) → **Rt = {tr(tp['r_esdeger_ohm'])} Ω** (hedef ≤ 5 Ω, ρ = {tr(tp['ozdirenc_ohm_m'])} Ω·m)",
          "- Uygulamadan sonra ölçülmeli; hesap toprak özdirenci varsayımına bağlıdır.", "",
          "## 8. Zayıf Akım, Yangın İhbar ve Kamera", f"- {za['abone_sayisi']} abone; TV/uydu {za['tv_uydu_multiswitch_cikis']} çıkış, data/telefon {za['telefon_data_kutu_port']} port (%20 yedek)",
          f"- Yangın ihbar: adresli panel (YAP) ve {za['yangin_cevrim_sayisi']} çevrim; {za['yangin_dedektor_sayisi']} duman dedektörü, {za['isi_dedektor_sayisi']} ısı dedektörü, {za['yangin_buton_sayisi']} buton, {za['yangin_siren_sayisi']} flaşörlü siren. Panel MP'den müstakil linyeyle ve kendi aküsüyle beslenir.",
          f"- Kamera: {za['kamera_sayisi']} IP kamera (4 dış köşe + giriş), PoE; kayıt {za['kamera_gun']} gün × {za['kamera_mbit']} Mbit/s kabulüyle en az {za['kamera_disk_tb']} TB. Kameralar komşu parseli ve daire içlerini görmeyecek şekilde ayarlanır, KVKK aydınlatma levhası asılır."]
    if ho["asansor"]:
        s.append("- Asansör zayıf akımı: kabin, asansör panosu ve giriş katı arasında interkom/alarm hattı; yangın panelinden asansöre \"yangın\" sinyali (kabin çıkış katına gider, kapılar açık kalır).")
    s += ["", "## 9. Malzeme Listesi", "Çizilen sembol ve hatlardan sayılmıştır; kablo ve boruda %10 fire dahildir. Fiyat içermez (malzeme_listesi.csv dosyasında fiyat sütunları boştur).", "",
          "| Sıra | Grup | Malzeme | Birim | Miktar |", "| :---: | :--- | :--- | :---: | :---: |"]
    s += [f"| {m['sira']} | {m['grup']} | {m['malzeme']} | {m['birim']} | {m['miktar']} |" for m in plan["malzeme_listesi"]]
    s += ["", "## 10. Proje Dosyası Kontrol Listesi", "| Belge | Durum | Not |", "| :--- | :---: | :--- |"]
    s += [f"| {a} | {b} | {c} |" for a, b, c in plan["dosya_kontrol_listesi"]] + [""]
    os.makedirs(os.path.dirname(os.path.abspath(cikti_md)), exist_ok=True)
    with open(cikti_md, "w", encoding="utf-8") as f:
        f.write("\n".join(s))


def main():
    parser = argparse.ArgumentParser(description="Bina elektrik tesisat yerleşim ve mühendislik hesap motoru")
    parser.add_argument("bina_olculu_json")
    parser.add_argument("cikti_hesap_json")
    parser.add_argument("cikti_rapor_md")
    args = parser.parse_args()

    with open(args.bina_olculu_json, "r", encoding="utf-8") as f:
        data = json.load(f)
    plan = bina_projesi_olustur(data)
    os.makedirs(os.path.dirname(os.path.abspath(args.cikti_hesap_json)), exist_ok=True)
    with open(args.cikti_hesap_json, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    hesap_raporu_yaz(plan, args.cikti_rapor_md)
    csv_yol = os.path.join(os.path.dirname(os.path.abspath(args.cikti_rapor_md)), "malzeme_listesi.csv")
    malzeme_csv_yaz(plan["malzeme_listesi"], csv_yol)
    ho = plan["hesap_ozeti"]
    print(f"Hesap ve yerleşim tamamlandı: {ho['toplam_bagimsiz_bolum']} bağımsız bölüm, {len(plan['kat_planlari'])} kat grubu")
    print(f"ASP talep {binlik(ho['asp_talep_w'])} W | ana kesici {ho['asp_ana_kesici_a']} A | {ho['ana_kablo_metni']}")
    print(f"En kritik gerilim düşümü {ho['kritik_daire']}: %{tr(ho['kritik_daire_toplam_e_yuzde'], 3)} | Rt = {tr(ho['topraklama']['r_esdeger_ohm'])} ohm")
    print(f"Malzeme listesi: {csv_yol} ({len(plan['malzeme_listesi'])} kalem)")
    for u in plan["uyarilar"]:
        print(f"  UYARI: {u}")


if __name__ == "__main__":
    main()
