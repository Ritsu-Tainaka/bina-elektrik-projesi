---
name: bina-elektrik-projesi
description: Tek bir ev krokisinden, her kat için ayrı krokilerden ya da kroki hiç yoksa yalnızca oda bilgisinden (ör. "3+1, 2 banyo, 6 kat") tüm çok katlı binanın Türkiye mevzuatına göre elektrik tesisat projesini üretirken kullan. Krokisiz projede kat planını kendisi tasarlar. LED aydınlatma hesabı, kuvvetli ve zayıf akım, yangın ihbar, dört köşe kamera, asansör, topraklama, vaziyet planı, yükleme cetveli, kolon şemaları ve malzeme listesini AutoCAD R2018 (.dxf), çok sayfalı PDF ve PNG olarak verir.
dependencies: python>=3.10, ezdxf>=1.1.0, matplotlib>=3.6.0, numpy>=1.24.0, pillow>=10.0.0
---

# Bina Elektrik Projesi

İki başlangıç yolu var; ikisi de aynı `bina.json` biçiminde birleşir:
- **Kroki var:** 1A adımından başla.
- **Kroki yok:** 1B adımından başla; planı `kroki_tasarla.py` oda bilgisinden çizer.

Sıra: **kurulum ve parametreler, kroki ölçümü ya da tasarımı, doğrulama, yerleşim ve hesap, DXF üretimi, 26 maddelik denetim ve görsel inceleme**. Her adımın çıktısına (özellikle `dogrulama_*.png` ve `pafta_*.png`) bakmadan sonrakine geçme.

## Başlamadan Önce Öğrenilecekler (İlk Kural)

Kullanıcı yalnızca tek bir ev krokisi paylaştıysa, hiç kroki vermediyse veya bina detayları eksikse çizime başlamadan şu bilgileri sor (söylenmeyen teknik değerler için makul varsayılanı seçip açıkça belirt):

0. **Kroki yoksa oda bilgisi (zorunlu):** Daire tipi (ör. `3+1`), banyo ve WC sayısı, balkon isteyip istemediği, varsa oda m²'leri veya dairenin brüt alanı; kat sayısı ve kattaki daire sayısı; zeminde dükkân, çatıda daha küçük daire/teras isteniyor mu; arsanın eni ve boyu biliniyor mu. Kullanıcı yalnızca oda sayısını yazdıysa kalanını varsayılanla tamamla ve neyi varsaydığını söyle.
1. **Kat Kurgusu (Zorunlu soru):** *"Tüm katlar bu krokiyle aynı mı (`her_kat_ayni: true`), yoksa zemin kat, normal katlar veya çatı katı için ayrı krokileriniz var mı?"*
   - Her kat için ayrı kroki verilirse `her_kat_ayni: false` ve açık `katlar` listesi kullanılır.
   - "Her kat aynı" denirse `her_kat_ayni: true` ve `varsayilan_sablon_id` kullanılır.
2. **Bina Yapısı:** Toplam normal kat sayısı (varsayılan `4`), kat başına bağımsız bölüm sayısı (`1`–`4`; varsayılan `2`), bodrum kat var mı (`true`), asansör var mı (`true`, varsayılan `7500 W`), hidrofor gücü (`2200 W`).
3. **Çekirdek (sorulmazsa şematik çizilir):** Merdiven, asansör, elektrik şaftı ve bina girişi krokide görünüyor mu? Görünüyorsa yerlerini `cekirdek` alanına gir. Görünmüyorsa kullanıcıya, çekirdeğin **şematik** çizileceğini ve uygulamaya verilemeyeceğini söyle.
4. **Şebeke Verisi (kısa devre için):** Trafo gücü, uzaklığı, ağ kablosu ve TT/TN sistemi biliniyor mu? Bilinmiyorsa varsayım kullanılır; bunu teslimde açıkça belirt.
5. **Saha ve Antet Bilgileri:** Proje adı, adres/ada/parsel, şebeke kofra mesafesi (varsayılan `12 m`), toprak özdirenci (varsayılan `100 Ω·m`), varsa krokideki en az bir gerçek duvar ölçüsü (`cm`).
6. **Vaziyet (isteğe bağlı):** Parsel eni/boyu, yolun hangi cephede olduğu, yol adı, ada/parsel, kuzey yönü. Verilmezse vaziyet planı varsayılan çekme mesafeleriyle ve "VARSAYIM" yazısıyla çizilir.
7. **İstenen evrak:** Ödev ya da ruhsat dosyasıysa hangi evrakların istendiğini sor. Skill dilekçe, SMM belgesi, taahhütname ve kurum formu üretmez; bunları kontrol listesine yazar.

