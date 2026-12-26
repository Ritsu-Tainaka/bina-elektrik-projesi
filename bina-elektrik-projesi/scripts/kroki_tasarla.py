#!/usr/bin/env python3
"""
kroki_tasarla.py
Krokisi olmayan projeler için oda bilgisinden (ör. "3+1, 2 banyo") kat planı tasarlar:
- Daire: iki yanında odalar olan hol düzeni; salon, mutfak ve yatak odaları her zaman cepheye bakar.
- Çekirdek: merdiven, asansör, şaft ve bina girişi; bütün katlarda aynı düşeyde.
- Zemin, ara ve çatı katı ayrı ayrı tasarlanır. 'tohum' değişince plan da değişir.
Çıktı: bina.json (kroki_olcek.py ile aynı biçimde) ve her kat için PNG kroki.

Bu bir ÖN TASARIMDIR; mimari proje, statik proje ve imar durumu yerine geçmez.

Kullanım:
  python3 kroki_tasarla.py <istek.json> <cikti_dizini>
  python3 kroki_tasarla.py --tip 3+1 --banyo 2 --kat 3 --daire 2 [--tohum 7] <cikti_dizini>
"""

import argparse
import copy
import hashlib
import json
import math
import os
import random
import re
from typing import Dict, List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Arc, Rectangle

from bina_hesap_yerlesim import AYNA_X, AYNA_Y, BIRIM_D, aciklik_donustur, d_carp, dis_kenarlar, d_kutu, d_otele, kroki_cekirdek

# tip: (ad, hedef m², en az m², en az genişlik cm). En az değerler Planlı Alanlar İmar Yönetmeliği
# Md. 29'daki asgari ölçülerin altına inmez; genişlikler kullanışlılık için daha büyük tutulur.
ODA = {
    "salon": ("Salon", 26.0, 12.0, 340.0),
    "oturma": ("Oturma Odası", 16.0, 12.0, 310.0),
    "mutfak": ("Mutfak", 12.0, 3.3, 240.0),
    "ebeveyn_yatak": ("Ebeveyn Yatak Odası", 15.5, 9.0, 300.0),
    "yatak": ("Yatak Odası", 11.5, 9.0, 260.0),
    "banyo": ("Banyo", 5.0, 3.0, 190.0),
    "wc": ("WC", 2.8, 1.2, 140.0),
    "balkon": ("Balkon", 5.0, 2.0, 140.0),
    "depo": ("Kiler", 3.2, 1.5, 140.0),
}
CEPHE = ("salon", "oturma", "mutfak", "ebeveyn_yatak", "yatak")
KAPI = {"banyo": 80.0, "wc": 75.0, "balkon": 85.0, "depo": 75.0}
BALKON_D = 140.0  # balkon derinliği; boyu, önünde durduğu odanın genişliğidir
ARALIK_CM = 400.0  # 3-4 dairede arka arkaya gelen daireler arasındaki açık boşluk


ODA_ALAN = {"tip", "ad", "alan_m2", "en_cm", "boy_cm", "adet", "lux", "ozel_cihazlar", "priz_sayisi", "yaninda", "cephe", "konum", "oda"}
DAIRE_ALAN = {"tip", "banyo", "wc", "balkon", "kiler", "brut_m2", "odalar"}
ISTEK_ALAN = {"proje_bilgileri", "kat_sayisi", "kat_basina_daire", "daire", "zemin", "cati", "katlar_ayni", "asansor", "bodrum", "tohum",
              "azami_en_m", "azami_boy_m", "bina_yapisi", "vaziyet"}


def hata(metin: str):
    raise SystemExit(f"HATA: {metin}")


def alan_denetle(d: dict, izinli: set, yer: str):
    """Yanlış yazılan alan sessizce atlanmasın ('_' ile başlayanlar açıklamadır)."""
    fazla = [k for k in d if k not in izinli and not k.startswith("_")]
    if fazla:
        hata(f"{yer} içinde bilinmeyen alan: {', '.join(fazla)}. Kullanılabilecekler: {', '.join(sorted(izinli))}.")


# ---------------------------------------------------------------------------
# İstek -> oda programı
# ---------------------------------------------------------------------------
def program_yap(istek: dict) -> dict:
    """{'tip': '3+1', 'banyo': 2, ...} veya {'odalar': [...]} -> oda listesi."""
    odalar: List[dict] = []
    alan_denetle(istek, DAIRE_ALAN, "daire")
    if istek.get("odalar"):
        for o in istek["odalar"]:
            tip = o.get("tip")
            alan_denetle(o, ODA_ALAN, f"'{o.get('ad') or tip}' odası")
            if o.get("cephe") not in (None, "on", "arka") or o.get("konum") not in (None, "giris", "uc"):
                hata(f"'{o.get('ad') or tip}': 'cephe' için on/arka, 'konum' için giris/uc yazın.")
            if tip not in ODA:
                hata(f"bilinmeyen oda tipi '{tip}'. Kullanılabilecekler: {', '.join(ODA)}. Hol/antre kendiliğinden eklenir.")
            alan = o.get("alan_m2") or (o["en_cm"] * o["boy_cm"] / 1e4 if o.get("en_cm") and o.get("boy_cm") else None)
            for _ in range(int(o.get("adet", 1))):
                odalar.append({"tip": tip, "ad": o.get("ad"), "alan": float(alan or ODA[tip][1]), "istenen": float(alan) if alan else None,
                               "olcu": sorted((o["en_cm"], o["boy_cm"])) if o.get("en_cm") and o.get("boy_cm") else None,
                               "dilek": {k: o[k] for k in ("yaninda", "cephe", "konum", "oda") if o.get(k)},
                               "ek": {k: o[k] for k in ("ozel_cihazlar", "priz_sayisi", "lux") if k in o}})
        if not any(o["tip"] == "ebeveyn_yatak" for o in odalar):
            yataklar = [o for o in odalar if o["tip"] == "yatak"]
            if yataklar:
                buyuk = max(yataklar, key=lambda o: o["alan"])
                buyuk["tip"] = "ebeveyn_yatak"
                if not buyuk["istenen"]:
                    buyuk["alan"] = ODA["ebeveyn_yatak"][1]
        etiket = istek.get("tip") or f"{sum(o['tip'] in ('yatak', 'ebeveyn_yatak') for o in odalar)}+{sum(o['tip'] in ('salon', 'oturma') for o in odalar)}"
    else:
        etiket = str(istek.get("tip", "3+1")).replace(" ", "")
        m = re.fullmatch(r"(\d)\+(\d)", etiket)
        if not m or not 1 <= int(m[1]) <= 6 or not 1 <= int(m[2]) <= 2:
            hata(f"daire tipi '{etiket}' anlaşılamadı; 1+1 … 6+1 veya 3+2 gibi yazın ya da 'odalar' listesi verin.")
        y, s = int(m[1]), int(m[2])
        sayi = {"salon": 1, "oturma": s - 1, "mutfak": 1, "ebeveyn_yatak": 1, "yatak": y - 1,
                "banyo": int(istek.get("banyo", 2 if y >= 3 else 1)), "wc": int(istek.get("wc", 1 if y >= 3 else 0)),
                "balkon": int(istek.get("balkon", 1)), "depo": int(istek.get("kiler", 0))}
        for tip, n in sayi.items():
            odalar += [{"tip": tip, "ad": None, "alan": ODA[tip][1], "istenen": None, "ek": {}} for _ in range(n)]
    say = lambda t: sum(o["tip"] == t for o in odalar)
    if not say("salon"):
        hata("dairede en az bir salon olmalı.")
    if say("salon") > 1:
        for o in [o for o in odalar if o["tip"] == "salon"][1:]:
            o["tip"] = "oturma"
    if say("mutfak") != 1:
        hata("dairede tam bir mutfak olmalı.")
    if not say("ebeveyn_yatak"):
        hata("dairede en az bir yatak odası olmalı.")
    if not say("banyo"):
        hata("dairede en az bir banyo olmalı.")
    for o in odalar:
        if o["alan"] < ODA[o["tip"]][2]:
            hata(f"{ODA[o['tip']][0]} için {o['alan']:g} m² verildi; en az {ODA[o['tip']][2]:g} m² olmalı (Planlı Alanlar İmar Yönetmeliği Md. 29).")

    # Ad ve kimlik
    sayac: Dict[str, int] = {}
    banyo_no = 0
    for o in odalar:
        sayac[o["tip"]] = sayac.get(o["tip"], 0) + 1
        n, cok = sayac[o["tip"]], say(o["tip"]) > 1
        o["id"] = o["tip"] + (f"_{n}" if cok else "")
        if o["tip"] == "banyo":
            banyo_no += 1
            o["ebeveyn"] = banyo_no == 2
            o["ad"] = o["ad"] or ("Ebeveyn Banyosu" if banyo_no == 2 else "Banyo" if banyo_no == 1 else f"Banyo {banyo_no}")
        o["ad"] = o["ad"] or ODA[o["tip"]][0] + (f" {n}" if cok else "")
    balkonlar = [o for o in odalar if o["tip"] == "balkon"]
    if len(balkonlar) > 3:
        hata("en çok 3 balkon verilebilir.")
    p = {"etiket": etiket, "odalar": [o for o in odalar if o["tip"] != "balkon"], "balkonlar": balkonlar, "brut_m2": istek.get("brut_m2"), "eklenen": []}
    p["dilekler"] = dilekleri_coz(odalar)
    p["hassas"] = bool(p["dilekler"]) or any(o["istenen"] for o in odalar)
    return p


