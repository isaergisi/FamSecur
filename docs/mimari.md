# FamSecur mimarisi

## Tasarım sınırı

FamSecur bir ebeveyn gözetim ürünü değildir. Uygulama yalnızca DNS katmanında
istenen alan adı üzerinden politika kararı verir. Sohbet içeriği, ekran,
klavye, arama/izleme geçmişi ve izin verilen DNS sorguları kaydedilmez.

```mermaid
flowchart LR
    C["Çocuk veya aile cihazı"] --> R["Router / DHCP\nDNS: FamSecur"]
    R --> D["FamSecur DNS proxy"]
    D --> W{"İzin listesinde mi?"}
    W -->|Evet| U["Upstream DNS\nçözümleme"]
    W -->|Hayır| S["Yerel risk karar motoru\nalan adı + sinyaller"]
    S --> P{"Kategori etkin ve\neşik üstünde mi?"}
    P -->|Hayır| U
    P -->|Evet| B["NXDOMAIN / isteğe bağlı uyarı yönlendirmesi"]
    B --> L["Yalnızca engel olayı\nSQLite günlüğü"]
    L --> A["Kimlik doğrulamalı\nebeveyn paneli"]
```

Bu akışta internet içeriği veya tam URL alınmaz; DNS sorgusunun alan adı yeterli
olduğu için TLS trafiği açılmaz.

## Bu depodaki MVP

| Katman | Uygulama | Sorumluluk |
| --- | --- | --- |
| DNS | Python standart kütüphanesi ile UDP proxy | DNS sorusunu çözmek, karar vermek, upstream'e iletmek veya NXDOMAIN dönmek |
| Karar | Açıklanabilir kurallı puanlama | Alan adı parçaları, riskli TLD ve biçim sinyalleriyle kategori/puan üretmek |
| Veri | SQLite (WAL) | İzin listesi ve yalnızca engellenmiş alan adı, kategori, puan, neden, zaman |
| API | Python `ThreadingHTTPServer` | Yerel panel için oturumlu politika, analiz, izin listesi ve olay API'leri |
| Panel | HTML/CSS/JavaScript | Politika, izin listesi, test analizi ve sınırlı olay günlüğü |

MVP'nin karar motoru **yapay zekâ modeli olduğunu iddia etmez**. Bu bilinçli
bir başlangıçtır: her engel kararının hangi sinyale dayandığı panelde görülebilir
ve hatalı engeller beyaz listeyle geri alınabilir.

## Üretim teknoloji stack'i

Küçük ev kurulumu için bu MVP yeterli bir doğrulama ortamıdır. Çok sayıda ev
ve yüksek sorgu hacmi için aşağıdaki ayrım önerilir:

| Katman | Öneri | Neden |
| --- | --- | --- |
| DNS veri düzlemi | Go ile CoreDNS eklentisi veya Rust tabanlı servis | DNS işleme, önbellek ve metrikler yönetim API'sinden ayrılır. CoreDNS eklenti zinciriyle DNS işlevlerini bileştirir. |
| Yönetim API | FastAPI + Pydantic | Politika ve panel API'si; asenkron I/O gerektiren yönetim işlemleri için uygundur. |
| Panel | React + TypeScript | Politika formu, olay listesi ve erişilebilir bileşenler için bileşen temelli arayüz. |
| Kalıcı veri | PostgreSQL | Kullanıcı/ev/politika/izin listesi için denetlenebilir ilişkisel veri. |
| Sıcak veri | Redis | Kısa TTL'li karar/tehdit istihbaratı önbelleği ve kuyruk desteği. |
| Asenkron analiz | Ayrı işçi + imzalı olay kuyruğu | Ağ isteğini bekletmeden yeni domain zenginleştirmesi ve model puanlaması. |

CoreDNS'in eklenti tabanlı yapısı ve DNS port yapılandırması resmi belgelerde
tanımlıdır; FastAPI `async`/`await` tabanlı eşzamanlılıkla kullanılabilir;
React arayüzleri bileşenlerden kurar. [CoreDNS](https://coredns.io/manual/toc/),
[FastAPI](https://fastapi.tiangolo.com/async/), [React](https://react.dev/learn/describing-the-ui)

## Dinamik sınıflandırma tasarımı

DNS sorgu yolunda saniyeler sürecek web taraması ya da uzaktaki büyük model
çağrısı yapmak gecikme ve gizlilik riski yaratır. Bunun yerine iki katmanlı
tasarım kullanılmalıdır:

1. **Senkron karar (milisaniye bütçesi):** İzin/engel listesi, yeni gözlenen
   domain için yerel sözcüksel model, daha önceki güvenilir sınıflandırma,
   sertifika saydamlık/itibar sağlayıcısından önbellekli sinyaller.
2. **Asenkron zenginleştirme:** İlk kez görülen ve belirsiz alan adları ayrı
   işçiye kimliksizleştirilmiş biçimde gönderilir. İşçi alan adının yapısı,
   kayıt yaşı, sertifika bilgisi ve güvenli sandbox'ta alınmış genel meta
   verilerden sınıf/olasılık üretir. Sonuç, model sürümü ve açıklama ile TTL'li
   önbelleğe yazılır.
3. **Koruyucu hata politikası:** Yüksek güvenli zararlı sınıflar engellenir;
   belirsiz sonuçlar varsayılan olarak izinli kalır ve ebeveyn isterse daha
   sıkı eşiğe geçer. Bu, hatalı engellemenin eğitim, sağlık veya destek
   sitelerine zarar vermesini azaltır.

İçerik alma yapılacaksa açık rıza, açık veri işleme açıklaması, kötü amaçlı
içerik için izole sandbox, DNS sorgularının üçüncü tarafa gereksiz
gönderilmemesi ve model geri-bildirim denetimi zorunludur.

## Ölçeklenebilirlik

MVP her sorguda upstream'e gider ve yalnızca engel olayında SQLite yazar;
dolayısıyla bir geliştirme/tek ev kanıtı içindir, ölçülmüş kapasite iddiası
değildir. Üretim geçiş kriterleri:

- Pozitif/negatif DNS kararları için TTL'li bellek önbelleği ve tek-uçuş
  (single-flight) sorgu birleştirme eklemek.
- Olay yazımını kuyrukla asenkronlaştırmak; DNS yanıt yolunda disk I/O yapmamak.
- Veri düzlemini stateless tutup iki DNS düğümünü health check ile çalıştırmak.
- Politika değişikliklerini imzalı sürüm numarasıyla yayınlamak ve düğümlerde
  atomik geri alma sağlamak.
- p50/p95 DNS gecikmesi, upstream hata oranı, yanlış pozitif oranı ve önbellek
  vuruş oranı için metrik toplamak. Yük testi yapmadan kapasite değeri ilan
  edilmemelidir.

