#!/usr/bin/env python3
"""
kontrol_onizle.py
Üretilen DXF'i ÇİZİMDEN okuyarak denetler: sembol, hat, kapı ve kolonların yeri
ile boyunu DXF'ten ölçer, gerilim düşümünü, aydınlığı ve malzeme sayılarını bu
ölçülerle yeniden hesaplar ve hesap_plan.json ile karşılaştırır. Sonra her paftayı beyaz zeminde PNG ve gerçek
kâğıt boyutunda (1:50) çok sayfalı PDF olarak dışa aktarır.

Kullanım:
  python3 kontrol_onizle.py <proje.dxf> <hesap_plan.json> <onizleme_dizini> [--pdf <cikti.pdf>] [--sadece-denetim]
"""

import argparse
import json
import math
import os
import sys
from typing import Dict, List, Tuple

import ezdxf
from ezdxf import bbox
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from aydinlatma_metraj import KIRLENME, oda_indeksi, verim

# Baskı renkleri: AutoCAD'in koyu zemin renkleri beyaz kâğıtta okunmaz
BASKI_RENK = {
    "PAFTA_ANTET": "#111111", "MIMARI_DUVAR": "#1f2937", "MIMARI_DOGRAMA": "#6b7280", "MIMARI_YAZI": "#374151",
    "AYDINLATMA": "#15803d", "PRIZ": "#c81e1e", "ORTAK_ALAN": "#a21caf", "ZAYIF_AKIM": "#1d4ed8", "TOPRAKLAMA": "#4d7c0f",
    "PANO": "#0e7490", "KOLON_HATTI": "#c2410c", "KOLON_SEMASI": "#0e7490", "TABLO": "#1f2937", "YAZI": "#111111", "YANGIN_IHBAR": "#dc2626", "KAMERA": "#7e22ce",
}
ISLAK = ("banyo", "wc", "balkon")
RCD_STANDART = (25, 40, 63, 80, 100, 125)
# Denetimin kendi tablosu (TS HD 60364-5-52, PVC/Cu, B1, 2 yüklü iletken)
DEDEKTORLU = {"salon", "oturma", "ebeveyn_yatak", "yatak", "antre", "koridor", "dukkan"}  # duman; mutfakta ısı
IZ_LINYE = {1.5: 17.5, 2.5: 24, 4: 32, 6: 41, 10: 57}
# EİTY Çizelge-13: kesite göre en büyük kesici (A). 1. grup boru içi tek damarlı (linye), 2. grup çok damarlı kablo (kolon)
CIZ13_LINYE = {1.5: 16, 2.5: 20, 4: 25, 6: 35, 10: 50, 16: 63, 25: 80}
CIZ13_KABLO = {4: 35, 6: 50, 10: 63, 16: 80, 25: 100, 35: 125, 50: 160, 70: 224, 95: 250, 120: 300}
PRIZ_ANMA_A = 16

Kutu = Tuple[float, float, float, float]


def kesisim(a: Kutu, b: Kutu) -> Tuple[float, float]:
    return min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])


def govde_kutulari(kat: dict) -> List[Kutu]:
    """Bina gövdesi: odalar, cepheye gömülü balkonlar, çekirdek ve varsa dışa bitişik asansör kuyusu."""
    cek, ic = kat["cekirdek"], []
    for b in kat["birimler"]:
        oda = [tuple(o["kutu"]) for o in b["odalar"] if o["tip"] != "balkon"]
        z = [f(k[i] for k in oda) for i, f in enumerate((min, min, max, max))]
        ic += oda + [(max(k[0], z[0]), max(k[1], z[1]), min(k[2], z[2]), min(k[3], z[3])) for k in (o["kutu"] for o in b["odalar"] if o["tip"] == "balkon")]
    ic = [k for k in ic if k[2] - k[0] > 5 and k[3] - k[1] > 5]
    return ic + [tuple(cek["kutu"])] + ([tuple(cek["asansor_kutu"])] if cek.get("asansor_kapi") else [])


def icinde(p, kutular: List[Kutu], pay: float) -> bool:
    return any(k[0] - pay <= p[0] <= k[2] + pay and k[1] - pay <= p[1] <= k[3] + pay for k in kutular)


def bilgi(e) -> Dict[str, str]:
    if not e.has_xdata("KBEP"):
        return {}
    return dict(t.value.split("=", 1) for t in e.get_xdata("KBEP") if t.code == 1000 and "=" in t.value)


def yakin(p, q, tol: float = 1.0) -> bool:
    return abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol


def ulasilan(hatlar: List[dict], saft: Kutu) -> List[Tuple[float, float]]:
    """Şafttan başlayıp uç uca bağlı hatlarla varılabilen noktalar."""
    uclar = [(q["nokta"][0], q["nokta"][-1]) for q in hatlar if q["katman"] != "TOPRAKLAMA"]
    varilan = [n for u in uclar for n in u if saft[0] <= n[0] <= saft[2] and saft[1] <= n[1] <= saft[3]]
    degisti = True
    while degisti:
        degisti, kalan = False, []
        for u in uclar:
            if any(yakin(n, v) for n in u for v in varilan):
                varilan += u
                degisti = True
            else:
                kalan.append(u)
        uclar = kalan
    return varilan


class Pafta:
    """Bir paftadaki DXF öğeleri, plan koordinatına çevrilmiş olarak."""

    def __init__(self, meta: dict, ogeler: list, onbellek):
        self.meta, self.ogeler = meta, ogeler
        ox, oy = meta["orijin"] or meta["sinir"][:2]
        self.semboller, self.hatlar, self.yaylar, self.cizgiler, self.metinler = [], [], [], [], []
        for e in ogeler:
            t = e.dxftype()
            if t == "INSERT":
                b = bbox.extents([e], fast=True, cache=onbellek)
                self.semboller.append({"blok": e.dxf.name, "xy": (e.dxf.insert.x - ox, e.dxf.insert.y - oy), "katman": e.dxf.layer, "aci": e.dxf.rotation,
                                       "kutu": (b.extmin.x - ox, b.extmin.y - oy, b.extmax.x - ox, b.extmax.y - oy), **bilgi(e)})
            elif t == "LWPOLYLINE" and e.has_xdata("KBEP"):
                self.hatlar.append({"nokta": [(x - ox, y - oy) for x, y in e.get_points("xy")], "katman": e.dxf.layer, **bilgi(e)})
            elif t == "ARC":
                self.yaylar.append((e.dxf.center.x - ox, e.dxf.center.y - oy, e.dxf.radius))
            elif t == "LINE" and e.has_xdata("KBEP"):
                self.cizgiler.append({"a": (e.dxf.start.x - ox, e.dxf.start.y - oy), "b": (e.dxf.end.x - ox, e.dxf.end.y - oy), **bilgi(e)})
            elif t == "TEXT" and e.dxf.text.strip():
                b = bbox.extents([e], cache=onbellek)
                self.metinler.append((e.dxf.text.strip(), (b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y), e.dxf.layer, e.dxf.height))


def boy_m(noktalar) -> float:
    return sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(noktalar, noktalar[1:])) / 100.0


def aciklik(kutu, k) -> Tuple[Kutu, Tuple[float, float], Tuple[float, float]]:
    """(açıklık kutusu, küçük uç, büyük uç)"""
    x0, y0, x1, y1 = kutu
    g, m = float(k["genislik_cm"]) / 2.0, float(k["merkez_cm"])
    s = {"alt": y0, "ust": y1, "sol": x0, "sag": x1}[k["duvar"]]
    if k["duvar"] in ("alt", "ust"):
        return (m - g, s - 16.0, m + g, s + 16.0), (m - g, s), (m + g, s)
    return (s - 16.0, m - g, s + 16.0, m + g), (s, m - g), (s, m + g)