def dilekleri_coz(odalar: List[dict]) -> List[dict]:
    """Yerleşim isteklerini oda kimliklerine bağlar: yanında, cephe (on/arka), konum (giris/uc), balkonun odası."""
    sade = lambda t: str(t).replace("İ", "i").replace("I", "ı").lower().strip()

    def bul(ad: str, kendisi: dict) -> List[str]:
        r = [o["id"] for o in odalar if o is not kendisi and sade(ad) in (o["id"], sade(o["ad"]))]
        return r or [o["id"] for o in odalar if o is not kendisi and (sade(ad) == o["tip"] or (sade(ad) == "yatak" and o["tip"] == "ebeveyn_yatak"))]

    dilekler = []
    for o in odalar:
        d = o.get("dilek", {})
        if o["tip"] == "balkon":
            if set(d) - {"oda"}:
                hata("balkon için yalnızca 'oda' yazılabilir (balkonun çıkacağı oda, ör. \"oda\": \"salon\").")
        elif "oda" in d:
            hata(f"'{o['ad']}': 'oda' alanı yalnızca balkon içindir; komşuluk için 'yaninda' yazın.")
        komsular = d.get("yaninda", [])
        for ad in [komsular] if isinstance(komsular, str) else komsular:
            hedef = bul(ad, o)
            if not hedef:
                hata(f"'{o['ad']}' için yanında istenen '{ad}' oda listesinde yok.")
            dilekler.append({"oda": o["id"], "tur": "yaninda", "hedef": hedef, "metin": f"{o['ad']}, {ad} yanında"})
        if "oda" in d:
            hedef = [h for h in bul(d["oda"], o) if next(q for q in odalar if q["id"] == h)["tip"] in CEPHE]
            if not hedef:
                hata(f"balkon için istenen '{d['oda']}' odası listede yok ya da balkona uygun değil.")
            dilekler.append({"oda": o["id"], "tur": "balkon", "hedef": hedef, "metin": f"{o['ad']}, {d['oda']} önünde"})
        for tur, ad in (("cephe", {"on": "ön cephede", "arka": "arka cephede"}), ("konum", {"giris": "daire girişine yakın", "uc": "daire girişinden uzakta"})):
            if tur in d:
                dilekler.append({"oda": o["id"], "tur": tur, "hedef": d[tur], "metin": f"{o['ad']} {ad[d[tur]]}"})
    return dilekler


def olmayan_dilekler(p: dict, ub: List[dict], gu: List[float], ab: List[dict], ga: List[float], balkonlu: tuple, on_ust: bool, serit: bool) -> List[dict]:
    """Bu yerleşimde karşılanmayan istekler."""
    if not p["dilekler"]:
        return []
    kim = lambda q: {q["oda"]["id"]} if "oda" in q else {q["ic"]["id"], q["dis"]["id"]}
    yer = {i: (ust, n, len(band)) for ust, band in ((True, ub), (False, ab)) for n, q in enumerate(band) for i in kim(q)}
    # Salon hol şeridini kapatınca karşı sıranın ilk odaları da salona bitişik olur
    salon = next(o["id"] for o in p["odalar"] if o["tip"] == "salon")
    dolayli = set()
    if serit:
        sg, karsi, gk = (gu[0], ab, ga) if yer[salon][0] else (ga[0], ub, gu)
        x = 0.0
        for q, g in zip(karsi, gk):
            if min(x + g, sg) - x >= 100.0:
                dolayli |= {q["oda"]["id"]} if "oda" in q else {q["ic"]["id"]}
            x += g
    bitisik = lambda a, b: (yer[a][0] == yer[b][0] and abs(yer[a][1] - yer[b][1]) <= 1) or (a == salon and b in dolayli) or (b == salon and a in dolayli)
    kalan = []
    for d in p["dilekler"]:
        if d["tur"] == "balkon":
            sira = next(i for i, b in enumerate(p["balkonlar"]) if b["id"] == d["oda"])
            tamam = sira < len(balkonlu) and balkonlu[sira] in d["hedef"]
        else:
            ust, n, son = yer[d["oda"]]
            if d["tur"] == "yaninda":  # aynı sırada bitişik ya da aynı ıslak grupta
                tamam = any(h in yer and bitisik(d["oda"], h) for h in d["hedef"])
            elif d["tur"] == "cephe":
                tamam = ust == (on_ust if d["hedef"] == "on" else not on_ust)
            else:
                tamam = n >= son - 1 if d["hedef"] == "giris" else n == 0
        if not tamam:
            kalan.append(d)
    return kalan


def bloklari_kur(p: dict) -> List[List[dict]]:
    """
    Islak hacimler iki katlı 'kolon' olur: holden girilen iç oda + yanındaki odadan
    girilen cephe odası (ebeveyn banyosu, kiler). Balkon kolona girmez; bir odanın önündedir. Kolon, sahibi olan odayla bitişik durur.
    """
    al = lambda t: [o for o in p["odalar"] if o["tip"] == t]
    ic = [o for o in al("banyo") if not o["ebeveyn"]] + al("wc")
    ebeveyn, mutfak = al("ebeveyn_yatak")[0], al("mutfak")[0]
    dis = [(o, ebeveyn) for o in al("banyo") if o["ebeveyn"]]
    adaylar = [mutfak] + al("salon") + al("oturma") + al("yatak")
    kiler = [(o, mutfak) for o in al("depo")]
    dis += kiler
    while len(dis) < len(ic):  # Cephede boşluk kalmasın
        n = len(dis)
        o = {"tip": "depo", "id": f"ek_depo_{n}", "alan": 3.2, "istenen": None, "ek": {}, "ad": "Kiler" if n else "Giyinme Odası"}
        dis.append((o, mutfak if n else ebeveyn))
        p["eklenen"].append(o["ad"])
    while len(ic) < len(dis):
        o = {"tip": "depo", "id": f"ek_vestiyer_{len(ic)}", "alan": 3.0, "istenen": None, "ek": {}, "ad": "Vestiyer"}
        ic.append(o)
        p["eklenen"].append(o["ad"])
    # Aynı odaya iki kolon düşerse ikisi iki yanına gelir; üçüncüsü başka odaya kayar
    sahip_say: Dict[str, int] = {}
    kolonlar = []
    for a, (b, sahip) in zip(ic, dis):
        if sahip_say.get(sahip["id"], 0) >= 2:
            sahip = next(q for q in adaylar if sahip_say.get(q["id"], 0) < 2)
        sahip_say[sahip["id"]] = sahip_say.get(sahip["id"], 0) + 1
        kolonlar.append({"ic": a, "dis": b, "sahip": sahip["id"]})
    bloklar = []
    for o in [o for o in p["odalar"] if o["tip"] in CEPHE]:
        k = [q for q in kolonlar if q["sahip"] == o["id"]]
        bloklar.append(([k[1]] if len(k) > 1 else []) + [{"oda": o}] + k[:1])
    return bloklar


# ---------------------------------------------------------------------------
# Yerleşim araması
# ---------------------------------------------------------------------------
def kolon_olcu(k: dict, D: float) -> Tuple[float, float]:
    """(genişlik, iç odanın derinliği)"""
    en_az = max(ODA[k["ic"]["tip"]][3], ODA[k["dis"]["tip"]][3])
    gen = min(320.0, max(en_az, k["ic"]["alan"] / 2.15 * 100.0, k["dis"]["alan"] / (D - 215.0) * 1e4))
    if k["ic"]["istenen"] or k["dis"]["istenen"]:
        gen = min(320.0, max(en_az, (k["ic"]["alan"] + k["dis"]["alan"]) / D * 1e4))
        gen = round(gen / 5.0) * 5.0
        ic_d = min(D - 170.0, max(160.0 if k["ic"]["tip"] == "wc" else 190.0, k["ic"]["alan"] / gen * 1e4))
        return gen, round(ic_d / 5.0) * 5.0
    gen = math.ceil(gen / 5.0) * 5.0
    ic_d = min(D - 170.0, max(190.0, k["ic"]["alan"] / gen * 1e4))
    return gen, round(ic_d / 5.0) * 5.0


