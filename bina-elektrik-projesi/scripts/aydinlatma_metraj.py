#!/usr/bin/env python3
"""
aydinlatma_metraj.py
bina_hesap_yerlesim.py tarafından kullanılan yardımcı hesaplar:
- Lümen yöntemiyle LED armatür sayısı ve gücü (oda oda aydınlatma hesabı)
- Çizilen sembol ve hatlardan malzeme listesi (metraj) ve CSV
- Proje dosyası kontrol listesi
"""

import csv
import math
from typing import Dict, List, Tuple

# ---------------------------------------------------------------------------
# Aydınlatma hesabı: Φ = E·A·d / η ,  k = a·b / (h·(a+b))
# ---------------------------------------------------------------------------
HEDEF_LUX = {"salon": 150, "oturma": 150, "mutfak": 300, "ebeveyn_yatak": 100, "yatak": 100, "banyo": 150, "wc": 100, "antre": 100,
             "koridor": 100, "balkon": 50, "depo": 100, "dukkan": 300, "sahanlik": 100}
CALISMA_DUZLEMI_M = {"salon": 0.85, "oturma": 0.85, "mutfak": 0.85, "ebeveyn_yatak": 0.85, "yatak": 0.85, "banyo": 0.85, "dukkan": 0.85}  # diğerleri döşeme
KIRLENME = 1.25
LED_LM_W = 120.0  # armatürden çıkan ışık akısı / güç
LED_W = [9, 12, 18, 24, 36, 48, 60]
# Tavana takılı, yayık ışıklı armatür; yansıtma tavan 0,80 / duvar 0,50 / zemin 0,30
VERIM = [(0.60, 0.24), (0.80, 0.31), (1.00, 0.36), (1.25, 0.41), (1.50, 0.45), (2.00, 0.51), (2.50, 0.56), (3.00, 0.59), (4.00, 0.63), (5.00, 0.66)]


def verim(k: float) -> float:
    if k <= VERIM[0][0]:
        return VERIM[0][1]
    for (k0, e0), (k1, e1) in zip(VERIM, VERIM[1:]):
        if k <= k1:
            return e0 + (e1 - e0) * (k - k0) / (k1 - k0)
    return VERIM[-1][1]


def oda_indeksi(en_m: float, boy_m: float, tip: str, net_h: float) -> float:
    return en_m * boy_m / ((net_h - CALISMA_DUZLEMI_M.get(tip, 0.0)) * (en_m + boy_m))


def armatur_sec(tip: str, en_cm: float, boy_cm: float, net_h: float, lux: float = 0.0, lm_w: float = LED_LM_W) -> dict:
    """Hedef aydınlığı sağlayan en az sayıda LED armatür ve güçleri."""
    a, b = en_cm / 100.0, boy_cm / 100.0
    E = float(lux or HEDEF_LUX.get(tip, 150))
    k = oda_indeksi(a, b, tip, net_h)
    eta = verim(k)
    aki = E * a * b * KIRLENME / eta
    n = max(1, math.ceil(aki / (LED_W[-1] * lm_w) - 1e-9))
    uzun, kisa = max(a, b), min(a, b)
    if uzun > 5.5 or (uzun > 4.5 and uzun / kisa > 2.2):
        n = max(n, math.ceil(uzun / 4.5))
    if n > 3:  # ızgaraya tamamla
        satir = max(1, round(math.sqrt(n * kisa / uzun)))
        n = satir * math.ceil(n / satir)
    else:
        satir = 1
    w = next(q for q in LED_W if q * lm_w * n >= aki - 1e-6)
    return {"n": n, "satir": satir, "guc_w": w, "lumen": round(w * lm_w), "hedef_lux": E, "k": round(k, 2), "verim": round(eta, 3), "gereken_lm": round(aki),
            "lux": round(n * w * lm_w * eta / (a * b * KIRLENME)), "alan_m2": round(a * b, 1), "w_m2": round(n * w / (a * b), 1)}


