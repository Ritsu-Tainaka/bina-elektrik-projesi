"""Fotoğraf düzeltmeyi sınar: bilinen bir plan yamultulur, 'duzelt' komutuyla geri açılır, duvarlar yerine dönmüş mü bakılır.
Kullanım: python3 testler/foto_testi.py"""
import pathlib, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw
KOK = pathlib.Path(__file__).resolve().parent.parent
BETIK = KOK / "bina-elektrik-projesi/scripts/kroki_olcek.py"
EN, BOY, IC_X, IC_Y = 10.0, 9.0, (5.0, 8.0), (4.0, 5.4)  # metre; dış ölçü ve iç duvarlar


def katsayi(kaynak, hedef):
    A, b = [], []
    for (x, y), (u, v) in zip(kaynak, hedef):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    return tuple(np.linalg.solve(np.array(A, float), np.array(b, float)))


def dene(koseler):
    duz = Image.new("RGB", (1000, 900), "white")
    c = ImageDraw.Draw(duz)
    c.rectangle([0, 0, 999, 899], outline="black", width=6)
    for x in IC_X:
        c.line([(x * 100, 0), (x * 100, 900)], fill="black", width=6)
    for y in IC_Y:
        c.line([(0, y * 100), (1000, y * 100)], fill="black", width=6)
    foto = duz.transform((2000, 1700), Image.Transform.PERSPECTIVE, katsayi(koseler, [(0, 0), (1000, 0), (1000, 900), (0, 900)]), Image.Resampling.BICUBIC, fillcolor=(255, 255, 255))
    with tempfile.TemporaryDirectory() as t:
        foto.save(t + "/foto.png")
        subprocess.run([sys.executable, str(BETIK), "duzelt", t + "/foto.png", t + "/duz.png", "--koseler", *[f"{x},{y}" for x, y in koseler],
                        "--en", str(EN), "--boy", str(BOY)], check=True, stdout=subprocess.DEVNULL)
        g = np.array(Image.open(t + "/duz.png").convert("L"), float)
    olc, pay, en_kotu = 1800.0 / max(EN, BOY), 260, 0.0
    for degerler, eksen in ((IC_X, 0), (IC_Y, 1)):
        for v in degerler:
            m = int(round(pay + v * olc))
            for diger in (0.6, 2.0, 6.5):  # duvar boyunca üç yerde
                n = int(round(pay + diger * olc))
                serit = g[n - 3:n + 4, m - 40:m + 41].mean(axis=0) if eksen == 0 else g[m - 40:m + 41, n - 3:n + 4].mean(axis=1)
                koyu = 255.0 - serit
                en_kotu = max(en_kotu, abs(float((koyu * np.arange(-40, 41)).sum() / koyu.sum())) / olc * 100.0)
    return en_kotu


if __name__ == "__main__":
    hata = 0
    for ad, k in (("düz", [(300, 250), (1700, 250), (1700, 1510), (300, 1510)]), ("dönük", [(386, 313), (1508, 248), (1608, 1248), (427, 1343)]),
                  ("çok yamuk", [(500, 300), (1500, 420), (1800, 1500), (200, 1350)])):
        s = dene(k)
        hata += s > 3.0
        print(f"{'OK   ' if s <= 3.0 else 'KALDI'} {ad}: en büyük duvar kayması {s:.1f} cm")
    sys.exit(bool(hata))