def dogal_genislik(o: dict, D: float, balkonlu: tuple) -> float:
    """Odanın hedef alanı için gereken genişlik; önünde balkon varsa derinliği o kadar azalır."""
    if o["id"] not in balkonlu:
        return max(ODA[o["tip"]][3], o["alan"] * 1e4 / D)
    alan = o["alan"] * (0.74 if o["tip"] == "salon" and not o["istenen"] else 1.0)
    return max(ODA[o["tip"]][3], 245.0, alan * 1e4 / (D - BALKON_D))


def bant_sigdir(birimler: List[dict], D: float, K: float, W: float, salon_serit: bool, gevsek: int = 0, balkonlu: tuple = ()) -> Optional[Tuple[List[float], float]]:
    """Bandı W genişliğine oturtur; (genişlikler, ceza) veya sığmıyorsa None."""
    dogal, sabit = [], 0.0
    for i, b in enumerate(birimler):
        if "oda" in b:
            dogal.append(dogal_genislik(b["oda"], D + (K if salon_serit and i == 0 else 0.0), balkonlu))
        else:
            g = kolon_olcu(b, D)[0]
            dogal.append(g)
            sabit += g
    esnek = sum(g for g, b in zip(dogal, birimler) if "oda" in b)
    if esnek <= 0 or W <= sabit:
        return None
    r = (W - sabit) / esnek
    if not (0.70, 0.62)[gevsek] <= r <= (1.50, 1.85)[gevsek]:
        return None
    kesin = sum(g for g, b in zip(dogal, birimler) if "oda" in b and b["oda"]["istenen"])
    rk = rs = r  # rk: m²'si verilen odalar, rs: serbest odalar
    if 0.0 < kesin < esnek:
        rs = min(1.45, max(0.72, (W - sabit - kesin) / (esnek - kesin)))
        rk = (W - sabit - rs * (esnek - kesin)) / kesin
        if rk <= 0:
            return None
    gen = [g * (rk if b["oda"]["istenen"] else rs) if "oda" in b else g for g, b in zip(dogal, birimler)]
    if kesin:  # en az genişliğin altına düşen odayı sabitle, farkı diğerlerinden al
        en_az = [(max(ODA[b["oda"]["tip"]][3], 245.0 if b["oda"]["id"] in balkonlu else 0.0) if "oda" in b else 0.0) for b in birimler]
        for _ in range(len(gen)):
            dar = [i for i, g in enumerate(gen) if g < en_az[i] - 0.01]
            bol = [i for i, b in enumerate(birimler) if "oda" in b and gen[i] > en_az[i] + 0.01]
            if not dar:
                break
            fark, bos = sum(en_az[i] - gen[i] for i in dar), sum(gen[i] - en_az[i] for i in bol)
            if bos < fark:
                return None
            for i in dar:
                gen[i] = en_az[i]
            for i in bol:
                gen[i] -= fark * (gen[i] - en_az[i]) / bos
    for g, b in zip(gen, birimler):
        if "oda" in b:
            t = b["oda"]["tip"]
            derinlik = D + (K if salon_serit and b is birimler[0] else 0.0) - (BALKON_D if b["oda"]["id"] in balkonlu else 0.0)
            if g < ODA[t][3] * 0.98 or (b["oda"]["id"] in balkonlu and not 242.0 <= g <= (680.0 if t == "salon" and kesin else 560.0)) or g * derinlik / 1e4 < ODA[t][2] or max(g / derinlik, derinlik / g) > (2.1, 2.5)[gevsek]:
                return None
    gen = [round(g / 5.0) * 5.0 for g in gen]
    son = max(i for i, b in enumerate(birimler) if "oda" in b)
    gen[son] += W - sum(gen)
    if kesin:  # ceza, son genişliklerin istenen m²'den sapmasıdır
        c = 0.0
        for i, (g, b) in enumerate(zip(gen, birimler)):
            if "oda" in b:
                derinlik = D + (K if salon_serit and i == 0 else 0.0) - (BALKON_D if b["oda"]["id"] in balkonlu else 0.0)
                c += (4.0 if b["oda"]["istenen"] else 0.6) * math.log(g * derinlik / 1e4 / b["oda"]["alan"]) ** 2
        return gen, c
    return gen, sum(math.log(rs) ** 2 for b in birimler if "oda" in b)