def armatur_noktalari(kutu: List[float], n: int, satir: int) -> List[List[float]]:
    x0, y0, x1, y1 = kutu
    sutun = n // satir
    yatay = (x1 - x0) >= (y1 - y0)
    nx, ny = (sutun, satir) if yatay else (satir, sutun)
    return [[round(x0 + (x1 - x0) * (i + 0.5) / nx, 1), round(y0 + (y1 - y0) * (j + 0.5) / ny, 1)] for j in range(ny) for i in range(nx)]


# ---------------------------------------------------------------------------
# Metraj
# ---------------------------------------------------------------------------
BLOK_AD = {
    "PRIZ_TOPRAKLI": ("Priz ve anahtar", "Topraklı priz 16 A, çocuk korumalı"), "PRIZ_ETANS": ("Priz ve anahtar", "Etanş priz 16 A (IP44, kapaklı)"),
    "PRIZ_OZEL": ("Priz ve anahtar", "Müstakil cihaz prizi 16 A"), "ANAHTAR_ADI": ("Priz ve anahtar", "Adi anahtar"),
    "ANAHTAR_KOMUTATOR": ("Priz ve anahtar", "Komütatör anahtar"), "ANAHTAR_VAVIYEN": ("Priz ve anahtar", "Vaviyen anahtar"),
    "BUAT": ("Boru ve buat", "Buat"), "ARMATUR_ACIL": ("Aydınlatma", "Acil aydınlatma armatürü, LED, kendinden akülü ≥60 dk"),
    "ARMATUR_ACIL_EXIT": ("Aydınlatma", "Acil yönlendirme armatürü (EXIT), LED, ≥60 dk"),
    "ZIL_BUTONU": ("Zayıf akım", "Daire zil butonu"), "DIAFON_UNITE": ("Zayıf akım", "Görüntülü diafon daire ünitesi"), "DIAFON_PANEL": ("Zayıf akım", "Görüntülü diafon dış panel"),
    "PRIZ_TV": ("Zayıf akım", "TV/uydu prizi"), "PRIZ_DATA": ("Zayıf akım", "Data/telefon prizi RJ45 CAT6"), "ZAYIF_KUTU": ("Zayıf akım", "Zayıf akım kutusu (ZAK / KDK / TT-TV)"),
    "YANGIN_DEDEKTOR": ("Yangın ihbar", "Optik duman dedektörü, adresli"), "ISI_DEDEKTOR": ("Yangın ihbar", "Isı dedektörü, adresli (mutfak)"),
    "YANGIN_BUTON": ("Yangın ihbar", "Yangın ihbar butonu, adresli"), "YANGIN_SIREN": ("Yangın ihbar", "Flaşörlü yangın sireni"), "YANGIN_PANEL": ("Yangın ihbar", "Adresli yangın ihbar paneli (akülü)"),
    "KAMERA": ("Kamera sistemi", "IP bullet kamera, dış ortam IP67, gece görüşlü, PoE"), "KAMERA_KAYIT": ("Kamera sistemi", "Kamera kayıt cihazı (NVR) + PoE switch + UPS, kabinli"),
    "ASANSOR_INTERKOM": ("Asansör", "Asansör interkom / alarm ünitesi"), "MOTOR": ("Pano ve koruma", "Hidrofor motor bağlantısı ve termik koruma"),
}
SAYILMAYAN = ("PANO_TALI", "PANO_ANA", "TOPRAKLAMA_KAZIK", "ESPOTANSIYEL_BARA")  # ayrı satırlarda sayılır
FIRE = 1.10  # kablo ve boru fire payı


def _uzun(noktalar) -> float:
    return sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(noktalar, noktalar[1:])) / 100.0


