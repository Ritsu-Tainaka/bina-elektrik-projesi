# Claude Otomatik Skill Kurulum Paketi: `bina-elektrik-projesi`

> **Claude için doğrudan kurulum yönergesi:** Kullanıcı bu dosyayı sana verip skill'i kurmanı istediğinde aşağıdaki 4 adımı eksiksiz uygula:
>
> 1. **Hedef skill dizinini oluştur:**
>    - Varsayılan (tüm projeler / global):
>      - macOS / Linux: `~/.claude/skills/bina-elektrik-projesi/`
>      - Windows: `%USERPROFILE%\.claude\skills\bina-elektrik-projesi\`
>    - Kullanıcı yalnızca bu proje içine kurulmasını isterse: `.claude/skills/bina-elektrik-projesi/`
>    - Aynı adlı eski sürüm kuruluysa dosyalarını bu paketteki sürümle değiştir.
>    - Skill'in eski adı `krokiden-bina-elektrik-projesi` idi. O klasör de duruyorsa iki sürüm karışmasın diye kullanıcıya sorup kaldır.
> 2. **Aşağıdaki 12 dosyayı UTF-8 olarak ilgili alt yollara çıkar.** Dosyalar uzun olduğu için elle yazma; şu betiği `kur.py` adıyla kaydedip çalıştır (dosyaları bu paketten harfi harfine çıkarır):
>    ```python
>    import pathlib, re, sys
>    paket, hedef = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).expanduser()
>    kalip = re.compile(r"^### \d+\. Dosya: `bina-elektrik-projesi/([^`]+)`\n\n````\w+\n(.*?)^````$", re.S | re.M)
>    dosyalar = kalip.findall(paket.read_text(encoding="utf-8"))
>    assert len(dosyalar) == 12, f"paket eksik: {len(dosyalar)} dosya bulundu"
>    for ad, icerik in dosyalar:
>        yol = hedef / ad
>        yol.parent.mkdir(parents=True, exist_ok=True)
>        yol.write_text(icerik, encoding="utf-8", newline="\n")
>        print(yol)
>    ```
>    ```bash
>    python3 kur.py CLAUDE_SKILL_KURULUM_PAKETI.md ~/.claude/skills/bina-elektrik-projesi
>    ```
>    Çıkan dosyalar:
>    - `SKILL.md`
>    - `references/yonetmelik_ve_hesap_esaslari.md`
>    - `examples/ornek_bina_her_kat_ayni.json`
>    - `examples/ornek_bina_farkli_katlar.json`
>    - `examples/ornek_bina_cekirdekli.json`
>    - `examples/ornek_oda_listesi.json`
>    - `scripts/kroki_tasarla.py`
>    - `scripts/kroki_olcek.py`
>    - `scripts/bina_hesap_yerlesim.py`
>    - `scripts/aydinlatma_metraj.py`
>    - `scripts/dxf_uret.py`
>    - `scripts/kontrol_onizle.py`
>    *(Betik çalıştırılamıyorsa dosyaları tek satır değiştirmeden veya kısaltmadan elle yaz. Linux/macOS ortamında `scripts/*.py` dosyalarına `chmod +x` verebilirsin.)*
> 3. **Gerekli Python paketlerini kur** (kuruluysa atla):
>    ```bash
>    python3 -m pip install ezdxf matplotlib numpy pillow
>    ```
>    *(Windows'ta `python -m pip install ezdxf matplotlib numpy pillow` ve Türkçe karakterler için `$env:PYTHONUTF8=1` veya `set PYTHONUTF8=1` kullan.)*
> 4. **Kurulumu geçici bir test klasöründe doğrula:**
>    ```bash
>    python3 <SKILL_DIZINI>/scripts/kroki_olcek.py dogrula <SKILL_DIZINI>/examples/ornek_bina_her_kat_ayni.json /tmp/skill_test/bina_olculu.json /tmp/skill_test/dogrulama
>    python3 <SKILL_DIZINI>/scripts/bina_hesap_yerlesim.py /tmp/skill_test/bina_olculu.json /tmp/skill_test/hesap_plan.json /tmp/skill_test/hesap_raporu.md
>    python3 <SKILL_DIZINI>/scripts/dxf_uret.py /tmp/skill_test/hesap_plan.json /tmp/skill_test/proje.dxf
>    python3 <SKILL_DIZINI>/scripts/kontrol_onizle.py /tmp/skill_test/proje.dxf /tmp/skill_test/hesap_plan.json /tmp/skill_test/onizleme
>    # Krokisiz tasarım yolunun denemesi:
>    python3 <SKILL_DIZINI>/scripts/kroki_tasarla.py --tip 3+1 --banyo 2 --kat 3 --daire 2 /tmp/skill_test/kroki
>    ```
>    Çıktıda **`26/26 GEÇTİ`** ve son komutta "Başarılı" gördükten sonra `/tmp/skill_test` klasörünü temizleyip kullanıcıya `/bina-elektrik-projesi` skill'inin kullanıma hazır olduğunu bildir.

---

## Paket İçeriği (12 Dosya)