def yerlesim_ara(p: dict, olcu: dict, rng: random.Random, W_hedef: Optional[float], W_azami: float, gevsek: int = 0) -> dict:
    bloklar = bloklari_kur(p)
    Db, Dt, K = olcu["Db"], olcu["Dt"], olcu["K"]
    mutfak_id = next(o["id"] for o in p["odalar"] if o["tip"] == "mutfak")
    adaylar = []
    # Balkon bir odanın önünde, cephe boyunca durur: önce salon, sonra mutfak, oturma ve yatak odası
    sahipler = [(o["id"], {"salon": 0.0, "mutfak": 0.12, "oturma": 0.10, "ebeveyn_yatak": 0.35}.get(o["tip"], 0.60)) for o in p["odalar"] if o["tip"] in CEPHE]
    if W_hedef:  # bu genişliğe hiç sığmayacak programı aramadan ele
        D = (Db + Dt) / 2.0
        kolon = {id(q): kolon_olcu(q, D)[0] for b in bloklar for q in b if "oda" not in q}
        oda_top = sum(q["oda"]["alan"] * 1e4 / D for b in bloklar for q in b if "oda" in q) + len(p["balkonlar"]) * BALKON_D * 330.0 / D
        if not 0.60 * oda_top + sum(kolon.values()) <= 2.0 * W_hedef <= (1.55, 1.9)[gevsek] * oda_top + sum(kolon.values()):
            return {}
    on_ust = bool(olcu.get("arka_avlu"))  # 1-2 dairede giriş cephesi alttadır; 3-4 dairede dış cephe üsttedir
    balkon_hedef = {d["oda"]: d["hedef"] for d in p["dilekler"] if d["tur"] == "balkon"}
    for _ in range(3500):
        sira = [list(b) if rng.random() < 0.5 else list(b)[::-1] for b in rng.sample(bloklar, len(bloklar))]
        bol = [rng.random() < 0.5 for _ in sira]
        ust = [b for b, q in zip(sira, bol) if q]
        alt = [b for b, q in zip(sira, bol) if not q]
        if not ust or not alt:
            continue
        serit = rng.random() < 0.75
        if serit:  # salon hol şeridinin sonunu kapatır: en solda, tek başına
            for band in (ust, alt):
                i = next((i for i, b in enumerate(band) if any("oda" in q and q["oda"]["tip"] == "salon" for q in b)), None)
                if i is not None:
                    band.insert(0, band.pop(i))
                    if "oda" not in band[0][0]:
                        band[0].reverse()
        ub, ab = [q for b in ust for q in b], [q for b in alt for q in b]
        secim = sorted(sahipler, key=lambda t: t[1] + rng.random() * 0.5)[:len(p["balkonlar"])]
        if balkon_hedef:  # balkonun odası istendiyse o oda seçilir
            bos, yeni = [t for t in sorted(sahipler, key=lambda t: t[1] + rng.random() * 0.5)], []
            for b in p["balkonlar"]:
                t = next((t for t in bos if t[0] in balkon_hedef.get(b["id"], [])), None) or next((t for t in bos if not any(t[0] in h for h in balkon_hedef.values())), None)
                if t is None:
                    break
                yeni.append((t[0], 0.0))
                bos.remove(t)
            secim = yeni
        balkonlu = tuple(t[0] for t in secim)
        if serit and ("oda" not in ub[0] or "oda" not in ab[0]):
            continue
        salon_ust = any("oda" in q and q["oda"]["tip"] == "salon" for q in ub)
        # Çekirdeğe bitişik iki birimden biri düz oda olmalı (antrede pano duvarı kalsın)
        dogal = []
        for band, D, s in ((ub, Dt, serit and salon_ust), (ab, Db, serit and not salon_ust)):
            dogal.append(sum(dogal_genislik(q["oda"], D + (K if s and i == 0 else 0.0), balkonlu) if "oda" in q else kolon_olcu(q, D)[0] for i, q in enumerate(band)))
        W = W_hedef or round(min(W_azami, sum(dogal) / 2.0) / 10.0) * 10.0
        if p["hassas"] and not W_hedef:  # dar odalı sırada en az genişlikler sığsın
            enler = [sum(max(ODA[q["oda"]["tip"]][3], 245.0 if q["oda"]["id"] in balkonlu else 0.0) if "oda" in q else kolon_olcu(q, D)[0] for q in band) for band, D in ((ub, Dt), (ab, Db))]
            W = max(W, math.ceil(max(enler) / 10.0) * 10.0)
            if W > W_azami:
                continue
        a, b = bant_sigdir(ub, Dt, K, W, serit and salon_ust, gevsek, balkonlu), bant_sigdir(ab, Db, K, W, serit and not salon_ust, gevsek, balkonlu)
        if not a or not b:
            continue
        gu, ga = a[0], b[0]
        if not any("oda" in band[-1] and g[-1] >= (285.0, 250.0)[gevsek] for band, g in ((ub, gu), (ab, ga))):
            continue
        # Balkonlu odaya bitişik kiler/banyo kapısı, duvarın balkondan artan kısmına sığmalı
        if any("oda" not in q and q["sahip"] in balkonlu and D - kolon_olcu(q, D)[1] - BALKON_D < KAPI[q["dis"]["tip"]] + 20.0 for band, D in ((ub, Dt), (ab, Db)) for q in band):
            continue
        ceza = a[1] + b[1] + sum(t[1] for t in secim)
        if olcu.get("arka_avlu"):  # 3-4 dairede alt cephe karşı daireye bakar: balkon ve salon dışa baksın
            alt_oda = {q["oda"]["id"] for q in ab if "oda" in q}
            ceza += 0.6 * sum(q in alt_oda for q in balkonlu) + (0.0 if salon_ust else 0.25)
        if serit:
            sg, kg, karsi = (gu[0], ga[0], ab[0]) if salon_ust else (ga[0], gu[0], ub[0])
            if W - sg < (330.0, 280.0)[gevsek]:
                continue
            if kg < sg + 125.0 and karsi["oda"]["id"] != mutfak_id:
                continue
            # Salonun kapattığı şeritte kalan birimlerin hole kapısı sığmalı
            x, sigar = kg, True
            for g in (ga if salon_ust else gu)[1:]:
                x += g
                sigar = sigar and x - max(x - g, sg) >= 125.0
            if not sigar:
                continue
        else:
            ceza += 0.12  # uzun hol: alan kaybı
        # Mutfak salona yakın olsun
        yer = {}
        for band, g, v in ((ub, gu, 1), (ab, ga, 0)):
            x = 0.0
            for q, gg in zip(band, g):
                if "oda" in q:
                    yer[q["oda"]["tip"]] = (x + gg / 2.0, v)
                x += gg
        ceza += 0.03 * abs(yer["salon"][0] - yer["mutfak"][0]) / 100.0
        ceza += 1.5 * len(olmayan_dilekler(p, ub, gu, ab, ga, balkonlu, on_ust, serit))
        adaylar.append((ceza, serit, salon_ust, ub, gu, ab, ga, W, balkonlu))
    if not adaylar:
        return {}
    adaylar.sort(key=lambda t: t[0])
    # En iyi adaylardan biri: tohum değişince farklı plan
    farkli, gorulen = [], set()
    for a in adaylar:
        imza = tuple("|".join(q["oda"]["id"] if "oda" in q else "k" + q["ic"]["id"] for q in band) for band in (a[3], a[5])) + a[8]
        if imza not in gorulen and a[0] <= adaylar[0][0] + (0.04 if p["hassas"] else 0.35):
            gorulen.add(imza)
            farkli.append(a)
        if len(farkli) >= 14:
            break
    c = farkli[rng.randrange(len(farkli))]
    y = dict(zip(("ceza", "serit", "salon_ust", "ust", "gu", "alt", "ga", "W", "balkonlu"), c))
    y["olmayan"] = olmayan_dilekler(p, y["ust"], y["gu"], y["alt"], y["ga"], y["balkonlu"], on_ust, y["serit"])
    return y


def oda_m2(s: dict) -> Dict[str, float]:
    return {o["id"]: (o["kutu"][2] - o["kutu"][0]) * (o["kutu"][3] - o["kutu"][1]) / 1e4 for o in s["odalar"]}


def sapma(s: dict, pr: dict) -> float:
    """İstenen m² ve yerleşimden uzaklık; 0 = tam istendiği gibi."""
    m2 = oda_m2(s)
    f = [abs(math.log(m2[o["id"]] / o["istenen"])) for o in pr["odalar"] + pr["balkonlar"] if o["istenen"] and o["id"] in m2]
    return len(pr["olmayan"]) + (sum(f) / len(f) + 0.5 * max(f) if f else 0.0)


# ---------------------------------------------------------------------------
# Yerleşim -> kroki şablonu
# ---------------------------------------------------------------------------
def cekirdek_yap(W: float, olcu: dict, daire: int, asansor: bool) -> dict:
    Db, K, H = olcu["Db"], olcu["K"], olcu["H"]
    yc = Db + K / 2.0
    if daire <= 2:
        cw = 400.0 if asansor else 370.0
        c = {"kutu": [W, 0.0, W + cw, H], "merdiven": [W, Db + K, W + 260.0, H]}
        if asansor:
            c["asansor"] = [W, Db - 190.0, W + 180.0, Db]
            c["saft"] = [W, Db - 260.0, W + 100.0, Db - 195.0]
            hol = (W + 180.0 + W + cw) / 2.0
        else:
            c["saft"] = [W, Db - 85.0, W + 100.0, Db - 20.0]
            hol = W + 100.0 + (cw - 100.0) / 2.0
        c["bina_girisi"] = {"duvar": "alt", "merkez_cm": hol, "genislik_cm": 150.0, "mentese": "sol"}
        return c
    # 3-4 daire: iki kapı hizası arasında merdiven + asansör + şaft; sağda geçiş holü
    orta, cw = -ARALIK_CM / 2.0, 440.0
    L = yc - orta + 160.0
    m0 = orta - 240.0
    c = {"kutu": [W, orta - L, W + cw, orta + L], "merdiven": [W, m0, W + 260.0, m0 + 480.0]}
    if asansor:
        c["asansor"] = [W, m0 + 490.0, W + 180.0, m0 + 680.0]
    c["saft"] = [W, m0 - 75.0, W + 100.0, m0 - 10.0]
    c["bina_girisi"] = {"duvar": "alt", "merkez_cm": W + cw / 2.0, "genislik_cm": 150.0, "mentese": "sol"}
    return c