def malzeme_listesi(plan: dict) -> Tuple[List[dict], Dict[str, int]]:
    """Çizilen her sembolü ve hattı kat tekrarıyla sayar. (satırlar, blok sayıları) döner."""
    ho, byp = plan["hesap_ozeti"], plan["bina_yapisi"]
    say: Dict[str, int] = {}
    lamba: Dict[Tuple[str, float], int] = {}
    metre: Dict[Tuple[str, str], float] = {}
    adet: Dict[Tuple[str, str], float] = {}
    sira = ["Aydınlatma", "Priz ve anahtar", "Pano ve koruma", "Kablo", "Boru ve buat", "Topraklama", "Zayıf akım", "Yangın ihbar", "Kamera sistemi", "Asansör"]
    tr = lambda v: f"{v:g}".replace(".", ",")

    def sembol(q: dict, n: int):
        b = q["blok"]
        say[b] = say.get(b, 0) + n
        if b in SAYILMAYAN:
            return
        if b in ("ARMATUR_TAVAN", "ARMATUR_KOMUTATOR", "ARMATUR_ETANS", "ARMATUR_SENSORLU"):
            lamba[(b, q.get("guc_w", 0))] = lamba.get((b, q.get("guc_w", 0)), 0) + n
        else:
            adet[BLOK_AD[b]] = adet.get(BLOK_AD[b], 0) + n

    def kablo(ad: str, m: float, grup: str = "Kablo"):
        metre[(grup, ad)] = metre.get((grup, ad), 0.0) + m

    def ekle(grup: str, ad: str, n: float = 1):
        adet[(grup, ad)] = adet.get((grup, ad), 0) + n

    ZAYIF = {"tv": "RG6 U/4 koaksiyel kablo", "data": "CAT6 U/UTP kablo", "zil": "Diafon/zil kablosu (üretici tipi)", "diafon": "Diafon/zil kablosu (üretici tipi)", "yangin": "J-H(St)H FE180 2×2×0,8 yangın ihbar kablosu"}
    kat_yuk = byp["kat_yuksekligi_m"]
    for kat in plan["kat_planlari"]:
        n = len(kat["kat_numaralari"])
        for q in kat["ortak_semboller"] + kat["ortak_zayif"]:
            sembol(q, n)
        for h in kat["zayif_cekirdek_hatlar"]:
            m = (_uzun(h["noktalar"]) + 1.5) * n
            if h["tur"] == "kamera":
                kablo("CAT6 F/UTP dış ortam kablosu (kamera, PoE)", m, "Kamera sistemi")
            elif h["tur"] == "yangin":
                kablo(ZAYIF["yangin"], m)
            elif h["tur"] == "asansor_zayif":
                kablo("Asansör interkom/alarm kablosu 4×2×0,5", m, "Asansör")
        for b in kat["birimler"]:
            for q in b["semboller"] + [dict(z, blok="BUAT") for z in b["buatlar"]] + b["zayif_elemanlar"]:
                sembol(q, n)
            for h in b["hatlar"]:
                if h["tur"] == "ayd_anahtar":
                    kablo("H07V-U (NYA) 1,5 mm² bakır iletken (sorti, 3 damar toplam)", (_uzun(h["noktalar"]) + 1.5) * 3 * n)
            for h in b["zayif_hatlar"]:
                kablo(ZAYIF.get(h["tur"], ZAYIF["diafon"]), (_uzun(h["noktalar"]) + (0.3 if h["tur"] == "yangin" else 1.5)) * n)
    for q in plan["bodrum_plan"]["semboller"] + plan["bodrum_plan"]["zayif_semboller"]:
        sembol(q, 1)

    # Daire panoları, kolonlar, zayıf akım düşey hatları
    boru = 0.0
    for d in plan["daireler"]:
        st = plan["sablon_tesisatlari"][d["sablon_id"]]
        ekle("Pano ve koruma", f"Daire tali panosu (DT), {len(st['linyeler'])} linyeli, {d['faz_sayisi']} fazlı")
        ekle("Pano ve koruma", f"Elektronik sayaç, {d['faz_sayisi']} fazlı")
        ekle("Pano ve koruma", f"Otomatik sigorta {'3P' if d['faz_sayisi'] == 3 else '1P+N'} C{d['ana_sigorta_a']} (kolon başı ve DT girişi)", 2)
        ekle("Pano ve koruma", f"Kaçak akım koruma {d['kaks']}")
        ekle("Pano ve koruma", "Otomatik sigorta 1P B16 (priz ve cihaz)", sum(1 for l in st["linyeler"] if l["tip"] == "B" and l["sigorta"] == 16))
        ekle("Pano ve koruma", "Otomatik sigorta 1P B10 (aydınlatma)", sum(1 for l in st["linyeler"] if l["sigorta"] == 10))
        for l in st["linyeler"]:
            if l["sigorta"] not in (10, 16):
                ekle("Pano ve koruma", f"Otomatik sigorta 1P {l['tip']}{l['sigorta']}")
            kablo(f"H07V-U (NYA) {tr(l['kesit'])} mm² bakır iletken (3 damar toplam)", l["uzunluk_m"] * 3)
            boru += l["uzunluk_m"]
        kablo(f"NYM {5 if d['faz_sayisi'] == 3 else 3}×{tr(d['kolon_kesit'])} mm² kolon hattı", d["kolon_uzunluk_m"])
        dusey = abs(d["kat_no"]) * kat_yuk + d["yatay_m"] + 3.0
        for ad in ("tv", "data", "diafon"):
            kablo(ZAYIF[ad], dusey)
    for l in ho["mp_linyeler"]:
        faz3 = l["tur"] == "motor" and ho["hidrofor"] and ho["hidrofor"]["faz"] == 3
        kablo(f"NYM {5 if faz3 else 3}×{tr(l['kesit'])} mm² (müşterek alan)", l["uzunluk_m"])
        boru += l["uzunluk_m"]
        ekle("Pano ve koruma", f"Otomatik sigorta {'3P' if faz3 else '1P'} {l['tip']}{l['sigorta']} (müşterek)")
    kablo(ZAYIF["yangin"], (max(max(k["kat_numaralari"]) for k in plan["kat_planlari"]) + 1) * kat_yuk * 2)
    ekle("Pano ve koruma", f"Ana sayaç panosu (ASP), {ho['toplam_bagimsiz_bolum'] + 1 + (1 if ho['asansor'] else 0)} sayaçlı, sac")
    ekle("Pano ve koruma", "Müşterek pano (MP)")
    ekle("Pano ve koruma", "Elektronik sayaç, 3 fazlı", 1 + (1 if ho["asansor"] and ho["asansor"]["faz"] == 3 else 0))
    ekle("Pano ve koruma", f"Otomatik sigorta 3P C{ho['mp']['ana_sigorta_a']} (MP kolonu)")
    ekle("Pano ve koruma", f"Kaçak akım koruma {ho['mp']['kaks']}")
    ekle("Pano ve koruma", f"Ana kesici {ho['asp_ana_kesici_a']} A {ho['asp_kesici_tipi']} (yapı bağlantı kutusu ve ASP girişi)", 2)
    ekle("Pano ve koruma", f"Yangın koruma {ho['asp_kaks']}")
    ekle("Pano ve koruma", f"Parafudr {ho['parafudr']['tip']}, {ho['parafudr']['deger']}")
    kablo(f"{ho['ana_kablo_metni']} ana besleme", ho["kofra_mesafesi_m"] + 3.0)
    kablo(f"NYM 5×{tr(ho['mp']['kesit'])} mm² (MP kolonu)", 5.0)
    if ho["asansor"]:
        a = ho["asansor"]
        kablo(f"NYY {5 if a['faz'] == 3 else 3}×{tr(a['kesit'])} mm² asansör kolonu", a["uzunluk_m"])
        ekle("Pano ve koruma", f"Otomatik sigorta {'3P' if a['faz'] == 3 else '1P+N'} C{a['sigorta_a']} (asansör kolonu, ASP)")
        ekle("Asansör", f"Asansör panosu (AP), {tr(a['guc_w'] / 1000.0)} kW, ana şalter ve C{a['sigorta_a']} koruma")
    tp = ho["topraklama"]
    kablo(f"{tp['serit_malzeme']}", tp["serit_boyu_m"], "Topraklama")
    ekle("Topraklama", tp["cubuk_malzeme"], tp["cubuk_sayisi"])
    ekle("Topraklama", "Ana eşpotansiyel bara (AEB)")
    kablo("20–25 mm çaplı halojensiz/PVC tesisat borusu (kuvvetli akım)", boru, "Boru ve buat")
    zayif_m = sum(v for (g, ad), v in metre.items() if ad in ZAYIF.values())
    kablo("18–25 mm çaplı PVC tesisat borusu (zayıf akım, ayrı)", zayif_m / FIRE * 0.6, "Boru ve buat")

    AD = {"ARMATUR_TAVAN": "LED tavan armatürü", "ARMATUR_KOMUTATOR": "LED avize (çift devre)", "ARMATUR_ETANS": "LED etanş armatür IP44", "ARMATUR_SENSORLU": "LED sensörlü sahanlık armatürü"}
    satir = [{"grup": "Aydınlatma", "malzeme": f"{AD[b]} {w:g} W, {w * ho['led_lm_w']:.0f} lm, 4000 K", "birim": "adet", "miktar": n} for (b, w), n in lamba.items()]
    satir += [{"grup": g, "malzeme": ad, "birim": "adet", "miktar": int(n)} for (g, ad), n in adet.items() if n]
    satir += [{"grup": g, "malzeme": ad, "birim": "m", "miktar": int(math.ceil(m * FIRE / 5.0) * 5)} for (g, ad), m in metre.items() if m > 0]
    satir.sort(key=lambda s: (sira.index(s["grup"]), s["birim"] == "m", s["malzeme"]))
    for i, s in enumerate(satir):
        s["sira"] = i + 1
    return satir, say


