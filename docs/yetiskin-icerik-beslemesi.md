# Yetiskin icerik beslemesi

FamSecur, yetiskin icerigi yalnizca alan adinda gecen kelimelerle degil,
dogrulanabilir bir alan adi beslemesiyle engeller. Bu yaklasim Google sonucuna,
kullanici hesabina veya arama siralamasina bagli degildir.

## Kaynak ve kapsam

- Kaynak: The Block List Project, Porn Block List
- Kaynak URL: `https://raw.githubusercontent.com/blocklistproject/Lists/master/porn.txt`
- Lisans: MIT (kaynak dosyanin basliginda belirtilir)
- Bicim: hosts veya domain-only satirlari kabul edilir
- Eslesme: tam alan adi ya da alt alan adi

Ilk indirmede kaynak beslemede 953.172 gecerli alan adi vardi. Bu sayi her
guncellemede degisebilir; FamSecur yerel meta veride alan adi sayisini ve
SHA-256 ozetini saklar.

## Guvenlik kontrolleri

- HTTPS uzerinden indirme ve `ETag` / `Last-Modified` kosullu istekleri
- Bos, IP, localhost ve gecersiz DNS adi satirlarini reddetme
- En az 1.000, en fazla 2.000.000 alan adi kabul siniri
- Atomik dosya degisimi: eksik veya bozuk indirme son basarili beslemenin
  yerini alamaz
- Basarisiz guncellemede son dogrulanmis yerel beslemeyle devam etme
- Beyaz liste kontrolunun her zaman once yapilmasi

## Guncelleme ve karar

Panel baslatildiginda besleme 24 saatten eskiyse arka planda yenilenir.
`adult` kategorisi etkinse besleme eslesmeleri 100/100 riskle engellenir.
DNS proxy, degisen dosyayi en gec bir dakika icinde yeniden yukler.

Elle guncellemek icin proje kok dizininden:

```powershell
python scripts/update_adult_feed.py
```

## DNS siniri

Bu koruma, DNS sorgusundaki alan adini gorur; HTTPS sayfa yolunu, sayfa
icerigini, sohbetleri veya ekran bilgisini toplamaz. Google SafeSearch ayri
bir arama sonucu koruma katmanidir; DNS alan adi beslemesinin yerine gecmez.

## Yeni alan adlari icin sinyal katmani

Beslemeye henuz girmemis yeni alan adlari icin iki seviyeli sinyal modeli
kullanilir:

- Yuksek guven: `porn`, `porno`, `xxx`, `seks`, `sikis`, `sikmek`, `blowjob`,
  `sakso`, `milf`, `7dk`, `doeda`, `badtv` ve benzeri acik terimler tek basina
  engel esigini asar.
- Belirsiz: `sex`, `teen`, `31`, `arzu`, `webcam`, `escort`, `mature` gibi
  parcalar tek basina engellenmez. Iki sinyal birlikteyse veya alan adi
  dogrulanmis beslemedeyse engellenir.

Bu ayrim, yeni alan adlarini yakalarken `31` iceren urun modelleri veya `sex`
harflerini masum bir yer adinda tasiyan domainler icin gereksiz engeli azaltir.