def sablon_yap(p: dict, y: dict, olcu: dict, rng: random.Random, daire: int, asansor: bool, teras_cm: float) -> dict:
    Db, Dt, K, H = olcu["Db"], olcu["Dt"], olcu["K"], olcu["H"]
    W = y["W"]
    salon_g = (y["gu"][0] if y["salon_ust"] else y["ga"][0]) if y["serit"] else 0.0
    odalar = [{"id": "antre", "ad": "Antre ve Hol", "tip": "antre", "kutu": [salon_g, Db, W, Db + K]}]
    kapilar, pencereler = [], []

    def oda_ekle(o: dict, kutu: List[float]):
        odalar.append({"id": o["id"], "ad": o["ad"], "tip": o["tip"], "kutu": [round(v, 1) for v in kutu], **o["ek"]})

    def pencere(oid: str, duvar: str, a: float, b: float, gen: float):
        g = min(gen, b - a - 50.0)
        if g >= 50.0:
            pencereler.append({"oda": oid, "duvar": duvar, "merkez_cm": round((a + b) / 2.0, 1), "genislik_cm": round(g / 5.0) * 5.0})

    def hol_kapisi(o: dict, x0: float, x1: float, ust: bool, sonda: bool):
        g = KAPI.get(o["tip"], 90.0)
        a = max(x0, salon_g)
        sol = sonda or rng.random() < 0.6 or a > x0
        m = a + 12.0 + g / 2.0 if sol else x1 - 12.0 - g / 2.0
        kapilar.append({"oda": o["id"], "duvar": "alt" if ust else "ust", "merkez_cm": round(m, 1), "genislik_cm": g, "mentese": "sol" if sol else "sag"})

    for band, gen, ust in ((y["ust"], y["gu"], True), (y["alt"], y["ga"], False)):
        x = 0.0
        D = Dt if ust else Db
        ic_y, dis_y = (Db + K, H) if ust else (Db, 0.0)
        cephe = "ust" if ust else "alt"
        for i, (b, g) in enumerate(zip(band, gen)):
            x1, sonda = x + g, i == len(band) - 1
            if "oda" in b:
                o = b["oda"]
                salon_serit = y["serit"] and i == 0 and o["tip"] == "salon"
                k = [x, min(ic_y, dis_y), x1, max(ic_y, dis_y)]
                if salon_serit:
                    k = [x, Db, x1, H] if ust else [x, 0.0, x1, Db + K]
                    kapilar.append({"oda": o["id"], "duvar": "sag", "merkez_cm": round(Db + K / 2.0, 1), "genislik_cm": 90.0, "mentese": "sol" if ust else "sag"})
                elif y["serit"] and i == 0 and x1 < salon_g + 125.0:  # mutfak salona açılır
                    kapilar.append({"oda": o["id"], "duvar": "alt" if ust else "ust", "merkez_cm": round(min(x1, salon_g) - 57.0, 1), "genislik_cm": 90.0, "mentese": "sag"})
                else:
                    hol_kapisi(o, x, x1, ust, sonda)
                px1 = x1
                if o["id"] in y["balkonlu"]:  # odanın önünde cephe boyunca balkon
                    b_ = p["balkonlar"][y["balkonlu"].index(o["id"])]
                    ic_k = k[3] - BALKON_D if ust else k[1] + BALKON_D
                    oda_ekle(b_, [x, ic_k, x1, H] if ust else [x, 0.0, x1, ic_k])
                    kapilar.append({"oda": b_["id"], "duvar": "alt" if ust else "ust", "merkez_cm": round(x1 - 78.0, 1), "genislik_cm": 90.0, "mentese": "sol"})
                    k[3 if ust else 1] = ic_k
                    px1 = x1 - 125.0
                oda_ekle(o, k)
                pencere(o["id"], cephe, x, px1, {"salon": 260.0, "oturma": 180.0, "mutfak": 130.0}.get(o["tip"], 150.0))
                if i == 0 and o["tip"] in ("salon", "oturma"):
                    pencere(o["id"], "sol", k[1], k[3], 180.0)
            else:
                _, ic_d = kolon_olcu(b, D)
                ara = ic_y + ic_d if ust else ic_y - ic_d
                oda_ekle(b["ic"], [x, min(ic_y, ara), x1, max(ic_y, ara)])
                hol_kapisi(b["ic"], x, x1, ust, sonda)
                d0, d1 = min(ara, dis_y), max(ara, dis_y)
                oda_ekle(b["dis"], [x, d0, x1, d1])
                if b["sahip"] in y["balkonlu"]:  # sahibinin önünde balkon var: kapı balkon hizasının gerisinde
                    d0, d1 = (d0, H - BALKON_D) if ust else (BALKON_D, d1)
                solda = i > 0 and "oda" in band[i - 1] and band[i - 1]["oda"]["id"] == b["sahip"]
                kapilar.append({"oda": b["dis"]["id"], "duvar": "sol" if solda else "sag", "merkez_cm": round((d0 + d1) / 2.0, 1), "genislik_cm": KAPI[b["dis"]["tip"]], "mentese": "sol"})
                pencere(b["dis"]["id"], cephe, x, x1, 60.0)
            x = x1
    if not y["serit"]:
        pencereler.append({"oda": "antre", "duvar": "sol", "merkez_cm": round(Db + K / 2.0, 1), "genislik_cm": 60.0})

    cek = cekirdek_yap(W, olcu, daire, asansor)
    giris = {"oda": "antre", "duvar": "sag", "merkez_cm": round(Db + K / 2.0, 1), "genislik_cm": 100.0, "mentese": "sol"}
    if teras_cm > 0:  # çatı katı geri çekilir; kalan alan teras olur
        for o in odalar:
            o["kutu"][0] += teras_cm
            o["kutu"][2] += teras_cm
        for a in kapilar + pencereler + [cek["bina_girisi"]]:
            if a["duvar"] in ("alt", "ust"):
                a["merkez_cm"] = round(a["merkez_cm"] + teras_cm, 1)
        for ad, k in cek.items():
            if ad != "bina_girisi":
                k[0] += teras_cm
                k[2] += teras_cm
        odalar.append({"id": "teras", "ad": "Teras", "tip": "balkon", "kutu": [0.0, 0.0, teras_cm, H]})
        solda = [o for o in odalar if abs(o["kutu"][0] - teras_cm) < 1 and o["tip"] in CEPHE]
        hol = [o for o in odalar if abs(o["kutu"][0] - teras_cm) < 1 and o["tip"] in ("antre", "koridor")]
        yer = (sorted(solda, key=lambda o: o["tip"] not in ("salon", "oturma"))[:1] if any(o["tip"] in ("salon", "oturma") for o in solda) else hol or solda or [odalar[0]])[0]  # terasa salondan, yoksa holden çıkılır
        ym = (yer["kutu"][1] + yer["kutu"][3]) / 2.0
        pencereler[:] = [q for q in pencereler if not (q["oda"] == yer["id"] and q["duvar"] == "sol")]
        kapilar.append({"oda": "teras", "duvar": "sag", "merkez_cm": round(ym, 1), "genislik_cm": 90.0, "mentese": "sol"})
    return {"bolum_turu": "konut", "birim": "cm", "giris_kapisi": giris, "cekirdek": cek, "odalar": odalar, "kapilar": kapilar, "pencereler": pencereler}


def dukkan_sablonu(W: float, olcu: dict, daire: int, asansor: bool) -> dict:
    """Zemin kat ticari: tek mekân + çekirdeğe açılan arka hol, WC ve depolar."""
    Db, K, H = olcu["Db"], olcu["K"], olcu["H"]
    x, yc = W - 260.0, Db + K / 2.0
    odalar = [
        {"id": "dukkan", "ad": "Dükkân", "tip": "dukkan", "kutu": [0.0, 0.0, x, H]},
        {"id": "antre", "ad": "Arka Hol", "tip": "antre", "kutu": [x, Db, W, Db + K]},
        {"id": "wc", "ad": "WC", "tip": "wc", "kutu": [x, Db + K, W, Db + K + 190.0]},
        {"id": "depo_1", "ad": "Depo 1", "tip": "depo", "kutu": [x, Db + K + 190.0, W, H]},
        {"id": "depo_2", "ad": "Depo 2", "tip": "depo", "kutu": [x, 0.0, W, Db]},
    ]
    kapilar = [
        {"oda": "dukkan", "duvar": "alt", "merkez_cm": round(x * 0.5, 1), "genislik_cm": 160.0, "mentese": "sol"},
        {"oda": "dukkan", "duvar": "sag", "merkez_cm": yc, "genislik_cm": 90.0, "mentese": "sol"},
        {"oda": "wc", "duvar": "alt", "merkez_cm": x + 52.0, "genislik_cm": 80.0, "mentese": "sol"},
        {"oda": "depo_1", "duvar": "sol", "merkez_cm": round((Db + K + 190.0 + H) / 2.0, 1), "genislik_cm": 80.0, "mentese": "sol"},
        {"oda": "depo_2", "duvar": "sol", "merkez_cm": round(Db * 0.45, 1), "genislik_cm": 80.0, "mentese": "sol"},
    ]
    pencereler = [{"oda": "dukkan", "duvar": "alt", "merkez_cm": round(x * q, 1), "genislik_cm": round(min(260.0, x * 0.28) / 5.0) * 5.0} for q in (0.22, 0.80)]
    pencereler.append({"oda": "dukkan", "duvar": "sol", "merkez_cm": round(H / 2.0, 1), "genislik_cm": 300.0})
    return {"bolum_turu": "dukkan", "birim": "cm", "giris_kapisi": {"oda": "antre", "duvar": "sag", "merkez_cm": yc, "genislik_cm": 100.0, "mentese": "sag"},
            "cekirdek": cekirdek_yap(W, olcu, daire, asansor), "odalar": odalar, "kapilar": kapilar, "pencereler": pencereler}


# ---------------------------------------------------------------------------
# Bina
# ---------------------------------------------------------------------------
def tohum_uret(istek: dict) -> int:
    pb = istek.get("proje_bilgileri", {})
    metin = json.dumps([pb.get("proje_adi", ""), pb.get("adres", ""), istek.get("kat_sayisi"), istek.get("daire")], ensure_ascii=False, sort_keys=True)
    return int(hashlib.sha256(metin.encode("utf-8")).hexdigest()[:6], 16)


