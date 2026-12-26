# Bina Elektrik Projesi

Apartman binaları için **elektrik tesisat projesi taslağı** çizen bir Claude skill'i.

Bir ev krokisi verirsiniz ya da yalnızca oda bilgisini yazarsınız ("3+1, 2 banyo, 4 kat, katta 2 daire"). Skill bütün binanın planlarını, şemalarını, hesaplarını ve malzeme listesini AutoCAD dosyası ve PDF olarak çıkarır.

> **Bu bir ön proje taslağıdır.** Yetkili elektrik mühendisi kontrol edip imzalamadan kullanılamaz. Oda bilgisinden tasarlanan kat planı da mimari projenin yerine geçmez.

## Neler çiziyor?

| Bölüm | İçerik |
| :--- | :--- |
| Kat planı | Kroki yoksa oda bilgisinden tasarlanır; zemin, ara ve çatı katı farklı olabilir |
| Kuvvetli akım | Her farklı kat için aydınlatma, priz ve cihaz hatları |
| LED aydınlatma | Her oda için lamba sayısı ve gücü hesabı |
| Zayıf akım | TV/uydu, internet, görüntülü diafon, zil |
| Kamera | Dört dış köşe ve bina girişi, kayıt cihazı, kablolar |
| Yangın ihbar | Panel; her katta siren, buton ve dedektör; daire içlerinde dedektör |
| Asansör | Kolon hattı, pano şeması, interkom, yangın sinyali |
| Topraklama ve vaziyet planı | Temel topraklama; parsel, yol ve bağlantı noktaları |
| Kolon şemaları | Kuvvetli ve zayıf akım ayrı; her daireye ayrı kolon ve sayaç |
| Hesaplar | Yükleme cetveli, gerilim düşümü, kısa devre, faz dengesi, topraklama |
| Listeler | Malzeme listesi (fiyatsız) ve proje dosyası kontrol listesi |

Çizim bitince 26 maddelik bir denetim çalışır. Denetim; ölçeği, kapı önlerini, kopuk hatları, kablo ve sigorta uyumunu, eksik kamera veya dedektörü DXF dosyasının kendisinden kontrol eder.

## Örnek çıktı

