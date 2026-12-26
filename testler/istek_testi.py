"""Verilen m² ve yerleşim istekleri planda tutuyor mu? Sonucu betiğin kendi raporundan değil, odaların koordinatından ölçer.
Karşılanamayan her istek ve %12'den büyük her m² farkı, planın notlarında yazmak zorundadır.
Kullanım: python3 testler/istek_testi.py [dilim parça]   ör. aynı anda '0 4' … '3 4'"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "bina-elektrik-projesi/scripts"))
import kroki_tasarla as T
from tasarim_tara import denetle as geometri

O = lambda tip, m2=None, **k: {"tip": tip, **({"alan_m2": m2} if m2 else {}), **k}
LISTE = {
    "2+1 küçük": [O("salon", 20), O("mutfak", 9), O("ebeveyn_yatak", 13), O("yatak", 10), O("banyo", 4.5), O("balkon")],
    "2+1 çok küçük": [O("salon", 16), O("mutfak", 7), O("ebeveyn_yatak", 12), O("yatak", 9.5), O("banyo", 4)],
    "3+1": [O("salon", 28), O("mutfak", 14), O("ebeveyn_yatak", 16), O("yatak", 12), O("yatak", 10), O("banyo", 5), O("banyo", 4), O("wc", 2.5), O("balkon", 6)],
    "3+1 yalnız salon": [O("salon", 32), O("mutfak"), O("ebeveyn_yatak"), O("yatak"), O("yatak"), O("banyo"), O("balkon")],
    "4+1 büyük": [O("salon", 40), O("mutfak", 18), O("ebeveyn_yatak", 20), O("yatak", 15), O("yatak", 14), O("yatak", 12), O("banyo", 7), O("banyo", 6), O("wc", 3), O("balkon", 7)],
    "mutfak salon yanında": [O("salon", 26), O("mutfak", 12, yaninda="salon"), O("ebeveyn_yatak", 15), O("yatak", 11), O("yatak", 11), O("banyo"), O("banyo"), O("balkon")],
    "salon önde, yataklar arkada": [O("salon", 26, cephe="on"), O("mutfak", 12, cephe="on"), O("ebeveyn_yatak", 15, cephe="arka"), O("yatak", 11, cephe="arka"), O("banyo")],
    "balkon salondan": [O("salon", 24), O("mutfak", 12), O("ebeveyn_yatak", 14), O("yatak", 11), O("banyo"), O("balkon", oda="salon")],
    "balkon salondan 3+1": [O("salon", 28), O("mutfak", 13), O("ebeveyn_yatak", 15), O("yatak", 12), O("yatak", 11), O("banyo", 5), O("banyo", 4.5), O("wc"), O("balkon", oda="salon")],
    "balkon yataktan": [O("salon", 26), O("mutfak", 12), O("ebeveyn_yatak", 15), O("yatak", 11), O("banyo"), O("balkon", oda="Ebeveyn Yatak Odası")],
    "mutfak girişte": [O("salon", 26), O("mutfak", 12, konum="giris"), O("ebeveyn_yatak", 15, konum="uc"), O("yatak", 11), O("banyo"), O("balkon")],
    "çocuk odası ebeveyn yanında": [O("salon"), O("mutfak"), O("ebeveyn_yatak"), O("yatak", ad="Çocuk Odası", yaninda="ebeveyn_yatak"), O("yatak", ad="Çalışma Odası"), O("banyo"), O("wc"), O("balkon")],
    "hepsi birden": [O("salon", 28, cephe="on"), O("mutfak", 13, yaninda="salon"), O("ebeveyn_yatak", 16, cephe="arka"), O("yatak", 12, ad="Çocuk Odası", yaninda="Ebeveyn Yatak Odası"), O("yatak", 11), O("banyo", 5), O("banyo", 4.5), O("balkon", oda="mutfak")],
}


def bitisik(a, b):
    dx, dy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return (abs(dx) < 1 and dy >= 50) or (abs(dy) < 1 and dx >= 50)


def denetle(ad, odalar, daire, tohum):
    d, _ = T.bina_tasarla({"daire": {"odalar": odalar}, "kat_sayisi": 3, "kat_basina_daire": daire, "tohum": tohum, "katlar_ayni": True})
    s = next(iter(d["kroki_sablonlari"].values()))
    notlar = " ".join(d["bina_yapisi"]["kroki_tasarim"]["notlar"])
    p = T.program_yap({"odalar": odalar})
    k = {o["id"]: o["kutu"] for o in s["odalar"]}
    H = max(q[3] for q in k.values())
    hata, fark, tutan, dilek = geometri(d), [], 0, 0
    for o in p["odalar"] + p["balkonlar"]:
        q = k[o["id"]]
        a = (q[2] - q[0]) * (q[3] - q[1]) / 1e4
        if o["istenen"]:
            f = abs(a / o["istenen"] - 1)
            if o["tip"] != "balkon":
                fark.append(f)
            if f > 0.13 and f"{o['ad']} {o['istenen']:g} m² istendi" not in notlar:
                hata.append(f"{o['ad']} {o['istenen']} -> {a:.1f} notu yok")
    for x in p["dilekler"]:
        q = k[x["oda"]]
        dilek += 1
        ust = q[3] > H - 1 or (q[1] > H / 2)
        if x["tur"] in ("yaninda", "balkon"):
            ok = any(bitisik(q, k[h]) for h in x["hedef"])
            if x["tur"] == "balkon":  # kapısı o odaya açılmalı
                kp = next(z for z in s["kapilar"] if z["oda"] == x["oda"])
                y = q[1] - 5 if kp["duvar"] == "alt" else q[3] + 5
                ok = any(k[h][0] < kp["merkez_cm"] < k[h][2] and k[h][1] < y < k[h][3] for h in x["hedef"])
        elif x["tur"] == "cephe":
            on = ust if daire > 2 else not ust
            ok = on == (x["hedef"] == "on")
        else:
            sag = {round(z[0]) for i, z in k.items() if i != "antre" and (z[1] > H / 2) == (q[1] > H / 2) and z[0] >= q[2] - 1}
            ok = len(sag) <= 1 if x["hedef"] == "giris" else q[0] < 1
        yazili = f"'{x['metin']}' isteği" in notlar
        tutan += ok
        if not ok and not yazili:
            hata.append(f"{x['metin']}: olmadı, notu yok")
        if ok and yazili:
            hata.append(f"{x['metin']}: oldu ama olmadı yazıyor")
    return hata, fark, tutan, dilek


if __name__ == "__main__":
    dilim, parca = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, 1)
    isler = [(ad, l, da, t) for ad, l in LISTE.items() for da in (1, 2, 4) for t in (1, 2)][dilim::parca]
    kotu = 0
    for ad, l, da, t in isler:
        try:
            hata, fark, tutan, dilek = denetle(ad, l, da, t)
        except SystemExit as e:
            hata, fark, tutan, dilek = [str(e)], [], 0, 0
        kotu += bool(hata)
        print(f"{'KALDI' if hata else 'OK':5} {ad:28} {da} daire, tohum {t}: m² farkı ort %{100 * sum(fark) / max(1, len(fark)):.0f}, en çok %{100 * max(fark, default=0):.0f}; istek {tutan}/{dilek} {hata or ''}")
    print(len(isler), "deneme,", kotu, "sorunlu")
    sys.exit(bool(kotu))
