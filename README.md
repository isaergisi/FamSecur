# FamSecur

FamSecur, ev ağında DNS/Router seviyesinde çalışan, yalnızca zararlı site
kategorilerine erişim isteklerinde karar veren gizlilik odaklı aile internet
güvenliği prototipidir. Çocuğun mesajları, arama geçmişi, video izleme geçmişi
veya ekranı toplanmaz.

> Bu depo çalışan bir **MVP** içerir. Karar motoru ilk aşamada açıklanabilir
> kurallı risk puanlaması kullanır; üretimde tehdit istihbaratı ve denetlenmiş
> bir sınıflandırıcıyla zenginleştirilmelidir. Ayrıntılar `docs/` altındadır.

## Hızlı başlatma (Windows)

```powershell
cd backend
python app.py
```

İlk çalıştırmada yönetici erişim anahtarı `data/initial-admin-token.txt`
dosyasına yazılır. Tarayıcıda `http://127.0.0.1:8080` adresini açıp bu anahtarla
oturum açın. DNS proxy'yi ayrı bir terminalde başlatın:

```powershell
cd backend
python dns_proxy.py --listen 0.0.0.0 --port 5353
```

USOM/Siber Guvenlik Baskanligi zararlı bağlantı güncellemesini almak için,
anahtar veya hesap gerektirmeden aşağıdaki komutu çalıştırın:

```powershell
cd ..
python scripts/update_usom_feed.py
```

Bu komut ilk kez çalıştırıldığında uzun sürebilir; sonrasında Windows Görev
Zamanlayıcı ile günde birkaç kez çalışacak şekilde kurulabilir.

Geliştirme sırasında 5353 kullanılır. Router cihazında 53 numaralı port için
gerekli izin ve yönlendirmeleri `docs/openwrt-kurulum.md` açıklar.

## İçerik

- `backend/`: DNS karar motoru, yerel API ve SQLite olay günlüğü
- `frontend/`: Ebeveyn kontrol paneli (bağımlılıksız istemci)
- `docs/`: mimari, router kurulumu, gizlilik, ölçekleme ve sinyal araştırma notları

## Son güncelleme

FamSecur artık iki ayrı resmî tehdit istihbaratı katmanı kullanır:

- **Kumar / bahis:** Sürümlenmiş resmî alan adı havuzu ve açıklanabilir alan adı sinyalleri.
- **Oltalama ve zararlı yazılım:** T.C. Siber Güvenlik Başkanlığı'nın herkese açık USOM API'sinden alınan güncel veri.

Kaynaklar, eşleştirme kuralları, önbellek davranışı ve test sonuçları için
[değişiklik günlüğüne](CHANGELOG.md) bakın.

Yetişkin içerik korumasının kaynak, güncelleme, gizlilik ve doğrulama ayrıntıları
için [yetişkin içerik beslemesi](docs/yetiskin-icerik-beslemesi.md) notuna bakın.

## Karar motoru: neden bu kurallar var?

FamSecur, alan adı kararını açıklanabilir sinyallerle verir. Böylece ebeveyn
hangi nedenle bir isteğin engellendiğini görebilir ve yanlış kararlar beyaz
liste ile düzeltilebilir.

- Kumar için yüksek yakalama politikası uygulanır. `bet`, `bahis`, `casino`,
  `kasino`, `slot`, `win`, `jackpot`, `sportsbook`, `poker` ve benzeri geniş
  bir kelime havuzu alan adında geçtiğinde doğrudan yüksek risk sayılır.
- Kelime+sayı varyasyonları (`bet2x.com`, `casino777.example`), tekrarlanan
  kelimeler (`betebet.com`) ve yaygın bahis marka/ad parçaları (`matbet.com`)
  aynı şekilde engellenir.
- `backend/feeds/poland_official_gambling_domains_20260723.txt` dosyasında
  ayrıca 36.282 benzersiz alan adından oluşan sürümlenmiş bir resmî kaynak
  havuzu bulunur. Bu havuz yalnızca tam alan adı ve alt alan adı eşleşmesiyle
  karar verir.
- `scripts/update_usom_feed.py`, Siber Guvenlik Baskanligi'nin herkese açık
  API'sinden oltalama ve zararlı yazılım alan adlarını yerel önbelleğe indirir.
  USOM kritiklik seviyesinde 1 en yüksek, 10 en düşük risktir; varsayılan olarak
  yalnızca 1-4 aralığı DNS üzerinden engellenir.
- Bu agresif tercih, `better.example` veya `winner.example` gibi masum
  alan adlarını da engelleyebilir. Bu davranış, ebeveynin isteğiyle yanlış
  negatifleri azaltmak için bilinçli olarak kabul edilmiştir.

Bu kurallar yeni ve açık varyasyonları yakalamayı güçlendirir; ancak yalnızca
alan adına bakarak her zararlı site kesin olarak sınıflandırılamaz. Üretim
sürümünde bu katman, güncel tehdit istihbaratı ve denetlenmiş itibar verisiyle
birlikte kullanılmalıdır.

Genişletilmiş kumar kelime havuzu, araştırma kaynakları ve yüksek yakalama
politikasının sonuçları için [kumar alan adı sinyalleri](docs/kumar-alan-adi-sinyalleri.md)
notuna bakın.

## Bilinen sınırlar

DNS, gizli mod ve tarayıcı değişikliğinden etkilenmez; ancak cihazın mobil
veriye geçmesi, başka bir Wi-Fi kullanması veya şifreli DNS/VPN tüneli açması
router tarafından ayrıca kısıtlanmazsa DNS filtresini aşabilir. Bu konu ile
HTTPS engel sayfasının sınırı dokümanlarda açıkça ele alınır.