## Çıktı Formatı ve Kapsam

- **Ana CAD çıktısı:** AutoCAD R2018 (`.dxf`, `AC1032`, UTF-8 Türkçe karakter destekli, `1 birim = 1 cm`, 16 özel katman, 38 sembol bloğu, Model Space + her pafta için gerçek 1:50 ölçekli A1/A0 Paper Space `Layout` sekmesi). AutoCAD, BricsCAD ve LibreCAD ile doğrudan kayıpsız açılır.
- **Ek çıktılar:** Gerçek kâğıt boyutunda çok sayfalı `bina_elektrik_projesi.pdf` (%100 basılınca 1:50), her pafta için `pafta_1.png`..`pafta_N.png`, `hesap_raporu.md`, `malzeme_listesi.csv` ve `denetim_raporu.json`. Krokisiz projede ayrıca `kroki_<kat>.png`.
- **Dahil edilen sistemler:**
  - Kuvvetli akım: LED aydınlatma (oda oda lümen hesabı), genel priz, müstakil cihaz linyeleri
  - Ortak alan: `MP`, hidrofor, sensörlü ve `EXIT` acil aydınlatma
  - Asansör: kolon hattı, `AP` pano şeması, kuyu ve kabin devreleri, interkom, yangın sinyali
  - Zayıf akım: zil, görüntülü diafon, TV/uydu, RJ45 data; `%20` yedek kapasite
  - Yangın ihbar: adresli panel (`YAP`), her katta siren, buton ve dedektör, daire içlerinde duman (`YD`) ve mutfakta ısı (`ID`) dedektörü
  - Kamera: binanın dört dış köşesi (`K1–K4`) + giriş (`K5`), kayıt cihazı (`NVR`), CAT6 PoE hatları
  - Temel topraklama (`30×3,5 mm` şerit, çubuklar, `AEB`), kısa devre ve dolaylı dokunma hesabı, parafudr (SPD)
  - Vaziyet planı, malzeme listesi (metraj) ve proje dosyası kontrol listesi

## 0. Kurulum ve Skill Dosyalarını Hazırlama

Bu `SKILL.md` dosyasının bulunduğu skill klasörü (`<SKILL_DIZINI>`) şu paketlenmiş dosyaları içerir:
- `./scripts/kroki_tasarla.py`
- `./scripts/kroki_olcek.py`
- `./scripts/bina_hesap_yerlesim.py`
- `./scripts/aydinlatma_metraj.py` (hesap betiği kullanır, tek başına çalıştırılmaz)
- `./scripts/dxf_uret.py`
- `./scripts/kontrol_onizle.py`
- `./examples/ornek_bina_her_kat_ayni.json`
- `./examples/ornek_bina_farkli_katlar.json`
- `./examples/ornek_bina_cekirdekli.json`
- `./examples/ornek_oda_listesi.json`
- `./references/yonetmelik_ve_hesap_esaslari.md`

1. Çalışma klasöründe `refs/` ve `cikti/` dizinlerini aç. Kullanıcının kroki resimlerini `refs/` içine kopyala.
2. Betikleri doğrudan `<SKILL_DIZINI>/scripts/<betik>.py` yolundan çalıştır (veya istersen çalışma dizininde `scripts/`, `examples/`, `references/` klasörleri açıp kopyala). Yalnızca bu dosyalar yerel dosya sisteminde yoksa ve ortamda `get_skill_resources` aracı bulunuyorsa, `name: "bina-elektrik-projesi"` ile indirip kaydet.
3. Gerekli Python paketlerini kur (kurulu değilse):
   ```bash
   pip install ezdxf matplotlib numpy pillow
   ```
   (Windows'ta Türkçe karakter hatası çıkarsa komutlardan önce `set PYTHONUTF8=1` veya PowerShell'de `$env:PYTHONUTF8=1` ayarla.)
