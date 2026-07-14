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

Geliştirme sırasında 5353 kullanılır. Router cihazında 53 numaralı port için
gerekli izin ve yönlendirmeleri `docs/openwrt-kurulum.md` açıklar.

## İçerik

- `backend/`: DNS karar motoru, yerel API ve SQLite olay günlüğü
- `frontend/`: Ebeveyn kontrol paneli (bağımlılıksız istemci)
- `docs/`: mimari, router kurulumu, gizlilik ve ölçekleme notları

## Bilinen sınırlar

DNS, gizli mod ve tarayıcı değişikliğinden etkilenmez; ancak cihazın mobil
veriye geçmesi, başka bir Wi-Fi kullanması veya şifreli DNS/VPN tüneli açması
router tarafından ayrıca kısıtlanmazsa DNS filtresini aşabilir. Bu konu ile
HTTPS engel sayfasının sınırı dokümanlarda açıkça ele alınır.

