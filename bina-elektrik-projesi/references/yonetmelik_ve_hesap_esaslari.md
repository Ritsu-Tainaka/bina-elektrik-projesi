# Elektrik İç Tesisat Yönetmeliği ve Proje Hesap Esasları (Referans)

Bu doküman, `bina-elektrik-projesi` skill'inin Python hesap ve çizim betiklerinde kodlanan tüm teknik kuralların ve resmî mevzuat sınırlarının özetidir.

> **Önemli Uyarı:** Üretilen dosyalar taslak ve mühendislik ön proje niteliğindedir. Resmî kurum (belediye, yapı denetim, EMO mesleki denetim ve elektrik dağıtım şirketi) onayına sunulacak projeler güncel yönetmeliklerle doğrulanmalı ve SMM belgeli yetkili elektrik / elektrik-elektronik mühendisi tarafından imzalanmalıdır.

---

## 1. Dayanak Mevzuat ve Standartlar

- **Elektrik İç Tesisleri Yönetmeliği (EİTY)** (RG: 04.11.1984 / 18565 ve değişiklikleri; özellikle Madde 18, 22, 26, 27, 52, 53, 57, 58, 69; son değişiklik RG 12.01.2020 / 31006: Md. 7, 19, 24 ve 69). Madde madde teyit için aşağıdaki tabloya bak
- **Elektrik İç Tesisleri Proje Hazırlama Yönetmeliği** (RG: 03.12.2003 / 25305) — TN'de I"k1min, Lmax ve Zs; TT'de Ra ve I"k1 istenir
- **Elektrik Tesislerinde Topraklamalar Yönetmeliği** (RG: 21.08.2001 / 24500)
- **EMO Elektrik Projesi Kontrol Formu** (54 maddelik mesleki denetim esasları)
- **TEDAŞ Kablo Bacası, Enerji Odası ve Elektrik Sayaç Panosu Usul ve Esasları**
- **Binaların Yangından Korunması Hakkında Yönetmelik** (2007/12937; acil aydınlatma, yönlendirme ve yangın algılama). Yerine geçecek yönetmelik [RG 27.11.2026 / 33443](https://www.resmigazete.gov.tr/eskiler/2026/11/20261127-21.pdf)'te yayımlandı, **01.01.2028**'de yürürlüğe girer (Md. 147). Bu tarihten önce ruhsata başvurulmuş yapıda, istenirse eskisi uygulanır (Geçici Md. 4)
- **TS HD 60364 Serisi**, **TS EN 60617** (semboller), **TS EN 12464-1** (aydınlatma), **TS EN 62305** (yıldırımdan korunma)

### Resmî metinden teyit edilen sınırlar

Yürürlükteki birleştirilmiş metin ([mevzuat.gov.tr](https://www.mevzuat.gov.tr/MevzuatMetin/yonetmelik/7.5.10391%20metin.doc)) ile Resmî Gazete asılları karşılaştırıldı (Aralık 2026). "Değişiklik" sütunu, bugünkü hükmü getiren Resmî Gazete'dir.

| Konu | Hüküm | Madde | Değişiklik |
| :--- | :--- | :--- | :--- |
| Sorti sınırı | Tek fazlı linyede en çok **9 aydınlatma** / **7 priz** sortisi; konutta en az 2 aydınlatma linyesi | 52/d-xi, xiii | [22479](https://www.resmigazete.gov.tr/arsiv/22479.pdf) |
| Kesit | Aydınlatma sortisi ≥1,5, linyesi ≥2,5; priz ≥2,5; kolon ≥4; yapı bağlantı hattı ≥6 mm² Cu | 52/d-vii…x | [19068](https://www.resmigazete.gov.tr/arsiv/19068.pdf), 22479 |
| Kesici kısa devre dayanımı | Kolon hattı en az **10 kA**, linye en az 3 kA | 52/d-viii, x | 22479 |
| Priz akımı | Genel priz ≥10 A; belirli bir cihazın prizi ≥**16 A** | 52/c-i | [22798](https://www.resmigazete.gov.tr/arsiv/22798.pdf) |
| Priz–kesici uyumu | Kesici, hattın sınırı ile prizin anma akımından **küçük olanı** geçemez. 16 A kesici gecikmesiz ev tipi otomatik sigorta olmalı | 57/c.1 | [18565](https://www.resmigazete.gov.tr/arsiv/18565.pdf) |
| Priz sayısı | 20 m² üstü salon ve mutfak en az 2; odalar ve banyo en az 1 | 52/c-viii | [24254](https://www.resmigazete.gov.tr/arsiv/24254.pdf) |
| Müstakil linye | Çamaşır 2,5 kW, bulaşık 2,5 kW, fırın/ocak 2,0 kW | 52/c-viii | 24254 |
| Daire talep gücü | 8 kW'a kadar %60, kalanı %40; **en az 3 kW**. 1995 metnindeki 2 kW, 1996'da 3 kW'a çıkarıldı | 57/a.2 | 22479, sonra 22798 |
| Gerilim düşümü | Yapı bağlantı kutusundan tüketiciye: aydınlatma ve priz %1,5, motor %3 | 57/a.3 | 22479 |
| Üç faz | 5 kW üstü yük üç fazlı beslenir | 22 | 22479 |
| Duy | Anahtardan gelen faz **orta (iç) kontağa** bağlanır; duy yerinde dönmez; zorunlu olmadıkça lambadan lambaya geçilmez | 53/a.3, a.5, a.19 | 18565 |
| Buat | Ek yalnız buatta ve klemensle yapılır, boru içinde yapılmaz; buat erişilebilir kalır; anahtar ve priz ek yeri olarak kullanılmaz | 58/a.7, c.8; 52/b-viii, c-iv | 18565 |
| Kaçak akım | Yangın koruma yapı bağlantı kutusunda, hayat koruma sayaç kolon devresinde; metin **mA değeri vermez** | 18 | 22798 |
| Kofre | Yapıda tek sayaç varsa kofre tesis edilemez | 18 | 22798 |
| Haberleşme | Bina içi tesisat BTK teknik şartnamesine uyar | 69 | [30339](https://www.resmigazete.gov.tr/eskiler/2018/02/20180221-1.htm) ve [31006](https://www.resmigazete.gov.tr/eskiler/2020/01/20200112-2.htm) |

**Kesite göre en büyük kesici (Çizelge-13, A).** 1. grup: boru içinde tek damarlı iletken (linye). 2. grup: çok damarlı kablo (kolon).

| Kesit (mm²) | 1,5 | 2,5 | 4 | 6 | 10 | 16 | 25 | 35 | 50 | 70 | 95 | 120 |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| 1. grup | 16 | 20 | 25 | 35 | 50 | 63 | 80 | 100 | 125 | 160 | 200 | 250 |
| 2. grup | 20 | 25 | 35 | 50 | 63 | 80 | 100 | 125 | 160 | 224 | 250 | 300 |

**32 A kuralı.** EİTY'de yoktur; TS HD 60364-4-41, 411.3.3'ten gelir: 32 A'e kadar genel kullanım prizlerine 30 mA kaçak akım koruması. EİTY'de hüküm bulunmayan yerde TS ve EN standartları uygulanır (Md. 68). Skill daire ve müşterek panonun tamamını 30 mA arkasına aldığı için iki okumada da sağlanır. **Türkçe standart metni ücretli olduğundan aslından okunmadı;** değer standardın yayımlanan tanıtımından alındı.

### Hâlâ teyit edilmeyenler
Bunları projeyi imzalayacak mühendis kontrol eder:
- Aydınlatma hesabındaki `η` (verim) tablosu; seçilen armatürün kataloğuyla yenilenir.
- `Iz` tablolarının bir kısmı ve `0,72` gruplama katsayısı (bölüm 4). Seçilen kesiciler ayrıca Çizelge-13'le sınırlandığı için resmî metindeki üst sınır aşılmaz.
- TS HD 60364-4-41'in 32 A maddesinin Türkçe metni.
- TS EN 81-28 ve TS EN 81-73 ayrıntıları (asansör çağrı ve yangın sinyali).

---

## 2. Linye, Sorti ve Mahal Kuralları

| Devre / Linye Tipi | Kablo Kesiti | Koruma Elemanı | Maks. Sorti / Güç | Not |
| :--- | :--- | :--- | :--- | :--- |
| Aydınlatma linyesi | Linye **`3×2,5 mm²`**, sorti `3×1,5 mm²` Cu | `10 A` B tipi MCB | En fazla **9 sorti** | Md. 52/d ix ve xiii bentleri; dairede en az 2 aydınlatma linyesi. Güç, aşağıdaki aydınlatma hesabından gelir; hesap yapılmazsa en az `12 W/m²` alınır |
| Genel priz linyesi | `3×2,5 mm²` Cu | `16 A` B tipi MCB | En fazla **7 sorti** | Her genel priz sortisi `300 W` alınır (Md. 52/d-xii alt sınırı). 16 A kesiciye bağlı prizler `16 A` olmalı |
| Çamaşır makinesi | `3×2,5 mm²` Cu | `16 A` B tipi MCB | `1 sorti` (`2500 W`) | Müstakil (bağımsız) linye |
| Bulaşık makinesi | `3×2,5 mm²` Cu | `16 A` B tipi MCB | `1 sorti` (`2500 W`) | Müstakil (bağımsız) linye |
| Fırın | `3×2,5 mm²` Cu | `16 A` B tipi MCB | `1 sorti` (`2000 W`) | Müstakil (bağımsız) linye |
| Ankastre ocak + fırın | `3×4 mm²` Cu | `16 A` B tipi MCB | `1 sorti` (`3500 W`) | Kesici, 16 A'lik prizi aşamaz (Md. 57/c.1) |
| Klima | `3×2,5 mm²` Cu | `16 A` B tipi MCB | `1 sorti` (`2500 W`) | Müstakil (bağımsız) linye |
| Kombi | `3×2,5 mm²` Cu | `16 A` B tipi MCB | `1 sorti` (`1000 W`) | Müstakil (bağımsız) linye |
| Termosifon / Şofben | `3×2,5 mm²` Cu | `16 A` B tipi MCB | `1 sorti` (`3000 W`) | Islak hacimde IP44 koruma |
| Hidrofor motoru | `3×2,5` / `5×2,5 mm²` ve üstü (hesapla) | `C tipi` MCB / MKŞ | `1 sorti` (`2200 W` vb.) | EİTY Madde 26–27: `0,5–3 kW` ayrı hat, `>3 kW` 3 faz |
| Asansör beslemesi (`AP`) | En az **`5×6 mm²`** Cu | `C tipi` MCB / TMŞ | Motor gücüne göre | EMO Madde 45; kalkış (deveraj) akımı dikkate alınır, kuyu/makine dairesi ışık+priz hattı `MP`'den bağımsız etanş hat |

**Zorunlu üç müstakil linye (konut, Md. 52/c-viii):** çamaşır makinesi `2500 W`, bulaşık makinesi `2500 W`, fırın/ocak `2000 W`. **Kesme kapasitesi:** kolon kesicileri en az `10 kA`, linye kesicileri en az `3 kA` (Md. 52/d; skill linyede `6 kA` ve üstünü seçer).

**En az priz (konut, Md. 52/c-viii):** 20 m² üstü salon ve mutfakta 2, diğer odalarda ve banyoda 1. Kullanıcı daha az isterse betik yükseltir ve not yazar.

### Mahal Yerleşim ve Islak Hacim Kuralları
- **Islak hacimler (`banyo`, `wc`, `balkon`):** Zorunlu olarak `IP44/IP54` etanş armatür ve kapaklı etanş priz kullanılır.
- **Anahtar konumu:** Kapı açılış yönünün ters (kapı kolu) tarafında, kapı kasasından ~`20 cm` mesafede. **`banyo` ve `wc` anahtarları kapının DIŞINDA** (antre/koridor yüzeyinde) konumlandırılır.
- **Komütatör anahtar:** `≥ 20 m²` salonlarda veya çift devreli avize gruplarında kullanılır.
- **Vaviyen anahtar:** `> 4,5 m` uzunluğundaki koridorlarda (iki uçtan kontrol) veya ebeveyn yatak odalarında (kapı girişi + yatak başı) kullanılır.

### LED Aydınlatma Hesabı (lümen yöntemi)
$$\Phi = \frac{E \cdot A \cdot d}{\eta}, \qquad k = \frac{a \cdot b}{h\,(a+b)}$$
- `d = 1,25` (kirlenme), LED `120 lm/W`, armatür güçleri `9, 12, 18, 24, 36, 48, 60 W`. `h`: net kat yüksekliği eksi çalışma düzlemi (odalarda `0,85 m`, geçişlerde döşeme).
- Hedefler (lüks): salon/oturma `150`, mutfak `300`, yatak `100`, banyo `150`, WC/antre/koridor/sahanlık/kiler `100`, balkon `50`, dükkân `300`. Oda `lux` alanıyla değiştirilir.
- **Doğrulama notu:** Hedefler yayımlanmış konut aralıklarının içindedir ama tek bir yönetmelik tablosundan alınmamıştır. `η` (verim) tablosu tavana takılı yayık ışıklı armatür için **yaklaşık değerdir ve teyit edilmemiştir**; uygulamadan önce seçilen armatürün kataloğuyla (DIALux vb.) hesabı yenile.
- **Dağıtım panosu (`DT`) ve Zayıf Akım Kutusu (`ZAK`):** Daire giriş kapısına en yakın antre/koridor iç duvarında, birbirinden ~`45 cm` ayrı konumlandırılır.

---

## 3. Talep Gücü ve Eşzamanlılık Katsayıları (EİTY Madde 22 & 57)

### A. Tek Daire / Bağımsız Bölüm Talep Gücü
- **Konut:** İlk `8.000 W` kurulu güç için **`0,60`**, `8.000 W` üstündeki kısım için **`0,40`** eşzamanlılık katsayısı uygulanır. Sonuç `3 kW`'ın altına inemez (1995'teki `2 kW` sınırını RG 25.10.1996 / 22798 yükseltti).
  $$P_{\text{talep,daire}} = \max\left(3000,\; \min(P_k, 8000)\times 0,60 + \max(0, P_k - 8000)\times 0,40\right)$$
- **Ticari (dükkân / ofis):** Aydınlatma `%100`; prizin ilk `10 kVA`'sı `%100`, kalanı `%50`; klima ve diğer cihazlar `%100` (Md. 57/a.2, RG 22479). `3.000 W` alt sınırı skill'in kabulüdür. Mutfağı olan işyerinde yönetmelik mutfak yükü için `%70` verir; skill bunu düşürmez.
- **Besleme Faz Sayısı (EİTY Madde 22):** Bağımsız bölüm talep gücü **`> 5.000 W`** ise besleme **3 fazlı (`400 V`, 5 telli)** yapılır ve iç linyeler `R-S-T` fazlarına dengelenir. `≤ 5.000 W` ise **1 fazlı (`230 V`, 3 telli)** yapılabilir ve daireler ana panoda `R, S, T` fazlarına sırayla dengelenir.

### B. Apartman Konut Eşzamanlılık Katsayıları (`k_bina`, Madde 57)

| Daire Sayısı | Katsayı (%) | Katsayı |
| :---: | :---: | :---: |
| 1 – 2 | 100 | `1,00` |
| 3 – 5 | 45 | `0,45` |
| 6 – 10 | 43 | `0,43` |
| 11 – 15 | 41 | `0,41` |
| 16 – 20 | 39 | `0,39` |
| 21 – 25 | 36 | `0,36` |
| 26 – 30 | 34 | `0,34` |
| 31 – 35 | 31 | `0,31` |
| 36 – 40 | 29 | `0,29` |
| 41 – 45 | 28 | `0,28` |
| 46 – 50 | 26 | `0,26` |
| 51 – 55 | 25 | `0,25` |
| 56 – 61 | 24 | `0,24` |
| 62 ve üstü | 23 | `0,23` |

> Yönetmelik tablosu 3 daireden başlar; 1–2 daire için katsayı vermediğinden indirim uygulanmaz.
>
> Eski sürümdeki 68 daire üstü `0,22` ve `0,21` satırları yayımlanan yönetmelik metinlerinde bulunamadı ve kaldırıldı.

### C. Karma Bina ve Ortak Alan Toplam Talep Gücü (`ASP`)
$$P_{\text{ASP}} = \left(\sum P_{\text{talep,konut}} \times k_{\text{bina}}\right) + \left(\sum P_{\text{talep,dükkan}}\right) + P_{\text{ortak,ayd}} \times 0,80 + P_{\text{hidrofor}} \times 1,00 + P_{\text{asansör}} \times 1,00$$

Yönetmelik apartman asansörü için `%55` verir (Md. 57/a.2). Skill güvenli tarafta kalıp `%100` alır; ana kesici sınırda kalırsa mühendis `%55`'i uygulayabilir.

---

## 4. Gerilim Düşümü (`%e`) ve Bakır Kablo Akım Taşıma Tablosu

Bakır iletken öz iletkenliği: **`k = 56 m/(Ω·mm²)`**

- **Tek faz (`U = 230 V`):**
  $$\%e = \frac{200 \cdot L \cdot P}{k \cdot S \cdot U^2}$$
- **Üç faz dengeli (`U = 400 V`):**
  $$\%e = \frac{100 \cdot L \cdot P}{k \cdot S \cdot U^2}$$

### Yönetmelik Sınırları (yapı bağlantı kutusundan itibaren, Md. 57/a.3)
- **Aydınlatma ve priz hatları (Ana kolon + Daire kolonu + En uzak linye toplamı):** **`%e ≤ 1,5%`**
- **Kuvvet ve motor hatları (Asansör, hidrofor vb.):** **`%e ≤ 3,0%`**

### Bakır Kablo Akım Taşıma Kapasiteleri (`Iz`, A) — TS HD 60364-5-52, PVC

| Kesit (`mm²`) | 1,5 | 2,5 | 4 | 6 | 10 | 16 | 25 | 35 | 50 | 70 | 95 | 120 | 150 | 185 | 240 |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| Linye: sıva altı boru, 1 faz (B1) | 17,5 | 24 | 32 | 41 | 57 | 76 | 101 | 125 | 151 | 192 | 232 | 269 | 300 | 341 | 400 |
| Kolon: şaftta tava, 3 faz (E) | 18,5 | 25 | 34 | 43 | 60 | 80 | 101 | 126 | 153 | 196 | 238 | 276 | 319 | 364 | 430 |
| Ana besleme: toprakta boru, 3 faz (D1) | 18 | 24 | 30 | 38 | 50 | 64 | 82 | 98 | 116 | 143 | 169 | 192 | 217 | 243 | 278 |

- Şaftta çok kablo yan yana olduğundan kolon değerleri `0,72` ile çarpılır. Paralel kabloda her kablo aynı kesit ve boydadır.
- Seçim kuralı: **`Ib ≤ In ≤ Iz`**; kesici ayrıca Çizelge-13'teki üst sınırı ve prizin anma akımını geçemez. Tek kablo yetmezse paralel kabloya geçilir.
- **Doğrulama notu:** E sütunu `95 mm²`'ye kadar ve D1'in `1,5` / `16 mm²` değerleri ikincil kaynaklardan teyit edildi. Diğer değerleri ve `0,72` katsayısını kullanmadan önce standardın aslından kontrol et.

### Standart Kesici / Sigorta Dizisi (`A`)
`10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000`

- **Kesici seçiciliği (Selektivite):** Şebekeden son linyeye doğru nominal akım ve kesme kapasitesi azalır:
  - Ana Pano (`ASP`): `I_n ≥ 40 A` için **TMŞ (`≥ 25 kA`)**, daha küçük binalarda `10 kA` C tipi kesici + **`300 mA` (S tipi, gecikmeli) Yangın KAKŞ**.
  - `125 A` üstünde ana kaçak akım koruması TMŞ + toroidli röle ile yapılır.
  - EİTY Md. 18 yangın korumayı **yapı bağlantı kutusunda**, hayat korumayı **sayaç kolon devresinde** ister; mA değerlerini vermez. Skill `300 mA`'i kofrede, `30 mA`'i `DT` girişinde çizer. Dağıtım şirketi sayaç panosunda isterse şemayı ona göre düzelt.
  - Daire (`DT`) ve Müşterek (`MP`) panoları: **`30 mA` Hayat Koruma KAKŞ** + `B tipi` linye sigortaları (motorlarda `C tipi`).
  - İletken renk kodları (TS HD 308 S2): `L1` kahverengi, `L2` siyah, `L3` gri, Nötr (`N`) açık mavi, Koruma (`PE`) sarı-yeşil.

### Kısa Devre, Dolaylı Dokunma ve Parafudr
- Zincir: trafo → ağ kablosu → ana besleme → kolon → linye. I"k3max `c = 1,10`, I"k1min `c = 0,95` ve sıcak iletken direnciyle bulunur.
- Kesme kapasitesi ≥ o noktadaki I"k3max. Linye sonundaki I"k1min ≥ kesicinin manyetik eşiği (B: `5·In`, C: `10·In`); Lmax bu koşuldan çıkar.
- **TT:** `Ra · IΔn ≤ 50 V`. **TN:** I"k1min, Lmax ve Zs kolon tablosunda ve şemada yazılır.
- `sebeke` verilmezse `630 kVA, uk %4, 150 m, 150 mm² Al, TT` **varsayılır** ve her yerde "VARSAYIM" yazar.
- Parafudr: dış yıldırımlık yoksa **Tip 2** (`In ≥ 20 kA`), varsa **Tip 1+2** (`Iimp ≥ 12,5 kA`). Gerek olup olmadığını TS EN 62305-2 risk analizi belirler; skill bu analizi yapmaz.

---

## 5. Temel Topraklama Hesabı

- **Sistem:** `30×3,5 mm` galvaniz çelik temel şeridi (bina dış konturundan ~`50 cm` içeride kapalı halka, en çok `20 m` aralıkla ara bağ) + köşelerde `20 mm` çaplı, `2,0 m` bakır kaplı / galvaniz çubuk elektrotlar + elektrik şaftı altında **AEB (Ana Eşpotansiyel Bara)**.
- **Yaklaşık formüller (zemin özdirenci `ρ`, tipik `100 Ω·m`):**
  - Kapalı çevre şeridi (`L_s = çevre`): $R_s \approx \frac{2\rho}{L_s}$
  - Dikey çubuk elektrot (`L_c = 2 m, d = 0,02 m`, `n` adet): $R_c = \frac{\rho}{2\pi L_c} \ln\left(\frac{4 L_c}{d}\right)$, paralel etkileşim faktörüyle (`η ≈ 0,75`) $R_{c,\text{top}} = \frac{R_c}{n \cdot \eta}$
  - Eşdeğer direnç: $R_t = \frac{R_s \cdot R_{c,\text{top}}}{R_s + R_{c,\text{top}}}$
- Kolon şeması ve planda çubuklar `Ç1…` diye adlandırılır (kameralarla karışmasın).
- **Hedef sınır:** **`R_t ≤ 5,0 Ω`** (sağlanmazsa çubuk elektrot sayısı otomatik artırılır).

---

## 6. Zayıf Akım ve Yangın Algılama Kuralları

- **Yıldız topoloji ve ayrı borulama:** Kuvvetli akım hatlarından en az `35 cm` mesafede priz/kutu yerleşimi; zayıf akım ayrı paftada çizilir.
- **Zil / Görüntülü Diafon:** Bina girişinde dış diafon paneli, her daire kapısı dışında zil butonu, kapı içinde görüntülü diafon ünitesi.
- **TV / Uydu & Telefon / Data (EMO Madde 51–52):** Bina girişinde ana dağıtım kutuları, katlarda şaft yanında **KDK (Kat Dağıtım Kutusu)**, her daire girişinde **ZAK (Zayıf Akım Kutusu)**. Kutularda toplam abone sayısına ek **`%20` yedek kapasite** bırakılır.
- **Yangın İhbar:** Girişte adresli panel (`YAP`), her katta flaşörlü siren, ihbar butonu ve duman dedektörü, ortak alanda `EXIT` armatürü bulunur. `yangin_algilama: "tam"` iken daire odalarında duman, mutfakta ısı dedektörü de çizilir. Çevrim kablosu `J-H(St)H FE180`; dönüş hattı aynı yoldan gösterilir.
  - **Zorunluluk sınırı (konut).** Skill hepsini her binada çizer, hesap raporunda zorunlu olup olmadığını yazar:

    | | Dedektör | Buton |
    | :--- | :--- | :--- |
    | Yürürlükteki 2007/12937 (Md. 75, Ek-7) | yapı yüksekliği > `51,50 m` | yalnız yüksek binada (bina > `21,50 m` ya da yapı > `30,50 m`) |
    | 01.01.2028'den sonra (Md. 76, Ek-8) | yapı yüksekliği > `30,50 m` | yapı yüksekliği > `12,50 m` ya da bir katı > `400 m²` |

    Yapı yüksekliği bodrumu da sayar, bina yüksekliği saymaz (Md. 4). Ticari bölümlerin sınırları daha düşüktür ve ayrıca kontrol edilmelidir.
- **Kamera:** Dört dış köşede ve girişte IP kamera (`K1–K5`), girişte `NVR` + PoE switch + UPS. Hatlar CAT6; `90 m` üstünde ara switch gerekir. Komşu parseli ve daire içini görmeyecek ayar ve KVKK aydınlatma levhası gerekir.
- **Asansör zayıf akımı:** Kabin–pano–giriş interkomu, uzaktan yardım çağrısı (TS EN 81-28), yangında çıkış katına dönüş sinyali (TS EN 81-73). Ana şalter kabin ışığını, kuyu aydınlatmasını ve prizleri kesmez; bunlar `MP` panosundan beslenir. **Bu iki standardın ayrıntıları aslından teyit edilmedi**; asansörün uygulama projesini yetkili asansör firması yapar.


### Krokisiz Tasarımda Oda Ölçüleri
`kroki_tasarla.py` Planlı Alanlar İmar Yönetmeliği Md. 29 asgarilerinin altına inmez: oturma `12 m²` / `3,00 m`, yatak `9 m²` / `2,50 m`, mutfak `3,3 m²` / `1,50 m`, banyo `3 m²` / `1,50 m`. Yangın kaçışı, engelli erişimi, ışıklık, çekme mesafesi ve emsal hesabı **yapılmaz**; bunlar mimarın işidir.

---

## 7. AutoCAD Katman ve Renk Standartları (`1 birim = 1 cm`, `R2018`)

| Katman | ACI Rengi | Çizgi Tipi | Çizgi Kalınlığı (`mm`) | Kullanım |
| :--- | :---: | :---: | :---: | :--- |
| `0` | 7 | Continuous | 0.18 | Blok içi geometriler |
| `PAFTA_ANTET` | 7 | Continuous | 0.35 | Pafta çerçeveleri ve antet |
| `MIMARI_DUVAR` | 8 (Gri) | Continuous | 0.25 | Duvar çizgileri ve çekirdek |
| `MIMARI_DOGRAMA` | 9 (Açık Gri) | Continuous | 0.13 | Kapı, açılış yayı, pencere |
| `MIMARI_YAZI` | 252 (Koyu Gri) | Continuous | 0.13 | Oda adları ve m² |
| `AYDINLATMA` | 3 (Yeşil) | Continuous | 0.25 | Armatür, anahtar, aydınlatma hattı |
| `PRIZ` | 1 (Kırmızı) | Continuous | 0.25 | Topraklı/etanş/özel prizler ve hatları |
| `ORTAK_ALAN` | 6 (Magenta) | Continuous | 0.25 | Merdiven/sahanlık/hidrofor/asansör tesisatı |
| `ZAYIF_AKIM` | 141 (Mavi) | DASHED | 0.20 | Zil, diafon, TV, data, asansör interkomu |
| `YANGIN_IHBAR` | 10 (Kırmızı) | DASHDOT | 0.25 | Dedektör, buton, siren, panel ve çevrim hattı |
| `KAMERA` | 202 (Mor) | DASHED | 0.20 | Kameralar, kayıt cihazı ve hatları |
| `TOPRAKLAMA` | 92 (Sarı-Yeşil) | DASHDOT | 0.35 | Temel topraklama şeridi, kazık, AEB |
| `PANO` | 4 (Cyan) | Continuous | 0.35 | ASP, DT, MP, AP, ZAK, KDK |
| `KOLON_HATTI` | 30 (Turuncu) | Continuous | 0.50 | Kat planında şaft → DT kolon hattı |
| `KOLON_SEMASI` | 4 (Cyan) | Continuous | 0.40 | Ana bara, kolon hatları, şalt sembolleri |
| `TABLO` | 7 (Beyaz/Siyah) | Continuous | 0.20 | Yükleme ve hesap tabloları |
| `YAZI` | 2 (Sarı) | Continuous | 0.15 | Linye numaraları, güç/kesit etiketleri |
