"""Skill klasöründen zip ve CLAUDE_SKILL_KURULUM_PAKETI.md üretir (cikti/paket/ içine).
Kullanım: python3 araclar/paketle.py
Yeni dosya eklenirse aşağıdaki listeye ve kurulum_basligi.md içindeki listeye/sayılara da ekle."""
import pathlib, re, zipfile

AD = "bina-elektrik-projesi"
KOK = pathlib.Path(__file__).resolve().parent.parent
SKILL, HEDEF = KOK / AD, KOK / "cikti" / "paket"
DOSYALAR = ["SKILL.md", "references/yonetmelik_ve_hesap_esaslari.md", "examples/ornek_bina_her_kat_ayni.json", "examples/ornek_bina_farkli_katlar.json",
            "examples/ornek_bina_cekirdekli.json", "examples/ornek_oda_listesi.json", "scripts/kroki_tasarla.py", "scripts/kroki_olcek.py",
            "scripts/bina_hesap_yerlesim.py", "scripts/aydinlatma_metraj.py", "scripts/dxf_uret.py", "scripts/kontrol_onizle.py"]
DIL = {"md": "markdown", "json": "json", "py": "python"}

var = sorted(p.relative_to(SKILL).as_posix() for p in SKILL.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
assert sorted(DOSYALAR) == var, f"dosya listesi tutmuyor: {set(DOSYALAR) ^ set(var)}"
metin = (KOK / "araclar" / "kurulum_basligi.md").read_text(encoding="utf-8")
assert re.findall(r"^>    - `([^`]+\.(?:md|json|py))`$", metin, re.M) == DOSYALAR and metin.count(f"{len(DOSYALAR)} dosya") + metin.count(f"({len(DOSYALAR)} Dosya)") == 2, "kurulum_basligi.md güncel değil"
for i, f in enumerate(DOSYALAR, 1):
    ic = (SKILL / f).read_text(encoding="utf-8")
    assert "\n````" not in ic and "\r" not in ic and ic.endswith("\n"), f
    metin += f"### {i}. Dosya: `{AD}/{f}`\n\n````{DIL[f.rsplit('.', 1)[1]]}\n{ic}````\n\n"
HEDEF.mkdir(parents=True, exist_ok=True)
(HEDEF / "CLAUDE_SKILL_KURULUM_PAKETI.md").write_text(metin, encoding="utf-8")
with zipfile.ZipFile(HEDEF / f"{AD}.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in DOSYALAR:
        z.write(SKILL / f, f"{AD}/{f}")
print(f"{len(DOSYALAR)} dosya -> {HEDEF}")