def daire_tasarla(istek: dict, olcu: dict, tohum: str, W_hedef: Optional[float], W_azami: float, daire: int, asansor: bool, teras_cm: float = 0.0, gevsek: int = 0) -> Tuple[Optional[dict], dict]:
    """(şablon, program); brüt alan verildiyse odaları ona göre ölçekler."""
    p0 = program_yap(istek)
    s = 1.0
    sonuc = (None, p0)
    for tur in range(5 if p0["brut_m2"] else 1):
        p = copy.deepcopy(p0)
        for o in p["odalar"]:
            if o["tip"] in CEPHE and not o["istenen"]:
                o["alan"] = max(ODA[o["tip"]][2] * 1.02, o["alan"] * s)
        rng = random.Random(f"{tohum}")
        y = yerlesim_ara(p, olcu, rng, W_hedef, W_azami, gevsek)
        if not y:
            break
        sonuc = (sablon_yap(p, y, olcu, rng, daire, asansor, teras_cm), dict(p, W=y["W"], olmayan=y["olmayan"]))
        if p0["brut_m2"]:
            oran = float(p0["brut_m2"]) * 1e4 / (y["W"] * olcu["H"])
            if abs(oran - 1.0) < 0.03:
                break
            s *= oran ** 1.25
    return sonuc


def bir_az(istek: dict) -> dict:
    """Çatı katı için bir yatak odası eksik program (en az 2+1)."""
    y = copy.deepcopy(istek)
    y.pop("brut_m2", None)
    if y.get("odalar"):
        yataklar = [o for o in y["odalar"] if o["tip"] == "yatak"]
        if yataklar and sum(int(o.get("adet", 1)) for o in y["odalar"] if o["tip"] in ("yatak", "ebeveyn_yatak")) > 2:
            son = yataklar[-1]
            if int(son.get("adet", 1)) > 1:
                son["adet"] = int(son["adet"]) - 1
            else:
                y["odalar"].remove(son)
                for o in y["odalar"]:  # çıkarılan odaya bağlı istekler düşer
                    for ad in ("yaninda", "oda"):
                        if ad in o and son.get("ad") and son["ad"] in ([o[ad]] if isinstance(o[ad], str) else o[ad]):
                            o.pop(ad)
            y.pop("tip", None)
        return y
    m = re.fullmatch(r"(\d)\+(\d)", str(y.get("tip", "3+1")).replace(" ", ""))
    if m and int(m[1]) > 2:
        y.setdefault("banyo", 2)
        y["tip"] = f"{int(m[1]) - 1}+{m[2]}"
    return y


def balkonsuz(istek: dict) -> dict:
    """Teraslı çatı katı: balkonun yerini teras tutar."""
    y = copy.deepcopy(istek)
    y["balkon"] = 0
    if y.get("odalar"):
        y["odalar"] = [o for o in y["odalar"] if o["tip"] != "balkon"]
    return y


def bina_tasarla(istek: dict) -> Tuple[dict, List[str]]:
    alan_denetle(istek, ISTEK_ALAN, "istek")
    kat = int(istek.get("kat_sayisi", 3))
    daire = int(istek.get("kat_basina_daire", 2))
    if not 1 <= kat <= 20:
        hata("kat_sayisi 1-20 arasında olmalı.")
    if not 1 <= daire <= 4:
        hata("kat_basina_daire 1-4 arasında olmalı.")
    asansor = bool(istek.get("asansor", kat >= 3))
    tohum = istek.get("tohum")
    tohum = tohum_uret(istek) if tohum is None else tohum
    ana = istek.get("daire", {"tip": "3+1"})
    azami_en, azami_boy = istek.get("azami_en_m"), istek.get("azami_boy_m")
    cw = 440.0 if daire > 2 else (400.0 if asansor else 370.0)
    W_azami = (float(azami_en) * 100.0 - cw) / (1 if daire == 1 else 2) if azami_en else 1e9
    notlar: List[str] = []

    en_iyi, hassas, en_az = None, program_yap(ana)["hassas"], 1e9
    for deneme in range(26 if hassas else 14):  # ilk denemeler rahat ölçüyle, sonrakiler daha geniş toleransla
        rng = random.Random(f"{tohum}/olcu/{deneme}")
        Db, Dt, K = rng.choice([420.0, 430.0, 440.0, 450.0, 460.0]), rng.choice([420.0, 430.0, 440.0, 450.0, 460.0]), rng.choice([140.0, 145.0, 150.0])
        if hassas and deneme % 2:  # m² tutsun diye derinliği de değiştir
            Db, Dt = rng.choice([380.0, 400.0, 480.0, 500.0, 520.0]), rng.choice([400.0, 480.0, 500.0, 520.0])
        if azami_boy:
            pay = float(azami_boy) * 100.0 if daire <= 2 else (float(azami_boy) * 100.0 - ARALIK_CM) / 2.0
            if Db + Dt + K > pay:
                d = math.floor((pay - K) / 2.0 / 5.0) * 5.0
                if d < 400.0:
                    hata(f"bina boyu {azami_boy} m bu düzen için yetersiz; en az {(800 + K) / 100 if daire <= 2 else (1600 + 2 * K + ARALIK_CM) / 100:.1f} m gerekir.")
                Db = Dt = d
        olcu = {"Db": Db, "Dt": Dt, "K": K, "H": Db + Dt + K, "arka_avlu": daire > 2}
        sablon, prog = daire_tasarla(ana, olcu, f"{tohum}/ara/{deneme}", None, W_azami, daire, asansor, 0.0, int(deneme >= (20 if hassas else 6)))
        if sablon and not hassas:
            en_iyi = (olcu, sablon, prog)
            break
        if sablon and sapma(sablon, prog) < en_az - 1e-9:
            en_iyi, en_az = (olcu, sablon, prog), sapma(sablon, prog)
        if en_iyi and (en_az < 0.05 or deneme == 19):
            break
    if not en_iyi:
        hata("bu oda listesi verilen ölçülere sığmadı. Alanları küçültün, 'azami_en_m' değerini büyütün veya oda sayısını azaltın.")
    olcu, ara, prog = en_iyi
    W = prog["W"]
    sablonlar, katlar, istenen = {}, [], {}

    def ekle(sid: str, s: dict, pr: Optional[dict], aciklama: str):
        sablonlar[sid] = {"aciklama": aciklama, **s}
        if pr:
            for ad in pr["eklenen"]:
                notlar.append(f"{aciklama}: ıslak hacmin cephe tarafında boşluk kalmaması için '{ad}' eklendi.")
            istenen[sid] = {o["id"]: o["istenen"] for o in pr["odalar"] + pr["balkonlar"] if o["istenen"]}
            for o in pr["odalar"] + pr["balkonlar"]:
                if o["istenen"]:
                    k = next(q["kutu"] for q in s["odalar"] if q["id"] == o["id"])
                    en, boy = k[2] - k[0], k[3] - k[1]
                    a = en * boy / 1e4
                    if abs(a / o["istenen"] - 1.0) > 0.12:
                        notlar.append(f"{aciklama}: {o['ad']} {o['istenen']:g} m² istendi, düzen gereği {a:.1f} m² oldu.")
                    elif o.get("olcu") and max(abs(u / v - 1.0) for u, v in zip(sorted((en, boy)), o["olcu"])) > 0.12:
                        notlar.append(f"{aciklama}: {o['ad']} {o['olcu'][0]:g}×{o['olcu'][1]:g} cm istendi; alanı tutuyor ama ölçüsü {en:g}×{boy:g} cm oldu.")
            notlar.extend(f"{aciklama}: '{d['metin']}' isteği bu düzende karşılanamadı." for d in pr["olmayan"])

    def farkli_kat(ad: str, spec: dict, W_h: Optional[float], W_a: float, teras: float) -> Tuple[Optional[dict], Optional[dict]]:
        iyi, puan = (None, None), 1e9
        for deneme in range(6):
            gevsek = int(deneme >= 3)
            s, pr = daire_tasarla(spec, olcu, f"{tohum}/{ad}/{deneme}", W_h, W_a, daire, asansor, 0.0, gevsek)
            if s and not (W_h and json.dumps(s["odalar"]) == json.dumps(ara["odalar"])):
                q = sapma(s, pr) if pr["hassas"] else 0.0
                if q < puan - 1e-9:
                    if teras:
                        s, pr = daire_tasarla(spec, olcu, f"{tohum}/{ad}/{deneme}", W_h, W_a, daire, asansor, teras, gevsek)
                    iyi, puan = (s, pr), q
                if puan < 0.05:
                    break
        return iyi

    # Zemin kat
    zemin_istek = istek.get("zemin")
    if zemin_istek and zemin_istek.get("tip") in ("dukkan", "dükkan", "dükkân", "ticari"):
        ekle("zemin_dukkan", dukkan_sablonu(W, olcu, daire, asansor), None, "Zemin Kat Dükkân")
        zemin_id = "zemin_dukkan"
    elif istek.get("katlar_ayni"):
        zemin_id = None
    else:
        s, pr = farkli_kat("zemin", zemin_istek or ana, W, W_azami, 0.0)
        if s is None:
            s, pr = farkli_kat("zemin", zemin_istek or ana, None, W, 0.0)
        if s is None:
            hata("zemin kat programı üst katın genişliğine sığmadı; zemin için daha az oda isteyin.")
        zemin_id = "zemin_" + pr["etiket"].replace("+", "arti")
        ekle(zemin_id, s, pr, f"Zemin Kat {pr['etiket']} Daire")
    ara_id = "ara_" + prog["etiket"].replace("+", "arti")
    if istek.get("katlar_ayni"):
        ara_id = "tip_" + prog["etiket"].replace("+", "arti")
        zemin_id = zemin_id or ara_id
    ekle_ara = lambda: ekle(ara_id, ara, prog, ("Tip Kat " if istek.get("katlar_ayni") else "Ara Kat ") + f"{prog['etiket']} Daire")
    cati_ayri = kat >= 3 and not istek.get("katlar_ayni") and istek.get("cati") != "ara"
    kat_kaydi = lambda kid, no, ad, tip, sid, n: {"kat_id": kid, "kat_no": no, "kat_adi": ad, "kat_tipi": tip, "sablon_id": sid, "kat_basina_birim": daire, "tekrar_kat_sayisi": n}
    katlar.append(kat_kaydi("zemin", 0, "ZEMİN KAT", "zemin", zemin_id, 1))
    ara_sayi = kat - 1 - (1 if cati_ayri else 0)
    if ara_sayi > 0 or zemin_id == ara_id:
        ekle_ara()
    if ara_sayi > 0:
        katlar.append(kat_kaydi("ara", 1, "1. KAT" if ara_sayi == 1 else f"1–{ara_sayi}. KATLAR", "normal", ara_id, ara_sayi))
    if cati_ayri:
        spec = istek.get("cati") or bir_az(ana)
        s, pr, puan = None, None, 1e9
        for geri in (350.0, 300.0, 250.0, 200.0, 150.0, 0.0):  # geri çekme payı teras olur
            for aday in ([spec] if istek.get("cati") or not geri else [balkonsuz(spec), spec]):
                s1, pr1 = farkli_kat("cati", aday, W - geri, W_azami, geri)
                if s1:
                    q = sapma(s1, pr1) if pr1["hassas"] else 0.0  # m² verildiyse teras için odaları daraltma
                    if q < puan - 0.02:
                        s, pr, puan = s1, pr1, q
                    break
            if puan < 0.12:
                break
        if s is None:
            s, pr = farkli_kat("cati", spec, None, W, 0.0)
        if s is None:
            hata("çatı katı programı alt katın genişliğine sığmadı; çatı için daha az oda isteyin.")
        if not any(o["id"] == "teras" for o in s["odalar"]):
            notlar.append("Çatı katı geri çekilmedi: istenen odalar daha dar alana yerleşmedi. Teras için 'cati' alanına daha az odalı bir daire yazın.")
        cid = "cati_" + pr["etiket"].replace("+", "arti")
        ekle(cid, s, pr, f"Çatı Katı {pr['etiket']} Daire")
        katlar.append(kat_kaydi("cati", kat - 1, "ÇATI KATI", "cati", cid, 1))
    if sum(s["bolum_turu"] == "konut" for s in sablonlar.values()) > 1:
        notlar.append("Katlar farklı olduğu için banyo ve mutfaklar alt alta gelmeyebilir; pis su ve havalandırma düşeylerini mimarla kontrol edin. Hepsi aynı hizada olsun istenirse 'katlar_ayni': true yazın.")
    en = W * (1 if daire == 1 else 2) + cw
    boy = olcu["H"] if daire <= 2 else 2 * olcu["H"] + ARALIK_CM
    if azami_en and en > float(azami_en) * 100.0 + 1:
        notlar.append(f"Bina eni {en / 100:.1f} m; istenen {azami_en} m sınırını aşıyor.")
    if daire > 2:
        notlar.append(f"Arka arkaya duran daireler arasında {ARALIK_CM / 100:g} m açık boşluk bırakıldı; imar durumuna göre mimarla kontrol edin.")
    by = {"her_kat_ayni": False, "kat_yuksekligi_m": 3.0, "bodrum_var": bool(istek.get("bodrum", False)), "asansor_var": asansor,
          "asansor_guc_w": 7500, "hidrofor_guc_w": 2200, "kofra_mesafesi_m": 12.0, "toprak_ozdirenci_ohm_m": 100.0,
          **istek.get("bina_yapisi", {}), "kroki_tasarim": {"tohum": tohum, "notlar": notlar, "istenen_m2": istenen}}
    data = {"proje_bilgileri": {"proje_adi": "Konut Binası Elektrik Tesisat Projesi", "adres": "-", "muellif": "Yetkili elektrik mühendisi", **istek.get("proje_bilgileri", {})},
            "bina_yapisi": by, "katlar": katlar, "kroki_sablonlari": sablonlar, **({"vaziyet": istek["vaziyet"]} if istek.get("vaziyet") else {})}
    ozet = [f"Bina oturumu: {en / 100:.2f} × {boy / 100:.2f} m, {kat} kat × {daire} daire, tohum {tohum}"]
    return data, ozet


