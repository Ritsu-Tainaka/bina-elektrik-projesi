#!/usr/bin/env python3
"""
dxf_uret.py
hesap_plan.json dosyasını okuyarak Türkiye yönetmeliklerine uygun, katmanlı,
bloklu, Türkçe UTF-8 destekli AutoCAD R2018 (.dxf) projesi üretir.
Her pafta Model Space'te yan yana dizilir ve gerçek 1:50 ölçekli Paper Space
Layout sekmesi olarak eklenir. Hatlar ve semboller, denetimin çizimden okuyabilmesi
için KBEP uygulama verisiyle (linye, birim, tür) etiketlenir. Pafta koordinatları <cikti>_paftalar.json dosyasına yazılır.

Kullanım:
  python3 dxf_uret.py <hesap_plan.json> <cikti_proje.dxf>
"""

import argparse
import json
import math
import os
import re
from typing import Dict, List, Tuple

import ezdxf
from ezdxf import bbox
from ezdxf.enums import TextEntityAlignment

from bina_hesap_yerlesim import dis_kenarlar

# ---------------------------------------------------------------------------
# Katmanlar (ACI renk, çizgi tipi, kalınlık [mm*100])
# ---------------------------------------------------------------------------
KATMANLAR = [
    ("PAFTA_ANTET", 7, "Continuous", 35),
    ("MIMARI_DUVAR", 8, "Continuous", 25),
    ("MIMARI_DOGRAMA", 9, "Continuous", 13),
    ("MIMARI_YAZI", 252, "Continuous", 13),
    ("AYDINLATMA", 3, "Continuous", 25),
    ("PRIZ", 1, "Continuous", 25),
    ("ORTAK_ALAN", 6, "Continuous", 25),
    ("ZAYIF_AKIM", 141, "DASHED", 20),
    ("YANGIN_IHBAR", 10, "DASHDOT", 25),
    ("KAMERA", 202, "DASHED", 20),
    ("TOPRAKLAMA", 92, "DASHDOT", 35),
    ("PANO", 4, "Continuous", 35),
    ("KOLON_HATTI", 30, "Continuous", 50),
    ("KOLON_SEMASI", 4, "Continuous", 40),
    ("TABLO", 7, "Continuous", 20),
    ("YAZI", 2, "Continuous", 15),
]

PAFTA_BOSLUK = 300.0
BYBLOCK = {"color": 0, "linetype": "BYBLOCK", "layer": "0"}


def dosya_guvenli_ad(metin: str) -> str:
    cevir = str.maketrans("ğüşöçıİĞÜŞÖÇ ", "gusociIGUSOC_")
    s = metin.translate(cevir)
    s = re.sub(r"[^A-Za-z0-9_-]", "", s)
    return s[:28] or "Pafta"


def dokuman_hazirla() -> ezdxf.document.Drawing:
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 5  # 1 birim = 1 cm
    doc.header["$MEASUREMENT"] = 1  # metrik
    doc.header["$LTSCALE"] = 12.0

    doc.appids.add("KBEP")

    # Türkçe karakterler için Unicode TrueType yazı stili
    if "TR_TEKNIK" not in doc.styles:
        doc.styles.add("TR_TEKNIK", font="arial.ttf")
    if "TR_KALIN" not in doc.styles:
        doc.styles.add("TR_KALIN", font="arialbd.ttf")

    # Çizgi tipleri
    if "DASHED" not in doc.linetypes:
        doc.linetypes.add("DASHED", pattern=[1.5, 1.0, -0.5])
    if "DASHDOT" not in doc.linetypes:
        doc.linetypes.add("DASHDOT", pattern=[2.0, 1.0, -0.4, 0.0, -0.4])

    for ad, renk, ltype, lw in KATMANLAR:
        if ad not in doc.layers:
            doc.layers.add(ad, color=renk, linetype=ltype, lineweight=lw)
    return doc


