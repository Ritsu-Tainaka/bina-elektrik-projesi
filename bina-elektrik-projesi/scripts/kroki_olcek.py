#!/usr/bin/env python3
"""
kroki_olcek.py
Kroki resimlerine piksel koordinat ızgarası bindirir ve bina.json içindeki
tekli veya çoklu kroki şablonlarını ölçekleyip geometrik olarak doğrular.

Kullanım:
  python3 kroki_olcek.py izgara <girdi_resmi> <cikti_izgara.png> [--adim 100]
  python3 kroki_olcek.py duzelt <foto> <cikti.png> --koseler x,y x,y x,y x,y --en 10 --boy 9
  python3 kroki_olcek.py dogrula <bina.json> <bina_olculu.json> <dogrulama_dizini>
"""

import argparse
import copy
import json
import math
import os
import sys
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def font_yukle(boyut: int):
    adaylar = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial.ttf",
    ]
    for yol in adaylar:
        if os.path.exists(yol):
            return ImageFont.truetype(yol, boyut)
    return ImageFont.load_default(boyut)


CEKIRDEK_KUTULARI = ("kutu", "merdiven", "asansor", "saft", "hidrofor")


def izgara_ciz(girdi_resmi: str, cikti_png: str, adim: int = 100) -> None:
    if not os.path.exists(girdi_resmi):
        print(f"HATA: Kroki resmi bulunamadı: {girdi_resmi}", file=sys.stderr)
        sys.exit(1)

    kaynak = Image.open(girdi_resmi).convert("RGBA")
    w, h = kaynak.size
    marj_sol, marj_ust, marj_sag, marj_alt = 68, 44, 34, 34
    tuval = Image.new("RGBA", (w + marj_sol + marj_sag, h + marj_ust + marj_alt), (248, 250, 252, 255))
    tuval.paste(kaynak, (marj_sol, marj_ust))

    katman = Image.new("RGBA", tuval.size, (0, 0, 0, 0))
    ciz = ImageDraw.Draw(katman)
    font = font_yukle(13)
    font_kucuk = font_yukle(10)
    ara = max(25, adim // 2)

    for x in range(0, w + 1, ara):
        ana = (x % adim == 0)
        renk = (220, 38, 38, 175) if ana else (59, 130, 246, 85)
        kalinlik = 2 if ana else 1
        gx = marj_sol + x
        ciz.line([(gx, marj_ust), (gx, marj_ust + h)], fill=renk, width=kalinlik)
        if ana:
            ciz.text((gx - 12, 12), str(x), fill=(15, 23, 42, 255), font=font)
            ciz.text((gx - 12, marj_ust + h + 8), str(x), fill=(71, 85, 105, 255), font=font_kucuk)

    for y in range(0, h + 1, ara):
        ana = (y % adim == 0)
        renk = (220, 38, 38, 175) if ana else (59, 130, 246, 85)
        kalinlik = 2 if ana else 1
        gy = marj_ust + y
        ciz.line([(marj_sol, gy), (marj_sol + w, gy)], fill=renk, width=kalinlik)
        if ana:
            ciz.text((8, gy - 8), str(y), fill=(15, 23, 42, 255), font=font)
            ciz.text((marj_sol + w + 5, gy - 6), str(y), fill=(71, 85, 105, 255), font=font_kucuk)

    ciz.rectangle([marj_sol, marj_ust, marj_sol + w, marj_ust + h], outline=(15, 23, 42, 255), width=2)
    sonuc = Image.alpha_composite(tuval, katman).convert("RGB")
    os.makedirs(os.path.dirname(os.path.abspath(cikti_png)), exist_ok=True)
    sonuc.save(cikti_png)
    print(f"Izgara görseli oluşturuldu: {cikti_png} ({w}x{h} px, adım={adim} px)")


def fotograf_duzelt(girdi_resmi: str, cikti_png: str, koseler: List[List[float]], en_m: float, boy_m: float) -> None:
    """
    Yamuk ya da açılı çekilmiş kroki fotoğrafını tam karşıdan görünüme çevirir.
    koseler: planın DIŞ dikdörtgeninin sol üst, sağ üst, sağ alt, sol alt köşesi (piksel); en_m × boy_m gerçek ölçüsü.
    """
    img = Image.open(girdi_resmi).convert("RGB")
    olc = 1800.0 / max(en_m, boy_m)
    w, h, pay = en_m * olc, boy_m * olc, 260
    hedef = [(pay, pay), (pay + w, pay), (pay + w, pay + h), (pay, pay + h)]
    A, b = [], []
    for (x, y), (u, v) in zip(hedef, koseler):  # çıktı pikseli -> fotoğraf pikseli
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    k = np.linalg.solve(np.array(A, float), np.array(b, float))
    boyut = (int(w) + 2 * pay, int(h) + 2 * pay)
    os.makedirs(os.path.dirname(os.path.abspath(cikti_png)), exist_ok=True)
    img.transform(boyut, Image.Transform.PERSPECTIVE, tuple(k), Image.Resampling.BICUBIC, fillcolor=(255, 255, 255)).save(cikti_png)
    print(f"Fotoğraf düzeltildi: {cikti_png} ({boyut[0]}x{boyut[1]} px, 1 m = {olc:.1f} px, planın sol üst köşesi {pay},{pay})")


def duvar_araligi(kutu: List[float], duvar: str) -> Tuple[float, float]:
    x0, y0, x1, y1 = kutu
    if duvar in ("alt", "ust"):
        return (x0, x1)
    return (y0, y1)


def parcali(xp: List[float], fp: List[float], egim: float) -> Callable[[float], float]:
    """Düğümler arasında doğrusal, dışında sabit eğimli dönüşüm."""
    def f(v: float) -> float:
        if v <= xp[0]:
            return fp[0] + (v - xp[0]) * egim
        if v >= xp[-1]:
            return fp[-1] + (v - xp[-1]) * egim
        return float(np.interp(v, xp, fp))
    return f


def yazili_olculer(s: dict) -> List[tuple]:
    """(ad, kutu_px, [en, boy]) — krokide odanın içine yazılmış ölçüler."""
    cek = s.get("cekirdek") or {}
    adlar = {"kutu": "Çekirdek", "merdiven": "Merdiven", "asansor": "Asansör", "saft": "Şaft", "hidrofor": "Hidrofor"}
    return [(o.get("ad", o["id"]), o["kutu"], o["yazili_cm"]) for o in s["odalar"] if o.get("yazili_cm")] + [
        (adlar[a], cek[a], v) for a, v in (cek.get("yazili_cm") or {}).items() if cek.get(a)]


def ayni_kroki_gruplari(data: dict) -> List[List[str]]:
    """Aynı kat krokisinde yan yana duran daireler (yerlesim='kroki'); tek ölçekle ve tek başlangıçla oturtulur."""
    sablonlar = data.get("kroki_sablonlari", {})
    gruplar: List[set] = []
    for k in data.get("katlar") or []:
        if k.get("yerlesim") != "kroki":
            continue
        resimler: Dict[str, set] = {}
        for b in k.get("birimler") or []:
            s = sablonlar.get(b.get("sablon_id"))
            if s and s.get("birim", "cm").lower() == "piksel":
                resimler.setdefault(s.get("kroki_resmi") or "", set()).add(b["sablon_id"])
        for yeni in resimler.values():
            for g in [g for g in gruplar if g & yeni]:
                gruplar.remove(g)
                yeni |= g
            gruplar.append(yeni)
    return [[sid for sid in sablonlar if sid in g] for g in gruplar if len(g) > 1]


def yaziya_oturt(grup: List[dict], yazili: List[tuple], yuk_px: float) -> Tuple[float, tuple, List[str], List[str]]:
    """
    Duvar çizgilerini, krokide YAZAN ölçülere en iyi uyacak yere oturtur (ağırlıklı en küçük kareler).
    Çizimle açıkça tutmayan yazı hesaba katılmaz ve bildirilir; ortak duvarlar ortak kalır.
    Döner: ölçek (cm/px), (fx, fy, ters_fx, ters_fy), karşılaştırma satırları, notlar.
    """
    ters = lambda k: [min(k[0], k[2]), yuk_px - max(k[1], k[3]), max(k[0], k[2]), yuk_px - min(k[1], k[3])]
    kayit = [(ad, ters(k), [float(v) for v in y_]) for ad, k, y_ in yazili]
    oran = lambda q: [q[2][0] / (q[1][2] - q[1][0]), q[2][1] / (q[1][3] - q[1][1])]
    olcek = float(np.median([r for q in kayit for r in oran(q)]))
    notlar, satirlar = [], []
    fark = lambda k, y_: sum(abs(math.log(v / ((k[i + 2] - k[i]) * olcek))) for i, v in enumerate(y_))
    for i, (ad, k, y_) in enumerate(kayit):  # "boy × en" sırasıyla yazılmış olabilir
        if fark(k, y_[::-1]) < fark(k, y_) - 0.10:
            kayit[i] = (ad, k, y_[::-1])
    olcek = float(np.median([r for q in kayit for r in oran(q)]))
    tum = [ters(o["kutu"]) for s in grup for o in s["odalar"]]
    tum += [ters(c[a]) for c in (s.get("cekirdek") or {} for s in grup) for a in CEKIRDEK_KUTULARI if c.get(a) and a != "saft"]
    donusum, sonuc = [], {}
    for e in (0, 1):
        cizgi: List[List[float]] = []
        for v in sorted({v for k in tum for v in (k[e], k[e + 2])}):
            if cizgi and (v - cizgi[-1][-1]) * olcek < 8.0:
                cizgi[-1].append(v)
            else:
                cizgi.append([v])
        px = [sum(c) / len(c) for c in cizgi]
        no = lambda v: next(i for i, c in enumerate(cizgi) if v in c)
        A, b = [], []
        for i in range(1, len(px)):  # yazı yoksa çizim geçerli
            r = [0.0] * len(px)
            r[i], r[i - 1] = 0.15, -0.15
            A.append(r)
            b.append(0.15 * (px[i] - px[i - 1]) * olcek)
        A.append([1.0] + [0.0] * (len(px) - 1))
        b.append(0.0)
        for ad, k, y_ in kayit:
            i, j = no(k[e]), no(k[e + 2])
            sapma = abs(y_[e] - (px[j] - px[i]) * olcek)
            kopuk = sapma > max(25.0, 0.15 * y_[e])
            sonuc[(ad, e, tuple(k))] = (i, j, y_[e], kopuk)
            if not kopuk:
                w = 1.0 / math.sqrt(1.0 + (sapma / 10.0) ** 2)
                r = [0.0] * len(px)
                r[j], r[i] = w, -w
                A.append(r)
                b.append(w * y_[e])
        cm = [round(float(v)) for v in np.linalg.lstsq(np.array(A), np.array(b), rcond=None)[0]]
        if any(q - p < 5 for p, q in zip(cm, cm[1:])):
            notlar.append("Yazan ölçüler birbiriyle çelişiyor; bu yönde çizimin kendi oranı kullanıldı.")
            cm = [round((v - px[0]) * olcek) for v in px]
        donusum.append((px, cm))
        for anahtar in [q for q in sonuc if q[1] == e]:
            i, j, yaz, kopuk = sonuc[anahtar]
            sonuc[anahtar] = (yaz, cm[j] - cm[i], kopuk)
    for ad, k, _ in kayit:
        (y0, c0, k0), (y1, c1, k1) = sonuc[(ad, 0, tuple(k))], sonuc[(ad, 1, tuple(k))]
        satirlar.append(f"{ad:<20} yazan {y0 / 100:.2f} × {y1 / 100:.2f} m -> planda {c0 / 100:.2f} × {c1 / 100:.2f} m")
        for yon, yaz, cik, kopuk in (("eni", y0, c0, k0), ("boyu", y1, c1, k1)):
            if kopuk:
                notlar.append(f"{ad} {yon} krokide {yaz / 100:.2f} m yazıyor ama çizim {cik / 100:.2f} m gösteriyor; çizim esas alındı.")
            elif abs(cik - yaz) >= 10.0:
                notlar.append(f"{ad} {yon} krokide {yaz / 100:.2f} m yazıyor; öteki ölçülerle tutmadığı için planda {cik / 100:.2f} m oldu.")
    (px, cx), (py, cy) = donusum
    fx, fy = parcali(px, cx, olcek), parcali(py, cy, olcek)
    return olcek, (fx, lambda v: fy(yuk_px - v), parcali(cx, px, 1.0 / olcek), lambda v: yuk_px - parcali(cy, py, 1.0 / olcek)(v)), satirlar, notlar


def duvar_onu(kutu: List[float], a: dict, derinlik: float) -> List[float]:
    """Çekirdek duvarındaki açıklığın İÇ tarafında boş kalması gereken alan."""
    x0, y0, x1, y1 = kutu
    g, m = float(a["genislik_cm"]) / 2.0, float(a["merkez_cm"])
    return {"alt": [m - g, y0, m + g, y0 + derinlik], "ust": [m - g, y1 - derinlik, m + g, y1],
            "sol": [x0, m - g, x0 + derinlik, m + g], "sag": [x1 - derinlik, m - g, x1, m + g]}[a["duvar"]]


def asansoru_bitistir(cek: dict) -> Optional[str]:
    """Çekirdek kutusunun dışındaki asansörü ortak duvara oturtur, kapısını yazar. Hata metni ya da None döner."""
    k, a = cek["kutu"], cek["asansor"]
    ort = (min(k[2], a[2]) - max(k[0], a[0]), min(k[3], a[3]) - max(k[1], a[1]))
    yan = {"alt": (abs(a[3] - k[1]), 0), "ust": (abs(a[1] - k[3]), 0), "sol": (abs(a[2] - k[0]), 1), "sag": (abs(a[0] - k[2]), 1)}
    duvar = min((d for d in yan if ort[yan[d][1]] >= 80.0), key=lambda d: yan[d][0], default=None)
    if duvar is None or yan[duvar][0] > 35.0:
        return "asansör ne çekirdek kutusunun içinde ne de duvarına bitişik"
    i, j, v = {"alt": (3, 1, k[1]), "ust": (1, 3, k[3]), "sol": (2, 0, k[0]), "sag": (0, 2, k[2])}[duvar]
    a[i] = v
    e = yan[duvar][1]
    lo, hi = max(k[e], a[e]), min(k[e + 2], a[e + 2])
    cek["asansor_kapi"] = {"duvar": duvar, "merkez_cm": round((lo + hi) / 2.0, 1), "genislik_cm": round(min(90.0, hi - lo - 30.0), 1)}
    return None


def saft_sec(cek: dict, giris: Optional[dict], oda_kutu: Optional[List[float]]) -> Optional[List[float]]:
    """Krokide şaft yoksa: kapı, merdiven, asansör ve pencere önü dışında, daire kapısına en yakın duvar dibi."""
    x0, y0, x1, y1 = cek["kutu"]
    yasak = [cek[a] for a in ("merdiven", "asansor", "hidrofor") if cek.get(a)]
    yasak += [duvar_onu(cek["kutu"], cek[a], 100.0) for a in ("bina_girisi", "asansor_kapi") if cek.get(a)]
    yasak += [duvar_onu(cek["kutu"], p, 40.0) for p in cek.get("pencereler", [])]
    if cek.get("asansor_ic_kapi"):  # kuyunun kendi kapısı: önü kuyunun dışında
        a, k = cek["asansor"], cek["asansor_ic_kapi"]
        g, m = k["genislik_cm"] / 2.0, k["merkez_cm"]
        yasak.append({"alt": [m - g, a[1] - 100.0, m + g, a[1]], "ust": [m - g, a[3], m + g, a[3] + 100.0],
                      "sol": [a[0] - 100.0, m - g, a[0], m + g], "sag": [a[2], m - g, a[2] + 100.0, m + g]}[k["duvar"]])
    hedef = [(x0 + x1) / 2.0, (y0 + y1) / 2.0]
    if giris and oda_kutu:
        ters = {"sag": "sol", "sol": "sag", "ust": "alt", "alt": "ust"}[giris["duvar"]]
        g = duvar_onu(cek["kutu"], dict(giris, duvar=ters), 100.0)
        hedef = [(g[0] + g[2]) / 2.0, (g[1] + g[3]) / 2.0]
        ax, ay = lambda k: [x0 + x1 - k[2], k[1], x0 + x1 - k[0], k[3]], lambda k: [k[0], y0 + y1 - k[3], k[2], y0 + y1 - k[1]]
        yasak += [g, ax(g), ay(g), ax(ay(g))]  # aynalanan dairelerin kapıları da boş kalsın
    en_iyi = None
    for w, h, sabit in ((60.0, 30.0, "y"), (30.0, 60.0, "x")):
        for i in range(int((x1 - x0 - w) // 5) + 1):
            for j in range(int((y1 - y0 - h) // 5) + 1):
                x, yy = x0 + 5.0 * i, y0 + 5.0 * j
                if (sabit == "y" and yy > y0 and yy + h < y1 - 5.0) or (sabit == "x" and x > x0 and x + w < x1 - 5.0):
                    continue  # duvara dayalı olsun
                x, yy = (x1 - w if sabit == "x" and x > x0 else x), (y1 - h if sabit == "y" and yy > y0 else yy)
                q = [x, yy, x + w, yy + h]
                if any(min(q[2], z[2]) - max(q[0], z[0]) > -8 and min(q[3], z[3]) - max(q[1], z[1]) > -8 for z in yasak):
                    continue
                skor = abs(x + w / 2 - hedef[0]) + abs(yy + h / 2 - hedef[1])
                if en_iyi is None or skor < en_iyi[0]:
                    en_iyi = (skor, [round(v, 1) for v in q])
    return en_iyi[1] if en_iyi else None


def ortak_kapi(kutu: List[float], komsu: List[float], k: dict) -> bool:
    """Komşu odaya yazılmış kapı bu odanın duvarında mı (ör. salona açılan balkon kapısı)?"""
    e = 0 if k["duvar"] in ("alt", "ust") else 1
    duvar = {"alt": komsu[1], "ust": komsu[3], "sol": komsu[0], "sag": komsu[2]}[k["duvar"]]
    karsi = {"alt": kutu[3], "ust": kutu[1], "sol": kutu[2], "sag": kutu[0]}[k["duvar"]]
    return abs(duvar - karsi) < 8.0 and kutu[e] < float(k["merkez_cm"]) < kutu[e + 2]


def sablon_normalize(
    sablon_id: str,
    sablon: dict,
    bina_dizini: str,
    dogrulama_dizini: str,
    grup: Optional[List[dict]] = None,
) -> Tuple[dict, List[str], List[str]]:
    """grup: aynı krokideki öteki dairelerle birlikte bu şablon (ham hâliyle, sıralı)."""
    grup = grup or [sablon]
    hatalar: List[str] = []
    uyarilar: List[str] = []
    s = copy.deepcopy(sablon)
    birim = s.get("birim", "cm").lower()

    if not s.get("odalar"):
        hatalar.append(f"[{sablon_id}] 'odalar' listesi boş.")
        return s, hatalar, uyarilar

    olcek = 1.0
    kroki_yolu = s.get("kroki_resmi")
    if kroki_yolu and not os.path.isabs(kroki_yolu):
        aday = os.path.join(bina_dizini, kroki_yolu)
        if os.path.exists(aday):
            kroki_yolu = aday

    if birim == "piksel":
        ref = s.get("referans_olcu") or next((g["referans_olcu"] for g in grup if g.get("referans_olcu")), None)
        yazili = [(f"{g.get('aciklama') or i + 1}: {ad}" if len(grup) > 1 else ad, k, y) for i, g in enumerate(grup) for ad, k, y in yazili_olculer(g)]
        if yazili:
            pass
        elif not ref or "p1" not in ref or "p2" not in ref or "gercek_cm" not in ref:
            hatalar.append(f"[{sablon_id}] birim='piksel' için odalara 'yazili_cm' ya da 'referans_olcu' (p1, p2, gercek_cm) gerekir.")
            return s, hatalar, uyarilar
        if ref:
            piksel_mesafe = math.hypot(ref["p2"][0] - ref["p1"][0], ref["p2"][1] - ref["p1"][1])
            if piksel_mesafe <= 1e-6:
                hatalar.append(f"[{sablon_id}] referans_olcu p1 ve p2 aynı nokta olamaz.")
                return s, hatalar, uyarilar
            olcek = ref_olcek = float(ref["gercek_cm"]) / piksel_mesafe
        resim_yukseklik_px = None
        if kroki_yolu and os.path.exists(kroki_yolu):
            resim_yukseklik_px = Image.open(kroki_yolu).size[1]
        else:
            resim_yukseklik_px = max(max(o["kutu"][1], o["kutu"][3]) for g in grup for o in g["odalar"])

        fx, fy = (lambda v: v * olcek), (lambda v: (resim_yukseklik_px - v) * olcek)
        if yazili:
            olcek, (fx, fy, *ters), s["olcu_raporu"], s["olcu_notlari"] = yaziya_oturt(grup, yazili, resim_yukseklik_px)
            if grup[0] is not sablon:  # ortak sonuç bir kez bildirilir
                s["olcu_raporu"], s["olcu_notlari"] = [], []
            uyarilar += [f"[{sablon_id}] {n}" for n in s["olcu_notlari"]]
            if ref and abs(ref_olcek / olcek - 1.0) > 0.10:
                uyarilar.append(f"[{sablon_id}] referans_olcu ile yazan oda ölçüleri %{abs(ref_olcek / olcek - 1.0) * 100:.0f} farklı; oda ölçüleri esas alındı.")

        ham_odalar = copy.deepcopy(s["odalar"])
        for oda in s["odalar"]:
            x0, y0, x1, y1 = oda["kutu"]
            nx0, nx1 = sorted([fx(x0), fx(x1)])
            ny0, ny1 = sorted([fy(y0), fy(y1)])
            oda["kutu"] = [round(nx0, 1), round(ny0, 1), round(nx1, 1), round(ny1, 1)]

        def kapi_cevir(k: dict, orig_oda_id: str = None) -> dict:
            kk = copy.deepcopy(k)
            # Duvar adı üst/alt için pikselde de aynı anlamdadır (resim üst = CAD üst).
            if "genislik_cm" not in kk and "genislik_px" in kk:
                kk["genislik_cm"] = round(float(kk.pop("genislik_px")) * olcek, 1)
            elif "genislik_cm" not in kk:
                kk["genislik_cm"] = 90.0

            if "merkez_px" in kk:
                mp = float(kk.pop("merkez_px"))
                if kk["duvar"] in ("alt", "ust"):
                    kk["merkez_cm"] = round(fx(mp), 1)
                else:
                    kk["merkez_cm"] = round(fy(mp), 1)
            elif "merkez_cm" in kk:
                kk["merkez_cm"] = float(kk["merkez_cm"])
            else:
                if orig_oda_id:
                    for ho in ham_odalar:
                        if ho["id"] == orig_oda_id:
                            x0, y0, x1, y1 = ho["kutu"]
                            if kk["duvar"] in ("alt", "ust"):
                                kk["merkez_cm"] = round(fx((x0 + x1) / 2.0), 1)
                            else:
                                kk["merkez_cm"] = round(fy((y0 + y1) / 2.0), 1)
                            break
            return kk

        cek = s.get("cekirdek")
        if cek:
            for ad in CEKIRDEK_KUTULARI:
                if cek.get(ad):
                    x0, y0, x1, y1 = cek[ad]
                    nx0, nx1 = sorted([fx(x0), fx(x1)])
                    ny0, ny1 = sorted([fy(y0), fy(y1)])
                    cek[ad] = [round(nx0, 1), round(ny0, 1), round(nx1, 1), round(ny1, 1)]
            if cek.get("bina_girisi"):
                cek["bina_girisi"] = kapi_cevir(cek["bina_girisi"])
            if cek.get("asansor_kapi"):
                cek["asansor_kapi"] = kapi_cevir(cek["asansor_kapi"])
            cek["pencereler"] = [kapi_cevir(p) for p in cek.get("pencereler", [])]

        if "giris_kapisi" in s and s["giris_kapisi"]:
            s["giris_kapisi"] = kapi_cevir(s["giris_kapisi"], s["giris_kapisi"].get("oda"))
        s["kapilar"] = [kapi_cevir(k, k.get("oda")) for k in s.get("kapilar", [])]
        s["pencereler"] = [kapi_cevir(p, p.get("oda")) for p in s.get("pencereler", [])]
    else:
        ham_odalar = None
        if "giris_kapisi" in s and s["giris_kapisi"]:
            s["giris_kapisi"].setdefault("genislik_cm", 100.0)
        for k in s.get("kapilar", []):
            k.setdefault("genislik_cm", 90.0)
        for p in s.get("pencereler", []):
            p.setdefault("genislik_cm", 150.0)

    # Sol-alt köşeyi (0, 0) noktasına hizala
    min_x = min(o["kutu"][0] for o in s["odalar"])
    min_y = min(o["kutu"][1] for o in s["odalar"])
    for oda in s["odalar"]:
        x0, y0, x1, y1 = oda["kutu"]
        oda["kutu"] = [round(x0 - min_x, 1), round(y0 - min_y, 1), round(x1 - min_x, 1), round(y1 - min_y, 1)]
        if x1 <= x0 or y1 <= y0:
            hatalar.append(f"[{sablon_id}] Oda kutusu geçersiz: {oda['id']} -> {oda['kutu']}")

    def kaydir_aciklik(a: dict):
        if a["duvar"] in ("alt", "ust"):
            a["merkez_cm"] = round(float(a["merkez_cm"]) - min_x, 1)
        else:
            a["merkez_cm"] = round(float(a["merkez_cm"]) - min_y, 1)

    if s.get("giris_kapisi"):
        kaydir_aciklik(s["giris_kapisi"])
    for k in s.get("kapilar", []):
        kaydir_aciklik(k)
    for p in s.get("pencereler", []):
        kaydir_aciklik(p)
    cek = s.get("cekirdek")
    if cek:
        for ad in CEKIRDEK_KUTULARI:
            if cek.get(ad):
                x0, y0, x1, y1 = cek[ad]
                cek[ad] = [round(x0 - min_x, 1), round(y0 - min_y, 1), round(x1 - min_x, 1), round(y1 - min_y, 1)]
        if cek.get("bina_girisi"):
            cek["bina_girisi"].setdefault("genislik_cm", 110.0)
            kaydir_aciklik(cek["bina_girisi"])
        if cek.get("asansor_kapi"):
            cek["asansor_kapi"].setdefault("genislik_cm", 90.0)
            kaydir_aciklik(cek["asansor_kapi"])
        for p in cek.get("pencereler", []):
            p.setdefault("genislik_cm", 100.0)
            kaydir_aciklik(p)

    # Piksel modunda orijinal merkez_cm zaten dönüşüm öncesi min_x/min_y ile hizalandı;
    # sınırları tekrar hesapla.
    max_x = max(o["kutu"][2] for o in s["odalar"])
    max_y = max(o["kutu"][3] for o in s["odalar"])
    s["sinirlar_cm"] = [0.0, 0.0, round(max_x, 1), round(max_y, 1)]
    s["birim"] = "cm"
    s["olcek_cm_px"] = round(olcek, 4)
    s["kaydirma_cm"] = [round(min_x, 1), round(min_y, 1)]  # aynı krokideki daireleri birlikte yerleştirmek için
    s.setdefault("bolum_turu", "konut")
    s.setdefault("aciklama", sablon_id)

    # Oda çakışma kontrolü (> 5 cm her iki eksende örtüşme)
    odalar = s["odalar"]
    oda_map: Dict[str, dict] = {o["id"]: o for o in odalar}
    for i in range(len(odalar)):
        for j in range(i + 1, len(odalar)):
            a = odalar[i]["kutu"]
            b = odalar[j]["kutu"]
            ox = min(a[2], b[2]) - max(a[0], b[0])
            oy = min(a[3], b[3]) - max(a[1], b[1])
            if ox > 5.0 and oy > 5.0:
                hatalar.append(
                    f"[{sablon_id}] Odalar iç içe geçiyor: {odalar[i]['id']} ve {odalar[j]['id']} "
                    f"(örtüşme: {ox:.1f} x {oy:.1f} cm)"
                )

    # Daire giriş kapısı kontrolü
    gk = s.get("giris_kapisi")
    if not gk:
        hatalar.append(f"[{sablon_id}] 'giris_kapisi' tanımlı değil.")
    else:
        g_oda = oda_map.get(gk.get("oda"))
        if g_oda is None and gk.get("oda"):
            uyarilar.append(f"[{sablon_id}] giris_kapisi.oda='{gk.get('oda')}' odalar içinde bulunamadı.")

        if g_oda is not None:
            gx0, gy0, gx1, gy1 = g_oda["kutu"]
            dis_mesafe = {"sol": gx0, "sag": max_x - gx1, "alt": gy0, "ust": max_y - gy1}[gk["duvar"]]
            if dis_mesafe > 20.0 and not s.get("cekirdek"):
                uyarilar.append(
                    f"[{sablon_id}] Daire giriş kapısı dış konturdan {dis_mesafe:.0f} cm içeride; "
                    f"çekirdeği krokiden 'cekirdek' alanıyla tanımlayın."
                )

    # Merdiven / asansör / şaft (çekirdek) krokiden okunduysa doğrula
    cek = s.get("cekirdek")
    if not cek and any(g.get("cekirdek") for g in grup):
        pass  # aynı krokideki komşu dairede tanımlı
    elif not cek:
        uyarilar.append(
            f"[{sablon_id}] Krokide 'cekirdek' (merdiven, asansör, şaft, bina girişi) tanımlanmamış; "
            f"ŞEMATİK çekirdek üretilecek ve paftada 'şematik' diye işaretlenecek."
        )
    else:
        if not cek.get("kutu") or not cek.get("merdiven"):
            hatalar.append(f"[{sablon_id}] 'cekirdek' için 'kutu' ve 'merdiven' zorunludur.")
        else:
            kx0, ky0, kx1, ky1 = cek["kutu"]
            a = cek.get("asansor")
            # Kapı yönü girilmişse: kuyu kutunun içindeyse kuyunun kendi duvarına, dışındaysa ortak duvara konur
            ic_kapi = cek.pop("asansor_kapi", None)
            if a and (a[0] < kx0 - 5 or a[1] < ky0 - 5 or a[2] > kx1 + 5 or a[3] > ky1 + 5):
                sorun = asansoru_bitistir(cek)
                if sorun:
                    hatalar.append(f"[{sablon_id}] {sorun}: {a}. Kutu yalnızca sahanlık ve merdiveni kapsamalı, asansör ona bitişik olmalı.")
                for o in odalar:
                    b = o["kutu"]
                    if min(a[2], b[2]) - max(a[0], b[0]) > 5 and min(a[3], b[3]) - max(a[1], b[1]) > 5:
                        hatalar.append(f"[{sablon_id}] Asansör '{o['id']}' odasıyla iç içe geçiyor.")
            elif a and ic_kapi:
                e = 0 if ic_kapi["duvar"] in ("alt", "ust") else 1
                g = min(float(ic_kapi["genislik_cm"]), a[e + 2] - a[e] - 20.0)
                cek["asansor_ic_kapi"] = {"duvar": ic_kapi["duvar"], "genislik_cm": round(g, 1),
                                          "merkez_cm": round(max(a[e] + g / 2.0 + 5.0, min(a[e + 2] - g / 2.0 - 5.0, float(ic_kapi["merkez_cm"]))), 1)}
            if not cek.get("saft"):
                cek["saft"] = saft_sec(cek, gk, oda_map.get((gk or {}).get("oda"), {}).get("kutu"))
                cek["saft_varsayim"] = True
                if cek["saft"]:
                    uyarilar.append(f"[{sablon_id}] Krokide elektrik şaftı yok; yeri VARSAYIMLA daire kapısının yanına kondu. Mimariyle kesinleştirin.")
                else:
                    hatalar.append(f"[{sablon_id}] Krokide elektrik şaftı yok ve çekirdekte 60×30 cm boş yer bulunamadı; 'cekirdek.saft' alanını girin.")
            for ad in ("merdiven", "asansor", "saft", "hidrofor"):
                if cek.get(ad) and not (ad == "asansor" and cek.get("asansor_kapi")):
                    x0, y0, x1, y1 = cek[ad]
                    if x0 < kx0 - 5 or y0 < ky0 - 5 or x1 > kx1 + 5 or y1 > ky1 + 5:
                        hatalar.append(f"[{sablon_id}] cekirdek.{ad} çekirdek kutusunun dışına taşıyor: {cek[ad]}")
            for i, a in enumerate(("merdiven", "asansor", "saft")):
                for b in ("merdiven", "asansor", "saft")[i + 1:]:
                    if cek.get(a) and cek.get(b):
                        ka, kb = cek[a], cek[b]
                        if min(ka[2], kb[2]) - max(ka[0], kb[0]) > 3 and min(ka[3], kb[3]) - max(ka[1], kb[1]) > 3:
                            hatalar.append(f"[{sablon_id}] cekirdek.{a} ile cekirdek.{b} iç içe geçiyor.")
            for o in odalar:
                a, b = o["kutu"], cek["kutu"]
                if min(a[2], b[2]) - max(a[0], b[0]) > 5 and min(a[3], b[3]) - max(a[1], b[1]) > 5:
                    hatalar.append(f"[{sablon_id}] Çekirdek kutusu '{o['id']}' odasıyla iç içe geçiyor.")
            if gk and oda_map.get(gk.get("oda")):
                ok = oda_map[gk["oda"]]["kutu"]
                duvar_k = {"sol": ok[0], "sag": ok[2], "alt": ok[1], "ust": ok[3]}[gk["duvar"]]
                cek_k = {"sol": kx1, "sag": kx0, "alt": ky1, "ust": ky0}[gk["duvar"]]
                if abs(duvar_k - cek_k) > 30.0:
                    hatalar.append(
                        f"[{sablon_id}] Daire giriş kapısı çekirdeğe açılmıyor "
                        f"(kapı duvarı {duvar_k:.0f} cm, çekirdek kenarı {cek_k:.0f} cm)."
                    )

    # Kapısı olmayan oda kontrolü
    kapili_odalar = {k["oda"] for k in s.get("kapilar", []) if "oda" in k}
    if gk and gk.get("oda"):
        kapili_odalar.add(gk["oda"])
    kapili_odalar |= {o["id"] for o in odalar if any(ortak_kapi(o["kutu"], oda_map[k["oda"]]["kutu"], k) for k in s.get("kapilar", []) if k.get("oda") in oda_map)}
    for oda in odalar:
        if oda["id"] not in kapili_odalar:
            if oda["tip"] in ("antre", "koridor", "dukkan"):
                continue
            uyarilar.append(f"[{sablon_id}] Kapısı tanımlanmamış oda: {oda['id']} ({oda['ad']})")

    # Kapı / pencere duvar aralığı kontrolü
    for k in s.get("kapilar", []):
        oda = oda_map.get(k["oda"])
        if not oda:
            hatalar.append(f"[{sablon_id}] Kapının oda kimliği bulunamadı: {k}")
            continue
        a0, a1 = duvar_araligi(oda["kutu"], k["duvar"])
        mc = k["merkez_cm"]
        if mc < a0 - 5 or mc > a1 + 5:
            uyarilar.append(
                f"[{sablon_id}] '{k['oda']}' kapı merkezi ({mc} cm), '{k['duvar']}' duvar aralığı "
                f"[{a0:.1f}, {a1:.1f}] dışında; otomatik duvar içine kırpılacaktır."
            )
            k["merkez_cm"] = round(max(a0 + k["genislik_cm"] * 0.5 + 10, min(a1 - k["genislik_cm"] * 0.5 - 10, mc)), 1)

    for p in s.get("pencereler", []):
        oda = oda_map.get(p["oda"])
        if not oda:
            hatalar.append(f"[{sablon_id}] Pencerenin oda kimliği bulunamadı: {p}")
            continue
        a0, a1 = duvar_araligi(oda["kutu"], p["duvar"])
        mc = p["merkez_cm"]
        if mc < a0 - 5 or mc > a1 + 5:
            uyarilar.append(
                f"[{sablon_id}] '{p['oda']}' pencere merkezi ({mc} cm), '{p['duvar']}' duvar aralığı "
                f"[{a0:.1f}, {a1:.1f}] dışında."
            )

    # Doğrulama görseli üret
    os.makedirs(dogrulama_dizini, exist_ok=True)
    cikti_png = os.path.join(dogrulama_dizini, f"dogrulama_{sablon_id}.png")
    dogrulama_gorseli_ciz(sablon_id, s, ham_odalar, kroki_yolu, olcek, cikti_png, (min_x, min_y), tuple(ters) if birim == "piksel" and yazili else None)
    s["dogrulama_gorseli"] = cikti_png

    return s, hatalar, uyarilar


def dogrulama_gorseli_ciz(
    sablon_id: str,
    sablon_cm: dict,
    ham_odalar_px: List[dict],
    kroki_yolu: str,
    olcek: float,
    cikti_png: str,
    kaydirma: Tuple[float, float] = (0.0, 0.0),
    ters: Optional[tuple] = None,
) -> None:
    renk_paleti = {
        "salon": (191, 219, 254, 115),
        "oturma": (199, 210, 254, 115),
        "mutfak": (254, 215, 170, 120),
        "ebeveyn_yatak": (221, 214, 254, 115),
        "yatak": (233, 213, 255, 115),
        "antre": (226, 232, 240, 120),
        "koridor": (203, 213, 225, 120),
        "banyo": (165, 243, 252, 130),
        "wc": (153, 246, 228, 130),
        "balkon": (187, 247, 208, 115),
        "dukkan": (253, 230, 138, 115),
        "depo": (214, 211, 209, 120),
    }

    font_b = font_yukle(15)
    font_o = font_yukle(12)
    font_k = font_yukle(10)

    w_cm = sablon_cm["sinirlar_cm"][2]
    h_cm = sablon_cm["sinirlar_cm"][3]
    cek = sablon_cm.get("cekirdek") or {}
    piksel_kipi = bool(ham_odalar_px and kroki_yolu and os.path.exists(kroki_yolu))
    if piksel_kipi:
        # Ölçülen geometri orijinal krokinin ÜSTÜNE geri çizilir; kayma varsa burada görünür.
        img = Image.open(kroki_yolu).convert("RGBA")
        img_w, img_h = img.size
        taban_h = img_h

        def cevir(x_cm: float, y_cm: float) -> Tuple[float, float]:
            if ters:
                return (ters[0](x_cm + kaydirma[0]), ters[1](y_cm + kaydirma[1]))
            return ((x_cm + kaydirma[0]) / olcek, taban_h - (y_cm + kaydirma[1]) / olcek)
    else:
        sx0 = min([0.0] + [cek[a][0] for a in ("kutu", "asansor") if cek.get(a)])
        sy0 = min([0.0] + [cek[a][1] for a in ("kutu", "asansor") if cek.get(a)])
        sx1 = max([w_cm] + [cek[a][2] for a in ("kutu", "asansor") if cek.get(a)])
        sy1 = max([h_cm] + [cek[a][3] for a in ("kutu", "asansor") if cek.get(a)])
        px_per_cm = min(1100.0 / max(sx1 - sx0, 1.0), 760.0 / max(sy1 - sy0, 1.0))
        marj = 85
        img_w = int((sx1 - sx0) * px_per_cm) + 2 * marj
        img_h = int((sy1 - sy0) * px_per_cm) + 2 * marj + 40
        img = Image.new("RGBA", (img_w, img_h), (255, 255, 255, 255))

        def cevir(x_cm: float, y_cm: float) -> Tuple[float, float]:
            return (marj + (x_cm - sx0) * px_per_cm, marj + 30 + (sy1 - y_cm) * px_per_cm)

    katman = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ciz = ImageDraw.Draw(katman)
    if not piksel_kipi:
        ciz.text((85, 18), f"DOĞRULAMA: {sablon_id} — {sablon_cm['aciklama']} ({w_cm:.0f} × {h_cm:.0f} cm)", fill=(15, 23, 42, 255), font=font_b)

    cek_renk = {"kutu": (148, 163, 184, 45), "merdiven": (251, 191, 36, 110), "asansor": (244, 114, 182, 110), "saft": (34, 211, 238, 150), "hidrofor": (96, 165, 250, 110)}
    cek_ad = {"kutu": "", "merdiven": "Merdiven", "asansor": "Asansör", "saft": "Şaft", "hidrofor": "Hidrofor"}
    for ad, renk in cek_renk.items():
        if cek.get(ad):
            x0, y0, x1, y1 = cek[ad]
            p0, p1 = cevir(x0, y1), cevir(x1, y0)
            ciz.rectangle([p0[0], p0[1], p1[0], p1[1]], fill=renk, outline=(15, 23, 42, 255), width=2)
            if cek_ad[ad]:
                ciz.text((p0[0] + 4, (p0[1] + p1[1]) / 2 - 7), cek_ad[ad], fill=(15, 23, 42, 255), font=font_o)

    oda_map = {o["id"]: o for o in sablon_cm["odalar"]}
    for o in sablon_cm["odalar"]:
        x0, y0, x1, y1 = o["kutu"]
        p0 = cevir(x0, y1)
        p1 = cevir(x1, y0)
        renk = renk_paleti.get(o["tip"], (226, 232, 240, 120))
        ciz.rectangle([p0[0], p0[1], p1[0], p1[1]], fill=renk, outline=(15, 23, 42, 255), width=3)
        alan = (x1 - x0) * (y1 - y0) / 10000.0
        cx, cy = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        ciz.text((cx - len(o["ad"]) * 3.4, cy - 16), o["ad"], fill=(15, 23, 42, 255), font=font_o)
        ciz.text((cx - 30, cy + 2), f"{alan:.1f} m²", fill=(51, 65, 85, 255), font=font_k)
        ciz.text((cx - 36, cy + 16), f"{x1-x0:.0f}×{y1-y0:.0f}cm", fill=(71, 85, 105, 255), font=font_k)

    # Pencereler (mavi kalın çizgi)
    for p in sablon_cm.get("pencereler", []):
        o = oda_map.get(p["oda"])
        if not o:
            continue
        x0, y0, x1, y1 = o["kutu"]
        g = p["genislik_cm"] / 2.0
        mc = p["merkez_cm"]
        if p["duvar"] in ("alt", "ust"):
            yy = y0 if p["duvar"] == "alt" else y1
            a, b = cevir(mc - g, yy), cevir(mc + g, yy)
        else:
            xx = x0 if p["duvar"] == "sol" else x1
            a, b = cevir(xx, mc - g), cevir(xx, mc + g)
        ciz.line([a, b], fill=(2, 132, 199, 255), width=6)

    # Kapılar (turuncu) ve giriş kapısı (kırmızı)
    def aciklik_ciz(k: dict, renk, kalin: int):
        o = oda_map.get(k.get("oda"))
        if o:
            x0, y0, x1, y1 = o["kutu"]
        else:
            x0, y0, x1, y1 = sablon_cm["sinirlar_cm"]
        g = k["genislik_cm"] / 2.0
        mc = k["merkez_cm"]
        if k["duvar"] in ("alt", "ust"):
            yy = y0 if k["duvar"] == "alt" else y1
            a, b = cevir(mc - g, yy), cevir(mc + g, yy)
        else:
            xx = x0 if k["duvar"] == "sol" else x1
            a, b = cevir(xx, mc - g), cevir(xx, mc + g)
        ciz.line([a, b], fill=renk, width=kalin)

    for k in sablon_cm.get("kapilar", []):
        aciklik_ciz(k, (234, 88, 12, 255), 5)
    if sablon_cm.get("giris_kapisi"):
        aciklik_ciz(sablon_cm["giris_kapisi"], (220, 38, 38, 255), 8)

    for bg, renk in [(cek.get("bina_girisi"), (22, 163, 74, 255))] + [(p, (2, 132, 199, 255)) for p in cek.get("pencereler", [])] + [(cek.get("asansor_kapi"), (190, 24, 93, 255))]:
        if not bg or not cek.get("kutu"):
            continue
        x0, y0, x1, y1 = cek["kutu"]
        g, mc = bg["genislik_cm"] / 2.0, bg["merkez_cm"]
        if bg["duvar"] in ("alt", "ust"):
            yy = y0 if bg["duvar"] == "alt" else y1
            a, b = cevir(mc - g, yy), cevir(mc + g, yy)
        else:
            xx = x0 if bg["duvar"] == "sol" else x1
            a, b = cevir(xx, mc - g), cevir(xx, mc + g)
        ciz.line([a, b], fill=renk, width=8)

    if piksel_kipi:
        Image.alpha_composite(img, katman).convert("RGB").save(cikti_png)
        return

    # Alt açıklama ve ölçek
    lx = 85
    ly = img_h - 46
    ciz.rectangle([lx, ly, lx + 20, ly + 8], fill=(220, 38, 38, 255))
    ciz.text((lx + 26, ly - 3), "Daire Giriş Kapısı", fill=(15, 23, 42, 255), font=font_k)
    ciz.rectangle([lx + 150, ly, lx + 170, ly + 8], fill=(234, 88, 12, 255))
    ciz.text((lx + 176, ly - 3), "İç Kapılar", fill=(15, 23, 42, 255), font=font_k)
    ciz.rectangle([lx + 265, ly, lx + 285, ly + 8], fill=(2, 132, 199, 255))
    ciz.text((lx + 291, ly - 3), "Pencereler", fill=(15, 23, 42, 255), font=font_k)
    ciz.rectangle([lx + 370, ly, lx + 390, ly + 8], fill=(22, 163, 74, 255))
    ciz.text((lx + 396, ly - 3), "Bina Girişi", fill=(15, 23, 42, 255), font=font_k)
    ciz.text((lx + 480, ly - 3), f"Ölçek: {olcek:.4f} cm/px", fill=(71, 85, 105, 255), font=font_k)

    # Dış ölçü çizgileri
    p_sol_alt = cevir(0, 0)
    p_sag_alt = cevir(w_cm, 0)
    p_sol_ust = cevir(0, h_cm)
    ciz.text(((p_sol_alt[0] + p_sag_alt[0]) / 2 - 28, p_sol_alt[1] + 10), f"{w_cm:.0f} cm", fill=(15, 23, 42, 255), font=font_k)
    ciz.text((12, (p_sol_ust[1] + p_sol_alt[1]) / 2 - 6), f"{h_cm:.0f} cm", fill=(15, 23, 42, 255), font=font_k)

    Image.alpha_composite(img, katman).convert("RGB").save(cikti_png)


def kat_kurgusunu_ac(data: dict) -> Tuple[List[dict], List[str]]:
    hatalar: List[str] = []
    sablonlar = data.get("kroki_sablonlari", {})
    by = data.get("bina_yapisi", {})
    her_kat_ayni = bool(by.get("her_kat_ayni", False))

    if her_kat_ayni:
        varsayilan_id = by.get("varsayilan_sablon_id") or next(iter(sablonlar.keys()))
        if varsayilan_id not in sablonlar:
            hatalar.append(f"varsayilan_sablon_id='{varsayilan_id}' kroki_sablonlari içinde yok.")
            return [], hatalar
        normal_sayisi = int(by.get("normal_kat_sayisi", 4))
        birim_sayisi = int(by.get("kat_basina_birim", 2))
        if birim_sayisi not in (1, 2, 3, 4):
            hatalar.append(f"kat_basina_birim 1, 2, 3 veya 4 olmalıdır (verilen: {birim_sayisi}).")
            return [], hatalar

        katlar = [
            {
                "kat_id": "zemin_kat",
                "kat_no": 0,
                "kat_adi": "ZEMİN (GİRİŞ) KAT",
                "kat_tipi": "zemin",
                "sablon_id": varsayilan_id,
                "kat_basina_birim": birim_sayisi,
                "tekrar_kat_sayisi": 1,
            }
        ]
        if normal_sayisi > 0:
            kat_adi = (
                f"1–{normal_sayisi}. NORMAL KATLAR (TİP KAT)"
                if normal_sayisi > 1
                else "1. NORMAL KAT"
            )
            katlar.append(
                {
                    "kat_id": "normal_tip_kat",
                    "kat_no": 1,
                    "kat_adi": kat_adi,
                    "kat_tipi": "normal",
                    "sablon_id": varsayilan_id,
                    "kat_basina_birim": birim_sayisi,
                    "tekrar_kat_sayisi": normal_sayisi,
                }
            )
        return katlar, hatalar

    katlar = data.get("katlar", [])
    if not katlar:
        hatalar.append("her_kat_ayni=false iken 'katlar' listesi boş olamaz.")
        return [], hatalar

    for k in katlar:
        if "birimler" in k and k["birimler"]:
            en_cok = 8 if k.get("yerlesim") == "kroki" else 4
            if not 1 <= len(k["birimler"]) <= en_cok:
                hatalar.append(f"Kat '{k.get('kat_id')}' için 'birimler' 1-{en_cok} daire içermeli (verilen: {len(k['birimler'])}).")
            for b in k["birimler"]:
                if b["sablon_id"] not in sablonlar:
                    hatalar.append(f"Kat '{k.get('kat_id')}' birim şablonu bulunamadı: {b['sablon_id']}")
        else:
            sid = k.get("sablon_id")
            if sid not in sablonlar:
                hatalar.append(f"Kat '{k.get('kat_id')}' şablonu bulunamadı: {sid}")
            k.setdefault("kat_basina_birim", 2)
            if int(k["kat_basina_birim"]) not in (1, 2, 3, 4):
                hatalar.append(f"Kat '{k.get('kat_id')}' için kat_basina_birim 1, 2, 3 veya 4 olmalı.")
        k.setdefault("tekrar_kat_sayisi", 1)
        k.setdefault("kat_tipi", "zemin" if int(k.get("kat_no", 1)) == 0 else "normal")
    return katlar, hatalar


def komut_dogrula(bina_json: str, cikti_json: str, dogrulama_dizini: str) -> None:
    if not os.path.exists(bina_json):
        print(f"HATA: Girdi dosyası bulunamadı: {bina_json}", file=sys.stderr)
        sys.exit(1)

    with open(bina_json, "r", encoding="utf-8") as f:
        data = json.load(f)

    bina_dizini = os.path.dirname(os.path.abspath(bina_json))
    sablonlar = data.get("kroki_sablonlari", {})
    if not sablonlar:
        print("HATA: 'kroki_sablonlari' sözlüğü boş veya eksik.", file=sys.stderr)
        sys.exit(1)

    tum_hatalar: List[str] = []
    tum_uyarilar: List[str] = []
    norm_sablonlar = {}

    ortak = {sid: [sablonlar[q] for q in g] for g in ayni_kroki_gruplari(data) for sid in g}
    for sid, sablon in sablonlar.items():
        ns, h, u = sablon_normalize(sid, sablon, bina_dizini, dogrulama_dizini, ortak.get(sid))
        norm_sablonlar[sid] = ns
        tum_hatalar.extend(h)
        tum_uyarilar.extend(u)

    katlar, kat_hatalari = kat_kurgusunu_ac(data)
    tum_hatalar.extend(kat_hatalari)

    sonuc = {
        "proje_bilgileri": data.get("proje_bilgileri", {}),
        "bina_yapisi": data.get("bina_yapisi", {}),
        **({"vaziyet": data["vaziyet"]} if data.get("vaziyet") else {}),
        "kroki_sablonlari": norm_sablonlar,
        "katlar": katlar,
        "uyarilar": tum_uyarilar,
    }
    os.makedirs(os.path.dirname(os.path.abspath(cikti_json)), exist_ok=True)
    with open(cikti_json, "w", encoding="utf-8") as f:
        json.dump(sonuc, f, ensure_ascii=False, indent=2)

    print(f"Doğrulanan şablon sayısı: {len(norm_sablonlar)}")
    for sid, ns in norm_sablonlar.items():
        print(f"  - {sid}: {ns['sinirlar_cm'][2]:.0f} × {ns['sinirlar_cm'][3]:.0f} cm, {len(ns['odalar'])} oda -> {ns['dogrulama_gorseli']}")
        for r in ns.get("olcu_raporu", []):
            print(f"      {r}")
    print(f"Açılan kat grubu sayısı: {len(katlar)}")
    for u in tum_uyarilar:
        print(f"UYARI: {u}")
    if tum_hatalar:
        for h in tum_hatalar:
            print(f"HATA: {h}", file=sys.stderr)
        sys.exit(1)
    print(f"Başarılı: {cikti_json}")


def main():
    parser = argparse.ArgumentParser(description="Kroki ızgara ve ölçekleme/doğrulama aracı")
    sub = parser.add_subparsers(dest="komut", required=True)

    p_izg = sub.add_parser("izgara", help="Kroki resmine piksel koordinat ızgarası bindir")
    p_izg.add_argument("girdi_resmi")
    p_izg.add_argument("cikti_png")
    p_izg.add_argument("--adim", type=int, default=100)

    p_duz = sub.add_parser("duzelt", help="Yamuk çekilmiş kroki fotoğrafını düzelt")
    p_duz.add_argument("girdi_resmi")
    p_duz.add_argument("cikti_png")
    p_duz.add_argument("--koseler", nargs=4, required=True, metavar="X,Y", help="planın dış köşeleri: sol üst, sağ üst, sağ alt, sol alt")
    p_duz.add_argument("--en", type=float, required=True, help="planın gerçek eni (m)")
    p_duz.add_argument("--boy", type=float, required=True, help="planın gerçek boyu (m)")

    p_dog = sub.add_parser("dogrula", help="bina.json kroki şablonlarını ölçekle ve doğrula")
    p_dog.add_argument("bina_json")
    p_dog.add_argument("cikti_json")
    p_dog.add_argument("dogrulama_dizini")

    args = parser.parse_args()
    if args.komut == "izgara":
        izgara_ciz(args.girdi_resmi, args.cikti_png, args.adim)
    elif args.komut == "duzelt":
        fotograf_duzelt(args.girdi_resmi, args.cikti_png, [[float(v) for v in k.split(",")] for k in args.koseler], args.en, args.boy)
    elif args.komut == "dogrula":
        komut_dogrula(args.bina_json, args.cikti_json, args.dogrulama_dizini)


if __name__ == "__main__":
    main()