def denetim_yap(doc, plan: dict, meta: dict) -> List[dict]:
    sonuc: List[dict] = []
    ho = plan["hesap_ozeti"]
    onbellek = bbox.Cache()

    def ekle(baslik: str, hatalar: List[str], tamam: str):
        tekil = list(dict.fromkeys(hatalar))
        sonuc.append({"kod": f"{len(sonuc) + 1:02d}", "baslik": baslik, "durum": "GEÇTİ" if not tekil else "KALDI",
                      "detay": tamam if not tekil else "; ".join(tekil[:6]) + (f" (+{len(tekil) - 6})" if len(tekil) > 6 else "")})

    # Öğeleri paftalara ayır
    adim = meta["paftalar"][1]["sinir"][0] - meta["paftalar"][0]["sinir"][0]
    gruplar: Dict[int, list] = {i: [] for i in range(len(meta["paftalar"]))}
    for e in doc.modelspace():
        t = e.dxftype()
        x = e.dxf.insert.x if t in ("INSERT", "TEXT") else e.dxf.center.x if t in ("ARC", "CIRCLE") else e.dxf.start.x if t == "LINE" else e[0][0]
        if t == "TEXT" and e.dxf.hasattr("align_point"):
            x = e.dxf.align_point.x
        gruplar[min(max(int((x + 150.0) // adim), 0), len(gruplar) - 1)].append(e)
    paftalar = [Pafta(m, gruplar[i], onbellek) for i, m in enumerate(meta["paftalar"])]
    tur = lambda t: [p for p in paftalar if p.meta["tur"] == t]
    kat_map = {k["kat_id"]: k for k in plan["kat_planlari"]}

    # Dosya, ölçek, yazı
    aud = doc.audit()
    ekle("DXF bütünlüğü", [f"{len(aud.errors)} hata"] if aud.errors else [], "audit hatasız")
    h = []
    for m in meta["paftalar"]:
        psp = doc.layouts.get(m["layout"])
        vps = [v for v in psp.query("VIEWPORT") if v.dxf.id != 1]
        if len(vps) != 1:
            h.append(f"{m['layout']}: görünüm penceresi {len(vps)}")
            continue
        olcek = vps[0].dxf.view_height * 10.0 / vps[0].dxf.height
        if abs(olcek - 50.0) > 0.1:
            h.append(f"{m['layout']}: 1:{olcek:.1f}")
        if abs(psp.dxf.paper_width - meta["pafta_w"] / 5.0) > 1 or abs(psp.dxf.paper_height - meta["pafta_h"] / 5.0) > 1:
            h.append(f"{m['layout']}: kâğıt {psp.dxf.paper_width:.0f}×{psp.dxf.paper_height:.0f}")
    ekle("Pafta ölçeği gerçekten 1:50", h, f"{len(meta['paftalar'])} pafta, {meta['kagit']}")
    h = [f"P{p.meta['pafta_no']} '{t[:18]}' {b * 0.2:.1f} mm" for p in paftalar for t, _, _, b in p.metinler if b < 12.49]
    h += [f"blok {b.name}: {t.dxf.height * 0.2:.1f} mm" for b in doc.blocks if not b.name.startswith("*") for t in b.query("TEXT") if t.dxf.height < 8.99]
    ekle("Yazı boyu (≥2,5 mm; sembol içi ≥1,8 mm)", h, "tüm yazılar okunur boyda")

    # Yazı çakışması ve taşması
    h = []
    for p in paftalar:
        x0, y0, x1, y1 = p.meta["sinir"]
        ms = p.metinler
        for t, k, _, _ in ms:
            if k[0] < x0 + 50 or k[1] < y0 + 50 or k[2] > x1 - 50 or k[3] > y1 - 50:
                h.append(f"P{p.meta['pafta_no']} çerçeve dışı '{t[:20]}'")
        sirali = sorted(ms, key=lambda q: q[1][0])
        for i, (t1, a, _, _) in enumerate(sirali):
            for t2, b, _, _ in sirali[i + 1:]:
                if b[0] > a[2]:
                    break
                gx, gy = kesisim(a, b)
                if gx > 3.0 and gy > 3.0:
                    h.append(f"P{p.meta['pafta_no']} '{t1[:16]}' ∩ '{t2[:16]}'")
    ekle("Yazılar çakışmıyor, çerçeveden taşmıyor", h, "çakışma yok")

    # Kat planları
    kapi_h, taraf_h, islak_h, pano_h, bag_h, kolon_h = [], [], [], [], [], []
    linye_yol: Dict[Tuple[str, str], Tuple[float, float]] = {}  # (kat/birim, linye) -> (moment, boy)
    kolon_boy: Dict[Tuple[str, str], float] = {}
    for p in tur("kuvvetli") + tur("zayif"):
        kat = kat_map[p.meta["kat_id"]]
        kuvvetli = p.meta["tur"] == "kuvvetli"
        cek = kat["cekirdek"]
        ad_kat = p.meta["kat_id"]
        acik: List[Tuple[str, Kutu]] = []
        pencere: List[Tuple[str, Kutu]] = []
        kapi_onu: List[Tuple[str, Kutu]] = []
        for b in kat["birimler"]:
            oda = {o["id"]: o for o in b["odalar"]}
            for q in b["pencereler"]:
                pencere.append((f"{b['birim_adi']}/{q['oda']} penceresi", aciklik(oda[q["oda"]]["kutu"], q)[0]))
            for q in b["kapilar"] + [b["giris_kapisi"]]:
                k, u0, u1 = aciklik(oda[q["oda"]]["kutu"], q)
                acik.append((f"{b['birim_adi']}/{q['oda']} kapısı", k))
                mentese = next((u for u in (u0, u1) if any(yakin(u, y, 1.0) and abs(y[2] - q["genislik_cm"]) < 1 for y in p.yaylar)), None)
                if mentese is None:
                    kapi_h.append(f"{ad_kat} {b['birim_adi']}/{q['oda']}: kapı yayı çizilmemiş")
                    continue
                kol = u1 if mentese == u0 else u0
                ilk = next((z for z in b["kapilar"] if z["oda"] == q["oda"]), b["giris_kapisi"])
                if kuvvetli and q is ilk:
                    an = [s for s in p.semboller if s["blok"].startswith("ANAHTAR") and s.get("birim") == b["birim_adi"] and s.get("oda") == q["oda"]]
                    uz = lambda s, u: math.hypot(s["xy"][0] - u[0], s["xy"][1] - u[1])
                    if not an:
                        taraf_h.append(f"{ad_kat} {b['birim_adi']}/{q['oda']}: anahtar yok")
                    elif not any(uz(s, kol) < uz(s, mentese) and uz(s, kol) <= 95.0 for s in an):
                        taraf_h.append(f"{ad_kat} {b['birim_adi']}/{q['oda']}: anahtar kapı kolunun yanında değil")
                if not kuvvetli and q is b["giris_kapisi"]:
                    for s in p.semboller:
                        if s["blok"] == "ZIL_BUTONU" and kesisim(s["kutu"], tuple(v + d for v, d in zip(b["kutu"], (-40, -40, 40, 40))))[0] > 0:
                            d_kol, d_men = math.hypot(s["xy"][0] - kol[0], s["xy"][1] - kol[1]), math.hypot(s["xy"][0] - mentese[0], s["xy"][1] - mentese[1])
                            if min(d_kol, d_men) < 80 and d_men < d_kol:
                                taraf_h.append(f"{ad_kat} {b['birim_adi']}: zil menteşe tarafında")
            gk = b["giris_kapisi"]
            k = oda[gk["oda"]]["kutu"]
            if kuvvetli:
                gx_, gy_ = {"sag": (k[2], gk["merkez_cm"]), "sol": (k[0], gk["merkez_cm"]), "ust": (gk["merkez_cm"], k[3]), "alt": (gk["merkez_cm"], k[1])}[gk["duvar"]]
                dt = [s["xy"] for s in p.semboller if s["blok"] == "PANO_TALI" and s.get("birim") == b["birim_adi"]]
                if not dt:
                    pano_h.append(f"{ad_kat} {b['birim_adi']}: daire panosu yok")
                elif min(abs(q[0] - gx_) + abs(q[1] - gy_) for q in dt) > 600.0:
                    pano_h.append(f"{ad_kat} {b['birim_adi']}: daire panosu giriş kapısından {min(abs(q[0] - gx_) + abs(q[1] - gy_) for q in dt) / 100.0:.1f} m uzakta")
            g, m = gk["genislik_cm"] / 2.0, gk["merkez_cm"]
            kapi_onu.append((f"{b['birim_adi']} giriş kapısı", {"sag": (k[2], m - g, k[2] + 90, m + g), "sol": (k[0] - 90, m - g, k[0], m + g), "ust": (m - g, k[3], m + g, k[3] + 90), "alt": (m - g, k[1] - 90, m + g, k[1])}[gk["duvar"]]))
        if cek.get("bina_girisi"):
            acik.append(("bina girişi", aciklik(cek["kutu"], cek["bina_girisi"])[0]))
            x0, y0, x1, y1 = cek["kutu"]
            g, m = cek["bina_girisi"]["genislik_cm"] / 2.0, cek["bina_girisi"]["merkez_cm"]
            kapi_onu.append(("bina girişi", {"alt": (m - g, y0, m + g, y0 + 90), "ust": (m - g, y1 - 90, m + g, y1), "sol": (x0, m - g, x0 + 90, m + g), "sag": (x1 - 90, m - g, x1, m + g)}[cek["bina_girisi"]["duvar"]]))
        for q in cek.get("pencereler", []):
            pencere.append(("sahanlık penceresi", aciklik(cek["kutu"], q)[0]))
        if cek.get("asansor_kapi"):
            x0, y0, x1, y1 = cek["kutu"]
            g, m = cek["asansor_kapi"]["genislik_cm"] / 2.0, cek["asansor_kapi"]["merkez_cm"]
            kapi_onu.append(("asansör kapısı", {"alt": (m - g, y0, m + g, y0 + 90), "ust": (m - g, y1 - 90, m + g, y1), "sol": (x0, m - g, x0 + 90, m + g), "sag": (x1 - 90, m - g, x1, m + g)}[cek["asansor_kapi"]["duvar"]]))
        if cek.get("asansor_ic_kapi"):
            x0, y0, x1, y1 = cek["asansor_kutu"]
            g, m = cek["asansor_ic_kapi"]["genislik_cm"] / 2.0, cek["asansor_ic_kapi"]["merkez_cm"]
            kapi_onu.append(("asansör kapısı", {"alt": (m - g, y0 - 90, m + g, y0), "ust": (m - g, y1, m + g, y1 + 90), "sol": (x0 - 90, m - g, x0, m + g), "sag": (x1, m - g, x1 + 90, m + g)}[cek["asansor_ic_kapi"]["duvar"]]))
        engel = [(ad, tuple(cek[a])) for ad, a in (("merdiven", "merdiven_kutu"), ("asansör", "asansor_kutu"), ("şaft", "saft_kutu")) if cek.get(a)]
        for ad, k in kapi_onu:
            for ead, e in engel:
                gx, gy = kesisim(k, e)
                if gx > 3 and gy > 3:
                    kapi_h.append(f"{ad_kat} {ad} önünde {ead} var")

        for s in p.semboller:
            if s["blok"].startswith("ARMATUR") or s["blok"] in ("BUAT", "YANGIN_DEDEKTOR", "ISI_DEDEKTOR") or s.get("etiket") == "Kabin interkom":
                continue
            for ad, k in acik:
                gx, gy = kesisim(s["kutu"], k)
                if gx > 2 and gy > 2:
                    kapi_h.append(f"{ad_kat} {s['blok']} {ad} açıklığında")
            if s["blok"].startswith(("ANAHTAR", "PANO", "ZAYIF", "YANGIN", "KAMERA_KAYIT")):
                for ad, k in pencere:
                    gx, gy = kesisim(s["kutu"], k)
                    if gx > 2 and gy > 2:
                        kapi_h.append(f"{ad_kat} {s['blok']} {ad} üstünde")
            if s["blok"].startswith(("PANO", "ZAYIF", "MOTOR", "YANGIN", "KAMERA_KAYIT", "ASANSOR_INTERKOM")):
                for ad, k in engel + kapi_onu:
                    gx, gy = kesisim(s["kutu"], k)
                    if gx > 1 and gy > 1:
                        pano_h.append(f"{ad_kat} {s.get('etiket', s['blok'])}: {ad} alanında")
        if kuvvetli and kat["kat_tipi"] == "zemin":
            for blok, etiket in (("PANO_ANA", "ASP"), ("PANO_TALI", "MP")):
                if not any(s["blok"] == blok and s.get("etiket") == etiket for s in p.semboller):
                    pano_h.append(f"{ad_kat}: {etiket} planda yok")
        if not kuvvetli:
            uclar = ulasilan(p.hatlar, cek["saft_kutu"])
            bag_h += [f"{ad_kat} zayıf akım {s.get('etiket') or s['blok']}: şafta bağlı değil" for s in p.semboller if not any(yakin(s["xy"], u) for u in uclar)]
            continue

        # Islak hacim
        for b in kat["birimler"]:
            for o in b["odalar"]:
                if o["tip"] not in ISLAK:
                    continue
                k = o["kutu"]
                for s in p.semboller:
                    ic = k[0] < s["xy"][0] < k[2] and k[1] < s["xy"][1] < k[3]
                    if ic and s["blok"].startswith("PRIZ") and s["blok"] != "PRIZ_ETANS":
                        islak_h.append(f"{ad_kat} {b['birim_adi']}/{o['id']}: {s['blok']}")
                    if ic and s["blok"].startswith("ARMATUR") and s["blok"] != "ARMATUR_ETANS":
                        islak_h.append(f"{ad_kat} {b['birim_adi']}/{o['id']}: etanş olmayan armatür")
                    if ic and o["tip"] != "balkon" and s["blok"].startswith("ANAHTAR"):
                        islak_h.append(f"{ad_kat} {b['birim_adi']}/{o['id']}: anahtar içeride")

        # Hat sürekliliği ve boyları: DT -> 1. sorti -> 2. sorti ...
        for b in kat["birimler"]:
            dt = next((s for s in p.semboller if s["blok"] == "PANO_TALI" and s.get("birim") == b["birim_adi"]), None)
            if dt is None:
                kolon_h.append(f"{ad_kat} {b['birim_adi']}: DT yok")
                continue
            kol_h = [q for q in p.hatlar if q.get("tur") == "kolon" and q.get("birim") == b["birim_adi"]]
            sk = cek["saft_kutu"]
            if len(kol_h) != 1 or not (sk[0] <= kol_h[0]["nokta"][0][0] <= sk[2] and sk[1] <= kol_h[0]["nokta"][0][1] <= sk[3]) or not yakin(kol_h[0]["nokta"][-1], dt["xy"]):
                kolon_h.append(f"{ad_kat} {b['birim_adi']}: şafttan DT'ye kolon hattı yok")
            else:
                kolon_boy[(ad_kat, b["birim_adi"])] = boy_m(kol_h[0]["nokta"])
            st = plan["sablon_tesisatlari"][b["sablon_id"]]
            for l in st["linyeler"]:
                onceki, yol, moment, n = dt["xy"], 3.0, 0.0, 0
                for q in p.hatlar:
                    if q.get("birim") != b["birim_adi"] or q.get("linye") != l["linye"] or q.get("tur") == "ayd_anahtar":
                        continue
                    if not yakin(q["nokta"][0], onceki):
                        bag_h.append(f"{ad_kat} {b['birim_adi']} {l['linye']}: hat kopuk")
                    onceki = q["nokta"][-1]
                    yol += boy_m(q["nokta"])
                    uc = next((s for s in p.semboller if s.get("linye") == l["linye"] and s.get("birim") == b["birim_adi"] and yakin(s["xy"], onceki)), None)
                    if uc is None:
                        bag_h.append(f"{ad_kat} {b['birim_adi']} {l['linye']}: hattın ucunda sembol yok")
                        continue
                    n += 1
                    moment += yol * float(uc.get("guc", 0))
                if n != l["sorti"]:
                    bag_h.append(f"{ad_kat} {b['birim_adi']} {l['linye']}: çizimde {n}, cetvelde {l['sorti']} sorti")
                linye_yol[(f"{ad_kat}/{b['birim_adi']}", l["linye"])] = (moment, yol)
        uclar = ulasilan(p.hatlar, cek["saft_kutu"])
        for s in p.semboller:
            if s["blok"] == "BUAT":
                continue
            if not any(yakin(s["xy"], u) for u in uclar):
                bag_h.append(f"{ad_kat} {s['blok']} {s.get('etiket') or s.get('linye') or ''}: şafta bağlı değil")
    for p in tur("topraklama"):
        uclar = ulasilan(p.hatlar, plan["bodrum_plan"]["cekirdek"]["saft_kutu"])
        for s in p.semboller:
            if s["katman"] in ("ORTAK_ALAN", "ZAYIF_AKIM", "YANGIN_IHBAR", "KAMERA") and not any(yakin(s["xy"], u) for u in uclar):
                bag_h.append(f"temel planı {s.get('etiket')}: şafta bağlı değil")
    ekle("Kapı, pencere ve merdiven önü açık", kapi_h, "hiçbir sembol açıklıkta değil, daire kapıları sahanlığa açılıyor")
    ekle("Anahtar ve zil kapı kolu tarafında", taraf_h, "menteşeler çizimdeki yaydan okundu")
    ekle("Islak hacim (etanş, dış anahtar)", islak_h, "uygun")
    ekle("Panolar kapı/merdiven/asansör/şaft dışında, daire panosu girişte", pano_h, "uygun")
    ekle("Her sembol şafta kadar bağlı, sorti sayıları tutuyor", bag_h, "kopuk hat yok")

    # Sembol sembole binmiyor, linye etiketleri eksiksiz
    h = []
    for p in tur("kuvvetli") + tur("zayif") + tur("topraklama"):
        ss = [s for s in p.semboller if s["blok"] != "BUAT"]
        for i, s in enumerate(ss):
            for q in ss[i + 1:]:
                gx, gy = kesisim(s["kutu"], q["kutu"])
                if gx > 2 and gy > 2:
                    h.append(f"P{p.meta['pafta_no']} {s.get('linye') or s.get('etiket') or s['blok']} ∩ {q.get('linye') or q.get('etiket') or q['blok']}")
        yazilar = [t for t, _, _, _ in p.metinler]
        if p.meta["tur"] == "kuvvetli":
            kat = kat_map[p.meta["kat_id"]]
            gerek: Dict[str, int] = {}
            for b in kat["birimler"]:
                for l in plan["sablon_tesisatlari"][b["sablon_id"]]["linyeler"]:
                    gerek[l["linye"]] = gerek.get(l["linye"], 0) + 1
                gerek["DT"] = gerek.get("DT", 0) + 1
            for ad, n in gerek.items():
                if sum(1 for t in yazilar if t.split()[0] == ad) < n:
                    h.append(f"P{p.meta['pafta_no']}: {ad} etiketi eksik")
            # Müstakil cihaz yazısı ("L7 Bulaşık Makinesi") cihazın kendi odasında dursun
            oda_k = {(b["birim_adi"], o["id"]): tuple(o["kutu"]) for b in kat["birimler"] for o in b["odalar"]}
            for t, k, _, _ in p.metinler:
                bas, _, ad = t.partition(" ")
                ad_s = [s for s in ss if s.get("linye") == bas and s.get("birim") and s.get("oda") and s["blok"].startswith("PRIZ")]
                if not ad or not ad_s or ad[:1].isdigit():
                    continue
                mx, my = (k[0] + k[2]) / 2.0 - p.meta["orijin"][0], (k[1] + k[3]) / 2.0 - p.meta["orijin"][1]
                s = min(ad_s, key=lambda s: math.hypot(s["xy"][0] - mx, s["xy"][1] - my))
                if not icinde((mx, my), [oda_k[(s["birim"], s["oda"])]], 5.0):
                    h.append(f"P{p.meta['pafta_no']} '{t}' yazısı {s['birim']}/{s['oda']} dışında")
        for s in ss:
            if s.get("etiket") and s["blok"] not in ("PRIZ_TV", "PRIZ_DATA", "YANGIN_DEDEKTOR", "ISI_DEDEKTOR") and s["etiket"] not in yazilar:
                h.append(f"P{p.meta['pafta_no']}: '{s['etiket']}' yazısı eksik")
    # Hiçbir eleman binanın dışında kalmasın (bina dikdörtgen olmayabilir); kamera ve dış diafon dışarıdadır
    zemin_ = next(k for k in plan["kat_planlari"] if k["kat_tipi"] == "zemin")
    for p in tur("kuvvetli") + tur("zayif") + tur("topraklama"):
        kat = kat_map[p.meta["kat_id"]] if p.meta["kat_id"] else zemin_
        ic_ = govde_kutulari(kat) + [tuple(o["kutu"]) for b in kat["birimler"] for o in b["odalar"] if o["tip"] == "balkon"]
        for s in p.semboller:
            if s["blok"] not in ("KAMERA", "DIAFON_PANEL") and not icinde(s["xy"], ic_, 35.0 if p.meta["kat_id"] is None or not p.meta["kat_id"] else 8.0):
                h.append(f"P{p.meta['pafta_no']} {s.get('etiket') or s.get('linye') or s['blok']} binanın dışında")
        for q in p.hatlar:
            if q.get("tur") == "serit" and not all(icinde(n, ic_, 35.0) for n in q["nokta"]):
                h.append(f"P{p.meta['pafta_no']} temel şeridi binanın dışında")
    ekle("Semboller bina içinde, üst üste değil, etiketler tam", h, "uygun")

    # Asansör kuyusundan yalnız kuyunun kendi tesisatı geçebilir
    h = []
    for p in tur("kuvvetli") + tur("zayif") + tur("topraklama"):
        cek = kat_map[p.meta["kat_id"]]["cekirdek"] if p.meta["kat_id"] else plan["bodrum_plan"]["cekirdek"]
        k = cek.get("asansor_kutu")
        for q in p.hatlar if k else []:
            if q["katman"] == "TOPRAKLAMA" or any(k[0] - 1 <= n[0] <= k[2] + 1 and k[1] - 1 <= n[1] <= k[3] + 1 for n in (q["nokta"][0], q["nokta"][-1])):
                continue
            for a, b in zip(q["nokta"], q["nokta"][1:]):
                gx, gy = kesisim((min(a[0], b[0]) - 1, min(a[1], b[1]) - 1, max(a[0], b[0]) + 1, max(a[1], b[1]) + 1), tuple(k))
                if gx > 0.5 and gy > 0.5:
                    h.append(f"P{p.meta['pafta_no']} {q.get('tur')} {q.get('birim') or ''}")
    ekle("Asansör kuyusundan başka hat geçmiyor", h, "uygun")

    # Kolonlar: planda ve şemada her daireye ayrı hat ve sayaç
    sayac, dikey = {}, {}
    for p in tur("kolon"):
        for s in p.semboller:
            if s["blok"] == "SAYAC_KWH":
                sayac.setdefault(s.get("daire"), []).append((p.meta["pafta_no"], round(s["xy"][0])))
        for q in p.cizgiler:
            if q.get("tur") == "kolon":
                dikey.setdefault(q.get("daire"), []).append((p.meta["pafta_no"], round(q["a"][0])))
    beklenen = [d["kod"] for d in plan["daireler"]] + ["MP"] + (["AP"] if ho["asansor"] else [])
    for kod in beklenen:
        if len(sayac.get(kod, [])) != 1 or dikey.get(kod) != sayac.get(kod):
            kolon_h.append(f"kolon şeması {kod}: sayaç {len(sayac.get(kod, []))}, hat {len(dikey.get(kod, []))}")
    yerler = [y for v in sayac.values() for y in v]
    if len(yerler) != len(set(yerler)):
        kolon_h.append("kolon şemasında aynı hatta birden çok sayaç var")
    ekle("Her daireye ayrı kolon ve sayaç", kolon_h, f"{len(beklenen)} kolon, {len(yerler)} sayaç")

    # Gerilim düşümü: çizimden ölçülen boylarla
    h, en_buyuk = [], ("-", 0.0)
    kat_yuk = plan["bina_yapisi"]["kat_yuksekligi_m"]
    asp_saft = next((boy_m(q["nokta"]) for p in tur("kuvvetli") for q in p.hatlar if q.get("tur") == "ana_kolon"), 2.0)
    e_ana = 100.0 * ho["kofra_mesafesi_m"] * ho["asp_talep_w"] / (56.0 * ho["ana_kablo_kesit"] * ho["ana_kablo_paralel"] * 400.0 ** 2)
    for d in plan["daireler"]:
        anahtar = (d["kat_id"], d["birim_adi"])
        if anahtar not in kolon_boy:
            continue
        L = abs(d["kat_no"]) * kat_yuk + asp_saft + kolon_boy[anahtar] + 3.0
        e_kol = (100.0 * L * d["talep_w"] / (56.0 * d["kolon_kesit"] * 400.0 ** 2)) if d["faz_sayisi"] == 3 else (200.0 * L * d["talep_w"] / (56.0 * d["kolon_kesit"] * 230.0 ** 2))
        for l in plan["sablon_tesisatlari"][d["sablon_id"]]["linyeler"]:
            moment, _ = linye_yol.get((f"{d['kat_id']}/{d['birim_adi']}", l["linye"]), (0.0, 0.0))
            e = e_ana + e_kol + 200.0 * moment / (56.0 * l["kesit"] * 230.0 ** 2) + l["e_sorti_yuzde"]
            if e > 1.5:
                h.append(f"{d['kod']} {l['linye']} %{e:.2f}")
            if e > en_buyuk[1]:
                en_buyuk = (f"{d['kod']} {l['linye']}", e)
    if abs(en_buyuk[1] - ho["kritik_daire_toplam_e_yuzde"]) > 0.02:
        h.append(f"çizimden %{en_buyuk[1]:.3f}, raporda %{ho['kritik_daire_toplam_e_yuzde']:.3f}")
    h += [f"MP {l['linye']} %{l['toplam_e_yuzde']}" for l in ho["mp_linyeler"] if l["toplam_e_yuzde"] > (3.0 if l["tur"] == "motor" else 1.5)]
    if ho["asansor"] and ho["asansor"]["toplam_e_yuzde"] > 3.0:
        h.append(f"asansör %{ho['asansor']['toplam_e_yuzde']}")
    ekle("Gerilim düşümü, çizilen boyla (≤%1,5; motor ≤%3)", h, f"en yüksek {en_buyuk[0]}: %{en_buyuk[1]:.3f}")

    # Sorti sınırı, asgari kesit, müstakil linyeler
    h = []
    for sid, st in plan["sablon_tesisatlari"].items():
        for l in st["linyeler"]:
            sinir = {"aydinlatma": 9, "priz": 7}.get(l["tur"], 1)
            if l["sorti"] > sinir:
                h.append(f"{sid} {l['linye']}: {l['sorti']} sorti")
            if l["kesit"] < 2.5 or l["sorti_kesit"] < (1.5 if l["tur"] == "aydinlatma" else 2.5):
                h.append(f"{sid} {l['linye']}: {l['kesit']}/{l['sorti_kesit']} mm²")
        if st["bolum_turu"] == "konut":
            var = {l.get("cihaz") for l in st["linyeler"] if l["tur"] == "ozel"}
            for ad, kume in (("çamaşır", {"camasir_makinesi"}), ("bulaşık", {"bulasik_makinesi"}), ("fırın/ocak", {"firin", "ankastre_set"})):
                if not var & kume:
                    h.append(f"{sid}: {ad} müstakil linyesi yok")
    for l in ho["mp_linyeler"]:
        if l["kesit"] < 2.5 or (l["tur"] in ("ayd", "acil") and l["sorti"] > 9):
            h.append(f"MP {l['linye']}: {l['sorti']} sorti, {l['kesit']} mm²")
    for p in tur("kuvvetli"):  # Md. 52/c-viii: çizilen genel priz sayısı
        for b in kat_map[p.meta["kat_id"]]["birimler"]:
            st = plan["sablon_tesisatlari"][b["sablon_id"]]
            if st["bolum_turu"] != "konut":
                continue
            for o in b["odalar"]:
                x0, y0, x1, y1 = o["kutu"]
                m2 = (x1 - x0) * (y1 - y0) / 1e4
                az = 2 if o["tip"] == "mutfak" or (o["tip"] == "salon" and m2 > 20.0) else 1 if o["tip"] in ("salon", "oturma", "ebeveyn_yatak", "yatak", "banyo") else 0
                n = sum(1 for s in p.semboller if s["blok"] in ("PRIZ_TOPRAKLI", "PRIZ_ETANS") and s.get("oda") == o["id"] and s.get("birim") == b["birim_adi"])
                if n < az:
                    h.append(f"{b['birim_adi']} {o['ad']}: {n} priz, en az {az}")
    ekle("Sorti sınırı, asgari kesit ve priz, 3 müstakil linye (Md. 52)", h, "aydınlatma ≤9 / priz ≤7; linye ≥2,5 mm²")

    # Ib ≤ In ≤ Iz
    h = []

    def uclu(ad, ib, sigorta, iz):
        if not ib <= sigorta <= iz + 1e-6:
            h.append(f"{ad}: {ib:.1f} ≤ {sigorta} ≤ {iz:.0f} değil")

    for sid, st in plan["sablon_tesisatlari"].items():
        for l in st["linyeler"]:
            uclu(f"{sid} {l['linye']}", l["guc_w"] / 230.0, l["sigorta"], IZ_LINYE.get(l["kesit"], 0))
            en_cok = min(CIZ13_LINYE.get(l["kesit"], 0), PRIZ_ANMA_A if l["tur"] != "aydinlatma" else 999)
            if l["sigorta"] > en_cok:
                h.append(f"{sid} {l['linye']}: {l['sigorta']} A kesici, {l['kesit']} mm² ve 16 A priz için en çok {en_cok} A")
    for d in plan["daireler"]:
        uclu(f"{d['kod']} kolonu", d["akim_a"], d["ana_sigorta_a"], d["kolon_iz_a"])
        if d["ana_sigorta_a"] > CIZ13_KABLO.get(d["kolon_kesit"], 0):
            h.append(f"{d['kod']} kolonu: {d['kolon_kesit']} mm² için {d['ana_sigorta_a']} A Çizelge-13'ü aşıyor")
    uclu("ana besleme", ho["asp_akim_a"], ho["asp_ana_kesici_a"], ho["ana_kablo_iz_a"])
    uclu("MP kolonu", ho["mp"]["akim_a"], ho["mp"]["ana_sigorta_a"], ho["mp"]["iz_a"])
    for l in ho["mp_linyeler"]:
        uclu(f"MP {l['linye']}", l["akim_a"], l["sigorta"], l["iz_a"])
    if ho["asansor"]:
        uclu("asansör", ho["asansor"]["akim_a"], ho["asansor"]["sigorta_a"], ho["asansor"]["iz_a"])
    if ho["hidrofor"]:
        l = next((q for q in ho["mp_linyeler"] if q["linye"] == ho["hidrofor"]["linye"]), None)
        if not l or (l["kesit"], l["sigorta"]) != (ho["hidrofor"]["kesit"], ho["hidrofor"]["sigorta_a"]):
            h.append("hidrofor: cetvel ile hesap farklı")
    ekle("Kablo ve kesici uyumu (Ib ≤ In ≤ Iz, Çizelge-13)", h, "tüm linye ve kolonlar")

    # Faz
    h = []
    for sid, st in plan["sablon_tesisatlari"].items():  # Md. 57/a.2: talep gücü linyelerden yeniden
        t = {k: sum(l["guc_w"] for l in st["linyeler"] if l["tur"] == k) for k in ("aydinlatma", "priz", "ozel")}
        pk = sum(l["guc_w"] for l in st["linyeler"])
        olmali = 0.6 * min(pk, 8e3) + 0.4 * max(0.0, pk - 8e3) if st["bolum_turu"] == "konut" else t["aydinlatma"] + t["ozel"] + min(t["priz"], 1e4) + 0.5 * max(0.0, t["priz"] - 1e4)
        if st["hesap"]["talep_w"] < max(3e3, olmali) - 1.0:
            h.append(f"{sid}: talep {st['hesap']['talep_w']:.0f} W, en az {max(3e3, olmali):.0f} W olmalı")
    h += [f"{d['kod']} {d['talep_w']:.0f} W tek faz" for d in plan["daireler"] if d["talep_w"] > 5000 and d["faz_sayisi"] != 3]
    if ho["asp_faz_dengesizlik_yuzde"] > 20.0 and ho["toplam_bagimsiz_bolum"] > 3:
        h.append(f"dengesizlik %{ho['asp_faz_dengesizlik_yuzde']}")
    ekle("Talep gücü (Md. 57), faz sayısı (Md. 22) ve denge", h, f"dengesizlik %{ho['asp_faz_dengesizlik_yuzde']}")

    # Kaçak akım
    h = []
    if "300mA" not in ho["asp_kaks"]:
        h.append(f"ana pano {ho['asp_kaks']}")
    for ad, metin, sig in [(sid, st["hesap"]["kaks"], st["hesap"]["ana_sigorta_a"]) for sid, st in plan["sablon_tesisatlari"].items()] + [("MP", ho["mp"]["kaks"], ho["mp"]["ana_sigorta_a"])]:
        anma = int(metin.split("×")[1].split("A")[0])
        if "30mA" not in metin or "300mA" in metin or anma not in RCD_STANDART or anma < sig:
            h.append(f"{ad}: {metin} / {sig} A")
    ekle("Kaçak akım koruma (300 mA / 30 mA, In uyumu)", h, ho["asp_kaks"])

    # Kısa devre
    kd = ho["kisa_devre"]
    h = []
    if kd["icu_ana_ka"] < kd["ik3_kofra_ka"] or kd["icn_asp_ka"] < kd["ik3_asp_ka"]:
        h.append("ana pano kesme kapasitesi yetersiz")
    if kd["icn_asp_ka"] < 10:
        h.append(f"kolon kesicileri {kd['icn_asp_ka']} kA, en az 10 kA olmalı (Md. 52/d-viii)")
    for d in plan["daireler"]:
        if d["icn_dt_ka"] < max(3.0, d["ik3_dt_ka"]):
            h.append(f"{d['kod']}: Icn {d['icn_dt_ka']} < {d['ik3_dt_ka']} kA")
        if d["ik1min_linye_a"] < d["linye_manyetik_a"] or d["kritik_linye_m"] > d["l_max_m"]:
            h.append(f"{d['kod']} {d['kritik_linye']}: Ik1min {d['ik1min_linye_a']} A açtırmaz")
        if d["ik1min_dt_a"] < 5 * d["ana_sigorta_a"]:
            h.append(f"{d['kod']} kolonu: Ik1min {d['ik1min_dt_a']} A")
    if kd["ik1min_asp_a"] < 5 * ho["asp_ana_kesici_a"]:
        h.append(f"ASP: Ik1min {kd['ik1min_asp_a']} A, ana kesici {ho['asp_ana_kesici_a']} A (trafo mesafesi/kablo gerçek değerle girilmeli)")
    if kd["sistem"] == "TT" and kd["ra_idn_300_v"] > 50:
        h.append(f"Ra·IΔn = {kd['ra_idn_300_v']} V")
    ekle("Kısa devre ve dolaylı dokunma", h, f"I\"k3 {kd['ik3_kofra_ka']} kA, en küçük Ik1 {min(d['ik1min_linye_a'] for d in plan['daireler'])} A" + (" (varsayım şebeke)" if kd["varsayim"] else ""))

    # Topraklama: şerit boyu çizimden
    h, tp = [], ho["topraklama"]
    tps = tur("topraklama")
    rt = 0.0
    if not tps:
        h.append("temel topraklama paftası yok")
    else:
        serit = [q for q in tps[0].hatlar if q.get("tur") == "serit"]
        kazik = [s for s in tps[0].semboller if s["blok"] == "TOPRAKLAMA_KAZIK"]
        if len(serit) != 1 or not yakin(serit[0]["nokta"][0], serit[0]["nokta"][-1]):
            h.append("temel şeridi kapalı halka değil")
        elif len(kazik) != tp["cubuk_sayisi"]:
            h.append(f"çizimde {len(kazik)}, hesapta {tp['cubuk_sayisi']} çubuk")
        else:
            rs = 2.0 * tp["ozdirenc_ohm_m"] / max(16.0, boy_m(serit[0]["nokta"]))
            rc = tp["ozdirenc_ohm_m"] / (4.0 * math.pi) * math.log(400.0) / (len(kazik) * 0.75)
            rt = rs * rc / (rs + rc)
            if rt > 5.0:
                h.append(f"Rt = {rt:.2f} Ω")
        if not any(q.get("tur") == "aeb" for q in tps[0].hatlar):
            h.append("AEB bağlantısı yok")
    ekle("Temel topraklama çizildi, Rt ≤ 5 Ω", h, f"çizimden Rt = {rt:.2f} Ω")

    # Aydınlatma: çizilen armatürlerin gücüyle yeniden hesap
    h, en_dusuk = [], (9.9, "-")
    for p in tur("kuvvetli"):
        kat = kat_map[p.meta["kat_id"]]
        ck = kat["cekirdek"]["kutu"]
        yerler_ = []
        for b in kat["birimler"]:
            hedef = {a["oda"]: a["hedef_lux"] for a in plan["sablon_tesisatlari"][b["sablon_id"]]["aydinlatma"]}
            yerler_ += [(f"{p.meta['kat_id']} {b['birim_adi']}/{o['id']}", o["kutu"], o["tip"], hedef.get(o["id"]), [s for s in p.semboller if s["blok"].startswith("ARMATUR") and s.get("birim") == b["birim_adi"] and s.get("oda") == o["id"]]) for o in b["odalar"]]
        yerler_.append((f"{p.meta['kat_id']} sahanlık", [ck[0], 0.0, ck[2], kat["sahanlik"]["alan_m2"] * 1e4 / (ck[2] - ck[0])], "sahanlik", 100.0, [s for s in p.semboller if s["blok"] == "ARMATUR_SENSORLU"]))
        for ad, k, tip, hedef_lux, lamba in yerler_:
            a, b_ = (k[2] - k[0]) / 100.0, (k[3] - k[1]) / 100.0
            if not hedef_lux:
                h.append(f"{ad}: aydınlatma hesabı yok")
                continue
            lux = sum(float(s.get("guc", 0)) for s in lamba) * ho["led_lm_w"] * verim(oda_indeksi(a, b_, tip, ho["net_kat_yuksekligi_m"])) / (a * b_ * KIRLENME)
            if lux < hedef_lux * 0.985:
                h.append(f"{ad}: {lux:.0f} lüks < {hedef_lux:.0f}")
            en_dusuk = min(en_dusuk, (lux / hedef_lux, ad))
    ekle("Aydınlatma hedefi, çizilen LED armatürle", h, f"en sınırda {en_dusuk[1]}: hedefin %{en_dusuk[0] * 100:.0f}'i")

    # Kamera: dört dış köşe, dışa bakış, her birine ayrı hat
    h, n_kam = [], 0
    giris = next(k for k in plan["kat_planlari"] if k["kat_tipi"] == "zemin")
    for p in [q for q in tur("zayif") if q.meta["kat_id"] == giris["kat_id"]]:
        kutular = govde_kutulari(giris)
        zarf = (min(k[0] for k in kutular), min(k[1] for k in kutular), max(k[2] for k in kutular), max(k[3] for k in kutular))
        kam = [s for s in p.semboller if s["blok"] == "KAMERA"]
        n_kam = len(kam)
        orta = ((zarf[0] + zarf[2]) / 2.0, (zarf[1] + zarf[3]) / 2.0)
        for i, (sx, sy) in enumerate(((0, 1), (2, 1), (2, 3), (0, 3))):
            ks = [(k[sx], k[sy]) for k in kutular]
            kose = min(ks, key=lambda q: abs(q[0] - zarf[sx]) + abs(q[1] - zarf[sy]))
            s = next((s for s in kam if math.hypot(s["xy"][0] - kose[0], s["xy"][1] - kose[1]) <= 40.0), None)
            if s is None:
                h.append(f"{('sol alt', 'sağ alt', 'sağ üst', 'sol üst')[i]} köşede kamera yok")
                continue
            a = math.radians(float(s.get("aci", 0)) + 90.0)
            if (math.cos(a) * (s["xy"][0] - orta[0]) + math.sin(a) * (s["xy"][1] - orta[1])) <= 0:
                h.append(f"{s.get('etiket')} binaya bakıyor")
        uc = [n for q in p.hatlar if q.get("tur") == "kamera" for n in (q["nokta"][0], q["nokta"][-1])]
        h += [f"{s.get('etiket')}: kamera hattı yok" for s in kam if not any(yakin(s["xy"], n) for n in uc)]
        if sum(1 for q in p.hatlar if q.get("tur") == "kamera") < n_kam:
            h.append("her kameraya ayrı hat yok")
        if not any(s["blok"] == "KAMERA_KAYIT" for s in p.semboller):
            h.append("kayıt cihazı (NVR) yok")
    ekle("Dört dış köşede kamera ve hattı", h, f"{n_kam} kamera, kayıt cihazı girişte")

    # Yangın ihbar: panel, her katta siren + buton + dedektör, dairelerde oda oda dedektör
    h, n_ded = [], 0
    for p in tur("zayif"):
        kat = kat_map[p.meta["kat_id"]]
        ortak_ = [s["blok"] for s in p.semboller if not s.get("birim")]
        for blok, ad in (("YANGIN_SIREN", "siren"), ("YANGIN_BUTON", "buton"), ("YANGIN_DEDEKTOR", "sahanlık dedektörü")) + ((("YANGIN_PANEL", "yangın paneli"),) if kat["kat_tipi"] == "zemin" else ()):
            if blok not in ortak_:
                h.append(f"{p.meta['kat_id']}: {ad} yok")
        for b in kat["birimler"]:
            var = {(s["blok"], s.get("oda")) for s in p.semboller if s.get("birim") == b["birim_adi"] and s["blok"].endswith("DEDEKTOR")}
            n_ded += len(var)
            if plan["bina_yapisi"]["yangin_algilama"] == "tam":
                h += [f"{p.meta['kat_id']} {b['birim_adi']}/{o['id']}: dedektör yok" for o in b["odalar"]
                      if (o["tip"] in DEDEKTORLU and ("YANGIN_DEDEKTOR", o["id"]) not in var) or (o["tip"] == "mutfak" and ("ISI_DEDEKTOR", o["id"]) not in var)]
    if not any(l["aciklama"].startswith("Yangın ihbar paneli") and l["sorti"] == 1 for l in ho["mp_linyeler"]):
        h.append("yangın paneli müstakil linyesi yok")
    ekle("Yangın ihbar: panel, siren, buton, dedektör", h, "her katta tam" + (f", daire içlerinde {n_ded} dedektör (tip kat bir kez sayıldı)" if n_ded else " (yalnız ortak alan)"))

    # Kolon şemalarının geometrisi: her kutu kendi katında, düşey hatlar en üst kata ulaşıyor
    h = []
    kat_no_ = {d["kod"]: d["kat_no"] for d in plan["daireler"]}
    ust_no = max(kat_no_.values())
    ap_gorulen = False
    for p in tur("kolon") + tur("zayif_kolon"):
        no = p.meta["pafta_no"]
        cizgi_y = {int(q["kat"]): q["a"][1] for q in p.cizgiler if q.get("tur") == "kat_cizgi"}
        sirali = sorted(cizgi_y.items())
        if [y for _, y in sirali] != sorted(cizgi_y.values()):
            h.append(f"P{no}: katlar sıralı değil")

        def katta(kutu, n) -> bool:
            """Kutu n. katın çizgisiyle bir üst katın çizgisi arasında mı?"""
            ust_c = min([y for y in cizgi_y.values() if y > cizgi_y[n] + 1] or [1e9])
            return n in cizgi_y and cizgi_y[n] <= min(q[1] for q in kutu) and max(q[1] for q in kutu) <= ust_c
        kutu = {(q["tur"], q.get("daire") or q.get("kat")): q["nokta"] for q in p.hatlar if q.get("tur") in ("dt", "zak", "kdk")}
        if p.meta["tur"] == "kolon":
            for (_, kod), k in kutu.items():
                n = 0 if kod == "MP" else ust_no if kod == "AP" else kat_no_.get(kod)
                ap_gorulen |= kod == "AP"
                if kod == "MP" and n not in cizgi_y:
                    n = min(cizgi_y)
                if n not in cizgi_y or not katta(k, n):
                    h.append(f"P{no} {kod}: kutusu {n}. kat hizasında değil")
                hat = [q for q in p.cizgiler if q.get("tur") == "kolon" and q.get("daire") == kod]
                if not any(abs(max(q["a"][1], q["b"][1]) - min(z[1] for z in k)) <= 2 for q in hat):
                    h.append(f"P{no} {kod}: kolon hattı kutuya ulaşmıyor")
        else:
            for (t, kod), k in kutu.items():
                n = int(kod) if t == "kdk" else kat_no_.get(kod)
                if n not in cizgi_y or not katta(k, n):
                    h.append(f"P{no} {t.upper()} {kod}: yanlış kat hizasında")
            tepe_kat = max(cizgi_y)
            dusey = {q.get("sistem"): max(q["a"][1], q["b"][1]) for q in p.cizgiler if q.get("tur") == "zayif_dikey"}
            for s in ("TV", "DATA", "DİAFON", "YANGIN"):
                kk = kutu.get(("kdk", str(tepe_kat)))
                if s not in dusey or not kk or dusey[s] < min(q[1] for q in kk) - 1:
                    h.append(f"P{no} {s}: düşey hat en üst kata ulaşmıyor")
            for n in cizgi_y:
                for blok in ("YANGIN_SIREN", "YANGIN_BUTON", "YANGIN_DEDEKTOR"):
                    if not any(q["blok"] == blok and q.get("kat") == str(n) for q in p.semboller):
                        h.append(f"P{no} {n}. kat: {blok} yok")
    zak = [q.get("daire") for p in tur("zayif_kolon") for q in p.hatlar if q.get("tur") == "zak"]
    h += [f"zayıf kolon şemasında {k} yok" for k in kat_no_ if zak.count(k) != 1]
    if ho["asansor"] and not ap_gorulen:
        h.append("asansör panosu kolon şemasında yok")
    ekle("Kolon şemalarında kutular doğru katta, hatlar ulaşıyor", h, f"{len(kat_no_)} daire, en üst kat {plan['kat_adlari'][str(ust_no)]}")

    # Asansör
    h = []
    if ho["asansor"]:
        if len(tur("asansor")) != 1:
            h.append("asansör paftası yok")
        etk = {s.get("etiket") for p in tur("zayif") for s in p.semboller if s["blok"] == "ASANSOR_INTERKOM"}
        h += [f"{e} yok" for e in ("Asansör interkom", "Kabin interkom", "AP interkom") if e not in etk]
        ust_kat = next(k for k in plan["kat_planlari"] if ust_no in k["kat_numaralari"])
        if not any(s["blok"] == "PANO_TALI" and s.get("etiket", "").startswith("AP") for p in tur("kuvvetli") if p.meta["kat_id"] == ust_kat["kat_id"] for s in p.semboller):
            h.append("AP en üst kat planında yok")
        for p in tur("asansor"):
            turler = {q.get("tur") for q in p.hatlar}
            h += [f"asansör paftasında {ad} yok" for t, ad in (("ap_kolon", "kuvvet hattı"), ("interkom", "interkom hattı"), ("kabin_interkom", "kabin interkomu"), ("yangin", "yangın sinyali"), ("ap_sinir", "AP tek hat şeması")) if t not in turler]
        for ad in ("kuyu dibi", "makine prizi", "kabin aydınlatması"):
            if not any(ad in l["aciklama"] for l in ho["mp_linyeler"]):
                h.append(f"ana şalterden bağımsız devre yok: {ad}")
    ekle("Asansör: pano, kuvvet ve zayıf akım tesisatı", h, f"{ho['asansor']['guc_w'] / 1000.0:g} kW, C{ho['asansor']['sigorta_a']}" if ho["asansor"] else "asansör yok")

    # Malzeme listesi: çizilen semboller kat tekrarıyla sayılır
    h, say = [], {}
    for p in tur("kuvvetli") + tur("zayif") + tur("topraklama"):
        kat_n = len(kat_map[p.meta["kat_id"]]["kat_numaralari"]) if p.meta["kat_id"] else 1
        for s in p.semboller:
            say[s["blok"]] = say.get(s["blok"], 0) + kat_n
    beklenen_say = {b: n for b, n in plan["sembol_sayilari"].items() if b not in ("TOPRAKLAMA_KAZIK", "ESPOTANSIYEL_BARA")}
    for b in sorted(set(beklenen_say) | {q for q in say if q not in ("TOPRAKLAMA_KAZIK", "ESPOTANSIYEL_BARA")}):
        if say.get(b, 0) != beklenen_say.get(b, 0):
            h.append(f"{b}: çizimde {say.get(b, 0)}, listede {beklenen_say.get(b, 0)}")
    liste_yazi = "".join(t for p in tur("malzeme") for t, _, _, _ in p.metinler).replace(" ", "").replace("-", "")
    h += [f"paftada eksik: {m['malzeme'][:30]}" for m in plan["malzeme_listesi"] if m["malzeme"].replace(" ", "").replace("-", "")[:18] not in liste_yazi]
    ekle("Malzeme listesi çizimle aynı", h, f"{len(plan['malzeme_listesi'])} kalem, {sum(say.values())} sembol sayıldı")

    # Pafta bütünlüğü
    h = []
    for p in tur("vaziyet"):
        v = plan["vaziyet"]
        olcek_v = int(p.meta["olcek"].split("/")[1]) if "/" in str(p.meta.get("olcek", "")) else 0
        k = next((q["nokta"] for q in p.hatlar if q.get("tur") == "parsel"), None)
        en = (max(q[0] for q in k) - min(q[0] for q in k)) if k else 0.0
        if not olcek_v or abs(en - v["parsel_m"][0] * 100.0 * 50.0 / olcek_v) > 1.0:
            h.append("vaziyet planında parsel ölçeği yanlış")
        if sum(1 for s in p.semboller if s["blok"] == "KAMERA") < 4:
            h.append("vaziyet planında kamera eksik")
    for ad, p_tur in (("vaziyet planı", "vaziyet"), ("malzeme listesi", "malzeme"), ("cetvel", "cetvel"), ("kuvvetli kolon şeması", "kolon"), ("zayıf akım kolon şeması", "zayif_kolon")):
        if not tur(p_tur):
            h.append(f"{ad} paftası yok")
    tum = {t for p in tur("cetvel") for t, _, _, _ in p.metinler}
    h += [f"{d['kod']} cetvelde yok" for d in plan["daireler"] if d["kod"] not in tum]
    if not any(t.startswith("AYDINLATMA HESABI") for t in tum):
        h.append("aydınlatma hesabı tablosu yok")
    kolon_metin = " ".join(t for p in tur("kolon") for t, _, _, _ in p.metinler)
    h += [f"kolon şemasında '{a}' yok" for a in ("YAPI BAĞLANTI KUTUSU", "Parafudr", "AEB", "k3max") if a not in kolon_metin]
    if len(tur("kuvvetli")) != len(plan["kat_planlari"]) or len(tur("zayif")) != len(plan["kat_planlari"]):
        h.append("kat planı eksik")
    ekle("Zorunlu paftalar ve içerik tam", h, f"{len(paftalar)} pafta")
    return sonuc


def paftalari_render_et(doc, meta: dict, dizin: str, pdf_yolu: str) -> None:
    os.makedirs(dizin, exist_ok=True)
    ctx = RenderContext(doc)

    def baski(katmanlar):
        for k in katmanlar:
            if k.layer in BASKI_RENK:
                k.color = BASKI_RENK[k.layer]
                k.has_aci_color_7 = False  # yoksa "beyaz" katman beyaz kâğıda beyaz basılır

    ctx.set_layer_properties_override(baski)
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE, min_lineweight=0.10)
    adim = meta["paftalar"][1]["sinir"][0] - meta["paftalar"][0]["sinir"][0]
    gruplar: Dict[int, list] = {i: [] for i in range(len(meta["paftalar"]))}
    for e in doc.modelspace():
        t = e.dxftype()
        x = e.dxf.align_point.x if t == "TEXT" and e.dxf.hasattr("align_point") else e.dxf.insert.x if t in ("INSERT", "TEXT") else e.dxf.center.x if t in ("ARC", "CIRCLE") else e.dxf.start.x if t == "LINE" else e[0][0]
        gruplar[min(max(int((x + 150.0) // adim), 0), len(gruplar) - 1)].append(e)
    w_in, h_in = meta["pafta_w"] / 5.0 / 25.4, meta["pafta_h"] / 5.0 / 25.4
    dpi = 3300.0 / w_in
    with PdfPages(pdf_yolu) as pdf:
        for i, p in enumerate(meta["paftalar"]):
            fig = plt.figure(figsize=(w_in, h_in), facecolor="white")
            ax = fig.add_axes([0, 0, 1, 1])
            fe = Frontend(ctx, MatplotlibBackend(ax), config=cfg)
            ctx.set_current_layout(doc.modelspace())
            fe.draw_entities(gruplar[i])
            x0, y0, x1, y1 = p["sinir"]
            ax.set_xlim(x0, x1)
            ax.set_ylim(y0, y1)
            ax.set_aspect("equal", adjustable="box")
            ax.axis("off")
            yol = os.path.join(dizin, f"pafta_{p['pafta_no']}.png")
            fig.savefig(yol, dpi=dpi, facecolor="white")
            pdf.savefig(fig, facecolor="white")
            plt.close(fig)
            print(f"  {yol} ({p['baslik']})")
    print(f"  PDF ({meta['kagit']}, gerçek ölçek): {pdf_yolu}")


def main():
    parser = argparse.ArgumentParser(description="DXF denetimi ve PNG/PDF önizleme aracı")
    parser.add_argument("dxf_yolu")
    parser.add_argument("hesap_plan_json")
    parser.add_argument("onizleme_dizini")
    parser.add_argument("--pdf", default=None)
    parser.add_argument("--sadece-denetim", action="store_true")
    args = parser.parse_args()
    meta_yol = os.path.splitext(args.dxf_yolu)[0] + "_paftalar.json"
    if not os.path.exists(meta_yol):
        print(f"HATA: Pafta haritası bulunamadı: {meta_yol}", file=sys.stderr)
        sys.exit(1)
    doc = ezdxf.readfile(args.dxf_yolu)
    with open(args.hesap_plan_json, "r", encoding="utf-8") as f:
        plan = json.load(f)
    with open(meta_yol, "r", encoding="utf-8") as f:
        meta = json.load(f)

    sonuclar = denetim_yap(doc, plan, meta)
    gecen = sum(1 for s in sonuclar if s["durum"] == "GEÇTİ")
    print(f"\n=== DENETİM: {gecen}/{len(sonuclar)} GEÇTİ ===")
    for s in sonuclar:
        print(f"  [{s['durum']}] {s['kod']} {s['baslik']} -> {s['detay']}")
    if plan["uyarilar"]:
        print("\nElle doğrulanacaklar (denetim bunları kontrol edemez):")
        for u in plan["uyarilar"]:
            print(f"  ! {u}")
    os.makedirs(args.onizleme_dizini, exist_ok=True)
    with open(os.path.join(args.onizleme_dizini, "denetim_raporu.json"), "w", encoding="utf-8") as f:
        json.dump({"gecen": gecen, "toplam": len(sonuclar), "maddeler": sonuclar, "elle_dogrulanacaklar": plan["uyarilar"]}, f, ensure_ascii=False, indent=2)
    if not args.sadece_denetim:
        print("\nPaftalar:")
        paftalari_render_et(doc, meta, args.onizleme_dizini, args.pdf or os.path.join(args.onizleme_dizini, "bina_elektrik_projesi.pdf"))
    if gecen < len(sonuclar):
        print(f"\nUYARI: {len(sonuclar) - gecen} denetim maddesi kaldı.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