4. Teknik kural veya yönetmelik sınırlarını kontrol etmen gerekirse önce `./references/yonetmelik_ve_hesap_esaslari.md` dosyasını oku.

## 1A. Kroki Varsa: Ölçüm ve `bina.json` Hazırlama

Görsel kroki verildiyse **göz kararı koordinat tahmin etme**:

0. **Kroki fotoğrafsa** (telefonla çekilmiş, yamuk, dönük ya da defter sayfası) önce düzelt. Planın DIŞ dikdörtgeninin dört köşesini fotoğraftan oku (sol üst, sağ üst, sağ alt, sol alt; dışa taşan balkon ve asansör hariç) ve gerçek toplam en-boyunu ver:
   ```bash
   python3 scripts/kroki_olcek.py duzelt refs/foto.jpg refs/kroki.png --koseler 445,361 1737,286 1852,1438 492,1547 --en 10 --boy 9
   ```
   Köşeleri fotoğrafın **gerçek piksel boyutunda** ver: sana gösterilen resim küçültülmüş olabilir, önce `Image.open(...).size` ile karşılaştırıp ölçekle. Toplam ölçü yazmıyorsa oda ölçülerini topla. Bundan sonra `kroki_resmi` olarak düzeltilmiş `refs/kroki.png` dosyasını kullan. Düzeltilmiş resimde duvarlar yatay ve dikey değilse köşeleri yeniden oku.
1. Her kroki resmi için piksel koordinat ızgarası üret:
   ```bash
   python3 scripts/kroki_olcek.py izgara refs/kroki.png cikti/izgara.png --adim 100
   ```
