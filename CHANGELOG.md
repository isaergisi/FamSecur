# Degisiklik gunlugu

## 2026-07-24 — Yetiskin icerik beslemesi

- The Block List Project'in kategori bazli yetiskin icerik alan adi beslemesi eklendi.
- Ilk dogrulanmis guncellemede 953.172 alan adi alindi.
- HTTPS, HTTP onbellek dogrulayicilari, SHA-256 kaydi, alan adi dogrulamasi,
  boyut sinirlari ve atomik guncelleme eklendi.
- `adult` kategorisi etkinse tam alan adi ve alt alan adi eslesmeleri 100/100 riskle engellenir.
- 26 otomatik test basariyla calisti.
- `sikis`, `sikmek`, `7dk`, `doeda` ve `badtv` yüksek güvenli yetişkin içerik
  sinyali olarak eklendi; belirsiz terimler için iki-sinyal kuralı korundu.

Teknik ayrintilar: [`docs/yetiskin-icerik-beslemesi.md`](docs/yetiskin-icerik-beslemesi.md)

## 2026-07-24 — Resmi tehdit istihbarati katmani

FamSecur'un DNS karar motoru iki ayri, denetlenebilir veri kaynagiyla
guclendirildi.

### Eklenenler

- **USOM / Siber Guvenlik Baskanligi entegrasyonu:** Herkese acik resmi API'den
  `domain` ve `url` turundeki kayitlar alinir. URL kayitlari DNS'in gorebildigi
  ana bilgisayar adina donusturulur.
- **Kategori eslestirmesi:** Oltalama ve bankacilik-oltalama kayitlari
  `phishing`; zararli yazilim dagitimi ve komuta-kontrol kayitlari `malware`
  kategorisine aktarilir.
- **Yerel onbellek:** Veri `data/usom_domains.json` icinde saklanir. Ilk
  guncelleme guncel 30 gunu, sonraki guncellemeler son iki gunu tekrar alir.
  Boylece API gecici olarak kullanilamasa bile son basarili liste calisir.
- **Arka plan guncellemesi:** Panel acilirken liste alti saatten eskiyse
  guncelleme arka planda baslar; panel ve DNS yaniti bekletilmez.
- **DNS sureci yenilemesi:** DNS proxy, degisen yerel onbellegi en gec bir
  dakika icinde fark eder; guncelleme icin proxy'nin yeniden baslatilmasi
  gerekmez.
- **Resmi kumar alan adi havuzu:** Polonya Maliye Bakanligi aktif sicilinden
  normalize edilmis 36.282 benzersiz alan adi surumlenmis veri dosyasi olarak
  eklendi.

### Karar kurallari

- Beyaz liste her zaman ilk siradadir.
- Resmi alan adi havuzuyla tam alan adi veya alt alan adi eslesmesi 100/100
  riskle engellenir.
- USOM API'sinde kritiklik seviyesi **1 en yuksek**, **10 en dusuk** risktir.
  Varsayilan koruma araligi 1-4'tur.
- USOM, kumar listesi degildir; kumar korumasi ayri resmi havuz ve alan adi
  sinyalleriyle saglanir.

### Dogrulama

- 20 otomatik test calistirildi.
- USOM'da kayitli `markapalas.click` alan adi, guncel karar motorunda
  `phishing`, 100/100 ve `block` sonucu verir.
- USOM'da kayitli `haberler34063.sbs` alan adi, alt alan adiyla birlikte
  engellenir.

### Kaynaklar

- USOM/Siber Guvenlik Baskanligi API:
  `https://siberguvenlik.gov.tr/api/address/index`
- Kumar havuzu kaynak ve sinirlari:
  [`docs/resmi-kumar-alan-adi-havuzu.md`](docs/resmi-kumar-alan-adi-havuzu.md)
- USOM teknik entegrasyon notu:
  [`docs/usom-entegrasyonu.md`](docs/usom-entegrasyonu.md)