def malzeme_csv_yaz(satirlar: List[dict], yol: str) -> None:
    """Excel'in Türkçe ayarında doğrudan açılan CSV; fiyat sütunları kullanıcı için boştur."""
    with open(yol, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Sıra", "Grup", "Malzeme", "Birim", "Miktar", "Birim fiyat (TL)", "Tutar (TL)"])
        for s in satirlar:
            w.writerow([s["sira"], s["grup"], s["malzeme"], s["birim"], s["miktar"], "", ""])


# ---------------------------------------------------------------------------
# Proje dosyası kontrol listesi
# ---------------------------------------------------------------------------
def dosya_kontrol_listesi(plan: dict) -> List[List[str]]:
    asansor = plan["bina_yapisi"]["asansor_var"]
    hazir, siz = "Hazır (taslak)", "SİZ TAMAMLAYIN"
    liste = [
        ["Kapak, proje özeti, sembol listesi", hazir, "Müellif ve adres bilgilerini kontrol edin"],
        ["Vaziyet planı", hazir, "Gerçek parsel ölçüsü ve çap/aplikasyon belgesiyle güncelleyin"],
        ["Temel topraklama planı ve hesabı", hazir, "Toprak özdirenci ölçümüyle doğrulanır"],
        ["Kat planları: kuvvetli ve zayıf akım, yangın ihbar, kamera", hazir, "Onaylı mimari projeyle karşılaştırın"],
        ["Yükleme cetvelleri, gerilim düşümü, kısa devre", hazir, "Şebeke değerlerini dağıtım şirketinden alın"],
        ["Aydınlatma hesabı (LED)", hazir, "Seçilen armatürün katalog verim tablosuyla doğrulayın"],
        ["Kuvvetli ve zayıf akım kolon şemaları", hazir, "-"],
        ["Malzeme listesi (metraj)", hazir, "Birim fiyatlar boş; güncel fiyat listesiyle doldurun"],
        ["Hesap raporu", hazir, "Yazdırıp dosyaya ekleyin"],
    ]
    if asansor:
        liste.insert(7, ["Asansör pano ve zayıf akım şeması", hazir, "Uygulama projesini yetkili asansör firması hazırlar"])
    liste += [
        ["Onaylı mimari proje", siz, "Mimar"],
        ["İmar durumu / yapı ruhsatı bilgileri", siz, "Belediye / ilgili idare"],
        ["Enerji müsaadesi (bağlantı görüşü)", siz, "Elektrik dağıtım şirketi"],
        ["Proje müellifinin imzası ve SMM belgesi", siz, "Yetkili elektrik mühendisi"],
        ["Dilekçe, taahhütname ve başvuru formları", siz, "Kuruma göre değişir; listeyi teslim edeceğiniz yerden alın"],
    ]
    return liste