def bloklari_tanimla(doc: ezdxf.document.Drawing) -> None:
    """Elektrik, zayıf akım, yangın ihbar ve kamera sembol blokları (0 katmanında, BYBLOCK)."""
    b = doc.blocks

    def ekle_blok(ad: str):
        if ad in b:
            return b.get(ad)
        return b.new(name=ad)

    # 1. PRIZ_TOPRAKLI (duvar tabanı y=0, +Y içine bakar)
    blk = ekle_blok("PRIZ_TOPRAKLI")
    blk.add_line((-12, 0), (12, 0), dxfattribs=BYBLOCK)
    blk.add_line((0, 0), (0, 7), dxfattribs=BYBLOCK)
    blk.add_arc((0, 18), radius=11, start_angle=180, end_angle=360, dxfattribs=BYBLOCK)
    blk.add_line((-11, 18), (11, 18), dxfattribs=BYBLOCK)

    # 2. PRIZ_ETANS (ıslak hacim kapaklı)
    blk = ekle_blok("PRIZ_ETANS")
    blk.add_line((-12, 0), (12, 0), dxfattribs=BYBLOCK)
    blk.add_line((0, 0), (0, 7), dxfattribs=BYBLOCK)
    blk.add_lwpolyline([(-11, 18), (11, 18), (11, 8), (-11, 8)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((-11, 8), (11, 18), dxfattribs=BYBLOCK)

    # 3. PRIZ_OZEL (müstakil cihaz)
    blk = ekle_blok("PRIZ_OZEL")
    blk.add_line((-13, 0), (13, 0), dxfattribs=BYBLOCK)
    blk.add_line((0, 0), (0, 6), dxfattribs=BYBLOCK)
    blk.add_arc((0, 18), radius=12, start_angle=180, end_angle=360, dxfattribs=BYBLOCK)
    blk.add_line((-12, 18), (12, 18), dxfattribs=BYBLOCK)
    blk.add_circle((0, 12), radius=3.5, dxfattribs=BYBLOCK)

    # 4. ANAHTAR_ADI
    blk = ekle_blok("ANAHTAR_ADI")
    blk.add_circle((0, 6), radius=5.5, dxfattribs=BYBLOCK)
    blk.add_line((3.5, 10.5), (14, 23), dxfattribs=BYBLOCK)
    blk.add_line((14, 23), (19, 19), dxfattribs=BYBLOCK)

    # 5. ANAHTAR_KOMUTATOR
    blk = ekle_blok("ANAHTAR_KOMUTATOR")
    blk.add_circle((0, 6), radius=5.5, dxfattribs=BYBLOCK)
    blk.add_line((3.5, 10.5), (14, 23), dxfattribs=BYBLOCK)
    blk.add_line((14, 23), (19, 19), dxfattribs=BYBLOCK)
    blk.add_line((-3.5, 10.5), (-14, 23), dxfattribs=BYBLOCK)
    blk.add_line((-14, 23), (-19, 19), dxfattribs=BYBLOCK)

    # 6. ANAHTAR_VAVIYEN
    blk = ekle_blok("ANAHTAR_VAVIYEN")
    blk.add_circle((0, 6), radius=5.5, dxfattribs=BYBLOCK)
    blk.add_line((3.5, 10.5), (13, 22), dxfattribs=BYBLOCK)
    blk.add_line((13, 22), (18, 18), dxfattribs=BYBLOCK)
    blk.add_line((-3.5, 1.5), (-13, -10), dxfattribs=BYBLOCK)
    blk.add_line((-13, -10), (-18, -6), dxfattribs=BYBLOCK)

    # 7. ARMATUR_TAVAN
    blk = ekle_blok("ARMATUR_TAVAN")
    blk.add_circle((0, 0), radius=19, dxfattribs=BYBLOCK)
    blk.add_line((-13.4, -13.4), (13.4, 13.4), dxfattribs=BYBLOCK)
    blk.add_line((-13.4, 13.4), (13.4, -13.4), dxfattribs=BYBLOCK)

    # 8. ARMATUR_KOMUTATOR (çift devre avize)
    blk = ekle_blok("ARMATUR_KOMUTATOR")
    blk.add_circle((0, 0), radius=21, dxfattribs=BYBLOCK)
    blk.add_circle((0, 0), radius=12, dxfattribs=BYBLOCK)
    blk.add_line((-14.8, -14.8), (14.8, 14.8), dxfattribs=BYBLOCK)
    blk.add_line((-14.8, 14.8), (14.8, -14.8), dxfattribs=BYBLOCK)

    # 9. ARMATUR_ETANS (IP44)
    blk = ekle_blok("ARMATUR_ETANS")
    blk.add_circle((0, 0), radius=19, dxfattribs=BYBLOCK)
    blk.add_line((-13.4, -13.4), (13.4, 13.4), dxfattribs=BYBLOCK)
    blk.add_line((-13.4, 13.4), (13.4, -13.4), dxfattribs=BYBLOCK)
    blk.add_lwpolyline([(-21, -21), (21, -21), (21, 21), (-21, 21)], close=True, dxfattribs=BYBLOCK)

    # 10. ARMATUR_SENSORLU
    blk = ekle_blok("ARMATUR_SENSORLU")
    blk.add_circle((0, 0), radius=19, dxfattribs=BYBLOCK)
    blk.add_line((-13.4, -13.4), (13.4, 13.4), dxfattribs=BYBLOCK)
    blk.add_line((-13.4, 13.4), (13.4, -13.4), dxfattribs=BYBLOCK)
    blk.add_circle((0, 0), radius=25, dxfattribs=BYBLOCK)

    # 11. ARMATUR_ACIL_EXIT
    blk = ekle_blok("ARMATUR_ACIL_EXIT")
    blk.add_lwpolyline([(-24, -12), (24, -12), (24, 12), (-24, 12)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((-12, 0), (12, 0), dxfattribs=BYBLOCK)
    blk.add_line((6, 6), (12, 0), dxfattribs=BYBLOCK)
    blk.add_line((6, -6), (12, 0), dxfattribs=BYBLOCK)

    # 12. BUAT
    blk = ekle_blok("BUAT")
    blk.add_circle((0, 0), radius=6.5, dxfattribs=BYBLOCK)
    blk.add_line((-9, 0), (9, 0), dxfattribs=BYBLOCK)
    blk.add_line((0, -9), (0, 9), dxfattribs=BYBLOCK)

    # 13. PANO_TALI (DT / MP)
    blk = ekle_blok("PANO_TALI")
    blk.add_lwpolyline([(-22, 0), (22, 0), (22, 18), (-22, 18)], close=True, dxfattribs=BYBLOCK)
    blk.add_lwpolyline([(-22, 0), (22, 18), (-22, 18)], close=True, dxfattribs=BYBLOCK)

    # 14. PANO_ANA (ASP)
    blk = ekle_blok("PANO_ANA")
    blk.add_lwpolyline([(-32, 0), (32, 0), (32, 22), (-32, 22)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((-32, 0), (32, 22), dxfattribs=BYBLOCK)
    blk.add_line((-32, 22), (32, 0), dxfattribs=BYBLOCK)

    # 15. ZAYIF_KUTU (ZAK / KDK / TT)
    blk = ekle_blok("ZAYIF_KUTU")
    blk.add_lwpolyline([(-18, 0), (18, 0), (18, 16), (-18, 16)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((-18, 8), (18, 8), dxfattribs=BYBLOCK)
    blk.add_circle((0, 12), radius=2.5, dxfattribs=BYBLOCK)

    # 16. ZIL_BUTONU
    blk = ekle_blok("ZIL_BUTONU")
    blk.add_lwpolyline([(-9, 0), (9, 0), (9, 14), (-9, 14)], close=True, dxfattribs=BYBLOCK)
    blk.add_circle((0, 7), radius=4.0, dxfattribs=BYBLOCK)

    # 17. DIAFON_UNITE
    blk = ekle_blok("DIAFON_UNITE")
    blk.add_lwpolyline([(-12, 0), (12, 0), (12, 18), (-12, 18)], close=True, dxfattribs=BYBLOCK)
    blk.add_lwpolyline([(-8, 6), (8, 6), (8, 15), (-8, 15)], close=True, dxfattribs=BYBLOCK)
    blk.add_circle((0, 3), radius=1.8, dxfattribs=BYBLOCK)

    # 18. DIAFON_PANEL (Bina giriş dış panel)
    blk = ekle_blok("DIAFON_PANEL")
    blk.add_lwpolyline([(-18, 0), (18, 0), (18, 18), (-18, 18)], close=True, dxfattribs=BYBLOCK)
    for dy in (4, 9, 14):
        blk.add_line((-12, dy), (-4, dy), dxfattribs=BYBLOCK)
        blk.add_line((4, dy), (12, dy), dxfattribs=BYBLOCK)

    # 19. PRIZ_TV
    blk = ekle_blok("PRIZ_TV")
    blk.add_line((-12, 0), (12, 0), dxfattribs=BYBLOCK)
    blk.add_lwpolyline([(-12, 4), (12, 4), (12, 21), (-12, 21)], close=True, dxfattribs=BYBLOCK)
    blk.add_text("TV", height=9.0, dxfattribs={**BYBLOCK, "style": "TR_KALIN"}).set_placement((0, 12.5), align=TextEntityAlignment.MIDDLE_CENTER)

    # 20. PRIZ_DATA
    blk = ekle_blok("PRIZ_DATA")
    blk.add_line((-12, 0), (12, 0), dxfattribs=BYBLOCK)
    blk.add_lwpolyline([(-12, 4), (12, 4), (12, 21), (-12, 21)], close=True, dxfattribs=BYBLOCK)
    blk.add_text("RJ", height=9.0, dxfattribs={**BYBLOCK, "style": "TR_KALIN"}).set_placement((0, 12.5), align=TextEntityAlignment.MIDDLE_CENTER)

    # 21. YANGIN_DEDEKTOR
    blk = ekle_blok("YANGIN_DEDEKTOR")
    blk.add_circle((0, 0), radius=15, dxfattribs=BYBLOCK)
    blk.add_text("YD", height=9.5, dxfattribs={**BYBLOCK, "style": "TR_KALIN"}).set_placement((0, 0), align=TextEntityAlignment.MIDDLE_CENTER)

    # 22. YANGIN_BUTON
    blk = ekle_blok("YANGIN_BUTON")
    blk.add_lwpolyline([(-11, 0), (11, 0), (11, 18), (-11, 18)], close=True, dxfattribs=BYBLOCK)
    blk.add_circle((0, 9), radius=5.5, dxfattribs=BYBLOCK)
    blk.add_line((-5.5, 9), (5.5, 9), dxfattribs=BYBLOCK)

    # 23. TOPRAKLAMA_KAZIK
    blk = ekle_blok("TOPRAKLAMA_KAZIK")
    blk.add_circle((0, 0), radius=16, dxfattribs=BYBLOCK)
    blk.add_line((-10, -3), (10, -3), dxfattribs=BYBLOCK)
    blk.add_line((-7, -7), (7, -7), dxfattribs=BYBLOCK)
    blk.add_line((-4, -11), (4, -11), dxfattribs=BYBLOCK)
    blk.add_line((0, 10), (0, -3), dxfattribs=BYBLOCK)

    # 24. ESPOTANSIYEL_BARA
    blk = ekle_blok("ESPOTANSIYEL_BARA")
    blk.add_lwpolyline([(-24, -8), (24, -8), (24, 8), (-24, 8)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((-18, 0), (18, 0), dxfattribs=BYBLOCK)
    for dx in (-12, 0, 12):
        blk.add_circle((dx, 0), radius=2.3, dxfattribs=BYBLOCK)

    # 25. SIGORTA_OTOMATIK (kolon şeması için)
    blk = ekle_blok("SIGORTA_OTOMATIK")
    blk.add_lwpolyline([(-14, -20), (14, -20), (14, 20), (-14, 20)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((0, -28), (0, 28), dxfattribs=BYBLOCK)

    # 26. TMS_SALTER
    blk = ekle_blok("TMS_SALTER")
    blk.add_lwpolyline([(-18, -24), (18, -24), (18, 24), (-18, 24)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((-10, -10), (10, 10), dxfattribs=BYBLOCK)
    blk.add_line((-10, 10), (10, -10), dxfattribs=BYBLOCK)
    blk.add_line((0, -34), (0, 34), dxfattribs=BYBLOCK)

    # 27. KAKS_RCD
    blk = ekle_blok("KAKS_RCD")
    blk.add_lwpolyline([(-20, -18), (20, -18), (20, 18), (-20, 18)], close=True, dxfattribs=BYBLOCK)
    blk.add_circle((0, 0), radius=9, dxfattribs=BYBLOCK)
    blk.add_line((0, -26), (0, 26), dxfattribs=BYBLOCK)

    # 28. SAYAC_KWH
    blk = ekle_blok("SAYAC_KWH")
    blk.add_circle((0, 0), radius=22, dxfattribs=BYBLOCK)
    blk.add_line((-18, 10), (18, 10), dxfattribs=BYBLOCK)
    blk.add_text("kWh", height=9.5, dxfattribs={**BYBLOCK, "style": "TR_KALIN"}).set_placement((0, -4), align=TextEntityAlignment.MIDDLE_CENTER)

    # 29. ARMATUR_ACIL (kendinden akülü acil aydınlatma)
    blk = ekle_blok("ARMATUR_ACIL")
    blk.add_lwpolyline([(-20, -20), (20, -20), (20, 20), (-20, 20)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((-20, -20), (20, 20), dxfattribs=BYBLOCK)
    blk.add_line((-20, 20), (20, -20), dxfattribs=BYBLOCK)
    blk.add_circle((0, 0), radius=7, dxfattribs=BYBLOCK)

    # 30. MOTOR (hidrofor)
    blk = ekle_blok("MOTOR")
    blk.add_circle((0, 14), radius=18, dxfattribs=BYBLOCK)
    blk.add_text("M", height=14, dxfattribs={**BYBLOCK, "style": "TR_KALIN"}).set_placement((0, 14), align=TextEntityAlignment.MIDDLE_CENTER)

    # 31. PARAFUDR (SPD)
    blk = ekle_blok("PARAFUDR")
    blk.add_lwpolyline([(-16, -28), (16, -28), (16, 28), (-16, 28)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((0, 40), (0, 4), dxfattribs=BYBLOCK)
    blk.add_line((0, 4), (-7, 14), dxfattribs=BYBLOCK)
    blk.add_line((0, 4), (7, 14), dxfattribs=BYBLOCK)
    blk.add_line((0, -40), (0, -8), dxfattribs=BYBLOCK)
    blk.add_line((-10, -8), (10, -8), dxfattribs=BYBLOCK)

    # 32. ISI_DEDEKTOR
    blk = ekle_blok("ISI_DEDEKTOR")
    blk.add_circle((0, 0), radius=15, dxfattribs=BYBLOCK)
    blk.add_circle((0, 0), radius=12.5, dxfattribs=BYBLOCK)
    blk.add_text("ID", height=9.0, dxfattribs={**BYBLOCK, "style": "TR_KALIN"}).set_placement((0, 0), align=TextEntityAlignment.MIDDLE_CENTER)

    # 33. YANGIN_SIREN (flaşörlü)
    blk = ekle_blok("YANGIN_SIREN")
    blk.add_lwpolyline([(-12, 0), (12, 0), (12, 6), (-12, 6)], close=True, dxfattribs=BYBLOCK)
    blk.add_lwpolyline([(-5, 6), (5, 6), (12, 20), (-12, 20)], close=True, dxfattribs=BYBLOCK)

    # 34. YANGIN_PANEL (YAP)
    blk = ekle_blok("YANGIN_PANEL")
    blk.add_lwpolyline([(-18, 0), (18, 0), (18, 18), (-18, 18)], close=True, dxfattribs=BYBLOCK)
    blk.add_lwpolyline([(-14, 9), (4, 9), (4, 15), (-14, 15)], close=True, dxfattribs=BYBLOCK)
    blk.add_circle((11, 12), radius=3.5, dxfattribs=BYBLOCK)

    # 35. KAMERA (+Y yönüne bakar)
    blk = ekle_blok("KAMERA")
    blk.add_lwpolyline([(-7, -9), (7, -9), (7, 9), (-7, 9)], close=True, dxfattribs=BYBLOCK)
    blk.add_lwpolyline([(-5, 9), (5, 9), (9, 17), (-9, 17)], close=True, dxfattribs=BYBLOCK)

    # 36. KAMERA_KAYIT (NVR)
    blk = ekle_blok("KAMERA_KAYIT")
    blk.add_lwpolyline([(-18, 0), (18, 0), (18, 16), (-18, 16)], close=True, dxfattribs=BYBLOCK)
    blk.add_circle((-9, 8), radius=5, dxfattribs=BYBLOCK)
    for dy in (5, 11):
        blk.add_line((0, dy), (14, dy), dxfattribs=BYBLOCK)

    # 37. ASANSOR_INTERKOM
    blk = ekle_blok("ASANSOR_INTERKOM")
    blk.add_lwpolyline([(-12, 0), (12, 0), (12, 18), (-12, 18)], close=True, dxfattribs=BYBLOCK)
    blk.add_circle((-5, 9), radius=4, dxfattribs=BYBLOCK)
    blk.add_circle((6, 9), radius=2.5, dxfattribs=BYBLOCK)

    # 38. KONTAKTOR (sürücü / kontaktör, tek hat şeması)
    blk = ekle_blok("KONTAKTOR")
    blk.add_lwpolyline([(-18, -20), (18, -20), (18, 20), (-18, 20)], close=True, dxfattribs=BYBLOCK)
    blk.add_line((0, -28), (0, -8), dxfattribs=BYBLOCK)
    blk.add_line((0, -8), (10, 8), dxfattribs=BYBLOCK)
    blk.add_line((0, 8), (0, 28), dxfattribs=BYBLOCK)


# ---------------------------------------------------------------------------
# Yazı ölçüsü ve çakışmasız etiket yerleştirme
# ---------------------------------------------------------------------------
MIN_YAZI = 12.5  # cm (1:50'de 2,5 mm)
_DAR = set("iıljtfrIİ.,:;|!'()/-· ")
_GENIS = set("mwMW%@—…ΩÇĞÖÜŞ")


def metin_genislik(metin: str, boy: float, kalin: bool = False) -> float:
    """Arial için yaklaşık genişlik (DXF yazı boyu = büyük harf yüksekliği)."""
    em = sum(0.33 if c in _DAR else 0.86 if c in _GENIS else 0.68 if c.isupper() else 0.56 for c in metin)
    return em / 0.716 * boy * (1.07 if kalin else 1.0)


def yazi_ekle(msp, metin: str, x: float, y: float, boy: float, katman: str = "YAZI", align=TextEntityAlignment.MIDDLE_CENTER, kalin: bool = False, aci: float = 0.0):
    t = msp.add_text(metin, height=boy, rotation=aci, dxfattribs={"layer": katman, "style": "TR_KALIN" if kalin else "TR_TEKNIK"})
    t.set_placement((x, y), align=align)
    return t


SOL = TextEntityAlignment.MIDDLE_LEFT


def metin_sigdir(metin: str, genislik: float, boy: float, kalin: bool = False) -> str:
    if metin_genislik(metin, boy, kalin) <= genislik:
        return metin
    while metin and metin_genislik(metin + "…", boy, kalin) > genislik:
        metin = metin[:-1]
    return metin.rstrip() + "…"


def metin_sar(metin: str, genislik: float, boy: float, kalin: bool = False) -> List[str]:
    satirlar, su_an = [], ""
    for kelime in str(metin).split():
        aday = f"{su_an} {kelime}".strip()
        if su_an and metin_genislik(aday, boy, kalin) > genislik:
            satirlar.append(su_an)
            su_an = kelime
        else:
            su_an = aday
    satirlar.append(su_an)
    return [metin_sigdir(s, genislik, boy, kalin) for s in satirlar]


class Cizim:
    """Bir paftadaki plan çizimi: ofset, dolu kutular ve hat parçaları."""

    def __init__(self, doc, msp, ox: float, oy: float):
        self.doc, self.msp, self.ox, self.oy = doc, msp, ox, oy
        self.dolu: List[Tuple[float, float, float, float]] = []
        self.parca: List[Tuple[float, float, float, float]] = []

    def etiketle(self, e, **bilgi):
        e.set_xdata("KBEP", [(1000, f"{k}={v}") for k, v in bilgi.items() if v not in (None, "")])
        return e

    def hat(self, noktalar: List[List[float]], katman: str, **bilgi):
        self.parca += [(a[0], a[1], b[0], b[1]) for a, b in zip(noktalar, noktalar[1:])]
        return self.etiketle(self.msp.add_lwpolyline([(self.ox + x, self.oy + y) for x, y in noktalar], dxfattribs={"layer": katman}), **bilgi)

    def sembol(self, blok: str, x: float, y: float, aci: float, katman: str, olcek: float = 1.0, **bilgi):
        k = blok_kutusu(self.doc, blok, aci, olcek)
        self.dolu.append((x + k[0], y + k[1], x + k[2], y + k[3]))
        return self.etiketle(self.msp.add_blockref(blok, (self.ox + x, self.oy + y), dxfattribs={"layer": katman, "rotation": aci, "xscale": olcek, "yscale": olcek}), **bilgi)

    def etiket(self, metin: str, x: float, y: float, boy: float, katman: str, kalin: bool = False, yon: Tuple[float, float] = (0.0, 1.0), sinir=None, oda=None):
        """Sembolün çevresinde boş yer bulup yazar; hatların üstüne binmemeyi ve sembolün kendi odasında kalmayı tercih eder."""
        w, h = metin_genislik(metin, boy, kalin), boy * 1.25
        if oda and not (oda[0] <= x <= oda[2] and oda[1] <= y <= oda[3]):
            oda = None  # zil gibi, odaya bağlı ama dışında duran sembol
        en_iyi = None
        for r in (0.0, 24.0, 32.0, 40.0, 50.0, 62.0, 76.0, 92.0, 110.0, 135.0, 165.0, 200.0):
            for dx, dy in (yon, (0, 1), (0, -1), (1, 0), (-1, 0), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)):
                cx, cy = x + dx * (r + abs(dx) * w / 2.0), y + dy * r
                k = (cx - w / 2.0 - 2, cy - h / 2.0 - 1, cx + w / 2.0 + 2, cy + h / 2.0 + 1)
                if sinir and (k[0] < sinir[0] or k[1] < sinir[1] or k[2] > sinir[2] or k[3] > sinir[3]):
                    continue
                if any(min(k[2], d[2]) > max(k[0], d[0]) and min(k[3], d[3]) > max(k[1], d[1]) for d in self.dolu):
                    continue
                kesen = sum(1 for p in self.parca if min(k[2], max(p[0], p[2])) >= max(k[0], min(p[0], p[2])) and min(k[3], max(p[1], p[3])) >= max(k[1], min(p[1], p[3])))
                skor = kesen * 45.0 + r
                if oda:  # yazı duvarın öbür yanına geçerse cihaz komşu odada sanılır
                    icte = max(0.0, min(k[2], oda[2]) - max(k[0], oda[0])) * max(0.0, min(k[3], oda[3]) - max(k[1], oda[1]))
                    pay = icte / ((k[2] - k[0]) * (k[3] - k[1]))
                    skor += 130.0 * (1.0 - pay) + (200.0 if pay < 0.5 else 0.0)
                if en_iyi is None or skor < en_iyi[0]:
                    en_iyi = (skor, cx, cy, k)
        if en_iyi is None:
            return None
        self.dolu.append(en_iyi[3])
        return yazi_ekle(self.msp, metin, self.ox + en_iyi[1], self.oy + en_iyi[2], boy, katman, kalin=kalin)


_BLOK_KUTU: Dict[str, Tuple[float, float, float, float]] = {}


def blok_kutusu(doc, blok: str, aci: float, olcek: float = 1.0) -> Tuple[float, float, float, float]:
    if blok not in _BLOK_KUTU:
        b = bbox.extents(doc.blocks.get(blok), fast=True)
        _BLOK_KUTU[blok] = (b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y)
    x0, y0, x1, y1 = [v * olcek for v in _BLOK_KUTU[blok]]
    c, s = round(math.cos(math.radians(aci))), round(math.sin(math.radians(aci)))
    ps = [(x * c - y * s, x * s + y * c) for x in (x0, x1) for y in (y0, y1)]
    return min(p[0] for p in ps), min(p[1] for p in ps), max(p[0] for p in ps), max(p[1] for p in ps)


def dikdortgen(msp, x0: float, y0: float, x1: float, y1: float, katman: str):
    return msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": katman})


ANTET_W, ANTET_H, KENAR = 1480.0, 290.0, 55.0


def cerceve_ve_antet_ciz(msp, x0: float, y0: float, pw: float, ph: float, pno: int, ptop: int, baslik: str, pb: dict, olcek_str: str):
    dikdortgen(msp, x0, y0, x0 + pw, y0 + ph, "PAFTA_ANTET")
    m = KENAR
    dikdortgen(msp, x0 + m, y0 + m, x0 + pw - m, y0 + ph - m, "PAFTA_ANTET")
    yazi_ekle(msp, metin_sigdir(baslik, pw - 400, 44.0, True), x0 + pw / 2.0, y0 + ph - m - 60.0, 44.0, "PAFTA_ANTET", kalin=True)
    msp.add_line((x0 + m + 80, y0 + ph - m - 105.0), (x0 + pw - m - 80, y0 + ph - m - 105.0), dxfattribs={"layer": "PAFTA_ANTET"})
    aw, ah, bolme = ANTET_W, ANTET_H, 1040.0
    ax, ay = x0 + pw - m - aw, y0 + m
    dikdortgen(msp, ax, ay, ax + aw, ay + ah, "PAFTA_ANTET")
    for dy in (95, 190):
        msp.add_line((ax, ay + dy), (ax + aw, ay + dy), dxfattribs={"layer": "PAFTA_ANTET"})
    msp.add_line((ax + bolme, ay), (ax + bolme, ay + 190), dxfattribs={"layer": "PAFTA_ANTET"})

    def yaz(metin, dx, dy, gen, boy, kalin=False):
        yazi_ekle(msp, metin_sigdir(metin, gen - 40, boy, kalin), ax + dx + 20, ay + dy, boy, "PAFTA_ANTET", align=SOL, kalin=kalin)

    yaz(pb.get("proje_adi", "Konut Elektrik İç Tesisat Projesi"), 0, 240, aw, 24.0, True)
    yaz(f"PAFTA: {baslik}", 0, 160, bolme, 15.5, True)
    yaz(f"Adres: {pb.get('adres', 'İl / İlçe / Mahalle — Ada / Parsel')}", 0, 122, bolme, 14.0)
    yaz(f"Proje müellifi: {pb.get('muellif', 'Yetkili elektrik mühendisi')}", 0, 68, bolme, 14.0)
    yaz("ÖN PROJE TASLAĞI — yetkili mühendis kontrolü ve imzası olmadan kullanılamaz", 0, 28, bolme, 13.0, True)
    yaz(f"Ölçek: {olcek_str}", bolme, 160, aw - bolme, 18.0)
    yaz(f"Pafta No: {pno} / {ptop}", bolme, 122, aw - bolme, 18.0, True)
    yaz("Çizim birimi: cm", bolme, 48, aw - bolme, 14.0)


def kapi_ciz(msp, ox: float, oy: float, kutu: List[float], kapi: dict, giris: bool = False):
    """Kapı kanadı, açılış yayı ve eşik çizgisi. Menteşe 'sol' = küçük koordinat tarafı."""
    x0, y0, x1, y1 = kutu
    d, mc, g = kapi["duvar"], float(kapi["merkez_cm"]), float(kapi.get("genislik_cm", 90.0))
    yatay = d in ("alt", "ust")
    sabit = {"alt": y0, "ust": y1, "sol": x0, "sag": x1}[d]
    ic = 1.0 if d in ("alt", "sol") else -1.0
    sol = kapi.get("mentese", "sol") == "sol"
    pm, pk = (mc - g / 2.0, mc + g / 2.0) if sol else (mc + g / 2.0, mc - g / 2.0)

    def p(boyuna: float, dik: float) -> Tuple[float, float]:
        return (ox + boyuna, oy + sabit + dik) if yatay else (ox + sabit + dik, oy + boyuna)

    a = {"layer": "MIMARI_DOGRAMA"}
    msp.add_line(p(pm, 0), p(pk, 0), dxfattribs=a)
    msp.add_line(p(pm, 0), p(pm, ic * g), dxfattribs=a)
    m, u, k = p(pm, 0), p(pm, ic * g), p(pk, 0)
    a1 = math.degrees(math.atan2(u[1] - m[1], u[0] - m[0])) % 360
    a2 = math.degrees(math.atan2(k[1] - m[1], k[0] - m[0])) % 360
    if (a2 - a1) % 360 > 180:
        a1, a2 = a2, a1
    msp.add_arc(m, radius=g, start_angle=a1, end_angle=a2, dxfattribs=a)
    if giris:
        msp.add_line(p(pm, ic * 6), p(pk, ic * 6), dxfattribs={"layer": "PAFTA_ANTET"})


def pencere_ciz(msp, ox: float, oy: float, kutu: List[float], pen: dict):
    x0, y0, x1, y1 = kutu
    d, mc, g = pen["duvar"], float(pen["merkez_cm"]), float(pen.get("genislik_cm", 150.0)) / 2.0
    sabit = {"alt": y0, "ust": y1, "sol": x0, "sag": x1}[d]
    for f in (-6.0, 0.0, 6.0):
        if d in ("alt", "ust"):
            msp.add_line((ox + mc - g, oy + sabit + f), (ox + mc + g, oy + sabit + f), dxfattribs={"layer": "MIMARI_DOGRAMA"})
        else:
            msp.add_line((ox + sabit + f, oy + mc - g), (ox + sabit + f, oy + mc + g), dxfattribs={"layer": "MIMARI_DOGRAMA"})


def cekirdek_ciz(c: Cizim, cek: dict, sematik: bool):
    msp, ox, oy = c.msp, c.ox, c.oy
    k = lambda q, katman: dikdortgen(msp, ox + q[0], oy + q[1], ox + q[2], oy + q[3], katman)
    k(cek["kutu"], "MIMARI_DUVAR")
    # Merdiven: iki kol + ara sahanlık, basamaklar uzun eksene dik
    m = cek["merdiven_kutu"]
    k(m, "MIMARI_DOGRAMA")
    dikey = cek["merdiven_yon"] == "dikey" if cek.get("merdiven_yon") else (m[3] - m[1]) >= (m[2] - m[0])
    boy = (m[3] - m[1]) if dikey else (m[2] - m[0])
    kol = boy - 110.0 if boy > 300.0 else boy
    a = {"layer": "MIMARI_DOGRAMA"}
    n = max(5, int(round(kol / 28.0)))
    for i in range(1, n + 1):
        t = kol * i / n
        if dikey:
            msp.add_line((ox + m[0], oy + m[1] + t), (ox + m[2], oy + m[1] + t), dxfattribs=a)
        else:
            msp.add_line((ox + m[0] + t, oy + m[1]), (ox + m[0] + t, oy + m[3]), dxfattribs=a)
    if dikey:
        xx = ox + (m[0] + m[2]) / 2.0
        msp.add_line((xx, oy + m[1]), (xx, oy + m[1] + kol), dxfattribs=a)
    else:
        yy = oy + (m[1] + m[3]) / 2.0
        msp.add_line((ox + m[0], yy), (ox + m[0] + kol, yy), dxfattribs=a)
    s = cek["saft_kutu"]
    k(s, "PANO")
    msp.add_line((ox + s[0], oy + s[1]), (ox + s[2], oy + s[3]), dxfattribs={"layer": "PANO"})
    q = cek.get("asansor_kutu")
    if q:
        k(q, "MIMARI_DUVAR")
        msp.add_line((ox + q[0], oy + q[1]), (ox + q[2], oy + q[3]), dxfattribs=a)
        msp.add_line((ox + q[0], oy + q[3]), (ox + q[2], oy + q[1]), dxfattribs=a)
        ka = cek.get("asansor_kapi") or cek.get("asansor_ic_kapi")
        if ka:  # kayar kapı: dışa bitişik kuyuda çekirdek duvarında, içeridekinde kuyunun duvarında
            kutu, g = cek["kutu"] if cek.get("asansor_kapi") else q, ka["genislik_cm"] / 2.0
            sabit = {"alt": kutu[1], "ust": kutu[3], "sol": kutu[0], "sag": kutu[2]}[ka["duvar"]]
            for ofs, u0, u1 in ((-3.0, -g, 4.0), (3.0, -4.0, g)):
                p_ = [(ka["merkez_cm"] + u, sabit + ofs) for u in (u0, u1)]
                p_ = p_ if ka["duvar"] in ("alt", "ust") else [(b, a_) for a_, b in p_]
                msp.add_line(*[(ox + u, oy + v) for u, v in p_], dxfattribs=a)
    for p_ in cek.get("pencereler", []):
        pencere_ciz(msp, ox, oy, cek["kutu"], p_)
    bg = cek.get("bina_girisi")
    if bg:
        kapi_ciz(msp, ox, oy, cek["kutu"], dict(bg, mentese=bg.get("mentese", "sol")), giris=True)
        x0, y0, x1, y1 = cek["kutu"]
        mc = bg["merkez_cm"]
        gx, gy = {"alt": (mc, y0 - 34.0), "ust": (mc, y1 + 34.0), "sol": (x0 - 130.0, mc), "sag": (x1 + 130.0, mc)}[bg["duvar"]]
        yazi_ekle(msp, "BİNA GİRİŞİ", ox + gx, oy + gy, 16.0, "PAFTA_ANTET", kalin=True)
        w = metin_genislik("BİNA GİRİŞİ", 16.0, True) / 2.0
        c.dolu.append((gx - w, gy - 11, gx + w, gy + 11))


def cekirdek_yazilari(c: Cizim, cek: dict, sematik: bool):
    m = cek["merdiven_kutu"]
    c.etiket("MERDİVEN", (m[0] + m[2]) / 2.0, m[3] - 45.0, 14.0, "MIMARI_YAZI", True, sinir=m)
    if cek.get("asansor_kutu"):
        q = cek["asansor_kutu"]
        c.etiket("ASANSÖR", (q[0] + q[2]) / 2.0, (q[1] + q[3]) / 2.0, 14.0, "MIMARI_YAZI", True)
    s = cek["saft_kutu"]
    c.etiket("ŞAFT (varsayım)" if cek.get("saft_varsayim") else "ŞAFT", (s[0] + s[2]) / 2.0, (s[1] + s[3]) / 2.0, MIN_YAZI, "PANO", True)
    if cek.get("hidrofor_kutu"):
        h = cek["hidrofor_kutu"]
        orta = ((h[0] + h[2]) / 2.0, h[1] + 95.0)
        if not c.etiket("HİDROFOR DAİRESİ", *orta, 14.0, "MIMARI_YAZI", True, sinir=h):
            c.etiket("HİDROFOR", *orta, 14.0, "MIMARI_YAZI", True)
    k = cek["kutu"]
    if sematik:
        c.etiket("ÇEKİRDEK ŞEMATİKTİR", (k[0] + k[2]) / 2.0, k[3] + 26.0, 14.0, "YAZI", True)


def mimari_kat_ciz(c: Cizim, kat: dict):
    msp, ox, oy = c.msp, c.ox, c.oy
    tum_oda = [o["kutu"] for b in kat["birimler"] for o in b["odalar"]] + [kat["cekirdek"]["kutu"]]
    for b in kat["birimler"]:
        odalar = {o["id"]: o["kutu"] for o in b["odalar"]}
        for o in b["odalar"]:
            q = o["kutu"]
            if o["tip"] == "balkon":  # açık kenar korkuluk, kapalı kenar komşu odanın duvarıdır
                for a_, b_ in dis_kenarlar(q, [z for z in tum_oda if z is not q]):
                    msp.add_line((ox + a_[0], oy + a_[1]), (ox + b_[0], oy + b_[1]), dxfattribs={"layer": "MIMARI_DOGRAMA"})
            else:
                dikdortgen(msp, ox + q[0], oy + q[1], ox + q[2], oy + q[3], "MIMARI_DUVAR")
        for k in b["kapilar"]:
            kapi_ciz(msp, ox, oy, odalar[k["oda"]], k)
        kapi_ciz(msp, ox, oy, odalar[b["giris_kapisi"]["oda"]], b["giris_kapisi"], giris=True)
        for p in b["pencereler"]:
            pencere_ciz(msp, ox, oy, odalar[p["oda"]], p)
    cekirdek_ciz(c, kat["cekirdek"], kat["cekirdek"]["sematik"])
    w = kat["plan_w"]
    msp.add_line((ox, oy - 80), (ox + w, oy - 80), dxfattribs={"layer": "MIMARI_DOGRAMA"})
    for xx in (ox, ox + w):
        msp.add_line((xx, oy - 65), (xx, oy - 95), dxfattribs={"layer": "MIMARI_DOGRAMA"})
    yazi_ekle(msp, f"TOPLAM GENİŞLİK {tr(w / 100.0, 2)} m", ox + w / 2.0, oy - 100.0, 16.0, "MIMARI_YAZI")


def mimari_yazilar(c: Cizim, kat: dict):
    """Semboller yerleştikten sonra: oda adı + alan, daire başlıkları."""
    for b in kat["birimler"]:
        for o in b["odalar"]:
            q = o["kutu"]
            alan = (q[2] - q[0]) * (q[3] - q[1]) / 10000.0
            cx, cy = (q[0] + q[2]) / 2.0, (q[1] + q[3]) / 2.0
            ic = (q[0] + 4, q[1] + 4, q[2] - 4, q[3] - 4)
            if not c.etiket(f"{o['ad']} {tr(alan, 1)} m²", cx, cy - 48.0, 14.0, "MIMARI_YAZI", True, (0, -1), ic):
                c.etiket(o["ad"], cx, cy - 34.0, MIN_YAZI, "MIMARI_YAZI", True, (0, -1), ic)
        k = b["kutu"]
        ust = b["giris_kapisi"]["duvar"] != "ust" and k[3] >= kat["plan_h"] - 1.0
        y = k[3] + 30.0 if ust else k[1] - 34.0
        aciklama = b.get("aciklama") or b["sablon_id"]
        c.etiket(f"{b['birim_adi']} — {aciklama if len(aciklama) <= 34 else b['sablon_id']}", (k[0] + k[2]) / 2.0, y, 20.0, "PAFTA_ANTET", True)
    cekirdek_yazilari(c, kat["cekirdek"], kat["cekirdek"]["sematik"])


def sembol_yonu(aci: float) -> Tuple[float, float]:
    return (-round(math.sin(math.radians(aci))), round(math.cos(math.radians(aci))))


def ortak_etiket(c: Cizim, kat: dict, q: dict, boy: float, katman: str, kalin: bool):
    """Müşterek eleman yazısı: önce çekirdeğin içinde, sığmazsa çevresinde."""
    k = kat["cekirdek"]["kutu"]
    alan = (k[0], k[1] - 60.0, k[2], k[3] + 60.0)
    ic = alan[0] <= q["x"] <= alan[2]
    if not (ic and c.etiket(q["etiket"], q["x"], q["y"], boy, katman, kalin, sembol_yonu(q["aci"]), alan)):
        c.etiket(q["etiket"], q["x"], q["y"], boy, katman, kalin, sembol_yonu(q["aci"]))


def plan_konumu(pw: float, ph: float, w: float, h: float) -> Tuple[float, float]:
    alt, ust = KENAR + ANTET_H + 125.0, 260.0
    return (pw - w) / 2.0, alt + max(0.0, (ph - alt - ust - h) / 2.0)


def alt_not(msp, x0: float, y0: float, satirlar: List[str], pw: float, katman: str = "YAZI"):
    gen = pw - 2 * KENAR - ANTET_W - 90.0
    yy = y0 + KENAR + 235.0
    for s in satirlar:
        for parca in metin_sar(s, gen, 14.0):
            yazi_ekle(msp, parca, x0 + 100.0, yy, 14.0, katman, align=SOL)
            yy -= 27.0


# ---------------------------------------------------------------------------
# Tablo akışı: sığmayan tablo sonraki sütuna / paftaya devam eder
# ---------------------------------------------------------------------------
SATIR_H, TABLO_BOY = 22.0, 12.5


def tablo_satirlari(sutun_gen: List[float], satirlar: List[List], kalin: bool = False) -> List[Tuple[float, List[List[str]]]]:
    sonuc = []
    for s in satirlar:
        h = [metin_sar(str(v), g - 12.0, TABLO_BOY, kalin) for v, g in zip(s, sutun_gen)]
        sonuc.append((max(len(q) for q in h) * SATIR_H + 8.0, h))
    return sonuc


def tablo_sayfala(tablolar: List[dict], pw: float, ph: float) -> List[List[dict]]:
    """Tabloları sütunlara, sütunları paftalara böler."""
    sutun_w, ara = 1270.0, 45.0
    adet = int((pw - 160.0 + ara) // (sutun_w + ara))
    ust = ph - 235.0
    sayfalar: List[List[dict]] = [[]]
    sut, y = 0, ust

    def alt_sinir(i: int) -> float:
        return KENAR + ANTET_H + 40.0 if 80.0 + i * (sutun_w + ara) + sutun_w > pw - KENAR - ANTET_W else KENAR + 30.0

    def ilerle():
        nonlocal sut, y
        sut, y = sut + 1, ust
        if sut >= adet:
            sut = 0
            sayfalar.append([])

    for t in tablolar:
        baslik = tablo_satirlari(t["gen"], [t["sutun"]], True)[0]
        kalan = tablo_satirlari(t["gen"], t["satir"])
        devam = False
        if t.get("butun") and y < ust and y - 40.0 - baslik[0] - sum(h for h, _ in kalan) < alt_sinir(sut):
            ilerle()  # kısa tablo bölünmesin
        while kalan:
            gereken = 40.0 + baslik[0] + sum(h for h, _ in kalan[:min(3, len(kalan))])
            if y - gereken < alt_sinir(sut):
                ilerle()
                continue
            yy, al = y - 40.0 - baslik[0], []
            while kalan and yy - kalan[0][0] >= alt_sinir(sut):
                yy -= kalan[0][0]
                al.append(kalan.pop(0))
            sayfalar[-1].append({"x": 80.0 + sut * (sutun_w + ara), "y": y, "baslik": t["baslik"] + (" (devam)" if devam else ""), "gen": t["gen"], "satir": [baslik] + al})
            y, devam = yy - 45.0, True
    return sayfalar


def tablo_ciz(msp, x: float, y: float, t: dict):
    yazi_ekle(msp, metin_sigdir(t["baslik"], sum(t["gen"]), 17.0, True), x, y - 16.0, 17.0, "PAFTA_ANTET", align=SOL, kalin=True)
    yy = y - 40.0
    for i, (h, hucreler) in enumerate(t["satir"]):
        cx = x
        for g, satirlar in zip(t["gen"], hucreler):
            dikdortgen(msp, cx, yy - h, cx + g, yy, "TABLO")
            for j, s in enumerate(satirlar):
                ty = yy - h / 2.0 + (len(satirlar) - 1) * SATIR_H / 2.0 - j * SATIR_H
                yazi_ekle(msp, s, cx + g / 2.0, ty, TABLO_BOY, "YAZI" if i == 0 else "TABLO", kalin=i == 0)
            cx += g
        yy -= h
    return yy


def tr(deger, basamak=None) -> str:
    return (f"{deger:.{basamak}f}" if basamak is not None else f"{deger:g}").replace(".", ",")


def binlik(w: float) -> str:
    return f"{w:,.0f}".replace(",", ".")


# ---------------------------------------------------------------------------
# Paftalar
# ---------------------------------------------------------------------------
LEJANT = [
    ("PRIZ_TOPRAKLI", "PRIZ", "Topraklı priz (300 W)"), ("PRIZ_ETANS", "PRIZ", "Etanş priz (ıslak hacim)"), ("PRIZ_OZEL", "PRIZ", "Müstakil cihaz prizi (16 A)"),
    ("ANAHTAR_ADI", "AYDINLATMA", "Adi anahtar"), ("ANAHTAR_KOMUTATOR", "AYDINLATMA", "Komütatör anahtar"), ("ANAHTAR_VAVIYEN", "AYDINLATMA", "Vaviyen anahtar"),
    ("ARMATUR_TAVAN", "AYDINLATMA", "LED tavan armatürü"), ("ARMATUR_KOMUTATOR", "AYDINLATMA", "LED avize (çift devre)"), ("ARMATUR_ETANS", "AYDINLATMA", "LED etanş armatür (IP44)"),
    ("ARMATUR_SENSORLU", "ORTAK_ALAN", "LED sensörlü sahanlık armatürü"), ("ARMATUR_ACIL", "ORTAK_ALAN", "Acil aydınlatma (≥60 dk)"), ("ARMATUR_ACIL_EXIT", "ORTAK_ALAN", "Acil yönlendirme (EXIT)"),
    ("BUAT", "AYDINLATMA", "Buat"), ("MOTOR", "ORTAK_ALAN", "Motor (hidrofor)"), ("PANO_TALI", "PANO", "Tali pano (DT / MP / AP)"), ("PANO_ANA", "PANO", "Ana sayaç panosu (ASP)"),
    ("ZAYIF_KUTU", "ZAYIF_AKIM", "Zayıf akım kutusu (ZAK/KDK)"), ("ZIL_BUTONU", "ZAYIF_AKIM", "Daire zil butonu"), ("DIAFON_UNITE", "ZAYIF_AKIM", "Görüntülü diafon"), ("DIAFON_PANEL", "ZAYIF_AKIM", "Dış diafon paneli"),
    ("PRIZ_TV", "ZAYIF_AKIM", "TV / uydu prizi"), ("PRIZ_DATA", "ZAYIF_AKIM", "Data / telefon prizi (RJ45)"), ("ASANSOR_INTERKOM", "ZAYIF_AKIM", "Asansör interkom / alarm"),
    ("YANGIN_PANEL", "YANGIN_IHBAR", "Yangın ihbar paneli (YAP)"), ("YANGIN_DEDEKTOR", "YANGIN_IHBAR", "Optik duman dedektörü"), ("ISI_DEDEKTOR", "YANGIN_IHBAR", "Isı dedektörü"),
    ("YANGIN_BUTON", "YANGIN_IHBAR", "Yangın ihbar butonu"), ("YANGIN_SIREN", "YANGIN_IHBAR", "Flaşörlü yangın sireni"),
    ("KAMERA", "KAMERA", "IP kamera (PoE)"), ("KAMERA_KAYIT", "KAMERA", "Kamera kayıt cihazı (NVR)"),
    ("TOPRAKLAMA_KAZIK", "TOPRAKLAMA", "Topraklama çubuğu (Ç)"), ("ESPOTANSIYEL_BARA", "TOPRAKLAMA", "Ana eşpotansiyel bara (AEB)"), ("SAYAC_KWH", "KOLON_SEMASI", "Elektrik sayacı"), ("SIGORTA_OTOMATIK", "KOLON_SEMASI", "Otomatik sigorta"),
    ("TMS_SALTER", "KOLON_SEMASI", "Termik manyetik şalter (TMŞ)"), ("KAKS_RCD", "KOLON_SEMASI", "Kaçak akım koruma (30/300 mA)"), ("PARAFUDR", "KOLON_SEMASI", "Parafudr (SPD)"),
]


def zayif_katman(ad: str) -> str:
    """Zayıf akım sembolünün veya hattının katmanı: yangın ihbar ve kamera ayrı renktedir."""
    if ad.startswith(("YANGIN", "ISI_")) or ad == "yangin":
        return "YANGIN_IHBAR"
    return "KAMERA" if ad.upper().startswith("KAMERA") else "ZAYIF_AKIM"


SEMBOLDE_YAZAN = ("PRIZ_TV", "PRIZ_DATA", "YANGIN_DEDEKTOR", "ISI_DEDEKTOR")  # adı sembolün içinde


def pafta_kapak(doc, msp, x0, y0, pw, ph, plan):
    pb, ho, byp = plan["proje_bilgileri"], plan["hesap_ozeti"], plan["bina_yapisi"]
    evet = lambda v: "Var" if v else "Yok"
    satir = [
        ["Proje adı", pb.get("proje_adi", "Apartman Elektrik Projesi")], ["Adres", pb.get("adres", "-")],
        ["Bağımsız bölüm", f"{ho['toplam_bagimsiz_bolum']} ({ho['konut_sayisi']} konut, {ho['dukkan_sayisi']} ticari)"],
        ["Bodrum / asansör", f"{evet(byp['bodrum_var'])} / {evet(byp['asansor_var'])}"], ["Bina / yapı yüksekliği", f"yaklaşık {tr(byp['bina_yuksekligi_m'])} m / {tr(byp['yapi_yuksekligi_m'])} m (bodrum dâhil)"],
        ["Bina eşzamanlılık katsayısı (Md. 57)", f"%{ho['eszamanlilik_katsayisi_bina'] * 100:.0f}"],
        ["Kurulu / talep gücü", f"{binlik(ho['asp_kurulu_w'])} W / {binlik(ho['asp_talep_w'])} W ({tr(ho['asp_akim_a'], 1)} A)"],
        ["Ana kesici ve yangın koruma", f"{ho['asp_ana_kesici_a']} A {ho['asp_kesici_tipi']}, {ho['asp_kaks']}"],
        ["Ana besleme", f"{ho['ana_kablo_metni']}, {tr(ho['kofra_mesafesi_m'])} m, %e = {tr(ho['ana_kablo_e_yuzde'], 3)}"],
        ["Aydınlatma", f"Tamamı LED ({tr(ho['led_lm_w'])} lm/W), oda oda lümen yöntemiyle hesaplandı"],
        ["Yangın ihbar", f"Adresli panel; {ho['zayif_akim']['yangin_dedektor_sayisi']} duman, {ho['zayif_akim']['isi_dedektor_sayisi']} ısı dedektörü, {ho['zayif_akim']['yangin_buton_sayisi']} buton, {ho['zayif_akim']['yangin_siren_sayisi']} siren"],
        ["Kamera sistemi", f"{ho['zayif_akim']['kamera_sayisi']} IP kamera (4 dış köşe + giriş), NVR ≥ {ho['zayif_akim']['kamera_disk_tb']} TB"],
        ["Parafudr", f"{ho['parafudr']['tip']}, {ho['parafudr']['deger']}"],
        ["Şebeke tipi / kısa devre", f"{ho['kisa_devre']['sistem']}, I\"k3max = {tr(ho['kisa_devre']['ik3_kofra_ka'])} kA" + (" (varsayım)" if ho["kisa_devre"]["varsayim"] else "")],
        ["Temel topraklama", f"Rt = {tr(ho['topraklama']['r_esdeger_ohm'])} Ω (hedef ≤ 5 Ω)"],
    ]
    gen = [470.0, 1000.0]
    yy = tablo_ciz(msp, x0 + 110, y0 + ph - 240, {"baslik": "1. PROJE ÖZETİ", "gen": gen, "satir": tablo_satirlari(gen, [["Özellik", "Değer"]], True) + tablo_satirlari(gen, satir)})
    notlar = [
        "Tesisat; Elektrik İç Tesisleri Yönetmeliği, Proje Hazırlama Yönetmeliği, Topraklamalar Yönetmeliği ve TS HD 60364'e göre yapılacaktır.",
        "İletken renkleri (TS HD 308 S2): L1 kahverengi, L2 siyah, L3 gri, nötr açık mavi, koruma (PE) yeşil-sarı.",
        "Aydınlatma linyesi en az 3×2,5 mm², aydınlatma sortisi en az 3×1,5 mm²; linye başına en çok 9 sorti.",
        "Priz linye ve sortisi en az 3×2,5 mm²; linye başına en çok 7 sorti. Çamaşır, bulaşık ve fırın/ocak için ayrı müstakil linye çekilir (Md. 52).",
        "16 A kesiciye bağlı bütün prizler 16 A anma akımlı, topraklı ve çocuk korumalı olacaktır (Md. 52/c, 57/c.1).",
        "Duylarda faz, orta (iç) kontağa bağlanır; duy yerinde dönmeyecek biçimde sabitlenir. Lambadan lambaya geçiş yapılmaz (Md. 53/a).",
        "Ekler yalnız buat içinde ve klemensle yapılır; boru içinde ek yapılmaz, buatlar erişilebilir kalır (Md. 58).",
        "Yapı bağlantı kutusunda 300 mA yangın koruma, dairelerde 30 mA hayat koruma; ikisi seçici çalışacaktır.",
        "Banyo ve WC'de IP44 malzeme kullanılır, anahtar kapı dışındadır. Banyoda 0-1-2 bölgelerine priz konmaz.",
        "Zayıf akım hatları ayrı boruda çekilir; haberleşme tesisatı BTK teknik şartnamesine uyar (Md. 69). Kablo ve boru geçişleri yangın kompartımanlarında yalıtılır.",
        "Kesitler paftada yazan değerden küçük olamaz; kesin değerler Yükleme Cetveli ve Kolon Şemasındadır.",
    ]
    for baslik, liste in (("2. UYGULAMA NOTLARI", notlar), ("3. DİKKAT EDİLECEKLER", plan["uyarilar"])):
        yy -= 45.0
        yazi_ekle(msp, baslik, x0 + 110, yy, 17.0, "PAFTA_ANTET", align=SOL, kalin=True)
        yy -= 34.0
        for n in liste:
            for i, p in enumerate(metin_sar(("• " if True else "") + n, 1440.0, 13.5)):
                yazi_ekle(msp, p, x0 + 110 + (18 if i else 0), yy, 13.5, "TABLO", align=SOL)
                yy -= 25.0
            yy -= 6.0
    rx, ry = x0 + 1720.0, y0 + ph - 256.0
    yazi_ekle(msp, "4. SEMBOL LEJANTI", rx, ry, 17.0, "PAFTA_ANTET", align=SOL, kalin=True)
    satir_say = math.ceil(len(LEJANT) / 2)
    adim = min(118.0, (ph - 256.0 - 80.0 - KENAR - ANTET_H - 60.0) / satir_say)
    yari = adim / 2.0 - 8.0
    for i, (blok, katman, ad) in enumerate(LEJANT):
        sx, sy = rx + (i // satir_say) * 1100.0, ry - 80.0 - (i % satir_say) * adim
        dikdortgen(msp, sx, sy - yari, sx + 1060, sy + yari, "TABLO")
        k = blok_kutusu(doc, blok, 0)
        olcek = min(1.2, (2 * yari - 8.0) / (k[3] - k[1]))
        msp.add_blockref(blok, (sx + 70 - (k[0] + k[2]) / 2.0 * olcek, sy - (k[1] + k[3]) / 2.0 * olcek), dxfattribs={"layer": katman, "xscale": olcek, "yscale": olcek})
        yazi_ekle(msp, ad, sx + 150, sy, 17.0, "TABLO", align=SOL)


def kolon_etiketi(plan: dict, kat: dict, birim: dict) -> str:
    ds = [d for d in plan["daireler"] if d["kat_id"] == kat["kat_id"] and d["birim_adi"] == birim["birim_adi"]]
    kes = sorted({d["kolon_kesit"] for d in ds})
    tel = 5 if ds[0]["faz_sayisi"] == 3 else 3
    return f"DT {tel}×{tr(kes[0])}" + (f"…{tr(kes[-1])}" if len(kes) > 1 else "") + " mm²"


def pafta_topraklama(doc, msp, x0, y0, pw, ph, plan):
    bp, tp = plan["bodrum_plan"], plan["hesap_ozeti"]["topraklama"]
    w, h = bp["plan_w"], bp["plan_h"]
    dx, dy = plan_konumu(pw, ph, w, h)
    c = Cizim(doc, msp, x0 + dx, y0 + dy)
    msp.add_lwpolyline([(c.ox + q[0], c.oy + q[1]) for q in bp["kontur"]], close=True, dxfattribs={"layer": "MIMARI_DUVAR"})
    cekirdek_ciz(c, bp["cekirdek"], bp["cekirdek"]["sematik"])
    hk = bp["cekirdek"].get("hidrofor_kutu")
    if hk:
        dikdortgen(msp, c.ox + hk[0], c.oy + hk[1], c.ox + hk[2], c.oy + hk[3], "MIMARI_DUVAR")
    s = bp["serit"]
    c.hat([list(q) for q in s + s[:1]], "TOPRAKLAMA", tur="serit")
    for ab in bp["ara_baglar"]:
        c.hat(ab, "TOPRAKLAMA", tur="ara_bag")
    for i, (kx, ky) in enumerate(bp["kaziklar"]):
        c.sembol("TOPRAKLAMA_KAZIK", kx, ky, 0, "TOPRAKLAMA", 1.2)
    ax, ay = bp["aeb_xy"]
    kenarlar = list(zip(s, s[1:] + s[:1]))  # AEB'den şeride en kısa dik bağlantı
    dik = [(ax, a[1]) for a, b in kenarlar if a[1] == b[1] and min(a[0], b[0]) <= ax <= max(a[0], b[0])]
    dik = dik or [(a[0], ay) for a, b in kenarlar if a[0] == b[0] and min(a[1], b[1]) <= ay <= max(a[1], b[1])] or [min(s, key=lambda q: abs(q[0] - ax) + abs(q[1] - ay))]
    kenar = min(dik, key=lambda q: abs(q[0] - ax) + abs(q[1] - ay))
    c.hat([[ax, ay], list(kenar)], "TOPRAKLAMA", tur="aeb")
    c.sembol("ESPOTANSIYEL_BARA", ax, ay, 0, "TOPRAKLAMA", 1.2)
    for hl in bp["hatlar"]:
        c.hat(hl["noktalar"], zayif_katman(hl["tur"]) if hl["katman"] == "ZAYIF_AKIM" else hl["katman"], tur=hl["tur"])
    for q in bp["semboller"]:
        c.sembol(q["blok"], q["x"], q["y"], q["aci"], q["katman"], etiket=q["etiket"])
    for q in bp["zayif_semboller"]:
        c.sembol(q["blok"], q["x"], q["y"], q["aci"], zayif_katman(q["blok"]))
    c.etiket("AEB", ax, ay, 14.0, "TOPRAKLAMA", True)
    for i, (kx, ky) in enumerate(bp["kaziklar"]):
        c.etiket(f"Ç{i + 1}", kx, ky, MIN_YAZI, "TOPRAKLAMA")
    for q in bp["semboller"]:
        c.etiket(q["etiket"], q["x"], q["y"], MIN_YAZI, q.get("katman", "ZAYIF_AKIM"), yon=sembol_yonu(q["aci"]))
    uzun = max((k for k in kenarlar if k[0][1] == k[1][1] and k[1][0] > k[0][0]), key=lambda k: k[1][0] - k[0][0])  # en uzun alt kenar
    c.etiket(f"{tp['serit_malzeme']}, toplam {tr(tp['serit_boyu_m'])} m", (uzun[0][0] + uzun[1][0]) / 2.0, uzun[0][1] + 24.0, 14.0, "TOPRAKLAMA", True)
    yer = next(((w * u, h * v) for u, v in ((0.24, 0.72), (0.24, 0.3), (0.72, 0.72), (0.72, 0.3), (0.5, 0.5)) if not any(b[0] < w * u < b[2] and b[1] < h * v < b[3] for b in bp["bosluk"])), (w / 2, h / 2))
    c.etiket("BODRUM KAT — iç bölmeler mimari projeden alınacak" if bp["bodrum_var"] else "TEMEL ALANI", *yer, 16.0, "MIMARI_YAZI", True)
    cekirdek_yazilari(c, bp["cekirdek"], bp["cekirdek"]["sematik"])
    alt_not(msp, x0, y0, [
        f"ρ = {tr(tp['ozdirenc_ohm_m'])} Ω·m; şerit {tr(tp['serit_boyu_m'])} m (Rs = {tr(tp['r_serit_ohm'])} Ω), {tp['cubuk_sayisi']} çubuk (Rç = {tr(tp['r_cubuk_top_ohm'])} Ω) → Rt = {tr(tp['r_esdeger_ohm'])} Ω. Uygulama sonrası ölçülecektir.",
        "AEB'ye bağlanacaklar: ana PE, temel topraklayıcı, su / gaz / ısıtma boruları, asansör rayları, anten, metal kolon tavası, yapı demiri filizi.",
        "Şerit temel betonu içinde kalacak, ek yerleri kaynaklı veya klemensli olacak, demir donatıya en çok 2 m arayla bağlanacaktır.",
    ], pw, "TOPRAKLAMA")
    return c.ox, c.oy


def pafta_kuvvetli(doc, msp, x0, y0, pw, ph, plan, kat):
    dx, dy = plan_konumu(pw, ph, kat["plan_w"], kat["plan_h"])
    c = Cizim(doc, msp, x0 + dx, y0 + dy)
    mimari_kat_ciz(c, kat)
    for h in kat["cekirdek_hatlar"]:
        c.hat(h["noktalar"], h["katman"], tur=h["tur"], birim=h.get("birim"))
    for b in kat["birimler"]:
        for h in b["hatlar"]:
            c.hat(h["noktalar"], h["katman"], tur=h["tur"], linye=h["linye"], birim=b["birim_adi"])
        for q in b["buatlar"]:
            c.sembol("BUAT", q["x"], q["y"], 0, q["katman"])
        for q in b["semboller"]:
            if q["katman"] != "ZAYIF_AKIM":
                c.sembol(q["blok"], q["x"], q["y"], q["aci"], q["katman"], linye=q.get("linye"), birim=b["birim_adi"], oda=q.get("oda"), guc=q.get("guc_w"))
    for q in kat["ortak_semboller"]:
        c.sembol(q["blok"], q["x"], q["y"], q["aci"], q["katman"], etiket=q["etiket"], guc=q.get("guc_w"))
    for q in kat["ortak_semboller"]:
        ortak_etiket(c, kat, q, 14.0 if q["blok"].startswith("PANO") else MIN_YAZI, q["katman"], q["blok"].startswith("PANO"))
    for b in kat["birimler"]:
        c.etiket(kolon_etiketi(plan, kat, b), b["dt_xy"][0], b["dt_xy"][1], MIN_YAZI, "PANO", True, sembol_yonu(next(q["aci"] for q in b["semboller"] if q["blok"] == "PANO_TALI")))
        for q in b["semboller"]:
            if q.get("etiket") and q["katman"] in ("AYDINLATMA", "PRIZ"):
                c.etiket(q["etiket"], q["x"], q["y"], MIN_YAZI, "YAZI", False, sembol_yonu(q["aci"]), oda=next((o["kutu"] for o in b["odalar"] if o["id"] == q.get("oda")), None))
    mimari_yazilar(c, kat)
    katlar = ", ".join("Zemin" if n == 0 else (f"{n}. Kat" if n > 0 else f"{-n}. Bodrum") for n in kat["kat_numaralari"])
    alt_not(msp, x0, y0, [
        f"Bu pafta şu katlar için geçerlidir: {katlar}.",
        "Yeşil: LED aydınlatma, güç etikette yazar (linye 3×2,5 mm², sorti 3×1,5 mm², B10). Kırmızı: priz ve müstakil hatlar (3×2,5 mm², B16; büyütülen kesitler Yükleme Cetvelinde).",
        "Turuncu: şafttan daire panosuna kolon hattı. Mor: müşterek alan (MP). Linye numaraları daire içinde L1, L2…; müşterek alanda M1, M2…",
    ] + (["Merdiven, asansör, şaft ve bina girişi şematiktir; mimari projeye göre düzeltilmeden uygulanamaz."] if kat["cekirdek"]["sematik"] else []), pw)
    return c.ox, c.oy


def pafta_zayif(doc, msp, x0, y0, pw, ph, plan, kat):
    dx, dy = plan_konumu(pw, ph, kat["plan_w"], kat["plan_h"])
    c = Cizim(doc, msp, x0 + dx, y0 + dy)
    mimari_kat_ciz(c, kat)
    sem = list(kat["ortak_zayif"])
    for h in kat["zayif_cekirdek_hatlar"]:
        c.hat(h["noktalar"], zayif_katman(h["tur"]), tur=h["tur"], birim=h.get("birim"), etiket=h.get("etiket"))
    for b in kat["birimler"]:
        for h in b["zayif_hatlar"]:
            c.hat(h["noktalar"], zayif_katman(h["tur"]), tur=h["tur"], birim=b["birim_adi"])
        zak = next(q for q in b["semboller"] if q["blok"] == "ZAYIF_KUTU")
        sem += [dict(zak, etiket="ZAK", birim=b["birim_adi"])] + [dict(z, birim=b["birim_adi"]) for z in b["zayif_elemanlar"]]
    for q in sem:
        c.sembol(q["blok"], q["x"], q["y"], q["aci"], zayif_katman(q["blok"]), etiket=q["etiket"], birim=q.get("birim"), oda=q.get("oda"))
    for q in sem:
        if q["blok"] not in SEMBOLDE_YAZAN:
            if "birim" not in q:
                ortak_etiket(c, kat, q, MIN_YAZI, zayif_katman(q["blok"]), q["blok"] in ("ZAYIF_KUTU", "YANGIN_PANEL", "KAMERA_KAYIT", "KAMERA"))
            else:
                c.etiket(q["etiket"], q["x"], q["y"], MIN_YAZI, "ZAYIF_AKIM", q["blok"] == "ZAYIF_KUTU", sembol_yonu(q["aci"]), oda=next((o["kutu"] for o in b["odalar"] if o["id"] == q.get("oda")), None))
    mimari_yazilar(c, kat)
    alt_not(msp, x0, y0, [
        "TV/uydu: RG6. Data/telefon: CAT6. Diafon ve zil: üretici kablosu. TV, data ve diafon ZAK'tan yıldız dağıtılır.",
        "Kırmızı: yangın ihbar çevrimi, J-H(St)H FE180; dedektörden dedektöre gider, dönüş hattı aynı borudadır. Daire dedektörleri ZAK'ta çevrime bağlanır. Mor: kamera, CAT6 PoE; dış köşe hatları cephede UV dayanımlı borudadır.",
        "Zayıf akım boruları kuvvetli akımdan ayrı çekilir; prizler yan yana gelirse kutular bölmeli olur.",
        "TV: anten/uydu prizi. RJ: data-telefon prizi. YD: duman, ID: ısı dedektörü. YB: ihbar butonu. YAP: yangın paneli. NVR: kamera kayıt. K1–K4: dış köşe kameraları. KDK: kat dağıtım kutusu. ZAK: daire zayıf akım kutusu.",
    ], pw, "ZAYIF_AKIM")
    return c.ox, c.oy


def aydinlatma_tablosu(plan: dict) -> dict:
    satir = []
    for sid, st in plan["sablon_tesisatlari"].items():
        satir += [[sid, a["ad"], tr(a["alan_m2"]), f"{a['hedef_lux']:.0f}", tr(a["k"]), tr(a["verim"]), binlik(a["gereken_lm"]), f"{a['n']}×{a['guc_w']} W", a["lux"], tr(a["w_m2"])] for a in st["aydinlatma"]]
    satir += [["Müşterek", f"{k['kat_adi']} sahanlık", tr(k["sahanlik"]["alan_m2"]), "100", tr(k["sahanlik"]["k"]), tr(k["sahanlik"]["verim"]), "-", f"{k['sahanlik']['n']}×{k['sahanlik']['guc_w']} W", k["sahanlik"]["lux"], "-"] for k in plan["kat_planlari"]]
    return {"baslik": f"AYDINLATMA HESABI — LED, lümen yöntemi (d = 1,25; {tr(plan['hesap_ozeti']['led_lm_w'])} lm/W; h = {tr(plan['hesap_ozeti']['net_kat_yuksekligi_m'])} m)",
            "sutun": ["Şablon", "Oda", "Alan (m²)", "Hedef (lüks)", "k", "η", "Gereken lm", "LED armatür", "Sağlanan (lüks)", "W/m²"],
            "gen": [195.0, 270.0, 95.0, 100.0, 75.0, 75.0, 125.0, 130.0, 125.0, 80.0], "satir": satir}


def malzeme_tablolari(plan: dict) -> List[dict]:
    return [
        {"baslik": "MALZEME LİSTESİ (METRAJ) — kablo ve boruda %10 fire dahil, fiyat içermez", "sutun": ["Sıra", "Grup", "Malzeme", "Birim", "Miktar"], "gen": [70.0, 210.0, 750.0, 90.0, 150.0],
         "satir": [[m["sira"], m["grup"], m["malzeme"], m["birim"], m["miktar"]] for m in plan["malzeme_listesi"]]},
        {"baslik": "PROJE DOSYASI KONTROL LİSTESİ", "sutun": ["Belge", "Durum", "Not / kimden"], "gen": [440.0, 220.0, 610.0], "satir": plan["dosya_kontrol_listesi"], "butun": True},
    ]


def cetvel_tablolari(plan: dict) -> List[dict]:
    ho = plan["hesap_ozeti"]
    kd, tp, mp = ho["kisa_devre"], ho["topraklama"], ho["mp"]
    gen = [72.0, 72.0, 88.0, 58.0, 128.0, 84.0, 72.0, 86.0, 92.0, 518.0]
    sut = ["Linye", "Sorti", "Güç (W)", "Faz", "Linye / sorti mm²", "Sigorta", "Iz (A)", "Boy (m)", "%e", "Açıklama"]
    tablolar = []
    satir_yap = lambda l, e: [l["linye"], l["sorti"], f"{l['guc_w']:.0f}", l["faz"], f"{tr(l['kesit'])} / {tr(l['sorti_kesit'])}", f"{l['tip']}{l['sigorta']}", tr(l["iz_a"]), tr(l["uzunluk_m"]), tr(l[e], 3), l["aciklama"]]
    for sid, st in plan["sablon_tesisatlari"].items():
        h = st["hesap"]
        tablolar.append({"baslik": f"DT YÜKLEME CETVELİ — {st['aciklama']} ({sid})", "sutun": sut, "gen": gen, "satir": [satir_yap(l, "e_yuzde") for l in st["linyeler"]] + [
            ["TOP.", sum(l["sorti"] for l in st["linyeler"]), f"{h['kurulu_w']:.0f}", f"{h['faz_sayisi']}F", "-", f"{h['ana_sigorta_a']} A", "-", "-", "-", f"Talep {binlik(h['talep_w'])} W, Ib = {tr(h['akim_a'])} A, KAKŞ {h['kaks']}, R/S/T = {' / '.join(binlik(v) for v in h['faz_yukleri_w'].values())} W"]]})
    tablolar.append(aydinlatma_tablosu(plan))
    tablolar.append({"baslik": "MP MÜŞTEREK PANO YÜKLEME CETVELİ (%e: yapı bağlantı kutusundan)", "sutun": sut, "gen": gen, "satir": [satir_yap(l, "toplam_e_yuzde") for l in ho["mp_linyeler"]] + [
        ["TOP.", sum(l["sorti"] for l in ho["mp_linyeler"]), f"{mp['kurulu_w']:.0f}", "3F", f"5×{tr(mp['kesit'])}", f"{mp['ana_sigorta_a']} A", tr(mp["iz_a"]), "-", "-", f"Talep {binlik(mp['talep_w'])} W, Ib = {tr(mp['akim_a'])} A, KAKŞ {mp['kaks']}"]]})
    tablolar.append({"baslik": "KOLON, GERİLİM DÜŞÜMÜ VE KISA DEVRE TABLOSU", "gen": [70.0, 100.0, 92.0, 62.0, 78.0, 78.0, 100.0, 78.0, 84.0, 92.0, 88.0, 136.0, 96.0, 116.0],
                     "sutun": ["Bölüm", "Kat", "Talep (W)", "Faz", "Ib (A)", "In (A)", "Kolon mm²", "Iz (A)", "Boy (m)", "%e top. ≤1,5", "Ik3 DT (kA)", "Ik1min linye sonu (A)", "Açma eşiği (A)", "Lmax (m) / durum"],
                     "satir": [[d["kod"], d["kat_adi"], binlik(d["talep_w"]), d["ana_faz"], tr(d["akim_a"]), d["ana_sigorta_a"], f"{5 if d['faz_sayisi'] == 3 else 3}×{tr(d['kolon_kesit'])}", tr(d["kolon_iz_a"]), tr(d["kolon_uzunluk_m"]), tr(d["toplam_e_yuzde"], 3), tr(d["ik3_dt_ka"]),
                                f"{d['ik1min_linye_a']} ({d['kritik_linye']})", d["linye_manyetik_a"], f"{d['l_max_m']:.0f} " + ("UYGUN" if d["toplam_e_yuzde"] <= 1.5 and d["ik1min_linye_a"] >= d["linye_manyetik_a"] else "UYGUN DEĞİL")] for d in plan["daireler"]]})
    oz = [
        ["Konut eşzamanlılığı (Md. 57/a.2)", f"{ho['konut_sayisi']} daire → %{ho['eszamanlilik_katsayisi_bina'] * 100:.0f}", f"{binlik(ho['konut_eszamanli_w'])} W"],
        ["Ana pano gücü", f"Kurulu {binlik(ho['asp_kurulu_w'])} W", f"Talep {binlik(ho['asp_talep_w'])} W, Ib = {tr(ho['asp_akim_a'], 1)} A"],
        ["Ana kesici", f"{ho['asp_ana_kesici_a']} A {ho['asp_kesici_tipi']}", ho["asp_kaks"]],
        ["Ana besleme", f"{ho['ana_kablo_metni']}, {tr(ho['kofra_mesafesi_m'])} m", f"Iz = {tr(ho['ana_kablo_iz_a'])} A, %e = {tr(ho['ana_kablo_e_yuzde'], 3)}"],
        ["Faz dengesi (R/S/T)", " / ".join(binlik(v) for v in ho["asp_faz_yukleri_w"].values()) + " W", f"Dengesizlik %{tr(ho['asp_faz_dengesizlik_yuzde'], 1)}"],
    ]
    if ho["asansor"]:
        a = ho["asansor"]
        oz.append(["Asansör (AP)", f"{binlik(a['guc_w'])} W, {5 if a['faz'] == 3 else 3}×{tr(a['kesit'])} mm², C{a['sigorta_a']}", f"%e = {tr(a['toplam_e_yuzde'], 3)} ≤ 3"])
    oz += [
        ["Kısa devre" + (" (VARSAYIM şebeke)" if kd["varsayim"] else ""), f"{kd['trafo_kva']:g} kVA, uk %{tr(kd['trafo_uk_yuzde'])}, {tr(kd['trafo_mesafe_m'])} m {kd['ag_kablo_mm2']:g} mm² {kd['ag_kablo_malzeme']}", f"I\"k3max: kofra {tr(kd['ik3_kofra_ka'])} kA, ASP {tr(kd['ik3_asp_ka'])} kA"],
        ["Kesme kapasitesi", f"Ana TMŞ ≥ {kd['icu_ana_ka']} kA, kolon kesicileri ≥ {kd['icn_asp_ka']} kA", f"DT linye kesicileri ≥ {max(d['icn_dt_ka'] for d in plan['daireler'])} kA"],
        (["TT dolaylı dokunma", f"Ra = {tr(kd['ra_ohm'])} Ω, I\"k1 = {tr(kd['ik1_toprak_a'])} A", f"Ra·0,3 A = {tr(kd['ra_idn_300_v'])} V, Ra·0,03 A = {tr(kd['ra_idn_30_v'])} V ≤ 50 V"] if kd["sistem"] == "TT"
         else ["TN dolaylı dokunma", f"Zs (en büyük) = {tr(max(d['zs_ohm'] for d in plan['daireler']))} Ω", "I\"k1min ve Lmax: kolon tablosu"]),
        ["Parafudr", f"{ho['parafudr']['tip']}, {ho['parafudr']['deger']}", ho["parafudr"]["baglanti"]],
        ["Temel topraklama", f"{tr(tp['serit_boyu_m'])} m şerit + {tp['cubuk_sayisi']} çubuk", f"Rt = {tr(tp['r_esdeger_ohm'])} Ω ≤ 5 Ω"],
    ]
    tablolar.append({"baslik": "ANA PANO, KISA DEVRE VE KORUMA ÖZETİ", "sutun": ["Başlık", "Değer", "Sonuç"], "gen": [350.0, 470.0, 450.0], "satir": oz})
    return tablolar


def daire_sayfala(daireler: List[dict], pw: float) -> List[List[dict]]:
    """Kolon şeması: bir paftada en çok 'azami' sütun ve 14 kat; kat bölünmez (sığdığı sürece)."""
    azami = int((pw - 330.0 - 100.0 - 520.0) // 150.0)
    katlar: Dict[int, List[dict]] = {}
    for d in daireler:
        katlar.setdefault(d["kat_no"], []).append(d)
    sayfalar, kat_say = [[]], 0
    for k in sorted(katlar):
        if sayfalar[-1] and (len(sayfalar[-1]) + len(katlar[k]) > azami or kat_say >= 14):
            sayfalar.append([])
            kat_say = 0
        sayfalar[-1] += katlar[k]
        kat_say += 1
    return sayfalar


def kat_adi(plan: dict, n: int) -> str:
    return plan["kat_adlari"][str(n)]


def pafta_kolon(doc, msp, x0, y0, pw, ph, plan, daireler, sayfa, sayfa_top):
    ho = plan["hesap_ozeti"]
    kd, mp = ho["kisa_devre"], ho["mp"]
    ilk = sayfa == 1
    K = "KOLON_SEMASI"
    c = Cizim(doc, msp, 0.0, 0.0)
    cizgi = lambda a, b, k=K: msp.add_line(a, b, dxfattribs={"layer": k})
    bara = y0 + 660.0
    sag = x0 + pw - 110.0
    gx = x0 + 330.0
    son = sayfa == sayfa_top  # AP en üst kattadır: onun olduğu paftada çizilir
    yuk_sut = (1 if ilk else 0) + (1 if son and ho["asansor"] else 0)
    adim = min(290.0, (sag - 30.0 - gx - yuk_sut * 240.0) / len(daireler))
    asp_ust = bara + 270.0
    # ASP sınırı ve bara
    dikdortgen(msp, x0 + 100, y0 + 385 if ilk else bara - 70, sag, asp_ust, "PANO")
    yazi_ekle(msp, "ANA SAYAÇ PANOSU (ASP)" + ("" if ilk else f" — bara devamı {sayfa}/{sayfa_top}"), sag - 20, bara - 48, 15.0, "PANO", align=TextEntityAlignment.MIDDLE_RIGHT, kalin=True)
    cizgi((x0 + 130, bara), (sag - 20, bara))
    cizgi((x0 + 130, bara - 14), (sag - 20, bara - 14), "TOPRAKLAMA")
    yazi_ekle(msp, "L1-L2-L3-N", x0 + 215, bara + 17, 13.0, "YAZI")
    yazi_ekle(msp, "PE", x0 + 160, bara - 32, 13.0, "TOPRAKLAMA")
    if ilk:
        bx = x0 + 260.0
        ky = y0 + 175.0
        dikdortgen(msp, bx - 130, ky - 85, bx + 960, ky + 175, "PANO")
        yazi_ekle(msp, "YAPI BAĞLANTI KUTUSU (KOFRE)", bx + 95, ky - 62, 14.0, "PANO", align=SOL, kalin=True)
        cizgi((bx, ky - 130), (bx, bara))
        yazi_ekle(msp, "Şebeke", bx + 14, ky - 105, 13.0, "YAZI", align=SOL)
        msp.add_blockref("TMS_SALTER", (bx, ky + 5), dxfattribs={"layer": K})
        yazi_ekle(msp, f"{ho['asp_ana_kesici_a']} A {ho['asp_kesici_tipi']}", bx + 40, ky + 5, 13.0, "YAZI", align=SOL)
        msp.add_blockref("KAKS_RCD", (bx, ky + 110), dxfattribs={"layer": K})
        yazi_ekle(msp, metin_sigdir(f"Yangın koruma: {ho['asp_kaks']}", 900, 13.0), bx + 40, ky + 110, 13.0, "YAZI", align=SOL)
        yazi_ekle(msp, f"{ho['ana_kablo_metni']}, {tr(ho['kofra_mesafesi_m'])} m, Iz = {tr(ho['ana_kablo_iz_a'])} A, %e = {tr(ho['ana_kablo_e_yuzde'], 3)}", bx + 40, y0 + 367, 13.0, "YAZI", align=SOL)
        msp.add_blockref("TMS_SALTER", (bx, y0 + 470), dxfattribs={"layer": K})
        yazi_ekle(msp, f"ASP giriş şalteri {ho['asp_ana_kesici_a']} A", bx + 40, y0 + 470, 13.0, "YAZI", align=SOL)
        px = bx + 560.0
        cizgi((px, bara), (px, bara - 90))
        cizgi((px, bara - 170), (px, bara - 215), "TOPRAKLAMA")
        msp.add_blockref("PARAFUDR", (px, bara - 130), dxfattribs={"layer": K})
        yazi_ekle(msp, f"Parafudr {ho['parafudr']['tip']}", px + 40, bara - 100, 13.0, "YAZI", align=SOL, kalin=True)
        yazi_ekle(msp, ho["parafudr"]["deger"], px + 40, bara - 125, 13.0, "YAZI", align=SOL)
        yazi_ekle(msp, ho["parafudr"]["baglanti"], px + 40, bara - 150, 13.0, "YAZI", align=SOL)
        ax = px + 640.0
        cizgi((px, bara - 215), (ax, bara - 215), "TOPRAKLAMA")
        cizgi((ax, bara - 14), (ax, y0 + 215), "TOPRAKLAMA")
        msp.add_blockref("ESPOTANSIYEL_BARA", (ax, y0 + 325), dxfattribs={"layer": "TOPRAKLAMA", "xscale": 1.2, "yscale": 1.2})
        msp.add_blockref("TOPRAKLAMA_KAZIK", (ax, y0 + 205), dxfattribs={"layer": "TOPRAKLAMA", "xscale": 1.2, "yscale": 1.2})
        yazi_ekle(msp, "AEB", ax + 45, y0 + 325, 14.0, "TOPRAKLAMA", align=SOL, kalin=True)
        yazi_ekle(msp, f"Temel topraklama Rt = {tr(ho['topraklama']['r_esdeger_ohm'])} Ω", ax + 45, y0 + 205, 13.0, "TOPRAKLAMA", align=SOL)
        for i, s in enumerate([
            f"Sistem {kd['sistem']}" + (" — şebeke değerleri VARSAYIM" if kd["varsayim"] else ""),
            f"I\"k3max: kofre {tr(kd['ik3_kofra_ka'])} kA, ASP {tr(kd['ik3_asp_ka'])} kA; I\"k1min (ASP) {kd['ik1min_asp_a']} A",
            (f"TT: Ra = {tr(kd['ra_ohm'])} Ω, I\"k1 = {tr(kd['ik1_toprak_a'])} A, Ra·IΔn = {tr(kd['ra_idn_300_v'])} V ≤ 50 V" if kd["sistem"] == "TT"
             else f"TN: I\"k1min = {min(d['ik1min_linye_a'] for d in plan['daireler'])} A, Lmax = {min(d['l_max_m'] for d in plan['daireler']):.0f} m, Zs = {tr(max(d['zs_ohm'] for d in plan['daireler']))} Ω"),
            f"Kolon kesicileri Icn ≥ {kd['icn_asp_ka']} kA, DT linye kesicileri ≥ {max(d['icn_dt_ka'] for d in plan['daireler'])} kA",
        ]):
            yazi_ekle(msp, s, ax + 60, bara - 75 - i * 26, 13.0, "YAZI", align=SOL)

    kat_nolar = sorted({d["kat_no"] for d in daireler})
    bant0 = asp_ust + 205.0
    kat_dy = min(470.0, (y0 + ph - 235.0 - bant0) / len(kat_nolar))
    for i, n in enumerate(kat_nolar):
        yy = bant0 + i * kat_dy
        c.etiketle(cizgi((x0 + 100, yy), (sag, yy), "MIMARI_DOGRAMA"), tur="kat_cizgi", kat=n)
        yazi_ekle(msp, kat_adi(plan, n), x0 + 200, yy + 30, 15.0, "MIMARI_YAZI", kalin=True)
    for i, d in enumerate(daireler):
        dx = gx + adim * (i + 0.5)
        yy = bant0 + kat_nolar.index(d["kat_no"]) * kat_dy
        e = msp.add_line((dx, bara), (dx, yy + 46), dxfattribs={"layer": K})
        c.etiketle(e, tur="kolon", daire=d["kod"])
        msp.add_blockref("SIGORTA_OTOMATIK", (dx, bara + 60), dxfattribs={"layer": K, "xscale": 0.9, "yscale": 0.9})
        c.etiketle(msp.add_blockref("SAYAC_KWH", (dx, bara + 150), dxfattribs={"layer": K}), daire=d["kod"])
        yazi_ekle(msp, d["kod"], dx, bara + 195, 13.0, "PANO", kalin=True)
        yazi_ekle(msp, f"{d['ana_sigorta_a']}A", dx + 22, bara + 100, MIN_YAZI, "YAZI", align=SOL)
        yazi_ekle(msp, f"{5 if d['faz_sayisi'] == 3 else 3}×{tr(d['kolon_kesit'])} mm² · {tr(d['kolon_uzunluk_m'])} m", dx - 14, asp_ust + 12, 13.0, "YAZI", align=SOL, aci=90)
        msp.add_blockref("KAKS_RCD", (dx, yy + 26), dxfattribs={"layer": K, "xscale": 0.75, "yscale": 0.75})
        w = min(adim - 12.0, 250.0)
        c.etiketle(dikdortgen(msp, dx - w / 2, yy + 46, dx + w / 2, yy + 100, "PANO"), tur="dt", daire=d["kod"])
        yazi_ekle(msp, metin_sigdir(f"DT {d['kod']}", w - 8, 14.0, True), dx, yy + 84, 14.0, "PANO", kalin=True)
        yazi_ekle(msp, metin_sigdir(f"{tr(d['talep_w'] / 1000.0, 1)}kW {d['ana_faz']}", w - 8, MIN_YAZI), dx, yy + 60, MIN_YAZI, "YAZI")
    yukler = []
    if ilk:
        yukler.append(("MP", f"{tr(mp['talep_w'] / 1000.0, 1)} kW", f"5×{tr(mp['kesit'])} mm²", f"{mp['ana_sigorta_a']}A", mp["kaks"], bant0))
    if son and ho["asansor"]:
        a_ = ho["asansor"]
        yukler.append(("AP (asansör)", f"{tr(a_['guc_w'] / 1000.0, 1)} kW", f"{5 if a_['faz'] == 3 else 3}×{tr(a_['kesit'])} mm² · {tr(a_['uzunluk_m'])} m", f"C{a_['sigorta_a']}A", "", bant0 + (len(kat_nolar) - 1) * kat_dy))
    for j, (ad, sat, kes, sig, kutup, yy) in enumerate(yukler):
        dx = sag - 30.0 - 240.0 * (len(yukler) - j) + 120.0
        O = "ORTAK_ALAN"
        c.etiketle(cizgi((dx, bara), (dx, yy + 46), O), tur="kolon", daire=ad[:2])
        msp.add_blockref("SIGORTA_OTOMATIK", (dx, bara + 60), dxfattribs={"layer": O, "xscale": 0.9, "yscale": 0.9})
        c.etiketle(msp.add_blockref("SAYAC_KWH", (dx, bara + 150), dxfattribs={"layer": O}), daire=ad[:2])
        yazi_ekle(msp, sig, dx + 22, bara + 100, MIN_YAZI, "YAZI", align=SOL)
        yazi_ekle(msp, ad[:2], dx, bara + 195, 13.0, O, kalin=True)
        yazi_ekle(msp, kes, dx - 14, asp_ust + 12, 13.0, "YAZI", align=SOL, aci=90)
        if kutup:
            msp.add_blockref("KAKS_RCD", (dx, yy + 26), dxfattribs={"layer": O, "xscale": 0.75, "yscale": 0.75})
        c.etiketle(dikdortgen(msp, dx - 105, yy + 46, dx + 105, yy + 100, O), tur="dt", daire=ad[:2])
        yazi_ekle(msp, ad, dx, yy + 84, 14.0, O, kalin=True)
        yazi_ekle(msp, sat, dx, yy + 60, MIN_YAZI, "YAZI")
    yazi_ekle(msp, "Her dairenin sayacı ASP'dedir; her daireye şafttan ayrı kolon hattı çıkar. DT içindeki KAKŞ 30 mA hayat korumadır. RST / STR / TRS: DT'nin L1-L2-L3 girişine sırayla bağlanacak bina fazları.", x0 + 110, y0 + ph - 185.0, 13.0, "YAZI", align=SOL)


def pafta_zayif_kolon(doc, msp, x0, y0, pw, ph, plan, daireler):
    za = plan["hesap_ozeti"]["zayif_akim"]
    Z, Y, KM = "ZAYIF_AKIM", "YANGIN_IHBAR", "KAMERA"
    c = Cizim(doc, msp, 0.0, 0.0)
    cizgi = lambda a, b, k=Z: msp.add_line(a, b, dxfattribs={"layer": k})
    kat_nolar = sorted({d["kat_no"] for d in daireler})
    taban = y0 + 700.0
    bant0 = taban + 130.0
    kat_dy = min(470.0, (y0 + ph - 240.0 - bant0) / len(kat_nolar))
    ust_kat = bant0 + (len(kat_nolar) - 1) * kat_dy
    ox, sag = x0 + 420.0, x0 + pw - 110.0
    fx = sag - 900.0  # yangın ihbar düşey hattı
    # Giriş katı santralleri
    for a, b, k, ad, satirlar in (
        (x0 + 130, x0 + 1130, Z, "TT / TV / DATA / DİAFON SANTRALİ", [f"Data/telefon {za['telefon_data_kutu_port']} port, TV/uydu {za['tv_uydu_multiswitch_cikis']} çıkış (%20 yedekli)", f"Diafon santrali {za['diafon_daire_unitesi']} daire; dış panel bina girişinde", "Uydu multiswitch çatı katındadır."]),
        (x0 + 1160, x0 + 1900, KM, "NVR — KAMERA KAYIT CİHAZI", [f"{za['kamera_sayisi']} kamera, PoE switch, UPS", f"En az {za['kamera_disk_tb']} TB ({za['kamera_gun']} gün, {za['kamera_mbit']} Mbit/s kabulü)", "Beslemesi MP'den müstakil linyedir."]),
        (fx - 60, sag, Y, "YAP — ADRESLİ YANGIN İHBAR PANELİ", [f"{za['yangin_cevrim_sayisi']} çevrim: {za['yangin_dedektor_sayisi']} duman, {za['isi_dedektor_sayisi']} ısı dedektörü,", f"{za['yangin_buton_sayisi']} buton, {za['yangin_siren_sayisi']} flaşörlü siren; akü yedekli", "Asansör panosuna yangın sinyali (kuru kontak)."]),
    ):
        dikdortgen(msp, a, taban - 230, b, taban - 60, k)
        yazi_ekle(msp, metin_sigdir(ad, b - a - 40, 14.0, True), a + 25, taban - 92, 14.0, k, align=SOL, kalin=True)
        for i, t in enumerate(satirlar):
            yazi_ekle(msp, metin_sigdir(t, b - a - 40, 13.0), a + 25, taban - 124 - 28 * i, 13.0, "YAZI", align=SOL)
    # Kameralar: her biri NVR'a ayrı CAT6
    kameralar = [q for k in plan["kat_planlari"] for q in k["ortak_zayif"] if q["blok"] == "KAMERA"]
    kx0 = x0 + 1980.0
    kadim = min(190.0, (fx - 110.0 - kx0) / max(1, len(kameralar)))
    for i, q in enumerate(kameralar):
        kx, ky = kx0 + 60.0 + i * kadim, taban - 215.0 + 26.0 * (i % 5)
        cizgi((x0 + 1900, ky), (kx, ky), KM)
        cizgi((kx, ky), (kx, taban - 69), KM)
        c.etiketle(msp.add_blockref("KAMERA", (kx, taban - 60), dxfattribs={"layer": KM}), etiket=q["etiket"])
        yazi_ekle(msp, q["etiket"], kx, taban - 28, 13.0, KM, kalin=True)
    # Düşey hatlar, en üst katın KDK kutusuna kadar
    for ad, dx in (("TV/UYDU RG6", 0), ("DATA CAT6", 55), ("DİAFON", 110)):
        c.etiketle(cizgi((ox + dx, taban - 60), (ox + dx, ust_kat + 30)), tur="zayif_dikey", sistem=ad.split()[0].split("/")[0])
        yazi_ekle(msp, ad, ox + dx - 12, taban - 48, 13.0, Z, align=SOL, aci=90)
    c.etiketle(cizgi((fx, taban - 60), (fx, ust_kat + 52), Y), tur="zayif_dikey", sistem="YANGIN")
    yazi_ekle(msp, "YANGIN FE180", fx - 12, taban - 48, 13.0, Y, align=SOL, aci=90)
    say = lambda d, b: sum(1 for z in next(q for k in plan["kat_planlari"] if k["kat_id"] == d["kat_id"] for q in k["birimler"] if q["birim_adi"] == d["birim_adi"])["zayif_elemanlar"] if z["blok"] == b)
    for i, n in enumerate(kat_nolar):
        yy = bant0 + i * kat_dy
        c.etiketle(cizgi((x0 + 110, yy), (sag, yy), "MIMARI_DOGRAMA"), tur="kat_cizgi", kat=n)
        yazi_ekle(msp, kat_adi(plan, n), x0 + 230, yy + 30, 15.0, "MIMARI_YAZI", kalin=True)
        c.etiketle(dikdortgen(msp, ox - 25, yy + 30, ox + 190, yy + 75, Z), tur="kdk", kat=n)
        yazi_ekle(msp, metin_sigdir(f"KDK {kat_adi(plan, n)}", 205, 13.0, True), ox + 82, yy + 52, 13.0, Z, kalin=True)
        ds = [d for d in daireler if d["kat_no"] == n]
        adim = min(330.0, (fx - 60.0 - ox - 260.0) / len(ds))
        w = min(230.0, adim - 24.0)
        cizgi((ox + 150, yy + 30), (ox + 150, yy + 15))
        cizgi((ox + 150, yy + 15), (ox + 300.0 + (len(ds) - 1) * adim, yy + 15))
        for j, d in enumerate(ds):
            dx = ox + 260.0 + j * adim
            cizgi((dx + 40, yy + 15), (dx + 40, yy + 30))
            c.etiketle(dikdortgen(msp, dx, yy + 30, dx + w, yy + 75, Z), tur="zak", daire=d["kod"])
            yazi_ekle(msp, metin_sigdir(f"ZAK {d['kod']}", w - 8, 13.0, True), dx + w / 2.0, yy + 52, 13.0, Z, kalin=True)
        # Katın yangın ihbar elemanları çevrim üstünde
        cizgi((fx, yy + 52), (fx + 330, yy + 52), Y)
        for blok, dx, dy, ad in (("YANGIN_SIREN", 90, 52, "Siren"), ("YANGIN_BUTON", 190, 52, "YB"), ("YANGIN_DEDEKTOR", 290, 67, "")):
            c.etiketle(msp.add_blockref(blok, (fx + dx, yy + dy), dxfattribs={"layer": Y}), kat=n)
            if ad:
                yazi_ekle(msp, ad, fx + dx, yy + 36, MIN_YAZI, Y)
        ek = [f"{sum(say(d, b) for d in ds)} {ad}" for b, ad in (("YANGIN_DEDEKTOR", "YD"), ("ISI_DEDEKTOR", "ID")) if sum(say(d, b) for d in ds)]
        yazi_ekle(msp, metin_sigdir("Daireler: " + ", ".join(ek) if ek else "Yalnız ortak alan", 540, 13.0), fx + 350, yy + 52, 13.0, Y, align=SOL)
    alt_not(msp, x0, y0, [
        "Alttaki yatay çizgi kablo kanalıdır: her ZAK'a KDK'dan kendi TV, data ve diafon kablosu çekilir.",
        "Yangın ihbar adresli çevrimdir; daire dedektörleri aynı çevrime ZAK üzerinden bağlanır, dönüş hattı panele geri gelir. Asansör interkomu için asansör paftasına bakınız.",
    ], pw, Z)


def vaziyet_olcegi(plan: dict, pw: float, ph: float) -> int:
    w, h = plan["vaziyet"]["parsel_m"]
    for olcek in (100, 200, 500, 1000):
        f = 50.0 / olcek
        if (w + 20.0) * 100.0 * f <= pw - 1350.0 and (h + 20.0) * 100.0 * f <= ph - 700.0:
            return olcek
    return 1000


def pafta_vaziyet(doc, msp, x0, y0, pw, ph, plan, olcek):
    """Parsel, yol, bina oturumu, kofre ve şebeke bağlantısı, zayıf akım girişi, topraklama ve kameralar."""
    v, ho, byp = plan["vaziyet"], plan["hesap_ozeti"], plan["bina_yapisi"]
    f = 50.0 / olcek
    PW, PH = (q * 100.0 * f for q in v["parsel_m"])
    ox, oy = x0 + 80.0 + (pw - 1350.0 - PW) / 2.0, y0 + KENAR + ANTET_H + 60.0 + (ph - 700.0 - PH) / 2.0
    bx, by = ox + v["bina_m"][0] * 100.0 * f, oy + v["bina_m"][1] * 100.0 * f
    B = lambda p: (bx + p[0] * f, by + p[1] * f)
    c = Cizim(doc, msp, 0.0, 0.0)
    cizgi = lambda a, b, k: msp.add_line(a, b, dxfattribs={"layer": k})
    kat = next(k for k in plan["kat_planlari"] if k["kat_tipi"] == "zemin")
    cek = kat["cekirdek"]
    c.etiketle(dikdortgen(msp, ox, oy, ox + PW, oy + PH, "PAFTA_ANTET"), tur="parsel")
    # Yol
    d, g, pay = v["yol"], 700.0 * f, 30.0
    for t in (pay, pay + g):
        cizgi(*{"alt": ((ox - 200, oy - t), (ox + PW + 200, oy - t)), "ust": ((ox - 200, oy + PH + t), (ox + PW + 200, oy + PH + t)),
                "sol": ((ox - t, oy - 200), (ox - t, oy + PH + 200)), "sag": ((ox + PW + t, oy - 200), (ox + PW + t, oy + PH + 200))}[d], "MIMARI_DOGRAMA")
    t = pay + g / 2.0
    yatay = d in ("alt", "ust")
    yx, yy = {"alt": (ox + PW * 0.25, oy - t), "ust": (ox + PW * 0.25, oy + PH + t), "sol": (ox - t, oy + PH * 0.25), "sag": (ox + PW + t, oy + PH * 0.25)}[d]
    yazi_ekle(msp, v["yol_adi"], yx, yy, 22.0, "MIMARI_YAZI", kalin=True, aci=0 if yatay else 90)
    yw, yh = (metin_genislik(v["yol_adi"], 22.0, True) / 2.0 + 10, 20.0) if yatay else (20.0, metin_genislik(v["yol_adi"], 22.0, True) / 2.0 + 10)
    c.dolu.append((yx - yw, yy - yh, yx + yw, yy + yh))
    # Bina
    kutular = [o["kutu"] for b in kat["birimler"] for o in b["odalar"]]
    for b in kat["birimler"]:
        k = b["kutu"]
        dikdortgen(msp, *B(k[:2]), *B(k[2:]), "MIMARI_DUVAR")
    k = cek["kutu"]
    ek = [cek["asansor_kutu"]] if cek.get("asansor_kapi") else []
    for z in [k] + ek:
        dikdortgen(msp, *B(z[:2]), *B(z[2:]), "MIMARI_DUVAR")
    s = plan["bodrum_plan"]["serit"]
    c.etiketle(msp.add_lwpolyline([B(q) for q in s], close=True, dxfattribs={"layer": "TOPRAKLAMA"}), tur="serit")
    ust_kenar = max(((a, b) for a, b in zip(s, s[1:] + s[:1]) if a[1] == b[1]), key=lambda k: (k[0][1], abs(k[0][0] - k[1][0])))
    s = plan["bodrum_plan"]["serit_kutu"]
    c.dolu.append((*B((s[0], s[1] - 6)), *B((s[2], s[1] + 6))))
    g_ = k if len(kat["birimler"]) > 1 else kat["birimler"][0]["kutu"]
    merkez = B(((g_[0] + g_[2]) / 2.0, (g_[1] + g_[3]) / 2.0))
    zw, zh = byp["bina_zarf_cm"]
    # Kameralar ve görüş alanları
    R = 900.0 * f
    for q in kat["ortak_zayif"]:
        if q["blok"] != "KAMERA" or not q["aci"]:
            continue
        p = B((q["x"], q["y"]))
        yon = q["aci"] + 90.0
        for a in (yon - 50.0, yon + 50.0):
            cizgi(p, (p[0] + R * math.cos(math.radians(a)), p[1] + R * math.sin(math.radians(a))), "KAMERA")
        msp.add_arc(p, radius=R, start_angle=yon - 50.0, end_angle=yon + 50.0, dxfattribs={"layer": "KAMERA"})
        c.sembol("KAMERA", p[0], p[1], q["aci"], "KAMERA", 1.3, etiket=q["etiket"])
    # Kofre ve şebeke: bina girişinin yanında, yola bakan taraftan
    bg = cek.get("bina_girisi")
    gd = bg["duvar"] if bg else "alt"
    gm = bg["merkez_cm"] if bg else (k[0] + k[2]) / 2.0
    gy = {"alt": (gm, k[1]), "ust": (gm, k[3]), "sol": (k[0], gm), "sag": (k[2], gm)}[gd]
    n = {"alt": (0, -1), "ust": (0, 1), "sol": (-1, 0), "sag": (1, 0)}[gd]
    dik = (1, 0) if gd in ("alt", "ust") else (0, 1)
    giris = B(gy)
    msp.add_lwpolyline([(giris[0] + n[0] * 55 + dik[0] * 14, giris[1] + n[1] * 55 + dik[1] * 14), (giris[0] + n[0] * 14, giris[1] + n[1] * 14), (giris[0] + n[0] * 55 - dik[0] * 14, giris[1] + n[1] * 55 - dik[1] * 14)], close=True, dxfattribs={"layer": "PAFTA_ANTET"})
    c.dolu.append((giris[0] - 30, giris[1] - 60, giris[0] + 30, giris[1] + 60))
    # Bağlantı hatları yola, parsel içinden binayı kesmeden iner
    def yola(ofs: float) -> Tuple[Tuple[float, float], List[Tuple[float, float]]]:
        """Giriş cephesinde 'ofs' cm yana kaydırılmış nokta ve yola giden dik açılı yol."""
        p = B((gy[0] + dik[0] * ofs, gy[1] + dik[1] * ofs))
        # Giriş girintideyse önce bina dış hattına çık
        cik = {"alt": (p[0], by - 45.0 * f - 12), "ust": (p[0], by + zh * f + 45.0 * f + 12), "sol": (bx - 45.0 * f - 12, p[1]), "sag": (bx + zw * f + 45.0 * f + 12, p[1])}[gd]
        yol = [p, cik]
        kenar = {"alt": oy - pay, "ust": oy + PH + pay, "sol": ox - pay, "sag": ox + PW + pay}[d]
        if d == gd:
            yol.append((p[0], kenar) if yatay else (kenar, p[1]))
        elif yatay == (gd in ("alt", "ust")):  # yol arka cephede: yandan dolan
            if yatay:
                yan = bx + zw * f + (45.0 + abs(ofs) * 0.2) * f + 12
                yol += [(yan, cik[1]), (yan, kenar)]
            else:
                yan = by + zh * f + (45.0 + abs(ofs) * 0.2) * f + 12
                yol += [(cik[0], yan), (kenar, yan)]
        else:
            yol.append((cik[0], kenar) if yatay else (kenar, cik[1]))
        return p, yol
    govde = [b["kutu"] for b in kat["birimler"]] + [k] + ek
    ic_ = lambda q: any(z[0] < q[0] < z[2] and z[1] < q[1] < z[3] for z in govde)
    # Kutular dış duvarda olmalı: içi bina, önü açık (giriş girintideyse yan daireye taşmasın)
    uygun = [o for o in (-150.0, 160.0, 250.0, -240.0, 340.0, -330.0) if ic_((gy[0] + dik[0] * o - n[0] * 10, gy[1] + dik[1] * o - n[1] * 10)) and not any(ic_((gy[0] + dik[0] * o + n[0] * t, gy[1] + dik[1] * o + n[1] * t)) for t in (10, 100, 300))]
    uygun = uygun if len(uygun) > 1 else [-150.0, 160.0]
    for ofs, katman, tur, ad in ((uygun[0], "KOLON_HATTI", "sebeke", f"Yapı bağlantı kutusu (kofre) {ho['asp_ana_kesici_a']} A"), (uygun[1], "ZAYIF_AKIM", "telekom", "TT / fiber bina giriş kutusu")):
        p, yol = yola(ofs)
        c.hat([list(q) for q in yol], katman, tur=tur)
        dikdortgen(msp, p[0] - 11, p[1] - 11, p[0] + 11, p[1] + 11, katman)
        c.dolu.append((p[0] - 14, p[1] - 14, p[0] + 14, p[1] + 14))
        c.etiket(ad, p[0] + (dik[0] * (1 if ofs > 0 else -1)) * 40, p[1] + n[1] * 40, 14.0, katman, True, (float(n[0]), float(n[1])))
        c.etiket("Şebeke bağlantısı (yeri dağıtım şirketinden)" if tur == "sebeke" else "Telekom bağlantısı", yol[-1][0], yol[-1][1], 14.0, katman, False, (-1.0 if ofs < 0 else 1.0, 0.0))
    c.etiket("BİNA GİRİŞİ", giris[0], giris[1] - n[1] * 40, 14.0, "PAFTA_ANTET", True, (-float(n[0]), -float(n[1])))
    for q in kat["ortak_zayif"]:
        if q["blok"] == "KAMERA" and q["aci"]:
            p = B((q["x"], q["y"]))
            c.etiket(q["etiket"], p[0], p[1], 15.0, "KAMERA", True, sembol_yonu(q["aci"]))
    kat_n = sum(len(z["kat_numaralari"]) for z in plan["kat_planlari"])
    c.etiket(f"BİNA — {kat_n} KAT" + (" + BODRUM" if byp["bodrum_var"] else ""), merkez[0], merkez[1] + 30, 20.0, "MIMARI_YAZI", True)
    c.etiket("Temel topraklama şeridi", *B((min(k_[0] for k_ in ust_kenar) + abs(ust_kenar[0][0] - ust_kenar[1][0]) * 0.3, ust_kenar[0][1])), 13.0, "TOPRAKLAMA", False, (0.0, -1.0))
    # Ölçüler: parsel kenarları ve çekme mesafeleri
    ol = lambda a, b: (cizgi(a, b, "MIMARI_DOGRAMA"), [cizgi((q[0] - 7, q[1] - 7), (q[0] + 7, q[1] + 7), "MIMARI_DOGRAMA") for q in (a, b)])
    yo, xo = (oy + PH + 60.0 if d != "ust" else oy - 60.0), (ox - 60.0 if d != "sol" else ox + PW + 60.0)
    ol((ox, yo), (ox + PW, yo))
    c.etiket(f"{tr(v['parsel_m'][0], 2)} m", ox + PW / 2.0, yo, 16.0, "MIMARI_YAZI", True, (0.0, 1.0 if d != "ust" else -1.0))
    ol((xo, oy), (xo, oy + PH))
    yazi_ekle(msp, f"{tr(v['parsel_m'][1], 2)} m", xo - 18 if d != "sol" else xo + 18, oy + PH / 2.0, 16.0, "MIMARI_YAZI", kalin=True, aci=90)
    bw, bh = zw * f, zh * f
    for a, b, m in (((ox, by + bh * 0.62), (bx, by + bh * 0.62), v["bina_m"][0]), ((bx + bw, by + bh * 0.62), (ox + PW, by + bh * 0.62), v["parsel_m"][0] - v["bina_m"][0] - zw / 100.0),
                    ((bx + bw * 0.22, oy), (bx + bw * 0.22, by), v["bina_m"][1]), ((bx + bw * 0.22, by + bh), (bx + bw * 0.22, oy + PH), v["parsel_m"][1] - v["bina_m"][1] - zh / 100.0)):
        if m > 0.3:
            ol(a, b)
            c.etiket(f"{tr(m, 2)} m", (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0, 14.0, "MIMARI_YAZI", False, (0.0, 1.0) if a[1] == b[1] else (1.0, 0.0))
    # Kuzey oku
    kx, ky, ka = x0 + 210.0, y0 + ph - 330.0, math.radians(90.0 - v["kuzey_derece"])
    u, w_ = (math.cos(ka), math.sin(ka)), (-math.sin(ka), math.cos(ka))
    msp.add_circle((kx, ky), radius=60.0, dxfattribs={"layer": "PAFTA_ANTET"})
    msp.add_lwpolyline([(kx + u[0] * 56, ky + u[1] * 56), (kx - u[0] * 40 + w_[0] * 24, ky - u[1] * 40 + w_[1] * 24), (kx - u[0] * 20, ky - u[1] * 20), (kx - u[0] * 40 - w_[0] * 24, ky - u[1] * 40 - w_[1] * 24)], close=True, dxfattribs={"layer": "PAFTA_ANTET"})
    yazi_ekle(msp, "K", kx + u[0] * 80, ky + u[1] * 80, 22.0, "PAFTA_ANTET", kalin=True)
    if v["kuzey_varsayim"]:
        yazi_ekle(msp, "Kuzey yönü VARSAYIM", kx + 100, ky, 13.0, "YAZI", align=SOL)
    # Bilgi tablosu
    taban = sum((q[2] - q[0]) * (q[3] - q[1]) for q in kutular + [k] + ek) / 1e4
    alan = v["parsel_m"][0] * v["parsel_m"][1]
    gen = [330.0, 720.0]
    satir = [["Ada / parsel", v["ada_parsel"] or "Girilmedi"], ["Adres", plan["proje_bilgileri"].get("adres", "-")], ["Parsel ölçüsü", f"{tr(v['parsel_m'][0], 2)} × {tr(v['parsel_m'][1], 2)} m = {tr(alan, 1)} m²" + (" (VARSAYIM)" if v["varsayim"] else "")],
             ["Zemin oturumu", f"{tr(taban, 1)} m² (parselin %{tr(100.0 * taban / alan, 1)}'i)"], ["Kat / yükseklik", f"{kat_n} kat, yaklaşık {tr(byp['bina_yuksekligi_m'])} m"],
             ["Bağımsız bölüm", f"{ho['toplam_bagimsiz_bolum']}"], ["Talep gücü", f"{binlik(ho['asp_talep_w'])} W, {ho['asp_ana_kesici_a']} A"], ["Ana besleme", f"{ho['ana_kablo_metni']}, {tr(ho['kofra_mesafesi_m'])} m (kofre–ASP)"],
             ["Kamera", "4 dış köşe (K1–K4), görüş açısı 100° gösterildi"]]
    tx, ty = x0 + pw - 1160.0, y0 + ph - 240.0
    yy = tablo_ciz(msp, tx, ty, {"baslik": "VAZİYET BİLGİLERİ", "gen": gen, "satir": tablo_satirlari(gen, [["Bilgi", "Değer"]], True) + tablo_satirlari(gen, satir)})
    notlar = ["TASLAK: parsel sınırı, çekme mesafesi ve yol VARSAYIMDIR. Çap / aplikasyon krokisi ve imar durumuna göre düzeltilmeden kullanılamaz."] if v["varsayim"] else ["Parsel ölçüleri kullanıcı girdisidir; çap / aplikasyon krokisiyle karşılaştırılmalıdır."]
    notlar += ["Şebeke bağlantı noktasını ve kofre yerini dağıtım şirketi belirler.", "Kameralar komşu parseli, yolu ve daire içlerini gereksiz görmeyecek biçimde ayarlanır; KVKK aydınlatma levhası asılır."]
    yy -= 40.0
    for m in notlar:
        for i, p in enumerate(metin_sar("• " + m, 1040.0, 14.0)):
            yazi_ekle(msp, p, tx + (18 if i else 0), yy, 14.0, "YAZI", align=SOL)
            yy -= 27.0
        yy -= 6.0


def pafta_asansor(doc, msp, x0, y0, pw, ph, plan):
    """Solda kuyu kesiti, ortada AP tek hat şeması, sağda hat listesi."""
    ho = plan["hesap_ozeti"]
    a, kd = ho["asansor"], ho["kisa_devre"]
    c = Cizim(doc, msp, 0.0, 0.0)
    P, Z, O, Y = "KOLON_SEMASI", "ZAYIF_AKIM", "ORTAK_ALAN", "YANGIN_IHBAR"
    cizgi = lambda p, q, k=P: msp.add_line(p, q, dxfattribs={"layer": k})
    yaz = lambda t, x, y, b=13.0, k="YAZI", kalin=False, hiza=SOL: yazi_ekle(msp, t, x, y, b, k, align=hiza, kalin=kalin)
    ref = lambda blok, x, y, k=P, o=1.0: msp.add_blockref(blok, (x, y), dxfattribs={"layer": k, "xscale": o, "yscale": o})
    linye = lambda parca: next(l for l in ho["mp_linyeler"] if parca in l["aciklama"])
    m_kuyu, m_priz, m_kabin = linye("kuyu dibi"), linye("makine prizi"), linye("kabin aydınlatması")
    katlar = sorted(int(n) for n in plan["kat_adlari"])
    # --- Kuyu kesiti ---
    alt, ust = y0 + KENAR + ANTET_H + 95.0, y0 + ph - 300.0
    kat_dy = min(420.0, (ust - alt - 330.0) / len(katlar))
    kx0, kx1 = x0 + 560.0, x0 + 800.0
    zemin_y = alt + 130.0
    kat_y = lambda i: zemin_y + i * kat_dy
    tepe = kat_y(len(katlar)) + 60.0
    yaz("KUYU KESİTİ (ŞEMATİK)", x0 + 110, y0 + ph - 205.0, 17.0, "PAFTA_ANTET", True)
    dikdortgen(msp, kx0, alt, kx1, tepe, "MIMARI_DUVAR")
    xk, xi, xy = kx0 - 60.0, kx0 - 100.0, kx0 - 140.0  # kolon, interkom, yangın düşeyleri
    for i, n in enumerate(katlar):
        yy = kat_y(i)
        cizgi((x0 + 110, yy), (kx0, yy), "MIMARI_DOGRAMA")
        cizgi((kx1, yy), (kx1 + 330, yy), "MIMARI_DOGRAMA")
        yaz(plan["kat_adlari"][str(n)], x0 + 115, yy + 24, 14.0, "MIMARI_YAZI", True)
        dikdortgen(msp, kx1 + 12, yy + 26, kx1 + 34, yy + 62, Z)
        cizgi((kx1, yy + 44), (kx1 + 12, yy + 44), Z)
        yaz("ÇB + KK", kx1 + 46, yy + 44, 13.0, Z)
    # Kuyu dibi
    ref("ARMATUR_ETANS", kx0 + 60, alt + 55, O, 0.9)
    ref("PRIZ_ETANS", kx0 + 135, alt + 40, O)
    dikdortgen(msp, kx0 + 180, alt + 40, kx0 + 204, alt + 64, Z)
    yaz("KUYU DİBİ: lamba, priz, STOP", kx1 + 14, alt + 52, 13.0, "YAZI")
    # Kabin (giriş katında gösterildi)
    yk = kat_y(0) + 10.0
    kh = min(kat_dy - 30.0, 200.0)
    dikdortgen(msp, kx0 + 26, yk, kx1 - 26, yk + kh, P)
    ref("ASANSOR_INTERKOM", kx0 + 70, yk + 12, Z)
    ref("ARMATUR_ETANS", kx1 - 75, yk + 34, O, 0.8)
    yaz("KABİN", (kx0 + kx1) / 2.0, yk + kh - 20, 13.0, P, True, TextEntityAlignment.MIDDLE_CENTER)
    # Fleksibl kablo: kabin -> AP
    xf = kx1 - 45.0
    motor_y = tepe - 48.0
    cizgi((xf, yk + kh), (xf, tepe - 14), Z)
    cizgi((xf, tepe - 14), (kx1 + 150, tepe - 14), Z)
    ref("MOTOR", kx0 + 90, motor_y - 14, O)
    cizgi((kx0 + 90, motor_y - 18), (kx0 + 90, yk + kh), "MIMARI_DOGRAMA")
    # AP, üst katta
    apx0, apx1 = kx1 + 150.0, kx1 + 330.0
    apy0, apy1 = tepe - 60.0, tepe + 10.0
    c.etiketle(dikdortgen(msp, apx0, apy0, apx1, apy1, O), tur="ap", kat=katlar[-1])
    yaz("AP", (apx0 + apx1) / 2.0, apy1 - 20, 15.0, O, True, TextEntityAlignment.MIDDLE_CENTER)
    yaz(f"{tr(a['guc_w'] / 1000.0, 1)} kW", (apx0 + apx1) / 2.0, apy0 + 18, 13.0, "YAZI", False, TextEntityAlignment.MIDDLE_CENTER)
    # Kuvvet: ASP -> şaft -> AP
    ust_y = tepe + 26.0
    for xx, k, tur, hedef, ofs in ((xk, "KOLON_HATTI", "ap_kolon", apx0 + 40, 0.0), (xi, Z, "interkom", apx0 + 90, 14.0), (xy, Y, "yangin", apx0 + 140, 28.0)):
        c.hat([[xx, alt + 20], [xx, ust_y + ofs], [hedef, ust_y + ofs], [hedef, apy1]], k, tur=tur)
    for xx, k, ad in ((xk, "KOLON_HATTI", f"ASP'den {5 if a['faz'] == 3 else 3}×{tr(a['kesit'])} mm²"), (xi, Z, "Girişteki interkom"), (xy, Y, "YAP yangın sinyali")):
        yazi_ekle(msp, ad, xx - 11, kat_y(0) + 60 if len(katlar) > 1 else alt + 60, 13.0, k, align=SOL, aci=90)
    c.hat([[xi, yk + 21], [kx0 + 58, yk + 21]], Z, tur="kabin_interkom")
    for i, s in enumerate(["ÇB: kat çağrı butonu ve gösterge, KK: kapı kilit kontağı", "(emniyet devresine seri bağlıdır).", "Kabin: alarm butonu, interkom, acil ışık, fan.", "Asansörün kat ve kapı sayısı üreticiye göre değişir."]):
        yaz(s, kx1 + 390, kat_y(0) + 150 - 26 * i, 13.0)
    # --- AP tek hat şeması ---
    tx = x0 + 1700.0
    yaz("AP — ASANSÖR PANOSU TEK HAT ŞEMASI", tx - 120, y0 + ph - 205.0, 17.0, "PAFTA_ANTET", True)
    ty = y0 + ph - 300.0
    c.etiketle(dikdortgen(msp, tx - 130, ty - 1000, tx + 900, ty - 150, O), tur="ap_sinir")
    yaz(f"ASP'den: {5 if a['faz'] == 3 else 3}×{tr(a['kesit'])} mm², {tr(a['uzunluk_m'])} m, C{a['sigorta_a']} (%e = {tr(a['toplam_e_yuzde'], 3)})", tx + 24, ty - 60)
    cizgi((tx, ty - 20), (tx, ty - 460))
    ref("TMS_SALTER", tx, ty - 220)
    yaz(f"Ana şalter 4×{max(40, a['sigorta_a'])} A, kilitlenebilir", tx + 34, ty - 212)
    yaz("Kabin, kuyu aydınlatmasını ve prizleri KESMEZ", tx + 34, ty - 238)
    ref("KAKS_RCD", tx, ty - 340)
    yaz(f"Kaçak akım 4×{max(40, a['sigorta_a'])} A 300 mA (sürücü için B tipi)", tx + 34, ty - 340)
    by = ty - 460.0
    dallar = [(tx, "SIGORTA_OTOMATIK", f"C{a['sigorta_a']}", "KONTAKTOR", "Sürücü (VVVF)", "MOTOR", f"{tr(a['guc_w'] / 1000.0, 1)} kW, {tr(a['akim_a'], 1)} A"),
              (tx + 270, "SIGORTA_OTOMATIK", "C6", "KONTAKTOR", "Kumanda trafosu", None, "24 V DC emniyet devresi"),
              (tx + 540, "SIGORTA_OTOMATIK", "C6", "KONTAKTOR", "Kapı ve fren", None, "Kabin kapı motoru, fren")]
    cizgi((tx - 60, by), (tx + 640, by))
    yaz("L1-L2-L3-N-PE", tx + 655, by)
    for dx, b1, t1, b2, t2, b3, t3 in dallar:
        cizgi((dx, by), (dx, by - (430 if b3 else 400)))
        ref(b1, dx, by - 90)
        yaz(t1, dx + 24, by - 90)
        ref(b2, dx, by - 220)
        yaz(t2, dx + 26, by - 220)
        if b3:
            ref(b3, dx, by - 462, O)
        else:
            dikdortgen(msp, dx - 34, by - 450, dx + 34, by - 400, Z)
        yazi_ekle(msp, metin_sigdir(t3, 255, MIN_YAZI), dx - 50, by - 490, MIN_YAZI, "YAZI", align=SOL)
    # MP'den gelen bağımsız devreler
    my = ty - 1130.0
    yaz("ANA ŞALTERDEN BAĞIMSIZ DEVRELER (MP panosundan, 30 mA kaçak akım korumalı)", tx - 120, my, 15.0, O, True)
    for i, (l, ad, blok) in enumerate(((m_kabin, "Kabin ışığı, fan, alarm", "ARMATUR_ETANS"), (m_kuyu, "Kuyu aydınlatması (LED)", "ARMATUR_ETANS"), (m_priz, "Kuyu dibi ve makine prizi", "PRIZ_ETANS"))):
        yy = my - 70.0 - 80.0 * i
        cizgi((tx - 110, yy), (tx + 330, yy), O)
        msp.add_blockref("SIGORTA_OTOMATIK", (tx + 40, yy), dxfattribs={"layer": O, "rotation": 90, "xscale": 0.8, "yscale": 0.8})
        yaz(f"{l['linye']}  {l['tip']}{l['sigorta']}", tx - 105, yy + 20, 13.0, O, True)
        yaz(f"3×{tr(l['kesit'])} mm²", tx + 90, yy + 20)
        ref(blok, tx + 350, yy if blok.startswith("ARM") else yy - 9, O, 0.9)
        yaz(ad, tx + 395, yy)
    # --- Hat listesi ---
    lx = x0 + pw - KENAR - 1330.0
    gen = [380.0, 400.0, 490.0]
    satir = [
        ["Kuvvet: ASP → AP", f"{5 if a['faz'] == 3 else 3}×{tr(a['kesit'])} mm², C{a['sigorta_a']}", f"Şafttan, müstakil; I\"k3 (ASP) {tr(kd['ik3_asp_ka'])} kA"],
        ["Kabin → AP", "Fleksibl asansör kablosu 24×0,75 mm²", "Kumanda, gösterge, kapı ve emniyet"],
        ["Emniyet devresi", "3×1 mm² + üretici kabloları", "Kapı kilitleri, paraşüt, regülatör, sınır ve STOP seri"],
        ["Kat butonları", "Üretici veri yolu kablosu", f"{len(katlar)} durak; çağrı butonu ve gösterge"],
        ["Interkom: kabin – AP – giriş", "4×2×0,5 mm² ekranlı", "İki yönlü konuşma, akü yedekli"],
        ["Uzaktan yardım çağrısı", "TT hattı veya GSM modülü", "Kabin alarmı 7/24 kurtarma hizmetine bağlanır (TS EN 81-28)"],
        ["Yangın sinyali: YAP → AP", "2×0,8 mm² FE180, kuru kontak", "Kabin çıkış katına iner, kapı açık kalır (TS EN 81-73)"],
        ["Kabin aydınlatması", f"{m_kabin['linye']}, 3×{tr(m_kabin['kesit'])} mm²", "Ana şalterden bağımsız; kesintide acil ışık"],
        ["Kuyu aydınlatması", f"{m_kuyu['linye']}, 3×{tr(m_kuyu['kesit'])} mm²", "Kuyu dibi ve kabin üstünde ≥ 50 lüks; üstten ve alttan kumanda"],
        ["Kuyu ve makine prizi", f"{m_priz['linye']}, 3×{tr(m_priz['kesit'])} mm²", "Etanş, 30 mA korumalı"],
        ["Topraklama", "AEB → kuyu rayları, 16 mm²", "Raylar, kabin ve kapı kasaları eşpotansiyele bağlanır"],
    ]
    yy = tablo_ciz(msp, lx, y0 + ph - 190.0, {"baslik": "ASANSÖR HAT VE KABLO LİSTESİ", "gen": gen, "satir": tablo_satirlari(gen, [["Hat", "Kablo / koruma", "Not"]], True) + tablo_satirlari(gen, satir)})
    yy -= 40.0
    for m in ["Bu pafta binanın asansöre getireceği beslemeyi ve prensip bağlantıyı gösterir. Asansörün kendi uygulama projesini ve pano imalatını yetkili asansör firması yapar.",
              "Motor gücü ve akımı üretici verisiyle kesinleşince kolon kesiti yeniden kontrol edilir."]:
        for i, p in enumerate(metin_sar("• " + m, 1250.0, 14.0)):
            yaz(p, lx + (18 if i else 0), yy, 14.0)
            yy -= 27.0
        yy -= 6.0


# ---------------------------------------------------------------------------
# Paper Space ve ana üretim
# ---------------------------------------------------------------------------
def layout_olustur(doc, ad: str, x0: float, y0: float, pw: float, ph: float):
    """Gerçek 1:50: 1 cm model = 0,2 mm kâğıt. Pafta çerçevesi kâğıt kenarıyla çakışır."""
    kw, kh = pw / 5.0, ph / 5.0
    psp = doc.layouts.new(ad)
    psp.page_setup(size=(round(kw), round(kh)), margins=(0, 0, 0, 0), units="mm")
    psp.add_viewport(center=(kw / 2.0, kh / 2.0), size=(kw, kh), view_center_point=(x0 + pw / 2.0, y0 + ph / 2.0), view_height=ph)


def dxf_projeyi_uret(plan: dict, cikti_dxf: str) -> str:
    doc = dokuman_hazirla()
    bloklari_tanimla(doc)
    for b in doc.blocks:  # kesikli katmanlarda da sembol çizgileri dolu kalsın
        if not b.name.startswith("*"):
            for e in b:
                e.dxf.linetype = "CONTINUOUS"
    msp = doc.modelspace()
    w, h = plan["bina_yapisi"]["bina_zarf_cm"]
    # Çerçeve + başlık + antet payı düşülünce 1:50 plana kalan alan
    pay_w, pay_h = 330.0, KENAR + ANTET_H + 125.0 + 260.0
    if w + pay_w <= 4205.0 and h + pay_h <= 2970.0:
        pw, ph, kagit = 4205.0, 2970.0, "A1"
    elif w + pay_w <= 5945.0 and h + pay_h <= 4205.0:
        pw, ph, kagit = 5945.0, 4205.0, "A0"
    else:
        pw, ph, kagit = max(5945.0, w + pay_w), max(4205.0, h + pay_h), "uzatılmış A0"

    cetvel = tablo_sayfala(cetvel_tablolari(plan), pw, ph)
    kolon = daire_sayfala(plan["daireler"], pw)
    malzeme = tablo_sayfala(malzeme_tablolari(plan), pw, ph)
    vaziyet_olcek = vaziyet_olcegi(plan, pw, ph)
    isler = [("kapak", "Kapak", "PROJE KAPAĞI, ÖZET VE SEMBOL LEJANTI", "-", None), ("vaziyet", "Vaziyet_Plani", "VAZİYET PLANI", f"1/{vaziyet_olcek}", vaziyet_olcek), ("topraklama", "Temel_Topraklama", plan["bodrum_plan"]["kat_adi"], "1/50", None)]
    for kat in plan["kat_planlari"]:
        g = dosya_guvenli_ad(kat["kat_id"])
        isler.append(("kuvvetli", f"Kuv_{g}", f"{kat['kat_adi']} — KUVVETLİ AKIM PLANI", "1/50", kat))
        isler.append(("zayif", f"Zay_{g}", f"{kat['kat_adi']} — ZAYIF AKIM, YANGIN İHBAR VE KAMERA PLANI", "1/50", kat))
    ek = lambda i, n: f" ({i}/{n})" if n > 1 else ""
    isler += [("cetvel", f"Cetvel_{i + 1}", "YÜKLEME CETVELLERİ, AYDINLATMA VE HESAPLAR" + ek(i + 1, len(cetvel)), "-", s) for i, s in enumerate(cetvel)]
    isler += [("kolon", f"Kolon_Semasi_{i + 1}", "KUVVETLİ AKIM KOLON ŞEMASI" + ek(i + 1, len(kolon)), "-", (d, i + 1)) for i, d in enumerate(kolon)]
    katlar = sorted({d["kat_no"] for d in plan["daireler"]})
    zk = [katlar[i:i + 14] for i in range(0, len(katlar), 14)]
    isler += [("zayif_kolon", f"Zayif_Kolon_{i + 1}", "ZAYIF AKIM, YANGIN İHBAR VE KAMERA KOLON ŞEMASI" + ek(i + 1, len(zk)), "-", [d for d in plan["daireler"] if d["kat_no"] in ks]) for i, ks in enumerate(zk)]

    if plan["hesap_ozeti"]["asansor"]:
        isler.append(("asansor", "Asansor", "ASANSÖR KUVVET, PANO VE ZAYIF AKIM ŞEMASI", "-", None))
    isler += [("malzeme", f"Malzeme_{i + 1}", "MALZEME LİSTESİ VE DOSYA KONTROL LİSTESİ" + ek(i + 1, len(malzeme)), "-", s) for i, s in enumerate(malzeme)]

    paftalar = []
    for i, (tur, ad, baslik, olcek, veri) in enumerate(isler):
        x0, y0 = i * (pw + PAFTA_BOSLUK), 0.0
        cerceve_ve_antet_ciz(msp, x0, y0, pw, ph, i + 1, len(isler), baslik, plan["proje_bilgileri"], olcek)
        orijin = None
        if tur == "kapak":
            pafta_kapak(doc, msp, x0, y0, pw, ph, plan)
        elif tur == "topraklama":
            orijin = pafta_topraklama(doc, msp, x0, y0, pw, ph, plan)
        elif tur == "kuvvetli":
            orijin = pafta_kuvvetli(doc, msp, x0, y0, pw, ph, plan, veri)
        elif tur == "zayif":
            orijin = pafta_zayif(doc, msp, x0, y0, pw, ph, plan, veri)
        elif tur == "vaziyet":
            pafta_vaziyet(doc, msp, x0, y0, pw, ph, plan, veri)
        elif tur == "asansor":
            pafta_asansor(doc, msp, x0, y0, pw, ph, plan)
        elif tur in ("cetvel", "malzeme"):
            for t in veri:
                tablo_ciz(msp, x0 + t["x"], y0 + t["y"], t)
        elif tur == "kolon":
            pafta_kolon(doc, msp, x0, y0, pw, ph, plan, veri[0], veri[1], len(kolon))
        else:
            pafta_zayif_kolon(doc, msp, x0, y0, pw, ph, plan, veri)
        layout = f"P{i + 1}_{ad}"[:31]
        layout_olustur(doc, layout, x0, y0, pw, ph)
        paftalar.append({"pafta_no": i + 1, "tur": tur, "baslik": baslik, "olcek": olcek, "layout": layout, "sinir": [x0, y0, x0 + pw, y0 + ph],
                         "orijin": list(orijin) if orijin else None, "kat_id": veri["kat_id"] if tur in ("kuvvetli", "zayif") else None})
    doc.layouts.delete("Layout1")
    os.makedirs(os.path.dirname(os.path.abspath(cikti_dxf)), exist_ok=True)
    doc.saveas(cikti_dxf)
    meta_yol = os.path.splitext(cikti_dxf)[0] + "_paftalar.json"
    with open(meta_yol, "w", encoding="utf-8") as f:
        json.dump({"pafta_w": pw, "pafta_h": ph, "kagit": kagit, "paftalar": paftalar}, f, ensure_ascii=False, indent=2)
    print(f"DXF üretildi: {cikti_dxf} (R2018, {len(isler)} pafta, {kagit}, 1:50)")
    print(f"Pafta haritası: {meta_yol}")
    return meta_yol


def main():
    parser = argparse.ArgumentParser(description="hesap_plan.json -> AutoCAD R2018 DXF üreticisi")
    parser.add_argument("hesap_plan_json")
    parser.add_argument("cikti_dxf")
    args = parser.parse_args()
    with open(args.hesap_plan_json, "r", encoding="utf-8") as f:
        plan = json.load(f)
    dxf_projeyi_uret(plan, args.cikti_dxf)


if __name__ == "__main__":
    main()
