# USOM / Siber Guvenlik Baskanligi tehdit istihbarati

FamSecur, T.C. Siber Guvenlik Baskanligi'nin herkese açık zararlı bağlantılar
API'sini yerel DNS korumasına dönüştürür. API erişimi için kullanıcı hesabı ya
da anahtar gerekmez.

## Güncelleme

Panel açıldığında FamSecur önbelleğin yaşını denetler. Liste altı saatten eskiyse
resmî API arka planda çağrılır; kontrol paneli ve DNS kararları bekletilmez.
Güncelleme başarısız olursa son başarılı yerel önbellek etkin kalır.

Proje kök dizininden çalıştırın:

```powershell
python scripts/update_usom_feed.py
```

İlk indirme, güncel 30 günlük tehdit istihbaratını alır. Sonraki çalıştırmalar
son iki günü yeniden sorgulayarak yeni veya gecikmeli kayıtları ekler. Yerel
önbellek `data/usom_domains.json` dosyasına yazılır; bu dosya kişisel çalışma
verisidir ve Git'e yüklenmez. Güncelleme başarısız olursa DNS motoru son
başarılı önbellekle çalışmaya devam eder.

Varsayılan eşik `--max-criticality 4` değeridir. API'de 1 en yüksek, 10 en
düşük kritiklik seviyesidir. Daha geniş koruma için örneğin 1-6 aralığını almak
isteyen yönetici şu komutu kullanabilir:

```powershell
python scripts/update_usom_feed.py --max-criticality 6
```

## DNS sınırı ve eşleştirme

USOM hem domain hem URL kaydı yayınlar. DNS, URL yolunu göremediğinden URL
kayıtlarının sadece ana bilgisayar adı alınır. Eşleştirme tam alan adı veya alt
alan adı düzeyindedir. `login.riskli.example` eşleşir; `riskli-example.com`
gibi benzer adlar eşleşmez.

USOM kaynak kodları `PH` ve `BP` olan kayıtlar `phishing`; `MD`, `MU` ve `MC`
olan kayıtlar `malware` kategorisine eklenir. Eşleşen kayıtlar kategori etkinse
100/100 riskle engellenir. Beyaz liste her zaman önce kontrol edilir.

API: `https://siberguvenlik.gov.tr/api/address/index`