# ---------------------------------------------------------------------------
# PNG kroki
# ---------------------------------------------------------------------------
RENK = {"salon": "#fdf3dc", "oturma": "#fdf3dc", "mutfak": "#e6f4ea", "ebeveyn_yatak": "#e8eefb", "yatak": "#e8eefb", "banyo": "#dff3f7", "wc": "#dff3f7",
        "balkon": "#f1f1ee", "antre": "#ffffff", "koridor": "#ffffff", "depo": "#f3ece4", "dukkan": "#fbe9e7"}


def kapi_png(ax, kutu, k, genis=2.0):
    x0, y0, x1, y1 = kutu
    d, m, g = k["duvar"], k["merkez_cm"], k["genislik_cm"]
    yatay = d in ("alt", "ust")
    s = {"alt": y0, "ust": y1, "sol": x0, "sag": x1}[d]
    ic = 1.0 if d in ("alt", "sol") else -1.0
    pm, pk = (m - g / 2, m + g / 2) if k.get("mentese", "sol") == "sol" else (m + g / 2, m - g / 2)
    nokta = (lambda b, q: (b, s + q)) if yatay else (lambda b, q: (s + q, b))
    a, b, c = nokta(pm, 0), nokta(pk, 0), nokta(pm, ic * g)
    ax.plot([a[0], b[0]], [a[1], b[1]], color="white", lw=genis * 2.6, zorder=4, solid_capstyle="butt")
    ax.plot([a[0], c[0]], [a[1], c[1]], color="#8a5a2b", lw=1.3, zorder=5)
    t1, t2 = math.degrees(math.atan2(c[1] - a[1], c[0] - a[0])), math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    if (t2 - t1) % 360 > 180:
        t1, t2 = t2, t1
    ax.add_patch(Arc(a, 2 * g, 2 * g, theta1=t1, theta2=t2, color="#8a5a2b", lw=0.8, zorder=5))


