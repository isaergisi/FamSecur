# Gizlilik ve güvenlik ilkeleri

## Toplanan ve toplanmayan veri

| Veri | Durum | Gerekçe |
| --- | --- | --- |
| Engellenen alan adı, kategori, puan, açıklama, zaman | Saklanır | Ebeveyne koruma olayını göstermek ve yanlış pozitifleri düzeltmek |
| İzin verilen alan adları | Saklanmaz | Ziyaret geçmişi oluşturmamak |
| Tam URL, sayfa içeriği, TLS trafiği | Saklanmaz | İçerik gözetimi yapmamak |
| Sohbet, medya, ekran görüntüsü, tuş vuruşu | Toplanmaz | Ürünün kapsamı dışındadır |
| Cihaz IP/MAC kimliği | MVP'de saklanmaz | Çocuğu veya cihazı profillememek |

Olaylar başlangıçta 30 gün saklanır; uygulama her başlatıldığında daha eski
kayıtları temizler. Üretimde bu sürenin ebeveyn tarafından azaltılabilmesi,
silme işleminin kayıt altına alınması ve yedeklerde de uygulanması gerekir.

## Erişim güvenliği

- Panel yalnızca varsayılan olarak `127.0.0.1:8080` üzerinde dinler. LAN'da
  açılacaksa ters proxy ile HTTPS ve ağ erişim kuralı kullanılmalıdır.
- İlk erişim anahtarı rastgele üretilir, yapılandırmada yalnızca SHA-256 özeti
  tutulur. İlk anahtar dosyası ilk girişten sonra silinmeli veya güvenli
  depolamaya taşınmalıdır.
- Oturum çerezi `HttpOnly`, `SameSite=Strict` kullanır. LAN üzerinden HTTP
  kullanıldığında çerez `Secure` olamaz; üretimde HTTPS ters proxy zorunludur.
- Panel yanıtları CSP, `X-Frame-Options`, `nosniff` ve `no-store` başlıklarıyla
  korunur.
- DNS servisi ayrı, sınırlı yetkili sistem kullanıcısında; panel ise mümkünse
  ayrı ağ hizmetinde çalıştırılmalıdır.

## Engelleme mesajı ve HTTPS gerçeği

DNS, HTTPS sayfasının içine temiz bir uyarı mesajı yerleştiremez. HTTPS
sertifikası alan adına bağlıdır; DNS ile yerel IP döndürmek sertifika uyarısına
sebep olur. Bu yüzden MVP'nin güvenilir varsayılanı **sessiz NXDOMAIN**
yanıtıdır. Ebeveyn görünür uyarı istiyorsa, router üzerinde HTTP için ayrı
bilgilendirme sayfası yönlendirmesi yapılabilir; HTTPS için sertifika kırma
(MITM) yapılmamalıdır. Bu ürünün gizlilik prensibiyle de uyumludur.

## Tehdit modeli ve sınırlar

| Durum | DNS filtresi sonucu |
| --- | --- |
| Gizli sekme veya farklı tarayıcı | Etkilenmez; aynı ağ DNS'ini kullanırsa politika uygulanır |
| Bilinen zararlı alan adı | Kategori etkinse engellenir |
| Yeni alan adı | Yerel sinyal/önbellek sonucuna göre karar; üretimde asenkron zenginleştirme gerekir |
| Mobil veri veya başka Wi-Fi | Ev ağının dışındadır, korunmaz |
| DoH/DoT veya VPN | Router çıkış kuralları yoksa DNS filtresi aşılabilir |
| VPN'i HTTPS üzerinden ayırt etmek | Güvenilir biçimde mümkün değildir; DPI/TLS kırma hem hatalı hem mahremiyet açısından sakıncalıdır |

Bu nedenle pazarlama veya kullanıcı arayüzü "VPN fark etmeksizin engeller"
vaadi vermemelidir. Daha doğru ifade: "Ev ağında DNS ve router ilkeleriyle
uygulanan, içerik izlemeden çalışan koruma." 