2. `cikti/izgara.png` görselini açıp her odanın `[x0, y0, x1, y1]` köşe piksellerini, kapıları (`duvar`, `merkez_px`, `genislik_px`, `mentese`), pencereleri oku. Oda köşesi olarak **duvarın ortasını** al; komşu odalar aynı çizgiyi paylaşsın.
   - **Kapının odası**, kanadın AÇILDIĞI odadır: salona açılan balkon kapısını `"oda": "salon"` diye gir, balkon onu kendiliğinden tanır. Aynı odaya birden çok kapı girilebilir; hole açılan kapı listede önce gelsin (anahtar onun yanına konur). `mentese`: yatay duvarda `"sol"`/`"sag"` olduğu gibi; düşey duvarda `"sol"` alt uç, `"sag"` üst uçtur.
   - **Ölçü yazıyorsa** (oda içinde "5,60 × 4,40" gibi): `birim: "piksel"` ile her odaya yazan ölçüyü `yazili_cm: [en, boy]` olarak gir. Yazanı düzeltme, yuvarlama, atlama; tutmayanı betik ayıklar. Çekirdek için `cekirdek.yazili_cm: {"kutu": [en, boy], "asansor": [en, boy]}`. `referans_olcu` gerekmez.
   - **Ölçü yazmıyorsa** bilinen bir duvarı ya da ölçek çubuğunu ver: `referans_olcu: {"p1": [x1,y1], "p2": [x2,y2], "gercek_cm": 560}`.
   - **Yapay zekâ ile çizilmiş krokiler** (Nano Banana vb.): yazılar çoğu zaman çizimle ve birbiriyle tutmaz. `yazili_cm` kullan, konsoldaki "yazan → planda" tablosunu ve tutmayan ölçüleri kullanıcıya aynen göster. Mimari tuhaflıkları (ör. WC'ye yalnız yatak odasından girilmesi) düzeltme, söyle.
3. `examples/ornek_bina_her_kat_ayni.json` ("her kat aynı") veya `examples/ornek_bina_farkli_katlar.json` ("her kat ayrı kroki") veya `examples/ornek_bina_cekirdekli.json` (merdiven, asansör ve şaft krokide) şablonunu temel alarak `bina.json` dosyasını oluştur:
   - `kroki_sablonlari` içine her benzersiz kat/daire krokisini ekle (`bolum_turu`: `"konut"`, `"dukkan"` veya `"ortak"`).
   - Desteklenen oda tipleri: `salon`, `oturma`, `mutfak`, `ebeveyn_yatak`, `yatak`, `antre`, `koridor`, `banyo`, `wc`, `balkon`, `dukkan`, `depo`.
   - Müstakil cihazlar (`ozel_cihazlar`): `camasir_makinesi`, `bulasik_makinesi`, `firin`, `ankastre_set`, `klima`, `kombi`, `termosifon`, `kurutma_makinesi`.
   - `her_kat_ayni: false` ise her farklı kat grubunu `katlar` listesinde (`kat_id`, `kat_no`, `kat_adi`, `kat_tipi`, `sablon_id`, `kat_basina_birim`, `tekrar_kat_sayisi`) veya aynı katta farklı krokiler için `birimler` dizisiyle tanımla.
   - **Çekirdek:** `cekirdek: {"kutu", "merdiven", "saft", "asansor", "hidrofor", "bina_girisi", "pencereler"}`. İlk ikisi zorunlu. `kutu` yalnızca sahanlık ve merdiven evini kapsar, **bina dışındaki boşluğu içine alma**; asansör bu kutunun dışına bitişikse kendi yerine gir, betik ortak duvara oturtur ve kapısını çizer. `merdiven` yalnız basamakların olduğu alandır; basamak yönü ters çıkarsa `"merdiven_yon": "dikey"` / `"yatay"` yaz. Asansör kutunun içindeyse kapısının yönünü `asansor_kapi: {"duvar", "merkez_px", "genislik_px"}` ile gir (kuyunun hangi duvarında olduğu); önüne pano konmaz. Krokide şaft yoksa `saft` alanını yazma: betik yer seçer ve "varsayım" diye işaretler. Hepsi odalarla aynı birimde (cm veya piksel) `[x0, y0, x1, y1]`; `bina_girisi` kapı gibi (`duvar`, `merkez_cm`/`merkez_px`, `genislik_cm`/`genislik_px`); normal kat krokisinde bina girişi görünmez, yerini kullanıcıya sor ya da varsayım olduğunu söyle. Daire giriş kapısı çekirdek kutusuna açılmalı.
   - **Tüm kat krokisi:** Krokide katın bütün daireleri görünüyorsa her daireyi kendi gerçek koordinatıyla ayrı şablon yap, katta `yerlesim: "kroki"` ve `birimler` listesi kullan (en çok 8 daire). Daireler aynalanmaz, krokideki yerlerine çizilir. Hepsine aynı `kroki_resmi` ver; çekirdeği yalnız birine yaz. `yazili_cm` girilen daireler ortak ölçekle birlikte oturtulur.
   - **Tek daire krokisi:** Daireler çekirdeğin çevresine aynalanarak dizilir. 3–4 dairede pencere komşu duvara gelirse betik uyarır; o zaman tüm kat krokisi iste.
   - **`bina_yapisi` isteğe bağlı alanlar:** `sebeke` (`sistem` TT/TN, `trafo_kva`, `trafo_uk_yuzde`, `trafo_mesafe_m`, `ag_kablo_mm2`, `ag_kablo_malzeme`, `isletme_topragi_ohm`) ve `dis_yildirimlik` (`true` ise Tip 1+2 parafudr), `kat_yuksekligi_m` (`3.0`), `net_kat_yuksekligi_m` (aydınlatma hesabı için), `led_lm_w` (armatür verimi, varsayılan `120 lm/W`), `yangin_algilama` (`"tam"`: daire içlerinde de dedektör, `"ortak"`: yalnız ortak alan).
   - **Oda için isteğe bağlı `lux`:** o odanın aydınlık hedefini değiştirir (ör. `"lux": 400`).
   - **`vaziyet` (isteğe bağlı, en üst düzeyde):** `parsel_en_m`, `parsel_boy_m`, `bina_konum_m` (`[x, y]`, verilmezse ortalanır), `yol` (`alt`/`ust`/`sol`/`sag`), `yol_adi`, `ada_parsel`, `kuzey_derece`.
   - **Balkon:** Krokide nerede ise oraya gir. Binanın dışına bakan kenarları kendiliğinden korkuluk olarak çizilir.
4. Ölçekleme ve geometrik doğrulamayı çalıştır:
   ```bash
   python3 scripts/kroki_olcek.py dogrula bina.json cikti/bina_olculu.json cikti/dogrulama
   ```
5. `cikti/dogrulama/dogrulama_<sablon_id>.png` görsellerini **mutlaka aç ve incele**. Odalar kaymış, üst üste binmiş, kapısı eksik ya da çekirdek yanlış yerdeyse `bina.json` dosyasını düzeltip yeniden çalıştır.

## 1B. Kroki Yoksa: Oda Bilgisinden Kroki Tasarlama

1. Kısa yol, yalnızca oda sayısıyla:
   ```bash
   python3 scripts/kroki_tasarla.py --tip 3+1 --banyo 2 --kat 3 --daire 2 cikti/kroki
   ```
   Diğer seçenekler: `--wc 1`, `--balkon 2` (`0`: balkonsuz), `--brut 130`, `--asansorsuz`, `--bodrum`, `--tohum 7`.
2. Oda m²'leri, odaların yeri, dükkân, çatı katı veya parsel verildiyse bir `istek.json` yaz (biçim için `examples/ornek_oda_listesi.json`):
   ```bash
   python3 scripts/kroki_tasarla.py istek.json cikti/kroki
   ```
   - **Örnek dosyadan yalnızca biçimi al, değerleri alma.** `examples/` ve `testler/` içindeki m², adres, kat sayısı ve parsel ölçüleri uydurmadır; kullanıcının projesine taşıma. İstek dosyasına yalnızca **kullanıcının söylediklerini** yaz. m²'si söylenmeyen odada `alan_m2` yazma; betik uygun ölçüyü kendisi seçer. `zemin`, `cati`, `vaziyet` alanlarını da ancak kullanıcı istediyse koy.
   - `daire`: ya `{"tip": "3+1", "banyo": 2, "wc": 1, "balkon": 1, "kiler": 0, "brut_m2": 130}` ya da `{"odalar": [{"tip", "ad", "alan_m2" veya "en_cm"+"boy_cm", "adet", "lux", "ozel_cihazlar", "yaninda", "cephe", "konum"}]}`. Hol kendiliğinden eklenir.
   - **Yerleşim istekleri:** Kullanıcı odaların nerede olacağını söylerse o odaya yaz:

     | Kullanıcı der ki | Yazılacak |
     | :--- | :--- |
     | "mutfak salonun yanında olsun" | mutfağa `"yaninda": "salon"` (oda adı da olur, birden çoksa liste) |
     | "salon yola / ön cepheye baksın", "yataklar arkada olsun" | `"cephe": "on"` / `"cephe": "arka"` (ön: bina girişinin olduğu cephe; 3–4 dairede dış cephe) |
     | "mutfak daire kapısına yakın", "yatak odası dipte olsun" | `"konum": "giris"` / `"konum": "uc"` |
     | "balkon salondan çıksın" | balkona `"oda": "salon"` |

     Bunların dışındaki istekleri (L salon, açık mutfak, odaların kesin eni ve boyu) betik uygulayamaz. Kullanıcı planı tam ölçüleriyle tarif ettiyse 1A'daki gibi `bina.json` dosyasını koordinatlarla kendin yaz.
   - `zemin`: `{"tip": "dukkan"}` veya ayrı daire. `cati`: ayrı daire ya da `"ara"` (ara katla aynı). Yazılmazsa üç kattan itibaren çatı bir oda eksik ve mümkünse teraslı olur.
   - `katlar_ayni: true` bütün katları aynı yapar. `azami_en_m` / `azami_boy_m` arsaya göre sınır koyar.
   - `proje_bilgileri`, `bina_yapisi` ve `vaziyet` alanları 1A'dakiyle aynıdır.
3. Betiğin kuralları: salon, mutfak ve yatak odaları cepheye bakar; ıslak hacimler daire içinde bitişik gruplanır; çekirdek her katta aynı yerdedir. Katlar farklıysa banyo ve mutfaklar alt alta gelmeyebilir (`katlar_ayni: true` ile gelir); betik bunu not olarak yazar. **Balkon iç mekân gibi iki odanın arasına konmaz:** salonun, mutfağın, oturma odasının ya da yatak odasının önünde, cephe boyunca durur, o odadan çıkılır ve dış kenarı korkuluktur. Teraslı katta terası balkonun yerine sayar.
4. **`cikti/kroki/kroki_*.png` görsellerini aç, kendin incele ve kullanıcıya göster; "bu planla devam edeyim mi?" diye onay al.** Konsolda her odanın çıkan m²'si ile `(istenen …)` değeri yan yana yazar; farkları ve `NOT:` satırlarını (tutmayan m², karşılanamayan istek) kullanıcıya açıkça söyle. Beğenmezse `--tohum` değerini değiştir (farklı sayı farklı plan verir) veya oda listesini düzelt.
   - Aynı proje adı, adres ve oda bilgisi aynı planı verir; proje adı/adresi değişince plan da değişir.
5. Onaydan sonra `cikti/kroki/bina.json` dosyasını doğrulamadan geçir, sonra 2. adıma geç:
   ```bash
   python3 scripts/kroki_olcek.py dogrula cikti/kroki/bina.json cikti/bina_olculu.json cikti/dogrulama
   ```

> Tasarlanan plan **ön tasarımdır**; mimari ve statik proje, imar durumu, yangın kaçışı ve engelli erişimi yerine geçmez. Bunu teslimde söyle.

## 2. Yerleşim ve Mühendislik Hesapları

```bash
python3 scripts/bina_hesap_yerlesim.py cikti/bina_olculu.json cikti/hesap_plan.json cikti/hesap_raporu.md
```

Betik otomatik olarak:
- Her oda için LED armatür sayısını ve gücünü lümen yöntemiyle hesaplar; sonuç hesap raporunda ve cetvel paftasında görünür.
- Yangın ihbar çevrimini, dört dış köşe kamerasını, kayıt cihazını, asansör interkomunu ve hatlarını yerleştirir.
- Çizilen sembol ve hat boylarından malzeme listesini çıkarır (`malzeme_listesi.csv`; kablo ve boruda `%10` fire payı).
- Her şablon için `DT`/`ZAK` panolarını, armatürleri (komütatör/normal/etanş), kapı kolu tarafı anahtarlarını (banyo ve WC'de dışarıda, uzun koridor ve ebeveyn odasında vaviyen), temiz duvar prizlerini, müstakil cihaz prizlerini ve zayıf akım elemanlarını (`ZIL_BUTONU`, `DIAFON_UNITE`, `PRIZ_TV`, `PRIZ_DATA`) yerleştirir.
- Linyeleri `0°/90°` dik açılı kanallardan geçirir ve yönetmelik sorti sınırlarına (aydınlatma `≤ 9`, genel priz `≤ 7`) göre böler. Boylar ve `%e`, **çizilen hattan** ölçülür.
- Konutta çamaşır, bulaşık ve fırın/ocak müstakil linyeleri unutulmuşsa kendisi ekler ve uyarı yazar.
- Çekirdeği krokiden okur; yoksa şematik üretir. Panolar kapı, merdiven, asansör ve şaft önüne konmaz; hatlar asansör kuyusundan geçirilmez.
- Temel topraklama planını bodrum olmasa da üretir; zemin girişe `ASP`, `MP`, `TT/TV` ve dış diafon panelini yerleştirir.
- Kablo ve kesicileri `Ib ≤ In ≤ Iz` ile seçer, EİTY Çizelge-13 ve 16 A priz sınırını aşmaz, kolon kesicisini en az `10 kA` alır; I"k3, I"k1min, Lmax ve TT/TN dolaylı dokunma değerlerini hesaplar.
- Konutta oda başına asgari priz sayısını (Md. 52/c-viii) sağlar; kullanıcı daha az isterse yükseltip not yazar.
- EİTY Madde 22 (`> 5 kW` talep gücünde 3 faz daire), Madde 57 (daire en az `3 kW`, işyerinde aydınlatma `%100` ve prizin ilk 10 kVA'sı `%100`, kalanı `%50`; daire sayısına göre bina eşzamanlılık katsayısı), `R-S-T` faz dengesi, gerilim düşümü (`%e ≤ 1,5%` daire, `≤ 3,0%` motor) otomatik kesit büyütme ve temel topraklama (`R_t ≤ 5,0 Ω`) hesaplarını yapar.

## 3. AutoCAD R2018 DXF Üretimi

```bash
python3 scripts/dxf_uret.py cikti/hesap_plan.json cikti/proje.dxf
```

Konsoldaki `UYARI:` satırlarını oku; hepsi kapakta "Dikkat edilecekler" bölümüne de yazılır.

Üretilen paftalar (dinamik; 1:50 plan A1'e sığmazsa A0 kullanılır):
- **Pafta 1:** Proje Kapağı, Bina Özeti, Sembol Lejantı ve Yönetmelik Notları
- **Pafta 2:** Vaziyet Planı (parsel, yol, kofre, telekom girişi, kamera görüş alanları; kendi ölçeğinde)
- **Pafta 3:** Temel Topraklama Planı (bodrum varsa bodrum tesisatıyla birlikte)
- **Her benzersiz kat grubu için 2 pafta:** Kuvvetli Akım Planı + Zayıf Akım, Yangın İhbar ve Kamera Planı
- **Cetveller:** `DT`, `MP`, `ASP` yükleme, LED aydınlatma hesabı, faz dengesi, gerilim düşümü, kısa devre ve topraklama tabloları
- **Kuvvetli Akım Kolon Şeması:** her daireye ayrı kolon ve sayaç; kalabalık binada birden çok pafta
- **Zayıf Akım, Yangın ve Kamera Kolon Şeması**
- **Asansör Paftası:** kuyu kesiti, `AP` tek hat şeması, kablo listesi (asansör varsa)
- **Malzeme Listesi ve Dosya Kontrol Listesi**

Aynı klasörde her paftanın Model Space koordinatlarını tutan `cikti/proje_paftalar.json` dosyası da üretilir.

## 4. 26 Maddelik Denetim ve Görsel Doğrulama

```bash
python3 scripts/kontrol_onizle.py cikti/proje.dxf cikti/hesap_plan.json cikti/onizleme --pdf cikti/bina_elektrik_projesi.pdf
```

Hızlı deneme için `--sadece-denetim` ekle (PNG/PDF üretmez). Bir madde kalırsa betik `1` koduyla çıkar.

1. Konsolda **`26/26 GEÇTİ`** gör. Denetim, sembol yerlerini ve hat boylarını hesap dosyasından değil **DXF'in kendisinden** okur:
   - **Dosya ve pafta:** DXF bütünlüğü, gerçek 1:50, yazı boyu, yazı çakışması ve taşması, zorunlu paftalar
   - **Çizim:** kapı/pencere/merdiven önü, anahtar ve zilin kapı kolu tarafında olması, ıslak hacim, pano yerleri, her sembolün şafta kadar kesintisiz bağlı olması, sembol çakışması ve etiketler, asansör kuyusu, her daireye ayrı kolon ve sayaç
   - **Hesap:** çizilen boyla `%e`, sorti/kesit/priz sayısı/müstakil linye, `Ib ≤ In ≤ Iz` ve Çizelge-13, talep gücü, faz sayısı ve denge, KAKŞ, kısa devre, `Rt ≤ 5 Ω`, çizilen armatürle aydınlık hedefi
   - **Ek sistemler:** dört köşede kamera ve hattı, yangın paneli/siren/buton/dedektör, kolon şemalarında kutuların doğru katta olması ve hatların ulaşması, asansör tesisatı, malzeme listesinin çizimle aynı olması
   - **`26/26` projenin onaya hazır olduğunu göstermez.** Konsoldaki "Elle doğrulanacaklar" listesini kullanıcıya aynen ilet.
2. `cikti/onizleme/pafta_1.png` .. `pafta_N.png` görsellerini **tek tek açıp kontrol et**:
   - Türkçe karakterler (`ğ, ü, ş, ı, İ, ö, ç`) düzgün görünüyor mu?
   - Kırmızı (`PRIZ`), yeşil (`AYDINLATMA`), mavi (`ZAYIF_AKIM`) hatlar dik açılı ve okunaklı mı?
   - Aynalanmış dairelerde yazılar düz okunuyor mu?
   - Tablolar ve kolon şeması hücre dışına taşmadan okunuyor mu?
3. Herhangi bir hata veya görsel çakışma varsa kaynak JSON'u veya ilgili betiği düzeltip **3. ve 4. adımları tekrarla**.

## 5. Teslim ve Yasal Uyarı

Kullanıcıya şu dosyaları ve `hesap_raporu.md` içindeki temel değerleri (`ASP` talep gücü, ana kesici, ana kablo kesiti, faz dengesizliği, en kritik `%e`, `R_t` topraklama direnci, I"k3 değeri, `26/26` denetim sonucu ve elle doğrulanacaklar listesi) özetleyerek teslim et:
- `cikti/proje.dxf` (AutoCAD R2018 — `.dwg` istenirse AutoCAD/ODA File Converter içinde "Farklı Kaydet -> DWG" ile kayıpsız çevrilebilir)
- `cikti/bina_elektrik_projesi.pdf`
- `cikti/hesap_raporu.md`
- `cikti/malzeme_listesi.csv`
- Krokisiz projede `cikti/kroki/kroki_*.png`
- `cikti/onizleme/denetim_raporu.json`

> **Önemli:** Üretilen dosyalar taslak ve ön proje niteliğindedir. Resmî kurum (EMO mesleki denetim, belediye, yapı denetim ve elektrik dağıtım şirketi) onayından önce güncel yerel şartnamelerle doğrulanmalı ve SMM belgeli yetkili elektrik mühendisi tarafından imzalanmalıdır. İmza, dilekçe, SMM belgesi ve kurum formları bu skill'in çıktısı değildir; son paftadaki **Proje Dosyası Kontrol Listesi** hangisinin kimden alınacağını gösterir.

## Sık Yapılan Hatalar

| Belirti | Sebep ve Çözüm |
| :--- | :--- |
| Odalar iç içe geçti hatası | `bina.json` içinde ortak duvar koordinatları `> 5 cm` taşmış; `dogrulama_*.png` üzerinden düzelt |
| Piksel modunda çizim ters döndü | `birim: "piksel"` iken `merkez_cm` yerine `merkez_px` kullan, `kroki_olcek.py` Y eksenini otomatik çevirir |
| Simetrik dairede yazılar ters okunuyor | `TEXT` öğelerine negatif ölçek verme; `bina_hesap_yerlesim.py` sadece koordinatı ve açıyı aynalar |
| `denetim_raporu.json` `%e > %1,5` verdi | Kofra mesafesi veya daire talep gücü çok yüksek; `bina_yapisi` kesit aralığını veya pano konumunu kontrol et |
| Banyo/WC anahtarı içeride uyarısı | İlgili oda `tip` değerini `"banyo"` veya `"wc"` olarak işaretle; betik anahtarı dış yüzeye alır |
| Pafta metinleri çakışıyor | Çok küçük odada `ad` alanını kısalt |
| Çekirdek "ŞEMATİKTİR" yazıyor | Krokiden `cekirdek` alanını gir; kroki yoksa kullanıcıdan kat planı iste |
| "daire kapısı merdivene açılıyor" veya "penceresi … duvarına geliyor" uyarısı | Tek daire krokisi aynalanınca kat planına uymuyor; daireleri `yerlesim: "kroki"` ile ayrı ver |
| "bu oda listesi verilen ölçülere sığmadı" | Oda m²'lerini küçült, `azami_en_m` değerini büyüt veya oda sayısını azalt |
| "krokide … yazıyor ama çizim … gösteriyor" notu | Krokideki yazı yanlış; kullanıcıya söyle. Gerçek ölçüyü verirse `yazili_cm` değerini düzelt |
| "çekirdek duvarında … yer bulunamadı" | `merdiven` kutusuna sahanlık da girmiş olabilir; yalnız basamakları kapsat. Yine sığmıyorsa elektrik odası gerekir |
| "bilinmeyen alan" hatası | İstek dosyasında alan adı yanlış yazılmış (ör. `alan` yerine `alan_m2`); hatadaki listeden düzelt |
| "isteği bu düzende karşılanamadı" notu | İstekler birbiriyle çelişiyor ya da sığmıyor; `--tohum` değiştir veya bir isteği kaldırıp kullanıcıya sor |
| "Çatı katı geri çekilmedi" notu | Çatıya teras için yer kalmadı; `cati` alanına daha az odalı daire yaz |
| Aydınlatma hedefi maddesi kaldı | `lux` çok yüksek ya da `led_lm_w` düşük; kullanılacak armatürün katalog değerini gir |
| Bina parsele sığmıyor hatası | `vaziyet` ölçülerini veya `azami_en_m`/`azami_boy_m` değerini düzelt |
| ASP kısa devre maddesi kaldı | Trafo uzak veya ağ kablosu ince girilmiş; `sebeke` değerlerini dağıtım şirketinden doğrula |