def kat_png(kat: dict, data: dict, yol: str):
    st = data["kroki_sablonlari"][kat["sablon_id"]]
    asansor = data["bina_yapisi"]["asansor_var"]
    cek = kroki_cekirdek(st["cekirdek"], asansor)
    x0, y0, x1, y1 = cek["kutu"]
    ax_, ay_ = d_otele(AYNA_X, x0 + x1, 0.0), d_otele(AYNA_Y, 0.0, y0 + y1)
    D = [BIRIM_D, ax_, ay_, d_carp(ax_, ay_)][:kat["kat_basina_birim"]]
    kutular = [d_kutu(q, o["kutu"]) for q in D for o in st["odalar"]] + [cek["kutu"]]
    X0, Y0, X1, Y1 = (f(k[i] for k in kutular) for i, f in enumerate((min, min, max, max)))
    w, h = X1 - X0, Y1 - Y0
    fig, ax = plt.subplots(figsize=(16, max(6.5, 16 * (h + 330) / (w + 300))))
    oda = {o["id"]: o for o in st["odalar"]}
    for i, q in enumerate(D):
        for o in st["odalar"]:
            k = d_kutu(q, o["kutu"])
            if o["tip"] == "balkon":  # dış kenarı duvar değil korkuluktur
                ax.add_patch(Rectangle((k[0], k[1]), k[2] - k[0], k[3] - k[1], fc=RENK["balkon"], ec="#c9c9c0", lw=0, hatch="++", zorder=1.8))
                for a_, b_ in dis_kenarlar(k, [z for z in kutular if z != k]):
                    ax.plot([a_[0], b_[0]], [a_[1], b_[1]], color="#222", lw=0.9, zorder=2.5)
            else:
                ax.add_patch(Rectangle((k[0], k[1]), k[2] - k[0], k[3] - k[1], fc=RENK.get(o["tip"], "white"), ec="#222", lw=2.4, zorder=2))
            en, boy = k[2] - k[0], k[3] - k[1]
            dik = boy > en * 1.5 and en < 210
            pt = max(5.5, min(10.0, (boy if dik else en) / (9.0 if len(o["ad"]) > 9 else 7.0) * 1000.0 / w / 2.2))
            ax.text((k[0] + k[2]) / 2, (k[1] + k[3]) / 2, f"{o['ad']}\n{en * boy / 1e4:.1f} m²\n{en / 100:.2f}×{boy / 100:.2f}", ha="center", va="center", fontsize=pt, rotation=90 if dik else 0, zorder=6, **({"bbox": dict(fc=RENK["balkon"], ec="none", pad=1.5)} if o["tip"] == "balkon" else {}))
        for p in st["pencereler"]:
            pp, k = aciklik_donustur(q, p, oda[p["oda"]]["kutu"]), d_kutu(q, oda[p["oda"]]["kutu"])
            m, g = pp["merkez_cm"], pp["genislik_cm"] / 2
            s = {"alt": k[1], "ust": k[3], "sol": k[0], "sag": k[2]}[pp["duvar"]]
            u = ([m - g, m + g], [s, s]) if pp["duvar"] in ("alt", "ust") else ([s, s], [m - g, m + g])
            ax.plot(*u, color="white", lw=5, zorder=4, solid_capstyle="butt")
            ax.plot(*u, color="#2f7fc1", lw=2.2, zorder=5, solid_capstyle="butt")
        for p in st["kapilar"] + [st["giris_kapisi"]]:
            kapi_png(ax, d_kutu(q, oda[p["oda"]]["kutu"]), aciklik_donustur(q, p, oda[p["oda"]]["kutu"]))
        tum = [d_kutu(q, o["kutu"]) for o in st["odalar"]]
        ust = max(k[3] for k in tum) >= Y1 - 1
        ax.text((min(k[0] for k in tum) + max(k[2] for k in tum)) / 2, (Y1 + 45) if ust else (Y0 - 60), f"DAİRE {'ABCD'[i]} — {st['aciklama']}", ha="center", fontsize=11, weight="bold")
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#f7f7f7", ec="#222", lw=2.4, zorder=1.5))
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="none", ec="#222", lw=2.4, zorder=2.4))
    for ad, et, renk in (("merdiven_kutu", "Merdiven", "#d9d9d9"), ("asansor_kutu", "Asansör", "#cfd8dc"), ("saft_kutu", "Şaft", "#ffe0b2")):
        k = cek.get(ad)
        if k:
            ax.add_patch(Rectangle((k[0], k[1]), k[2] - k[0], k[3] - k[1], fc=renk, ec="#222", lw=1.4, zorder=3))
            if ad == "merdiven_kutu":
                for j in range(1, 10):
                    yy = k[1] + (k[3] - k[1] - 110) * j / 9
                    ax.plot([k[0], k[2]], [yy, yy], color="#666", lw=0.7, zorder=3.5)
            ax.text((k[0] + k[2]) / 2, (k[1] + k[3]) / 2, et, ha="center", va="center", fontsize=8, zorder=6, bbox=dict(fc="white", ec="none", pad=1, alpha=0.8))
    if kat["kat_tipi"] == "zemin":
        kapi_png(ax, cek["kutu"], st["cekirdek"]["bina_girisi"])
        ax.text(st["cekirdek"]["bina_girisi"]["merkez_cm"], y0 - 40, "BİNA GİRİŞİ", ha="center", fontsize=10, weight="bold", color="#b71c1c")
    alt = Y0 - 115
    ax.annotate("", (X0, alt), (X1, alt), arrowprops=dict(arrowstyle="<->", color="#444"))
    ax.text((X0 + X1) / 2, alt - 34, f"{w / 100:.2f} m", ha="center", fontsize=10)
    ax.annotate("", (X0 - 60, Y0), (X0 - 60, Y1), arrowprops=dict(arrowstyle="<->", color="#444"))
    ax.text(X0 - 92, (Y0 + Y1) / 2, f"{h / 100:.2f} m", rotation=90, va="center", fontsize=10)
    ax.set_title(f"{kat['kat_adi']} — ÖN TASARIM KROKİSİ (mimari proje yerine geçmez)", fontsize=13, weight="bold")
    ax.set_xlim(X0 - 140, X1 + 60)
    ax.set_ylim(alt - 60, Y1 + 90)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.savefig(yol, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description="Oda bilgisinden kat planı (kroki) tasarlar")
    ap.add_argument("yollar", nargs="+", help="[istek.json] cikti_dizini")
    ap.add_argument("--tip", help="ör. 3+1")
    ap.add_argument("--banyo", type=int, help="banyo sayısı")
    ap.add_argument("--wc", type=int, nargs="?", const=1, help="ayrı WC sayısı")
    ap.add_argument("--balkon", type=int, nargs="?", const=1, help="balkon sayısı (0: balkonsuz)")
    ap.add_argument("--brut", type=float, help="daire brüt alanı (m²)")
    ap.add_argument("--kat", type=int, help="toplam kat sayısı (zemin dahil)")
    ap.add_argument("--daire", type=int, help="kattaki daire sayısı")
    ap.add_argument("--asansorsuz", action="store_true")
    ap.add_argument("--bodrum", action="store_true")
    ap.add_argument("--tohum", type=int, help="farklı sayı = farklı plan")
    a = ap.parse_args()
    if len(a.yollar) > 2:
        ap.error("en çok iki yol verin: [istek.json] cikti_dizini")
    istek = {}
    if len(a.yollar) == 2:
        with open(a.yollar[0], encoding="utf-8") as f:
            istek = json.load(f)
    daire = istek.setdefault("daire", {})
    for ad, v in (("tip", a.tip), ("banyo", a.banyo), ("wc", a.wc), ("balkon", a.balkon), ("brut_m2", a.brut)):
        if v is not None:
            daire[ad] = v
    for ad, v in (("kat_sayisi", a.kat), ("kat_basina_daire", a.daire), ("tohum", a.tohum)):
        if v is not None:
            istek[ad] = v
    if a.asansorsuz:
        istek["asansor"] = False
    if a.bodrum:
        istek["bodrum"] = True
    if not daire:
        hata("oda bilgisi yok: --tip 3+1 yazın veya istek.json içinde 'daire' verin.")
    data, ozet = bina_tasarla(istek)
    cikti = a.yollar[-1]
    os.makedirs(cikti, exist_ok=True)
    yol = os.path.join(cikti, "bina.json")
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("\n".join(ozet))
    for kat in data["katlar"]:
        st = data["kroki_sablonlari"][kat["sablon_id"]]
        png = os.path.join(cikti, f"kroki_{kat['kat_id']}.png")
        kat_png(kat, data, png)
        print(f"\n{kat['kat_adi']} — {st['aciklama']} -> {png}")
        ist = data["bina_yapisi"]["kroki_tasarim"]["istenen_m2"].get(kat["sablon_id"], {})
        for o in st["odalar"]:
            k = o["kutu"]
            print(f"  {o['ad']:<22} {(k[2] - k[0]) / 100:5.2f} × {(k[3] - k[1]) / 100:5.2f} m = {(k[2] - k[0]) * (k[3] - k[1]) / 1e4:5.1f} m²" + (f"  (istenen {ist[o['id']]:g})" if o["id"] in ist else ""))
    for n in data["bina_yapisi"]["kroki_tasarim"]["notlar"]:
        print(f"NOT: {n}")
    print(f"\nBaşarılı: {yol}\nBu ön tasarımdır; kullanıcı krokiyi onayladıktan sonra kroki_olcek.py dogrula ile devam edin.")


if __name__ == "__main__":
    main()