Aşağıdakiler gerçek çıktıdır: yalnızca *"3+1, 2 banyo, 4 kat, katta 2 daire"* bilgisinden üretildi. [Komut satırı](#komut-satırından) bölümündeki komutlar aynı projeyi yeniden çizer.

**Kuvvetli akım planı:** aydınlatma (yeşil), priz ve cihaz hatları (kırmızı), ortak alan (mor)

![Zemin kat kuvvetli akım planı: iki daire, merdiven, asansör, lamba, anahtar ve priz hatları](docs/kuvvetli-akim-plani.png)

**Zayıf akım, yangın ihbar ve kamera planı**

![Zemin kat zayıf akım planı: dört köşede kamera, dedektörler, siren, diafon, TV ve internet hatları](docs/zayif-akim-yangin-kamera-plani.png)

**Kolon şeması:** her daireye ayrı sayaç ve kolon

![Kuvvetli akım kolon şeması: yapı bağlantı kutusu, ana sayaç panosu, sekiz daire, müşterek ve asansör panosu](docs/kolon-semasi.png)

<details>
<summary><b>Aynı projenin denetim sonucu (26/26)</b></summary>

```text
=== DENETİM: 26/26 GEÇTİ ===
[GEÇTİ] 01 DXF bütünlüğü -> audit hatasız
[GEÇTİ] 02 Pafta ölçeği gerçekten 1:50 -> 14 pafta, A1
[GEÇTİ] 03 Yazı boyu (≥2,5 mm; sembol içi ≥1,8 mm) -> tüm yazılar okunur boyda
[GEÇTİ] 04 Yazılar çakışmıyor, çerçeveden taşmıyor -> çakışma yok
[GEÇTİ] 05 Kapı, pencere ve merdiven önü açık -> hiçbir sembol açıklıkta değil, daire kapıları sahanlığa açılıyor
[GEÇTİ] 06 Anahtar ve zil kapı kolu tarafında -> menteşeler çizimdeki yaydan okundu
[GEÇTİ] 07 Islak hacim (etanş, dış anahtar) -> uygun
[GEÇTİ] 08 Panolar kapı/merdiven/asansör/şaft dışında, daire panosu girişte -> uygun
[GEÇTİ] 09 Her sembol şafta kadar bağlı, sorti sayıları tutuyor -> kopuk hat yok
[GEÇTİ] 10 Semboller bina içinde, üst üste değil, etiketler tam -> uygun
[GEÇTİ] 11 Asansör kuyusundan başka hat geçmiyor -> uygun
[GEÇTİ] 12 Her daireye ayrı kolon ve sayaç -> 10 kolon, 10 sayaç
[GEÇTİ] 13 Gerilim düşümü, çizilen boyla (≤%1,5; motor ≤%3) -> en yüksek D6 L9: %1.402
[GEÇTİ] 14 Sorti sınırı, asgari kesit ve priz, 3 müstakil linye (Md. 52) -> aydınlatma ≤9 / priz ≤7; linye ≥2,5 mm²
[GEÇTİ] 15 Kablo ve kesici uyumu (Ib ≤ In ≤ Iz, Çizelge-13) -> tüm linye ve kolonlar
[GEÇTİ] 16 Talep gücü (Md. 57), faz sayısı (Md. 22) ve denge -> dengesizlik %9.19
[GEÇTİ] 17 Kaçak akım koruma (300 mA / 30 mA, In uyumu) -> 4×80A 300mA S tipi
[GEÇTİ] 18 Kısa devre ve dolaylı dokunma -> I"k3 6.68 kA, en küçük Ik1 299 A (varsayım şebeke)
[GEÇTİ] 19 Temel topraklama çizildi, Rt ≤ 5 Ω -> çizimden Rt = 2.47 Ω
[GEÇTİ] 20 Aydınlatma hedefi, çizilen LED armatürle -> en sınırda cati Birim A/salon: hedefin %100'i
[GEÇTİ] 21 Dört dış köşede kamera ve hattı -> 5 kamera, kayıt cihazı girişte
[GEÇTİ] 22 Yangın ihbar: panel, siren, buton, dedektör -> her katta tam, daire içlerinde 34 dedektör (tip kat bir kez sayıldı)
[GEÇTİ] 23 Kolon şemalarında kutular doğru katta, hatlar ulaşıyor -> 8 daire, en üst kat ÇATI KATI
[GEÇTİ] 24 Asansör: pano, kuvvet ve zayıf akım tesisatı -> 7.5 kW, C25
[GEÇTİ] 25 Malzeme listesi çizimle aynı -> 69 kalem, 703 sembol sayıldı
[GEÇTİ] 26 Zorunlu paftalar ve içerik tam -> 14 pafta
```

</details>

## Kurulum

Python 3.10 veya üstü gerekir.

```bash
git clone https://github.com/Ritsu-Tainaka/bina-elektrik-projesi.git
cd bina-elektrik-projesi
python3 -m pip install ezdxf matplotlib numpy pillow
```

**Claude Code (macOS / Linux):**

```bash
mkdir -p ~/.claude/skills
cp -r bina-elektrik-projesi ~/.claude/skills/
```

**Claude Code (Windows PowerShell):**

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills"
Copy-Item -Recurse -Force bina-elektrik-projesi "$env:USERPROFILE\.claude\skills\"
```

**claude.ai:** `python3 araclar/paketle.py` komutunu çalıştırın ve `cikti/paket/bina-elektrik-projesi.zip` dosyasını skill olarak yükleyin.

## Kullanım

### Claude ile

Kurduktan sonra ne istediğinizi yazmanız yeterli:

- *"3+1, 2 banyolu, 4 katlı, katta 2 daireli bina için elektrik projesi çiz."*
- *"Salon 28 m², mutfak 13 m² ve salonun yanında, balkon salondan çıksın; 3 yatak odası, 2 banyo, 4 kat."*
- *"Bu krokiden 5 katlı binanın elektrik projesini çıkar, bütün katlar aynı."* (kroki resmini ekleyin)

Kroki yoksa Claude önce kat planını tasarlayıp gösterir, siz onaylayınca elektrik projesine geçer.

### Komut satırından

```bash
S=bina-elektrik-projesi/scripts

# 1. Oda bilgisinden kat planı
python3 $S/kroki_tasarla.py --tip 3+1 --banyo 2 --kat 4 --daire 2 cikti/kroki

# 2. Ölçü ve geometri kontrolü
python3 $S/kroki_olcek.py dogrula cikti/kroki/bina.json cikti/bina_olculu.json cikti/dogrulama

# 3. Yerleşim ve hesaplar
python3 $S/bina_hesap_yerlesim.py cikti/bina_olculu.json cikti/hesap_plan.json cikti/hesap_raporu.md

# 4. AutoCAD dosyası
python3 $S/dxf_uret.py cikti/hesap_plan.json cikti/proje.dxf

# 5. Denetim, PDF ve pafta resimleri
python3 $S/kontrol_onizle.py cikti/proje.dxf cikti/hesap_plan.json cikti/onizleme --pdf cikti/bina_elektrik_projesi.pdf
```

Sık kullanılan tasarım seçenekleri:

| Seçenek | Anlamı |
| :--- | :--- |
| `--tip 3+1` | Daire tipi |
| `--banyo 2`, `--wc 1`, `--balkon 1` | Sayılar (`--balkon 0`: balkonsuz) |
| `--kat 4`, `--daire 2` | Toplam kat (zemin dahil) ve kattaki daire sayısı (en çok 4) |
| `--brut 130` | Dairenin brüt alanı (m²) |
| `--asansorsuz`, `--bodrum` | Asansör olmasın / bodrum olsun |
| `--tohum 7` | Farklı sayı, farklı plan |

Oda m²'leri, zeminde dükkân, çatıda küçük daire veya parsel ölçüsü için [`ornek_oda_listesi.json`](bina-elektrik-projesi/examples/ornek_oda_listesi.json) dosyasının biçimini kullanın; içindeki değerler uydurmadır.

Odaların yerini de söyleyebilirsiniz: mutfak salonun yanında (`"yaninda"`), salon ön cephede (`"cephe"`), yatak odası dipte (`"konum"`), balkon salondan çıksın (`"oda"`). Çıkan m² ile istenen m² yan yana yazılır; tutmayan ölçü ve karşılanamayan istek not olarak bildirilir.

Yamuk çekilmiş kroki fotoğrafı önce düzeltilir (`kroki_olcek.py duzelt`). Krokinin üzerinde ölçü yazıyorsa duvarlar o ölçülere oturtulur; çizimle tutmayan yazılar not olarak bildirilir. Asansörü dışarı taşan, dikdörtgen olmayan binalar da çizilir.

Krokiden başlama adımları ve bütün ayarlar [`SKILL.md`](bina-elektrik-projesi/SKILL.md) içindedir.

### Çıkan dosyalar

Hepsi `cikti/` klasörüne yazılır:

- `proje.dxf`: AutoCAD R2018 biçimi, kat planları 1:50
- `bina_elektrik_projesi.pdf`: bütün paftalar, gerçek kâğıt boyutunda
- `hesap_raporu.md` ve `malzeme_listesi.csv`
- `onizleme/`: pafta resimleri ve denetim raporu
- `kroki/`: tasarlanan kat planları

`cikti/`, `refs/` ve bütün resim, PDF ve çizim dosyaları `.gitignore` ile depo dışında tutulur; tek istisna `docs/` içindeki örnek görsellerdir.

## Klasörler

| Klasör | İçerik |
| :--- | :--- |
| `bina-elektrik-projesi/` | Skill: yönergeler, betikler, örnek girdiler, yönetmelik notları |
| `testler/` | Örnek binalar ve test betikleri |
| `araclar/` | Zip ve kurulum paketini üreten betik |
| `docs/` | README'deki örnek görseller |

## Testler

```bash
testler/hepsi.sh --sadece-denetim       # 42 örnek binayı üretir ve denetler
python3 testler/bozma_testi.py          # bilerek bozulan 66 örneği denetim yakalıyor mu (önce hepsi.sh çalışmalı)
python3 testler/foto_testi.py           # yamuk fotoğraf doğru düzeltiliyor mu
python3 testler/tasarim_tara.py 0 4     # tasarlanan 180 planın ilk çeyreği (sırayla 0, 1, 2, 3)
python3 testler/istek_testi.py          # verilen m² ve yerleşim istekleri planda tutuyor mu
```

## Sınırlar

- **Üretmediği belgeler:** imza, SMM belgesi, dilekçe, onaylı mimari proje, enerji müsaadesi ve kurum formları. Son paftadaki kontrol listesi bunların kimden alınacağını yazar.
- **Varsayımlar:** trafo ve şebeke bilgisi verilmezse kısa devre hesabı, parsel ölçüsü verilmezse vaziyet planı varsayımla yapılır ve paftada "VARSAYIM" yazar.
- **Resmî metinden teyit edilenler:** sorti sınırı, kesitler, priz sayısı ve akımı, kesici değerleri, daire talep gücü, gerilim düşümü, duy ve buat kuralları, yangın ihbar sınırları. Madde numarası ve Resmî Gazete bağlantısı [yönetmelik notlarında](bina-elektrik-projesi/references/yonetmelik_ve_hesap_esaslari.md#resmî-metinden-teyit-edilen-sınırlar).
- **Hâlâ mühendisin teyit etmesi gerekenler:** aydınlatma verim tablosu, kablo akım tablolarının bir kısmı, TS HD 60364'ün 32 A priz maddesinin Türkçe metni ve asansör standartlarının ayrıntıları.
- **Kat planı tasarımı:** imar durumu, emsal, yangın kaçışı ve engelli erişimi hesaplanmaz. Katlar farklıysa banyo ve mutfaklar alt alta gelmeyebilir.
- Yapay zekâ ile üretilmiş üç krokiyle denendi: düz çizim, defter sayfasına el çizimi ve katlanmış mimari pafta fotoğrafı görünümünde. Gerçek bir telefon fotoğrafıyla henüz denenmedi.

## Lisans

[MIT](LICENSE). Serbestçe kullanabilir, değiştirebilir ve paylaşabilirsiniz; lisans metnini koruyun.
