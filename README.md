# FamSecur Web

**Müdahale etmeden aileni koru.**

FamSecur'un web tarafı: tanıtım sitesi, ebeveyn paneli ve yönetim paneli. İki
ayrı uygulamadan oluşur: Django REST Framework ile yazılmış bir REST API
(`backend/`, Django 5.2/6) ve bu API'yi kullanan React istemcisi (`frontend/`,
React 19 + Vite + React Router).

FamSecur, ev ağında DNS/router seviyesinde çalışan, gizlilik odaklı bir aile
internet kalkanıdır. Kumar/bahis, yetişkin içerik, uyuşturucu, oltalama ve
zararlı yazılım alan adlarını engeller; çocuğun mesajlarını, ekranını veya
gezinme geçmişini toplamaz.

## Çözülen problem

Ebeveyn kontrol uygulamalarının çoğu çocuğun cihazına kurulur ve mesajlar,
ekran ve geçmiş gibi kişisel verileri toplar. FamSecur yalnızca istenen alan
adına bakar, yalnızca **engellenen** istekleri kaydeder ve her engelin nedenini
açıklar. Bu site ebeveynin:

- hesap açıp ailesinin cihazlarını tanımlamasını,
- koruma politikasını (risk eşiği, sessiz/uyarılı engel, kategoriler) belirlemesini,
- yanlış engelleri beyaz listeyle düzeltmesini,
- engel olaylarını gerekçeleriyle incelemesini,
- bir alan adının cihazında engellenip engellenmeyeceğini test etmesini

sağlar. Yöneticiler ise kullanıcıları, iletişim taleplerini, SSS içeriğini ve
tüm ailelerde geçerli tehdit istihbaratı kaynaklarını yönetir.

## Veri modelleri

| Model | Uygulama | Açıklama |
| --- | --- | --- |
| `User` | accounts | E-posta ile giriş yapan kullanıcı; `parent` veya `admin` rolü |
| `Family` | shield | Ebeveynin koruduğu ev (kullanıcıyla bire bir); paket, ödeme dönemi, iptal talebi |
| `Policy` | shield | Risk eşiği, engel biçimi, etkin kategoriler, olay saklama süresi, yapay zekâ ile otomatik engel |
| `Device` | shield | Ailenin cihazları; cihaz bazında koruma ve günlük özete dahil olma açılıp kapatılabilir |
| `WhitelistEntry` | shield | Ailenin izin verdiği alan adları (alt alan adları dâhil) |
| `BlockEntry` | shield | Ebeveynin elle engellediği alan adları (alt alan adları dâhil); her pakette çalışır |
| `BlockEvent` | shield | Yalnızca riskli bulunan istekler: alan adı, kategori, puan, gerekçe; engellendi veya (Başlangıç paketinde) engellenmeden kaydedildi |
| `ThreatSource` | shield | Yöneticinin yönettiği tehdit istihbaratı kaynağı ve alan adları |
| `ConsentRecord` | shield | Kullanıcının onayladığı metin, sürümü, onay ve geri alma zamanı |
| `DailyDomainStat` | shield | Aile Plus günlük özeti: gün, cihaz ve site başına sorgu ve gece (00.00-06.00) sorgu sayısı |
| `FAQ` | content | Sitedeki sıkça sorulan sorular |
| `ContactRequest` | content | Ziyaretçilerin demo/destek talepleri |

```mermaid
erDiagram
    User ||--o| Family : sahip
    User ||--o{ ConsentRecord : onaylar
    Family ||--|| Policy : uygular
    Family ||--o{ Device : içerir
    Family ||--o{ WhitelistEntry : izin verir
    Family ||--o{ BlockEntry : engeller
    Family ||--o{ BlockEvent : kaydeder
    Family ||--o{ DailyDomainStat : özetler
    Device |o--o{ BlockEvent : kaynağı
    Device |o--o{ DailyDomainStat : kaynağı
```

`ThreatSource`, `FAQ` ve `ContactRequest` diğer modellere bağlı değildir.

## Paketler

Üç paket vardır. Kimlikler backend'deki `Family.Plan` (`shield/models.py`) ile frontend'deki `PLANS`
(`frontend/src/site.js`) arasında ortaktır; fiyatlar ve metinler yalnızca `site.js`'ten okunur. Kayıtta
paket seçilmezse **Ebeveyn** paketi gelir. Üç pakette de ilk 7 gün ücretsizdir; fiyatlara KDV dâhildir.

| Paket | Kimlik | Aylık | Yıllık | Kısaca |
| --- | --- | --- | --- | --- |
| Başlangıç | `izleme` | 100 TL | 1.099 TL | Riskli girişleri gösterir ama cihazı göstermez; yalnızca ailenin eklediği siteleri engeller |
| Ebeveyn | `tam` | 149 TL | 1.490 TL | Riskli siteleri otomatik engeller, hangi cihazdan girildiğini gösterir; site elle de engellenebilir |
| Aile Plus | `plus` | 199 TL | 2.099 TL | Ebeveyn paketinin tamamı ve açık rızayla ağdaki sitelerin günlük özeti |

Paket kuralları `Family` modelinde tek yerde tutulur ve karar motoru, API ve panel bunları kullanır:

- `auto_blocks`: Başlangıç paketinde otomatik engel yoktur. Riskli istekler engellenmeden `observed` olayı
  olarak kaydedilir; yalnızca ailenin engel listesi (`BlockEntry`) uygulanır.
- `shows_devices`: Başlangıç paketinde isteğin hangi cihazdan geldiği kaydedilmez.
- `daily_summary_enabled`: Günlük özet (`/api/daily-summary/`) yalnızca Aile Plus'ta ve `plus_ozet` açık
  rızası geri alınmamışsa çalışır. Rıza geri alınınca o ana kadarki `DailyDomainStat` kayıtları silinir.
- Politikadaki "yapay zekâ ile otomatik engel" (`ai_auto_block`) Ebeveyn ve Aile Plus paketleri içindir.

## İş kuralları

- Her ebeveyn yalnızca kendi ailesinin verisini görebilir; başka ailenin kaydı `404` döner.
- Kayıt olan her kullanıcıya otomatik olarak bir aile ve varsayılan politika (eşik 70, sessiz engel, tüm kategoriler) oluşturulur.
- Risk eşiği 30-100 arasında olmalıdır; oltalama ve zararlı yazılım kategorileri kapatılamaz.
- `POST /api/check/` alan adını şu sırayla değerlendirir: cihaz koruması → beyaz liste → aktif tehdit kaynakları → resmî kumar havuzu → açıklanabilir sinyal puanlaması. Alan adı hiçbir listede yoksa yanıta ayrıca yapay zekâ risk tahmini (`ai`) eklenir; bu tahmin kararı değiştirmez.
- İzin verilen istekler **hiçbir yerde kaydedilmez**; engellenenler `BlockEvent` olarak yazılır, saklama süresi dolanlar silinir.
- Olaylar elle oluşturulamaz (`POST /api/events/` → `405`); yalnızca karar motoru üretir.
- Aynı ailede aynı adlı iki cihaz veya aynı alan adı iki kez beyaz listede olamaz.
- Yönetici kendi hesabını silemez, rolünü düşüremez veya kapatamaz.
- **Yönetici hiyerarşisi:** yönetici ya da süper kullanıcı olan bir hesabı
  kapatmak, silmek ve yönetici rolüyle yeni hesap açmak yalnızca Django süper
  kullanıcısına (`is_superuser`, ör. `createsuperuser` ile açılan hesap)
  serbesttir; diğer yöneticiler `403` alır. Böylece ele geçirilmiş tek bir
  yönetici hesabı diğer yöneticileri kilitleyemez. Ebeveyn hesaplarını her
  yönetici yönetebilir.
- **Denetim kaydı:** kullanıcı oluşturma, aktif/pasif yapma, silme ve tehdit
  kaynağı ekleme, değiştirme, silme, "Şimdi güncelle" işlemleri `famsecur.audit`
  logger'ına INFO seviyesinde yazılır (işlem, yapan kişinin kimliği ve e-postası,
  hedef, zaman); hiyerarşiye takılan denemeler WARNING olarak yazılır. Kişisel
  veri olarak yalnızca kimlik ve e-posta yazılır.
- Herkese açık uç noktalar hız sınırlıdır (demo analizi 30/dk, iletişim formu 5/saat).

## API uç noktaları

Tüm uç noktaların Türkçe açıklamalı, tarayıcıdan denenebilir belgesi backend
çalışırken şu adreslerdedir:

| Adres | Ne işe yarar |
| --- | --- |
| `http://127.0.0.1:8000/api/docs/` | **Swagger**: uç noktaları listeler, *Try it out* ile doğrudan denenir |
| `http://127.0.0.1:8000/api/redoc/` | ReDoc: okunması kolay belge görünümü |
| `http://127.0.0.1:8000/api/schema/` | OpenAPI 3 şeması (Postman'e içe aktarılabilir) |

Kilitli uç noktaları denemek için: `POST /api/auth/login/` ile giriş yapın
(geliştirmede demo hesaplarından biriyle), yanıttaki `access` değerini kopyalayıp sağ üstteki **Authorize**
düğmesine yapıştırın. 30 dakika sonra erişim anahtarının süresi dolunca
`POST /api/auth/refresh/` uç noktasını gövdesi `{}` olarak çalıştırın; yenileme
anahtarı girişte tarayıcıya çerez olarak kaydedildiği için kendiliğinden gider.
Dönen yeni `access` değerini tekrar **Authorize**'a yapıştırın. Belge
`drf-spectacular` ile koddan otomatik üretilir; internet bağlantısı olmadan da açılır.

Belge **üretimde varsayılan olarak kapalıdır**: `DEBUG` kapalıyken bu üç adres
404 döner. Açmak için `FAMSECUR_API_DOCS` ortam değişkenini kullanın:

| `FAMSECUR_API_DOCS` | Davranış |
| --- | --- |
| (tanımsız) | `DEBUG` açıksa herkese açık, kapalıysa belge yok (404) |
| `public` | Herkese açık |
| `admin` | Yalnızca yönetici (`role=admin`); diğer herkes 403 alır |
| `off` | Her durumda kapalı (404) |

Geçersiz bir değer verilirse sunucu açılışta hata vererek durur. `admin`
modunda Swagger ve ReDoc tarayıcıda açıldığı için JWT başlığı gönderilmez; bu
yüzden yönetici önce `/django-admin/` adresinden giriş yapar, aynı tarayıcıda
açılan Django oturumuyla `/api/docs/` ve `/api/redoc/` açılır (giriş
yapılmamışsa sayfa giriş bağlantısı gösterir). `/django-admin/` girişi
hesabın `is_staff` olmasını ister: **Swagger'ı tarayıcıda açacak yönetici
hesabının `is_staff=True` olması gerekir.** `createsuperuser` ve `seed_demo`
ile açılan yöneticilerde bu alan zaten açıktır; yönetim panelinden yönetici
yapılan hesaplarda ise kendiliğinden açılmaz (bilerek: `is_staff` Django
admin'e de erişim verir). Açmak için `/django-admin/` içinde kullanıcının
"Yetki" bölümündeki `is_staff` kutusunu işaretleyin ya da kabukta şunu
çalıştırın:

```bash
python manage.py shell -c "from accounts.models import User; User.objects.filter(email='yonetici@ornek.com').update(is_staff=True)"
```

`is_staff` kapalı bir yönetici `/django-admin/` girişini yapamaz ve tarayıcıda
belge adreslerinden 403 alır. curl veya Postman gibi istemciler `/api/schema/` adresini
yönetici hesabının JWT erişim anahtarıyla (`Authorization: Bearer ...`) da
alabilir. Üretimde belgenin açıklamasında demo hesap bilgileri yer almaz.

### Hata biçimi

Tüm hatalar aynı biçimde ve Türkçe döner (`config/exceptions.py`):

```json
{"detail": "Gönderilen veriler geçersiz.", "errors": {"email": ["Bu alan zorunlu."]}}
```

`detail` kullanıcıya gösterilecek özet, `errors` alan bazlı mesajlardır (alan
hatası yoksa `{}`). Arayüz `errors` içindeki mesajları ilgili form alanının
altında, diğer hataları uyarı kutusu veya bildirim (toast) olarak gösterir.

Sorgu parametreleri de doğrulanır: ör. `?device=abc` ya da NUL karakteri
içeren bir arama 500 değil 400 döner. Yine de oluşan 500'ler `django.request`
logger'ıyla traceback'leriyle standart hataya yazılır.

Kullanılan HTTP durum kodları: 200, 201, 204, 400 (geçersiz veri), 401 (giriş
yok veya anahtar geçersiz), 403 (yetki yok), 404 (kayıt yok ya da başka bir
aileye ait), 405 (desteklenmeyen metot), 409 (kayıt mevcut verilerle
çakışıyor), 429 (hız sınırı), 502 (tehdit kaynağı adresinden güncellenemedi).

### Oturum yönetimi

| Anahtar | Süre | Nerede durur |
| --- | --- | --- |
| Erişim (`access`) | 30 dk | Yanıt gövdesinde döner; arayüz yalnızca **bellekte** tutar (localStorage'a yazılmaz) |
| Yenileme (`refresh`) | 7 gün | Yalnızca `famsecur_refresh` çerezinde: `HttpOnly`, `SameSite=Strict`, `Path=/api/auth/`, `DEBUG` kapalıyken `Secure` |

- **Giriş / kayıt / yenileme** yanıtlarında yenileme anahtarı gövdede dönmez,
  çereze yazılır. JavaScript bu çerezi okuyamaz; böylece sayfaya sızan bir
  betik uzun ömürlü anahtarı çalamaz.
- **Sayfa yenilenince** arayüz `POST /api/auth/refresh/` çağırır; çerez geçerliyse
  yeni erişim anahtarı alınır ve oturum geri gelir. Bütün istekler
  `credentials: "include"` ile gider.
- **Erişim anahtarının süresi dolunca** bir istek 401 alırsa arayüz anahtarı
  bir kez yenileyip isteği tekrarlar; yenilenemezse oturum kapatılır
  (`frontend/src/api.js`).
- **Her yenilemede** kullanılan yenileme anahtarı kara listeye alınır, yenisi
  çereze yazılır. Yenileme atomiktir: aynı anahtarla eşzamanlı gelen
  isteklerden yalnızca biri yeni anahtar alır, diğerleri 401 (PostgreSQL'de
  satır kilidi, SQLite'ta kara liste tablosunun benzersizlik kısıtı).
- **Yeniden kullanım tespiti:** kara listedeki (daha önce kullanılmış ya da
  çıkışta kapatılmış) bir yenileme anahtarı tekrar gelirse anahtar çalınmış
  olabilir; hangi kopyanın meşru olduğu bilinemediği için kullanıcının **bütün**
  oturumları kapatılır (bütün yenileme anahtarları kara listeye alınır,
  `token_version` artar) ve `famsecur.audit` logger'ına kullanıcı kimliği ve
  IP adresiyle WARNING yazılır (anahtarın kendisi loglanmaz). Yan etki: yenileme
  yanıtı ağda kaybolan bir istemci eski anahtarla yeniden denerse o kullanıcı
  her yerden çıkış yapmış olur.
- **Mutlak oturum ömrü:** yenileme anahtarının 7 günlük süresi her yenilemede
  baştan başlar, ama şifreyle giriş anı (`auth_time` claim'i) zincir boyunca
  taşınır. `FAMSECUR_SESSION_MAX_DAYS` (varsayılan 30) gün geçince yenileme
  reddedilir ve yeniden giriş gerekir.
- **Çıkış** (`POST /api/auth/logout/`) yenileme anahtarını kara listeye alır ve
  çerezi siler. Anahtar yoksa ya da geçersizse 400 döner.
- **Şifre değiştirilince** (API, Django admin ya da `changepassword` komutuyla)
  ve **yönetici hesabı pasifleştirince** kullanıcının `token_version` değeri
  artar. Bu değer her erişim ve yenileme anahtarında claim olarak taşınır;
  uyuşmayan anahtar 401 alır. Böylece diğer cihazlardaki oturumlar, **erişim
  anahtarları dâhil, hemen** düşer (eskiden erişim anahtarı 30 dakika geçerli
  kalıyordu) ve pasifleştirilen hesap yeniden açılsa da eski anahtarları geri
  gelmez. Şifreyi değiştiren oturuma yeni anahtar verilir. Bu garanti kurulu
  simplejwt sürümüne bağlı değildir; yenileme anahtarları ayrıca kara listeye
  de alınır. `token_version` claim'i olmayan (bu değişiklikten önce verilmiş)
  anahtarlar kabul edilmez.
- **API yalnızca JSON gövde kabul eder** (`DEFAULT_PARSER_CLASSES`). Form
  (`application/x-www-form-urlencoded`) ve `multipart` gövdeler 415 döner:
  bu türler CORS ön-uçuşu gerektirmediği için başka bir sitedeki görünmez bir
  form, ziyaretçiyi saldırganın hesabına giriş yaptırabiliyordu (giriş CSRF'si).
- **Çerez yazan ve okuyan uçlar** (`register`, `login`, `refresh`, `logout`)
  ayrıca `Origin` başlığını denetler (`accounts.permissions.TrustedOrigin`):
  başlık varsa yalnızca sitenin kendi adresi, `CORS_ALLOWED_ORIGINS` ve
  `CSRF_TRUSTED_ORIGINS` kabul edilir; `null` dâhil diğerleri 403 alır. Başlık
  yoksa (curl, Postman, ev ajanı) istek geçer. Arayüz API'den farklı bir
  adresteyse o adresi `CORS_ALLOWED_ORIGINS`'e yazın.
- **Gezinilebilir API** (DRF'nin HTML form arayüzü) yalnızca `DEBUG` açıkken
  vardır; üretimde API yalnızca JSON döndürür. API belgesi (`/api/docs/`)
  bundan etkilenmez.
- Tarayıcı dışı istemciler (curl, Postman) yenileme ve çıkış isteklerinde
  anahtarı gövdede `{"refresh": "..."}` olarak da gönderebilir; anahtarı
  `Set-Cookie` başlığından alırlar.
- Arayüz ile API **aynı sitede** olmalıdır (ör. `famsecur.com` ve
  `api.famsecur.com`). Geliştirmede Vite `/api` isteklerini Django'ya
  yönlendirdiği için bu kendiliğinden sağlanır; `frontend/.env` içinde
  `VITE_API_URL=http://127.0.0.1:8000/api` tanımlamayın, yoksa `localhost`
  ile `127.0.0.1` farklı site sayılır ve çerez gönderilmez.
- Kara listedeki süresi dolmuş kayıtlar ara sıra
  `python manage.py flushexpiredtokens` ile temizlenebilir.
- Anahtarlar `SECRET_KEY` ile değil, ayrı `DJANGO_JWT_SIGNING_KEY` ile
  imzalanır (bkz. [Üretim notları](#üretim-notları)). Bu anahtar
  değiştirilince verilmiş bütün anahtarlar geçersiz olur ve herkes yeniden
  giriş yapar; `SECRET_KEY`'in değişmesi oturumları etkilemez.

### Hız sınırları

| Uç nokta | Kapsam (`DEFAULT_THROTTLE_RATES`) | Sınır |
| --- | --- | --- |
| `/api/auth/login/` | `auth` | 20/dk |
| `/api/auth/register/` | `register` | 5/saat |
| `/api/auth/login/` (aynı e-postaya başarısız deneme) | hesap bazlı, `FAMSECUR_LOGIN_MAX_FAILURES` / `FAMSECUR_LOGIN_FAILURE_WINDOW_MINUTES` | 10 / 15 dk |
| `/api/auth/change-password/` | `password_change` (kullanıcı başına) | 5/saat |
| `/api/check/` | `check` (kullanıcı başına, `FAMSECUR_CHECK_RATE`) | 60/dk |
| `/api/analyze/` | `public_analyze` | 30/dk |
| `/api/contact-requests/` (gönderme) | `contact` | 5/saat |
| `/api/blocked-domains/` | `blocked_domains` | 60/dk |
| `/api/admin/blocked-domains/` | `admin_blocked_domains` | 120/dk |
| `/api/threat-sources/summary/` | `threat_summary` | 30/dk |

Sınır aşılınca 429 ve Türkçe mesaj döner.

**Kayıtta hesap varlığı (kalan risk).** Giriş uç noktası bir e-postanın kayıtlı
olup olmadığını sızdırmaz (aynı mesaj, aynı süre). Kayıt uç noktası ise var olan
bir e-posta için "Bu e-posta adresiyle zaten bir hesap var." der; bu, adresin bir
ebeveyn kontrol hizmetine kayıtlı olduğunu (dolayısıyla evde çocuk olduğunu)
gösterir. E-posta doğrulaması olmadığı için bu bilinçli olarak kabul edilmiş bir
risktir; etkisi IP (IPv6'da /64) başına saatte 5 kayıt denemesiyle sınırlanır.
Kalıcı çözüm e-posta doğrulamalı kayıttır: her durumda "doğrulama e-postası
gönderdik" yanıtı verilir, adres zaten kayıtlıysa sahibine "zaten hesabınız var"
e-postası gider.

**Aile başına kayıt sınırları.** Bir ailede en fazla 50 cihaz
(`FAMSECUR_MAX_DEVICES`), 1.000 beyaz liste (`FAMSECUR_MAX_WHITELIST`) ve 1.000
engel listesi kaydı (`FAMSECUR_MAX_BLOCKLIST`) olabilir; fazlası 400 ve Türkçe
mesaj döner. Kayıt ücretsiz olduğu için bu sınırlar ve `/api/check/` sınırı,
tek bir hesabın veritabanını sınırsız büyütmesini engeller. Engellenen alan adları aramasında
`search` en az 2 karakter olmalıdır; daha kısası 400 döner.

**Hesap bazlı giriş sınırı.** IP sınırı dağıtık bir saldırganı (botnet, vekil
havuzu) durdurmaz. Bu yüzden aynı e-posta adresine 15 dakika içinde 10
başarısız giriş denemesi olunca, pencere kayana kadar o adrese yapılan girişler
(doğru şifreyle olsa bile) 429 alır. Yalnızca başarısız denemeler sayılır,
başarılı giriş sayacı sıfırlar; kalıcı kilit yoktur. Sayaç hesabın var olup
olmamasına bakmaz ve aynı 429'u döndürür, yani hesap varlığını sızdırmaz.
Önbellekte e-posta değil, küçük harfe çevrilmiş e-postanın SHA-256 özeti tutulur.
Kalan risk: bir saldırgan belirli bir hesaba her 15 dakikada 10 yanlış deneme
göndererek o hesabın girişini yavaşlatabilir (kalıcı kilitten bilerek kaçınıldı).

Oturum açmış kullanıcının sınırları (ör. `password_change`) kullanıcı
kimliğine, diğerleri istemcinin IP adresine göre sayılır. IPv6 adreslerinde
kimlik adresin tamamı değil **/64 ağıdır**: bir istemcinin elinde genellikle
bütün bir /64 blok olduğundan, aksi hâlde her istekte farklı adres kullanarak
sınırı atlatabilirdi. IPv4-mapped adresler (`::ffff:198.51.100.7`) IPv4
sayılır. Adresin nereden okunacağını
`DJANGO_NUM_PROXIES` ortam değişkeni belirler (DRF'nin `NUM_PROXIES` ayarı):

- **`0` (varsayılan):** `X-Forwarded-For` başlığı yok sayılır, bağlantının
  adresi (`REMOTE_ADDR`) kullanılır. Django doğrudan internete açıksa ya da
  `runserver` ile geliştirme yapıyorsanız böyle kalmalıdır. Aksi hâlde
  saldırgan her istekte farklı bir `X-Forwarded-For` göndererek sınırları
  tamamen atlatır.
- **`1`:** Django tek bir ters vekilin (nginx, Caddy) arkasındadır; başlıktaki
  son adres istemci sayılır. Bu durumda vekil, istemcinin gönderdiği başlığı
  **ezmelidir**: nginx'te `proxy_set_header X-Forwarded-For $remote_addr;`
  (`$proxy_add_x_forwarded_for` değil). Yoksa istemci başlığa istediği adresi
  yazar. Hazır ayar: [`deploy/nginx.conf.example`](deploy/nginx.conf.example).

Negatif ya da sayı olmayan bir değer verilirse sunucu `ImproperlyConfigured`
hatasıyla açılmaz. `1` değeri ancak Django'ya **yalnızca** nginx üzerinden
ulaşılabiliyorsa güvenlidir: gunicorn'u `127.0.0.1`'e bağlayın (bkz.
[Üretim notları](#üretim-notları)).

**Sayaçlar nerede tutulur?** DRF sayaçları Django önbelleğinde tutar. Bellek
içi önbellek (LocMemCache) her gunicorn worker'ında ayrıdır ve yeniden
başlatmada sıfırlanır: 4 worker'da gerçek sınır 4 katıdır. Bu yüzden
`REDIS_URL` verildiğinde önbellek bütün worker'ların paylaştığı Redis olur
(Django'nun yerleşik `RedisCache`'i, anahtar öneki `famsecur`, bağlantı zaman
aşımı 1 sn, okuma zaman aşımı 2 sn).

| Durum | Önbellek |
| --- | --- |
| `REDIS_URL` verilmiş | Redis (`redis://`, `rediss://` ya da `unix://`; başka biçimde sunucu açılmaz) |
| `DEBUG` açık, `REDIS_URL` yok | LocMemCache (geliştirme) |
| `python manage.py test` | Her zaman LocMemCache: testler `cache.clear()` çağırır, Redis'te bu `FLUSHDB` demektir |
| `DEBUG` kapalı, `REDIS_URL` yok | Sunucu `ImproperlyConfigured` hatasıyla açılmaz |
| `DEBUG` kapalı, `FAMSECUR_ALLOW_LOCAL_CACHE=1` | LocMemCache; yalnızca tek süreçli kurulum (ör. tek worker'lı gunicorn) için bilinçli kaçış yolu |

**Redis erişilemezse.** Bilinçli karar olarak istek reddedilmez: hız sınırı
sınıfı (`config.throttling.FailOpenScopedRateThrottle`, tüm uç noktalarda ve
iletişim formunda) önbellek hatasında isteği sınırlamadan geçirir ve
`config.throttling` logger'ına ERROR seviyesinde, hata türüyle birlikte
`Hız sınırı önbelleğine erişilemedi (ConnectionError: ...)` satırını yazar.
Böylece Redis düşünce bütün site 500 vermez; her istek en fazla zaman aşımı
kadar (birkaç saniye) bekler.

**Kalan risk:** Redis düşük olduğu sürece hiçbir hız sınırı çalışmaz; giriş ve
kayıt uç noktalarına parola denemesi (brute-force), iletişim formuna ve canlı
demoya yoğun istek sınırlanmaz. İzleme önerisi:

- Loglarda `Hız sınırı önbelleğine erişilemedi` satırı için uyarı kurun (ör.
  journald/Loki/CloudWatch'ta bu metne ya da `config.throttling` + `ERROR`
  filtresine alarm); tek satır bile Redis'in düştüğünü gösterir.
- Redis'in kendisini ayrıca izleyin: `redis-cli -a ... ping` ile sağlık
  denetimi, systemd'de `Restart=always`, bellek kullanımı (`INFO memory`).
- Uzun bir kesintide nginx'teki `limit_req` vekil düzeyinde ikinci savunma
  hattıdır. [`deploy/nginx.conf.example`](deploy/nginx.conf.example) `/api/auth/`
  (30/dk, ani 20), `/api/analyze/` (60/dk, ani 30) ve `/api/contact-requests/`
  gönderimi (10/dk, ani 5) için hazır bölgeler içerir; aşılınca nginx 429 döner.
  Oranlar Django'nunkinden gevşektir, normalde Türkçe 429'u Django verir. Aynı
  dosyada API gövdeleri `client_max_body_size 64k` ile sınırlıdır; yalnızca
  tehdit kaynağı listesini düzenleyen `/api/threat-sources/` 16 MB alır.

### Uç noktalar

"Giriş" yazan uç noktalar oturum açmış her hesap için çalışır ve yalnızca o hesabın ailesine ait veriyi
döndürür. Liste ve ayrıntı yolları ayrı sayılırsa `config/urls.py` ve router 36 adres tanımlar.

| Metot | Yol | Yetki | Açıklama |
| --- | --- | --- | --- |
| POST | `/api/auth/register/` | Herkes | Kayıt; kullanıcı + erişim anahtarı döner, yenileme anahtarı çereze yazılır |
| POST | `/api/auth/login/` | Herkes | Giriş; erişim anahtarı döner, yenileme anahtarı çereze yazılır |
| POST | `/api/auth/refresh/` | Çerez | Erişim anahtarını yeniler; yeni yenileme anahtarı çereze yazılır |
| POST | `/api/auth/logout/` | Çerez | Yenileme anahtarını kara listeye alır, çerezi siler |
| GET, PATCH | `/api/auth/me/` | Giriş | Profil |
| POST | `/api/auth/change-password/` | Giriş | Şifre değiştirme |
| GET, PUT, PATCH | `/api/family/` | Giriş | Aile bilgisi ve özet |
| GET, PUT, PATCH | `/api/policy/` | Giriş | Koruma politikası |
| GET, POST, PUT, PATCH, DELETE | `/api/devices/` | Giriş | Cihazlar |
| GET, POST, PUT, PATCH, DELETE | `/api/whitelist/` | Giriş | Beyaz liste (`?search=`) |
| GET, POST, PUT, PATCH, DELETE | `/api/blocklist/` | Giriş | Ailenin engel listesi (`?search=`), her pakette |
| GET, DELETE | `/api/events/` | Giriş | Engel olayları (`?category=&action=&device=&search=&page=`) |
| GET | `/api/events/stats/` | Giriş | Kategori, cihaz, gün bazlı istatistik ve haftalık özet |
| DELETE | `/api/events/clear/` | Giriş | Tüm olayları siler |
| POST | `/api/check/` | Giriş | Alan adını aile politikasıyla değerlendirir |
| GET, POST | `/api/consents/` | Giriş | Onay geçmişi; `plus_ozet` ve `ticari_ileti` açık rızasını verme / geri alma |
| POST, DELETE | `/api/subscription/cancel/` | Giriş | Aboneliği iptal eder / iptal talebini geri alır |
| GET | `/api/daily-summary/` | Giriş (Aile Plus + açık rıza) | Günlük özet (`?day=YYYY-AA-GG`); paket veya rıza yoksa 403 |
| POST | `/api/analyze/` | Herkes | Sitedeki canlı demo (kayıt tutmaz) |
| GET / POST, PUT, PATCH, DELETE | `/api/faqs/` | Herkes / Yönetici | SSS |
| POST / GET, PUT, PATCH, DELETE | `/api/contact-requests/` | Herkes / Yönetici | İletişim talepleri (`?status=`) |
| GET / POST, PUT, PATCH, DELETE | `/api/threat-sources/` | Herkes / Yönetici | Tehdit kaynakları (herkes yalnızca aktif olanları görür) |
| GET | `/api/threat-sources/summary/` | Herkes | Tekilleştirilmiş engelli alan adı sayısı |
| POST | `/api/threat-sources/{id}/refresh/` | Yönetici | Kaynağı adresinden şimdi günceller; başarısızsa 502 |
| GET, POST, PATCH, DELETE | `/api/admin/users/` | Yönetici | Kullanıcı yönetimi (var olan hesapta yalnızca aktif/pasif) |
| GET | `/api/admin/stats/` | Yönetici | Platform istatistikleri |
| GET | `/api/admin/blocked-domains/` | Yönetici | Listelerdeki engelli alan adları (`?search=&category=&source=&page=`, sayfa başına 50, arama en az 2 karakter) |
| GET | `/api/blocked-domains/` | Giriş | Aynı liste, salt okunur |

## Yapay zekâ risk modeli

Listeler ne kadar büyük olursa olsun her gün yeni kumar ve yetişkin içerik
siteleri açılıyor. Bu yüzden FamSecur'a, **hiçbir listede olmayan** bir alan
adının adına bakarak ne kadar riskli göründüğünü tahmin eden küçük bir makine
öğrenmesi modeli eklendi. Model ücretsizdir, tamamen yerelde (kendi
bilgisayarımızda) eğitilir ve çalışır; dışarıya hiçbir veri gönderilmez.

Ebeveyn panelindeki **Alan adı test et** sayfasında sonuç kartının altında
"Yapay zekâ risk tahmini: %NN" olarak görünür. Tahmin %60 ve üzerindeyse
ebeveyne uyarı gösterilir. Model **engellemez**, yalnızca uyarır: kesin engel
kararını açıklanabilir karar motoru ve listeler verir. Böylece modelin olası
yanlışları çocuğun masum bir siteye girmesini engellemez.

### Nasıl çalışıyor?

1. **Veri.** Riskli örnekler: resmî kumar alan adı havuzu (Polonya Maliye
   Bakanlığı), The Block List Project kumar ve yetişkin içerik listeleri. Temiz
   örnekler: Cisco Umbrella'nın dünyada en çok sorgulanan 1 milyon alan adı ve
   Google Chrome'un (CrUX) **Türkiye'de en çok ziyaret edilen ≈470.000 sitesi**.
2. **Temizleme.** Her alan adı kayıtlı alan adına indirilir
   (`www.m.ornek.com` → `ornek.com`). Riskli listelerde geçen hiçbir alan adı
   "temiz" sayılmaz. `tumblr.com` gibi binlerce kullanıcı sayfası barındıran
   platformlar iki taraftan da çıkarılır.
3. **Türkçe riskli örnekler (zayıf etiketleme).** Kara listeler çoğunlukla
   yabancı sitelerden oluşur. Türkiye'de popüler siteler arasında ise henüz
   hiçbir listeye girmemiş yasa dışı bahis ve yetişkin siteleri var. Kural
   tabanlı karar motorumuzun adından açıkça engellediği bu ≈24.000 site temiz
   kümeden çıkarılır ve riskli örnek olarak eklenir. Model böylece
   `canlibahis`, `yenibahisadresi` gibi Türkçe adları öğrenir, ama kurala
   birebir bağlı kalmaz: kuralın bilmediği benzer adları da tanıyabilir.
4. **Örneklem.** 100.000 kumar, 100.000 yetişkin ve ≈524.000 temiz alan adı
   (toplam ≈724.000). Sınıflar eşit sayıda değil; bunu
   `class_weight="balanced"` ile dengeliyoruz (az örnekli sınıfın hatası daha
   "pahalı" sayılır).
5. **Ayrım.** Verinin %80'i eğitime, %20'si teste ayrılır. Test kümesini model
   eğitim sırasında hiç görmez (hold-out), bu yüzden ölçülen doğruluk modelin
   yeni alan adlarındaki başarısını gösterir.
6. **Özellikler.** Alan adı 2-5 harflik parçalara (karakter n-gram) bölünür:
   `bahis` → `ba`, `ah`, `bah`, `ahi`, … Bu parçalar *hashing* ile sabit
   boyutlu bir vektöre yerleştirilir ve **TF-IDF** ile ağırlıklandırılır
   (bir alan adında geçen ama genelde nadir olan parçalar daha önemli sayılır).
7. **Sınıflandırıcı.** Çok sınıflı **Lojistik Regresyon**: her alan adı için
   `clean` (temiz), `gambling` (kumar), `adult` (yetişkin) olasılıkları
   hesaplanır. Risk puanı = 1 − P(temiz).
8. **Kayıt.** Model `joblib` ile sıkıştırılarak
   `backend/ml/model/domain_risk.joblib` dosyasına (≈3 MB) kaydedilir;
   ölçümler `backend/ml/model/metrics.json` dosyasına yazılır.

### Sonuçlar (144.850 alan adlık test kümesi)

Model eğitimde hiç görmediği alan adlarıyla ölçülür. Sitede uyarı, risk tahmini
**%60 ve üzerindeyse** gösterilir; bu yüzden asıl ölçüm o eşikte yapılır
(`metrics.json` → `at_warning_threshold`).

| Ölçüm (uyarı eşiği %60) | Değer |
| --- | --- |
| Doğruluk (riskli / temiz) | **%92,6** |
| Riskli alan adlarını yakalama oranı (recall) | %90,0 |
| Uyarıların gerçekten riskli çıkma oranı (precision) | %84,3 |
| Temiz sitelerde yanlış alarm oranı | %6,4 |
| Türkiye'de popüler temiz sitelerde yanlış alarm oranı | %5,4 |
| ROC AUC (riskli / temiz) | 0,972 |

| Sınıf | Kesinlik (precision) | Duyarlılık (recall) |
| --- | --- | --- |
| Kumar | %89,5 | %94,1 |
| Yetişkin | %71,0 | %84,7 |
| Temiz | %96,4 | %92,0 |

Örnek tahminler: `yenibahisadresi.net` %100, `canlimacizle-bahis.com` %97
(uyarı); `sahibinden.com` %10, `yemeksepeti.com` %1, `eba.gov.tr` %0 (uyarı yok).

Not: Test kümesindeki Türkçe riskli örneklerin etiketi kural motorundan geldiği
için bu dilimde ölçülen başarı biraz iyimser olabilir. Temiz listeler (Cisco
Umbrella) günlük değiştiği için model her yeniden eğitildiğinde sonuçlar küçük
farklar gösterebilir; sitedeki sayılar `metrics.json` dosyasıyla aynı tutulur.

Model yalnızca alan adının harflerine bakar, sitenin içeriğini görmez. Bu
yüzden `better.com` gibi "bet" içeren masum adlarda veya `n11.com` gibi çok
kısa adlarda yanılabilir. Modeli engel yerine uyarı olarak
kullanmamızın nedeni budur.

### Modeli yeniden eğitmek

```bash
cd backend
pip install --require-hashes -r requirements.txt
python -m ml.train_risk_model --download   # verileri indirir (~85 MB) ve eğitir, ~2 dk
python manage.py test tests                # model testleri dâhil
```

Ham veriler `backend/ml/data/` klasörüne iner ve git'e eklenmez. Eğitim
betiği sabit rastgelelik tohumu (`SEED = 42`) kullanır; aynı verilerle
çalıştırıldığında aynı sonucu verir. Model dosyası farklı bir scikit-learn
sürümüyle açılamazsa yukarıdaki komutla yeniden eğitmek yeterlidir; model
yüklenemezse site çalışmaya devam eder, yalnızca yapay zekâ tahmini görünmez.

**Özet dosyası (`backend/ml/model/domain_risk.sha256`).** `.joblib` dosyası
aslında Python'un pickle biçimidir ve açılırken içine gömülmüş kodu
çalıştırabilir; değiştirilmiş bir model dosyası sunucuda kod çalıştırmak
demektir. Bu yüzden site modeli açmadan önce dosyanın SHA-256 özetini hesaplar
ve beklenen değerle karşılaştırır. Beklenen değer `FAMSECUR_MODEL_SHA256` ortam
değişkeninden, yoksa bu dosyadan (tek satır, yalnızca onaltılık özet) okunur.
Özet tutmazsa ya da hiç yoksa model yüklenmez, günlüğe hata yazılır ve site
yapay zekâ tahmini olmadan çalışır. Eğitim betiği modeli kaydettikten sonra
özet dosyasını da yazar; modeli ve özet dosyasını **birlikte** commit'leyin.
`backend/ml/model/` klasöründeki değişiklikler `.github/CODEOWNERS` ile depo
sahibinin onayına bağlıdır. Model dosyasını yazabilen birinin özet dosyasını da
değiştirebileceği sunucularda beklenen özeti `FAMSECUR_MODEL_SHA256` ile
uygulama klasörünün dışında (ör. systemd `EnvironmentFile`) verin. Özeti elle
hesaplamak için:

```bash
python -c "import hashlib; print(hashlib.sha256(open('ml/model/domain_risk.joblib','rb').read()).hexdigest())"
```

Dosyalar: `backend/ml/train_risk_model.py` (eğitim),
`backend/ml/features.py` (eğitim ve tahminde ortak ön işleme),
`backend/shield/ml_risk.py` (Django'da modeli yükleyip tahmin yapan yardımcı).

## Kurulum

Gereksinimler: Python 3.11+, Node.js 20+. Veritabanı için kurulum gerekmez: `DATABASE_URL`
verilmezse backend `backend/db.sqlite3` dosyasını (SQLite) kullanır. Üretimdeki gibi
PostgreSQL ile çalışmak isterseniz bkz. [PostgreSQL](#postgresql).

Proje iki ayrı parçadan oluşur ve **iki ayrı terminal** gerekir: biri backend
(Python/Django), diğeri frontend (Node/React) için. `python` ve `pip`
komutları yalnızca `backend` klasöründe, `npm` komutları yalnızca `frontend`
klasöründe çalıştırılır. `backend` klasöründe `npm` çalıştırmayın; orada
`package.json` yoktur ve hata alırsınız.

`DEBUG` varsayılan olarak **kapalıdır**. Geliştirmede backend komutlarını
çalıştıracağınız terminalde önce `DJANGO_DEBUG=1` ayarlayın (aşağıdaki
adımlarda var). Ayarlamazsanız Django üretim kurallarıyla açılmaya çalışır ve
`DJANGO_SECRET_KEY ortam değişkeni üretimde (DJANGO_DEBUG=0) zorunludur`
hatasıyla durur. Değişken yalnızca o terminalde geçerlidir; yeni bir terminal
açınca tekrar ayarlayın. Tüm geliştirme değişkenlerinin listesi
`backend/.env.example` dosyasındadır (proje `python-dotenv` kullanmaz, dosya
kendiliğinden okunmaz). `python manage.py test` bu değişkene ihtiyaç duymaz.

### Windows'ta adım adım

Aşağıdaki komutlar PowerShell içindir (VS Code terminali de varsayılan olarak
PowerShell'dir). Önce proje klasörüne girin, ör. `cd C:\Users\Ad\FamSecur`.

**1. terminal: backend**

```powershell
cd backend
py -m venv .venv                     # "py" yoksa: python -m venv .venv
.venv\Scripts\Activate.ps1           # satır başında (.venv) görünmeli
pip install --require-hashes -r requirements.txt
$env:DJANGO_DEBUG = "1"              # geliştirme modu; her yeni terminalde tekrarlayın
python manage.py migrate             # oturum kara listesi tabloları da burada oluşur
python manage.py seed_demo           # demo hesapları ve örnek veri
python manage.py runserver           # http://127.0.0.1:8000 — bu terminali açık bırakın
```

`Activate.ps1` için "betik çalıştırma bu sistemde devre dışı" hatası alırsanız
bir kez şunu çalıştırıp tekrar deneyin:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Komut İstemi (cmd) kullanıyorsanız etkinleştirme komutu `.venv\Scripts\activate.bat`,
geliştirme modu komutu `set DJANGO_DEBUG=1` olur.

**2. terminal: frontend** (yeni bir terminal açın, proje klasörüne girin)

```powershell
cd frontend
npm install                          # yalnızca ilk seferde
npm run dev                          # http://localhost:5173
```

Tarayıcıda `http://localhost:5173` adresini açın ve aşağıdaki demo hesaplarından
biriyle giriş yapın.

**Sonraki açılışlarda** yalnızca şunlar yeterlidir:

- 1. terminal: `cd backend`, `.venv\Scripts\Activate.ps1`, `$env:DJANGO_DEBUG = "1"`, `python manage.py runserver`
- 2. terminal: `cd frontend`, `npm run dev`

**Güncelleme çektikten sonra** (`git pull` ya da yeni dal) 1. terminalde
`pip install --require-hashes -r requirements.txt` ve `python manage.py migrate` komutlarını
bir kez çalıştırın; yeni paketler ve tablolar böyle gelir.

Testler (1. terminalde, `.venv` etkinken):

```powershell
python manage.py test tests
```

### macOS / Linux

Backend (1. terminal):

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --require-hashes -r requirements.txt
export DJANGO_DEBUG=1            # geliştirme modu; her yeni terminalde tekrarlayın
python manage.py migrate
python manage.py seed_demo       # demo hesapları ve örnek veri
python manage.py runserver       # http://127.0.0.1:8000
```

Sonraki açılışlarda: `cd backend`, `source .venv/bin/activate`,
`export DJANGO_DEBUG=1`, `python manage.py runserver`. `backend/.env.example`
dosyasını `.env` olarak kopyalayıp düzenlediyseniz `export` yerine
`set -a && . ./.env && set +a` ile hepsini birden yükleyebilirsiniz.

Testler:

```bash
python manage.py test tests
```

Frontend (2. terminal):

```bash
cd frontend
npm install
npm run dev                      # http://localhost:5173
```

Geliştirmede Vite, `/api` isteklerini `http://127.0.0.1:8000` adresine yönlendirir.
Arayüzü her zaman `http://localhost:5173` üzerinden açın. API yayında başka bir
adresteyse `frontend/.env` dosyasında `VITE_API_URL` tanımlayın (arayüzle aynı
sitede olmalı, bkz. [Oturum yönetimi](#oturum-yönetimi)).

Hız sınırı sayaçları geliştirmede bellek içi önbellekte (LocMemCache) tutulur;
Redis kurmanız gerekmez. Üretimdeki gibi Redis ile denemek isterseniz
`REDIS_URL` verin (ör. `export REDIS_URL=redis://127.0.0.1:6379/0`, PowerShell'de
`$env:REDIS_URL = "redis://127.0.0.1:6379/0"`); gerekli `redis` paketi
`requirements.txt` ile kurulur. Testler `REDIS_URL` verilse de bellek içi
önbelleği kullanır; yalnızca Redis entegrasyon testi (`tests.test_cache`) bu
durumda gerçek Redis'e bağlanır, `REDIS_URL` yoksa atlanır. Log seviyesi
`DJANGO_LOG_LEVEL` ile değişir (varsayılan `INFO`).

### PostgreSQL

Üretim veritabanı PostgreSQL'dir; CI testleri hem PostgreSQL 18 hem SQLite ile
koşar. Seçim tek bir ortam değişkeniyle yapılır:

| `DATABASE_URL` | Veritabanı |
| --- | --- |
| tanımsız ya da boş | SQLite, `backend/db.sqlite3` (yolu `DJANGO_DB_PATH` değiştirir). Yerel geliştirme ve değerlendirme için; kurulum gerekmez |
| `postgres://kullanici:sifre@sunucu:5432/veritabani` | PostgreSQL (`postgresql://` de olur; TLS için sonuna `?sslmode=require`) |
| başka bir şey (`mysql://`, `sqlite://` ...) | Sunucu `ImproperlyConfigured` hatasıyla açılmaz; yalnızca PostgreSQL desteklenir |

Yerelde en kolay yol Docker'dır. Depo kökündeki [`compose.yaml`](compose.yaml)
yalnızca `127.0.0.1`'de dinleyen bir PostgreSQL 18 ve Redis açar (şifreleri
yalnızca geliştirme içindir):

```bash
docker compose up -d                       # depo kökünde
cd backend
export DATABASE_URL=postgres://famsecur:famsecur@127.0.0.1:5432/famsecur
export REDIS_URL=redis://127.0.0.1:6379/0  # isteğe bağlı
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

PowerShell'de: `$env:DATABASE_URL = "postgres://famsecur:famsecur@127.0.0.1:5432/famsecur"`.
Docker yoksa PostgreSQL'i doğrudan kurup bir kullanıcı ve veritabanı açın
(`CREATE ROLE famsecur LOGIN PASSWORD '...'` ve `createdb --owner famsecur famsecur`,
ayrıntılar [`deploy/postgresql.md`](deploy/postgresql.md)). Gerekli `psycopg`
sürücüsü `requirements.txt` ile kurulur. Servisleri kapatmak için
`docker compose down`; veriler `postgres-data` biriminde kalır, silmek için
`docker compose down -v`.

Testleri PostgreSQL'de çalıştırmak için aynı `DATABASE_URL` yeterlidir
(`python manage.py test tests`); Django ayrı bir `test_famsecur` veritabanı açıp
sonunda siler, bu yüzden kullanıcının veritabanı oluşturma yetkisi olmalıdır
(`compose.yaml`'daki kullanıcıda vardır; elle kurulumda `ALTER ROLE famsecur CREATEDB`).
Eşzamanlı yenileme testi (`tests.test_denetim.ConcurrentRefreshTests`) yalnızca
PostgreSQL'de koşar, SQLite'ta atlanır.

SQLite'la çalışan bir kurulumun verisini PostgreSQL'e taşımak
(`dumpdata` / `loaddata`) ve yedekleme için: [`deploy/postgresql.md`](deploy/postgresql.md).

### Bağımlılık kilidi

Python bağımlılıkları iki dosyadadır:

- `backend/requirements.in`: doğrudan bağımlılıklar ve izin verilen aralıklar.
  Alt sınırlar bilinen açığı olmayan sürümlerdir (ör. `djangorestframework-simplejwt>=5.5.1,<6`).
- `backend/requirements.txt`: `pip-compile --generate-hashes` ile üretilen
  kilit; dolaylı bağımlılıklar dâhil her paket tam sürüm ve SHA-256 özetiyle
  sabittir. Kurulum her zaman bu dosyayla ve `--require-hashes` ile yapılır;
  özeti tutmayan ya da kilitte olmayan bir paket kurulmaz. Ortamda önceden
  kurulu eski bir sürüm de kilitteki sürüme getirilir.

Kilit, CI'daki en düşük Python sürümüyle (3.11) üretilir; böylece aynı dosya
3.11 ve 3.13'te kurulur (Django 6.x Python 3.12+ istediği için 3.13'te üretilen
kilit 3.11'de kurulamaz; 3.11'de üretilen kilit Django 5.2 LTS'yi sabitler).
Bir paketi eklemek ya da yükseltmek için `requirements.in`'i düzenleyip kilidi
yeniden üretin. pip-tools yalnızca geliştirme aracıdır, sunucuya kurulmaz:

```bash
cd backend
python3.11 -m venv /tmp/pip-tools && /tmp/pip-tools/bin/pip install pip-tools
/tmp/pip-tools/bin/pip-compile --generate-hashes --strip-extras --allow-unsafe -o requirements.txt requirements.in
# tek paketi yükseltmek için: ... --upgrade-package djangorestframework-simplejwt
```

### Örnek aileler ve iletişim talepleri (isteğe bağlı)

Panelleri dolu göstermek için 10 örnek aile (cihazları ve engel olaylarıyla)
ve 3 iletişim talebi ekler. Tekrar çalıştırmak güvenlidir.

```bash
python manage.py seed_families
```

Örnek ebeveynlerin hepsinin şifresi `Aile.12345` (ör. `mehmet.demir@ornek.com`).

### Tehdit kaynaklarını otomatik güncellemek (internet gerekir)

Sekiz kaynak adresinden otomatik güncellenir:

| Kaynak | İçerik | Lisans |
| --- | --- | --- |
| Resmî Kumar Alan Adı Havuzu | Polonya Maliye Bakanlığı yasa dışı kumar sicili (`/api/Register`, XML) | Doğrulanamadı |
| HaGeZi Gambling | ~690 bin kumar sitesi, günde birkaç kez güncellenir; Türk bahis sitelerinin numaralı aynalarını (jojobet, matbet, casibom…) izler | GPL-3.0 |
| Turk-AdFilter Bahis Kalkanı | Türkiye'ye yönelik yasa dışı bahis siteleri, yerli liste, her gün güncellenir. Reklam engelleyici biçimi; yalnızca `\|\|alan-adi.com^` kuralları alınır | GPL-3.0 |
| USOM Zararlı Bağlantılar | Siber Güvenlik Başkanlığı'nın herkese açık API'si; son 30 gün, kritiklik 1-4 | Doğrulanamadı |
| UT1 Kara Listeleri | Toulouse Capitole Üniversitesi; kumar, uyuşturucu, oltalama, zararlı yazılım (kayıt bazlı kategori). UT1'in yetişkin arşivi milyonlarca kayıt olduğu için alınmaz | Doğrulanamadı (Creative Commons, türü ve sürümü belirtilmemiş) |
| OISD NSFW | ~430 bin yetişkin site, her gün güncellenir | GPL-3.0 |
| HaGeZi NSFW | ~100 bin yetişkin site, elle denetlenir | GPL-3.0 |
| StevenBlack Hosts (yetişkin içerik) | ~77 bin yetişkin site, hosts (`0.0.0.0 alan-adi.com`) biçimi | MIT (derleme); alt listeler MIT ve CC BY 4.0 |

Kaynakların sahibi, bağlantısı, lisansı ve kullanım amacı `frontend/src/site.js` içindeki `SOURCES`
(yapay zekâ eğitim verisi için `AI_TRAINING_SOURCES`) dizisinde tek yerde tutulur ve sitede herkese açık
**Kaynaklar ve lisanslar** sayfasında (`/kaynaklar`) gösterilir. Bu tablodaki lisans sütunu oradan
kopyalanmıştır; lisans bilgisi değişirse önce `SOURCES` güncellenir. Lisanslar Aralık 2026'da kaynağın kendi
deposundan veya sitesinden kontrol edildi. "Doğrulanamadı" yazan kaynaklar açık bir yeniden kullanım lisansı
yayımlamıyor ya da lisansın türü tam belirlenemedi. Yapay zekâ eğitim verisi: The Block List Project
(Unlicense), Cisco Umbrella Top 1M (doğrulanamadı), Chrome UX Report (CC BY 4.0).

Aralık 2026 ölçümü: üç yetişkin içerik listesi ~530 bin, iki kumar listesi ~690 bin tekil alan adı verir
(tüm kaynaklarla ~1,25 milyon). Listeler depoya kopyalanmaz, ilk güncellemede indirilir (~24 MB, ~25 sn).
Bellekte tutulan eşleme ve yönetim panelindeki tekil liste için sunucu süreci yaklaşık 400-500 MB RAM kullanır
(ilk yükleme ~2 sn); DNS kararı listeler yüklendikten sonra sorgu başına 0,1 milisaniyenin altındadır.

Yasal bayiler (nesine, bilyoner, misli, oley, tuttur) HaGeZi'de de yer aldığı için kumar kategorisi
açıkken engellenir; HaGeZi'deki birkaç spor/haber sitesi (ör. flashscore.fr, 365scores.com) ve tek tük
hatalı kayıt (ör. bestbuy.ca) için ebeveyn beyaz listeyi kullanır. Liste ayrıştırıcı güvenlik için
`com.tr`, `gov.tr` gibi uzantı kayıtlarını, reklam engelleyici görünüm kurallarını (`site.com##...`) ve
50 MB'ı aşan dosyaları almaz.

**Değerlendirilip eklenmeyen kaynaklar (Aralık 2026):**

| Kaynak | Neden eklenmedi |
| --- | --- |
| Block List Project porn / gambling | Temmuz 2026'dan beri güncellenmiyor. Yetişkin listesi ~600 bin doğrulanmamış kayıt ekler ve anahtar kelimeyle derlendiği için meşru Türk sitelerini içerir (adında "gay" geçtiği için 400'ü aşkın "gayrimenkul" emlak sitesi, bir k12.tr okul sitesi). Türkçe kısmındaki asıl katkı (escort + şehir, "ifşa" aynaları) classifier'a kalıp olarak eklendi; bu kalıplar yalnızca o listede bulunan 367 Türkçe yetişkin alan adının 347'sini yakalar; 1 milyonluk popüler site listesinde ekledikleri 73 engelin hepsi yetişkin veya bahis sitesi |
| Turk-AdFilter hosts.txt | 1.424 kaydın çoğu reklam/izleyici (google-analytics, doubleclick, csi.gstatic.com); kumar kategorisinde siteleri bozar. Bahis kayıtlarının neredeyse tamamı HaGeZi, Bahis Kalkanı veya kelime sinyalleriyle zaten engelleniyor |
| orhan-pihole-kumar-engel | 83 kayıt, Kasım 2025'ten beri güncellenmiyor; kayıtları (pin-up.com hariç) HaGeZi'de veya kelime sinyallerinde zaten var |
| berkaygediz universal-blocklist | Kategoriler karışık, kayıt bazında ayrılamıyor |
| USOM GitHub aynası | USOM verisi zaten resmî API'den doğrudan alınıyor; ayna eski ve ölü kayıtlarla ~480 bin satır |
| chadmayfield, PornAway, Sinfonietta | Bakımsız veya mevcut listelere yeni kayıt eklemiyor |
| HaGeZi Gambling medium/mini | Yalnızca popüler site listelerindeki alan adlarını içerir; Türk bahis aynalarının ~%88'ini kaçırır |

**Her gün otomatik:** Sunucu çalışırken arka planda saatte bir uyanan bir görev
(`shield/scheduler.py`), son başarılı güncellemesinin üzerinden 24 saat geçen
kaynakları yeniler (başarısız olursa 6 saat sonra yeniden dener) ve saklama
süresi dolan engel olaylarını siler. `runserver` ile kendiliğinden başlar;
gunicorn gibi başka bir sunucuda `FAMSECUR_AUTO_UPDATE=1`, kapatmak için
`FAMSECUR_AUTO_UPDATE=0` ortam değişkenini kullanın.

**İstendiğinde:** Yönetim panelinde Tehdit kaynakları sayfasındaki
**Şimdi güncelle** düğmesiyle ya da hepsini birden komutla:

```bash
python manage.py refresh_sources
```

Kaynak düzenleme ekranındaki "Kaynak adresinden otomatik güncelle" işaretli her
kaynak güncellenir. USOM adresleri API'den, UT1 adresleri kategori arşivlerinden (tar.gz), diğer adresler düz metin liste
(satır başına bir alan adı / hosts biçimi) veya XML sicil olarak okunur. Çekme
başarısız olursa eski liste korunur ve hata panelde görünür. Resmî havuz hiç
güncellenmediyse repodaki sürümlenmiş dosya kullanılır.

Tehdit kaynaklarında her satıra kayda özel kategori de yazılabilir
(`ornek-bahis.com gambling`); Engellenen alan adları sayfasındaki kategori
filtresi bu sayede tüm listelerde çalışır.

**Kaynak adresi güvenliği.** Sunucunun, yöneticinin yazdığı adres üzerinden
iç ağa ya da bulut meta veri servisine (`169.254.169.254`) istek atmaması için
(SSRF) her indirmede:

- yalnızca `https://` ve varsayılan bağlantı noktası (443) kabul edilir,
- adreste kullanıcı adı ya da şifre olamaz, sunucu kısmında `%`, `\` ve `@`
  geçemez (ör. `https://evil.example%2f@izinli/`: denetim izinli adı görür ama
  urllib başka bir ada bağlanmaya çalışırdı); bağlantı urllib'in ayrıştırdığı
  adla değil, denetlenen sunucu adıyla kurulur,
- sunucu izin listesinde olmalıdır: yukarıdaki sekiz kaynağın sunucuları
  (`raw.githubusercontent.com`, USOM, UT1, `hazard.mf.gov.pl`) kendiliğinden
  izinlidir; başka bir liste sunucusu `FAMSECUR_SOURCE_EXTRA_HOSTS` ortam
  değişkeniyle (virgülle ayrılmış alan adları) eklenir,
- sunucunun adı bağlanmadan önce çözülür; adreslerden biri bile iç ağ,
  loopback, link-local, multicast, ayrılmış ya da genel olmayan bir adresse
  (IPv4 eşlemeli IPv6 dâhil) istek gönderilmez ve bağlantı denetlenen adrese
  sabitlenir,
- yönlendirmeler en fazla 5 kez izlenir ve her adımda aynı denetim yapılır.

Kaynak kaydedilirken de aynı denetim yapılır; uygun olmayan adres Türkçe bir
400 hatasıyla reddedilir (boş adres geçerlidir). Reddedilen indirmenin nedeni
panelde gösterilir, çözülen iç adres gösterilmez.

### Demo hesapları (`seed_demo` sonrası)

Bu hesaplar **yalnızca geliştirme ortamı içindir**; şifreleri herkese açıktır.
`seed_demo` ve `seed_families` komutları `DEBUG` kapalıyken (üretimde) hesap
oluşturmadan hata verip durur. Bilerek çalıştırmak için `--force` gerekir ve
komut uyarı yazar.

| Rol | E-posta | Şifre |
| --- | --- | --- |
| Yönetici | `admin@famsecur.com` | `Admin.12345` |
| Ebeveyn | `ebeveyn@famsecur.com` | `Ebeveyn.12345` |

### Üretim notları

`DJANGO_SECRET_KEY`, `DJANGO_JWT_SIGNING_KEY`, `DJANGO_ALLOWED_HOSTS`,
`DATABASE_URL`, `REDIS_URL` ve (arayüz API'den farklı bir adresteyse) `CORS_ALLOWED_ORIGINS` ortam değişkenlerini ayarlayın; `DJANGO_DEBUG`'ı
tanımsız bırakın ya da `0` yapın. `DEBUG` kapalıyken iki gizli anahtardan
biri eksikse, depodaki geliştirme anahtarlarından birine eşitse, 50
karakterden kısaysa ya da iki anahtar birbirine eşitse sunucu
`ImproperlyConfigured` hatasıyla açılmaz. Her anahtarı ayrı ayrı şu komutla
üretin:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Demo şifrelerini
kullanmayın: `seed_demo` ve `seed_families` üretimde `--force` olmadan
çalışmaz. API belgesi (`/api/schema/`, `/api/docs/`, `/api/redoc/`) üretimde
varsayılan olarak kapalıdır; yalnızca yöneticilere açmak için
`FAMSECUR_API_DOCS=admin` verin. Bu modda belgeyi tarayıcıda açacak yönetici
hesabının `is_staff=True` olması gerekir (bkz. [API uç noktaları](#api-uç-noktaları)).

Üretimde veritabanı PostgreSQL olmalıdır: `DATABASE_URL` verilmezse sunucu
SQLite ile açılır ve `check --deploy` `famsecur.W001` uyarısı verir (SQLite aynı
anda tek yazmaya izin verir; birden fazla gunicorn worker'ı yoğun anda yazınca
istekler "database is locked" hatasıyla düşer). PostgreSQL'i yalnızca yerelde
dinleyecek biçimde kurmak, kullanıcı ve veritabanı açmak, SQLite'tan veri
taşımak ve yedeklemek: [`deploy/postgresql.md`](deploy/postgresql.md).

`DEBUG` kapalıyken `REDIS_URL` de zorunludur; yoksa sunucu açılmaz (bkz.
[Hız sınırları](#hız-sınırları)). Redis'i yalnızca `127.0.0.1`'de dinleyecek ve
şifreyle korunacak biçimde kurun: [`deploy/redis.md`](deploy/redis.md). Sunucu
gerçekten tek süreçle çalışıyorsa Redis yerine bilerek
`FAMSECUR_ALLOW_LOCAL_CACHE=1` verebilirsiniz.

nginx arkasında yayında ayrıca `DJANGO_NUM_PROXIES=1`, `DJANGO_SECURE_PROXY_SSL_HEADER=1` ve gerçek alan
adıyla `DJANGO_ALLOWED_HOSTS` gerekir; hazır ayar ve açıklaması: [`deploy/nginx.conf.example`](deploy/nginx.conf.example),
[SEO ve yayın](#seo-ve-yayın).

**gunicorn yalnızca `127.0.0.1`'e (ya da bir Unix soketine) bağlanmalıdır**
(`--bind 127.0.0.1:8000`). `0.0.0.0`'a bağlanırsa istemci nginx'i atlayıp
8000 numaralı bağlantı noktasına doğrudan gelir; `DJANGO_NUM_PROXIES=1` iken
Django `X-Forwarded-For`'daki son adrese güvendiği için istemci oraya istediği
adresi yazar ve parola deneme koruması dâhil bütün hız sınırlarını atlatır.
Güvenlik duvarında 8000'i dışarıya kapatmak ikinci bir önlemdir, bağlama
adresinin yerine geçmez. Hazır systemd unit'i (bağlama adresi, ortam dosyası,
`FAMSECUR_AUTO_UPDATE=0`, `/run/famsecur` kilit dizini ve systemd
sertleştirmesiyle): [`deploy/famsecur.service.example`](deploy/famsecur.service.example).
gunicorn kilit dosyasında yoktur; sanal ortama `pip install gunicorn` ile ayrıca
kurulur.

| Ortam değişkeni | Varsayılan | Ne işe yarar |
| --- | --- | --- |
| `DJANGO_DEBUG` | `0` | Yalnızca `1` geliştirme modunu açar (ayrıntılı hata sayfası, depodaki geliştirme anahtarları). Üretimde tanımsız bırakın ya da `0` yapın |
| `DJANGO_SECRET_KEY` | (yok; `DEBUG` kapalıyken zorunlu) | Django'nun oturum, CSRF ve parola sıfırlama imzaları. En az 50 karakter, geliştirme anahtarına eşit olamaz |
| `DJANGO_JWT_SIGNING_KEY` | (yok; `DEBUG` kapalıyken zorunlu) | Erişim ve yenileme anahtarlarının (JWT) imza anahtarı. Aynı kurallar; ayrıca `DJANGO_SECRET_KEY`'e eşit olamaz. Değiştirilirse bütün oturumlar kapanır, herkes yeniden giriş yapar |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Virgülle ayrılmış, sitenin yanıt vereceği alan adları, ör. `famsecur.com,www.famsecur.com` |
| `DATABASE_URL` | (yok, SQLite) | PostgreSQL bağlantısı, ör. `postgres://famsecur:sifre@127.0.0.1:5432/famsecur` (TLS: `?sslmode=require`). Yalnızca `postgres://` ve `postgresql://` kabul edilir. Üretimde verin; yoksa `check --deploy` `famsecur.W001` uyarısı verir. Şifre içerdiği için env dosyasının izni `600` olmalı (bkz. [`deploy/postgresql.md`](deploy/postgresql.md)) |
| `CORS_ALLOWED_ORIGINS` | `DEBUG` açıkken `http://localhost:5173,http://127.0.0.1:5173`, kapalıyken boş | Virgülle ayrılmış, API'ye çerezle (credentials) istek atabilecek arayüz adresleri. Arayüz ile API aynı adresteyse üretimde boş kalabilir |
| `CSRF_TRUSTED_ORIGINS` | (boş) | Virgülle ayrılmış güvenilir kaynaklar, ör. `https://famsecur.com`. `CORS_ALLOWED_ORIGINS` ile birlikte giriş/kayıt/yenileme/çıkış uçlarının kabul ettiği `Origin` değerlerini de belirler (sitenin kendi adresi her zaman kabul edilir) |
| `DJANGO_SECURE_SSL_REDIRECT` | `1` | HTTP isteklerini HTTPS'e yönlendirir |
| `DJANGO_SECURE_HSTS_SECONDS` | `3600` | HSTS süresi. Site HTTPS'te sorunsuz çalışınca kademeli artırın (ör. `86400`, sonra `31536000`) |
| `DJANGO_SECURE_HSTS_PRELOAD` | `0` | Tarayıcıların HSTS ön yükleme listesine girmek için `1` (en az 1 yıllık HSTS ister; geri alması zordur) |
| `FAMSECUR_API_DOCS` | (yok) | API belgesi kime açık: `public`, `admin` (yalnızca yönetici) veya `off`. Tanımsızken `DEBUG` açıksa herkese açık, kapalıysa kapalı |
| `DJANGO_SECURE_PROXY_SSL_HEADER` | `0` | nginx/Caddy gibi bir ters vekil HTTPS'i sonlandırıp `X-Forwarded-Proto` gönderiyorsa `1` |
| `FAMSECUR_MODEL_SHA256` | (yok, `ml/model/domain_risk.sha256` okunur) | Yapay zekâ model dosyasının beklenen SHA-256 özeti; tutmazsa model yüklenmez (bkz. [Modeli yeniden eğitmek](#modeli-yeniden-eğitmek)) |
| `FAMSECUR_SOURCE_EXTRA_HOSTS` | (boş) | Tehdit kaynaklarının indirilebileceği ek sunucular, virgülle ayrılmış alan adları (ör. `liste.ornek.org`). Varsayılan kaynakların sunucuları zaten izinlidir (bkz. [kaynak adresi güvenliği](#tehdit-kaynaklarını-otomatik-güncellemek-internet-gerekir)) |
| `DJANGO_NUM_PROXIES` | `0` | Hız sınırında istemci adresi için önünüzdeki ters vekil sayısı. `0`: `X-Forwarded-For` yok sayılır. nginx arkasında `1`; nginx bu başlığı `$remote_addr` ile ezmelidir (bkz. [Hız sınırları](#hız-sınırları)) |
| `REDIS_URL` | (yok; `DEBUG` kapalıyken zorunlu) | Hız sınırı sayaçlarının bütün worker'larda ortak tutulduğu Redis, ör. `redis://:sifre@127.0.0.1:6379/0` (TLS: `rediss://`, soket: `unix:///run/redis/redis.sock?db=0`). Şifre içerdiği için env dosyasının izni `600` olmalı (bkz. [`deploy/redis.md`](deploy/redis.md)) |
| `FAMSECUR_ALLOW_LOCAL_CACHE` | `0` | `1`: `DEBUG` kapalıyken `REDIS_URL` olmadan bellek içi önbellekle açılır. Yalnızca tek süreçli kurulum için; çok worker'da sınır worker sayısıyla çarpılır |
| `FAMSECUR_LOGIN_MAX_FAILURES` | `10` | Hesap bazlı giriş sınırı: pencere içinde aynı e-postaya izin verilen başarısız deneme sayısı (bkz. [Hız sınırları](#hız-sınırları)) |
| `FAMSECUR_LOGIN_FAILURE_WINDOW_MINUTES` | `15` | Hesap bazlı giriş sınırının penceresi (dakika). İkisi de pozitif tam sayı olmalı, yoksa sunucu açılmaz |
| `FAMSECUR_SCHEDULER_LOCK` | `backend/var/famsecur-scheduler.lock` | Arka plan zamanlayıcısının kilit dosyası; uygulamaya ait bir dizinde olmalı (bkz. "Zamanlanmış görevler") |
| `FAMSECUR_CHECK_RATE` | `60/minute` | `/api/check/` için kullanıcı başına hız sınırı (DRF biçimi: `<sayı>/<second\|minute\|hour\|day>`; geçersizse sunucu açılmaz) |
| `FAMSECUR_MAX_DEVICES` | `50` | Aile başına en fazla cihaz |
| `FAMSECUR_MAX_WHITELIST` | `1000` | Aile başına en fazla beyaz liste kaydı |
| `FAMSECUR_MAX_BLOCKLIST` | `1000` | Aile başına en fazla engel listesi kaydı |
| `FAMSECUR_SESSION_MAX_DAYS` | `30` | Oturumun mutlak ömrü (gün): şifreyle girişten bu kadar gün sonra yenileme reddedilir (bkz. [Oturum yönetimi](#oturum-yönetimi)) |
| `DJANGO_LOG_LEVEL` | `INFO` | `config`, `shield`, `django.security` ve `famsecur.audit` logger'larının seviyesi (`django.request` her zaman `ERROR`: yakalanmayan istisnalar, yani 500'ler, traceback'iyle yazılır): `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. Loglar standart hataya yazılır |

Sunucu internete bir HTTPS vekili (`HTTPS_PROXY`) üzerinden çıkıyorsa tehdit
kaynaklarının adını vekil çözer: adres yine bağlanmadan önce denetlenir ama
bağlantı denetlenen adrese sabitlenemez. Vekilin iç ağa erişimini kendi
ayarlarında kısıtlayın.

`DEBUG` kapalıyken ayrıca `SECURE_HSTS_INCLUDE_SUBDOMAINS`,
`SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_CONTENT_TYPE_NOSNIFF`
açılır ve oturum çerezi `Secure` olur. Ayarları denetlemek için:

```bash
DJANGO_DEBUG=0 \
DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(64))')" \
DJANGO_JWT_SIGNING_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(64))')" \
DJANGO_ALLOWED_HOSTS=famsecur.com \
DATABASE_URL=postgres://famsecur:sifre@127.0.0.1:5432/famsecur \
REDIS_URL=redis://127.0.0.1:6379/0 \
python manage.py check --deploy
```

**Zamanlanmış görevler.** Gunicorn birden fazla worker ile çalıştığında
arka plan görevini yalnızca dosya kilidini alan tek bir süreç yürütür. Kilit
dosyası varsayılan olarak `backend/var/famsecur-scheduler.lock`'tur (dizin
yoksa yalnızca sahibine açık olarak oluşturulur); `FAMSECUR_SCHEDULER_LOCK` ile
değiştirilebilir, ör. systemd'nin `RuntimeDirectory=famsecur` ile açtığı
`/run/famsecur/scheduler.lock`. Kilit herkesin yazabildiği `/tmp`'de tutulmaz:
orada sunucudaki başka bir kullanıcı dosyayı önceden açıp kilidi tutarak liste
güncellemesini ve saklama süresi dolan olayların silinmesini durdurabilirdi.
Ortam değişkeniyle verilen dizin yoksa görevler o süreçte çalışmaz ve
`shield.scheduler` logger'ına anlaşılır bir ERROR yazılır. Yine de üretimde
önerilen yol, worker'larda zamanlayıcıyı `FAMSECUR_AUTO_UPDATE=0` ile kapatıp
görevi işletim sisteminin zamanlayıcısına vermektir. `refresh_sources` komutu
kaynakları yeniledikten sonra saklama süresi dolan engel olaylarını da siler,
yani günlük bakımın tamamını yapar. Örnek cron satırı
(her gün 04:00):

```cron
0 4 * * * cd /srv/famsecur/backend && /srv/famsecur/backend/.venv/bin/python manage.py refresh_sources >> /var/log/famsecur-refresh.log 2>&1
```

ya da systemd timer:

```ini
# /etc/systemd/system/famsecur-refresh.service
[Unit]
Description=FamSecur tehdit kaynaklarını yenile

[Service]
Type=oneshot
User=famsecur
WorkingDirectory=/srv/famsecur/backend
EnvironmentFile=/srv/famsecur/.env
ExecStart=/srv/famsecur/backend/.venv/bin/python manage.py refresh_sources

# /etc/systemd/system/famsecur-refresh.timer
[Unit]
Description=FamSecur tehdit kaynaklarını her gün yenile

[Timer]
OnCalendar=*-*-* 04:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

`sudo systemctl enable --now famsecur-refresh.timer` ile etkinleştirin.

## SEO ve yayın

Herkese açık sayfalar (ana sayfa, SSS, iletişim, gizlilik, kullanım koşulları, mesafeli satış, açık rıza,
kaynaklar ve lisanslar, kayıt, giriş) `npm run build` sırasında statik HTML olarak üretilir. Böylece JavaScript çalıştırmayan
botlar ve WhatsApp/LinkedIn/X önizlemeleri de sayfanın gerçek metnini, başlığını ve görselini görür.

- **Site adresi:** `frontend/.env` içindeki `VITE_SITE_URL` (varsayılan `https://famsecur.com`). Canonical,
  `og:url`, `og:image`, JSON-LD, `sitemap.xml` ve `robots.txt`'deki bütün mutlak adresler buradan üretilir.
- **Sayfa bilgileri:** Başlık, açıklama ve dizine eklenip eklenmeyeceği `frontend/src/seo.js` içindeki
  `PAGES`'te tutulur. Sayfalar bunları `usePageMeta()` ile uygular; aynı bilgiler build'de HTML'e yazılır.
  Yeni bir herkese açık rota eklerseniz `App.jsx`'in yanında `PAGES`'e de ekleyin.
- **Dizine eklenmeyenler:** Kayıt, giriş, 404, `/panel` ve `/yonetim` sayfaları `noindex` alır.
  `robots.txt` `/panel`, `/yonetim`, `/api/` ve `/django-admin/` yollarının taranmasını engeller.
- **Fiyatlar (JSON-LD):** Üç paketin aylık ve yıllık fiyatları `frontend/src/site.js`'teki `PLANS`'tan
  üretilir; fiyat değişince yalnızca orayı güncellemek yeterlidir.
- **Prerender:** `vite build` sonrasında `src/entry-server.jsx` SSR olarak derlenir ve
  `scripts/prerender.mjs` her sayfayı `react-dom/server` ile render eder. Ek bir eklenti veya tarayıcı
  (Puppeteer) gerekmez ve rotalar `App.jsx`'te olduğu gibi kalır. API'den gelen bölümler (SSS, tehdit
  kaynakları) yükleniyor hâliyle üretilir ve tarayıcıda dolar. Render sırasında React uyarı verirse build durur.

`npm run build` sonrası `frontend/dist`:

| Dosya | Ne için |
| --- | --- |
| `index.html`, `<sayfa>/index.html` | Herkese açık sayfalar (ör. `sss/index.html`) |
| `spa.html` | `/panel` ve `/yonetim` altındaki her adres için içeriksiz uygulama kabuğu (`noindex`) |
| `404.html` | Bilinmeyen adresler, HTTP 404 koduyla |
| `robots.txt`, `sitemap.xml` | Arama motorları |
| `csp-script-hash.txt` | Satır içi JSON-LD betiğinin `'sha256-...'` hash'i; nginx'teki Content-Security-Policy'ye yazılır (aşağıda) |

`npm run preview` bu yönlendirmeyi yerelde taklit eder. Yayında web sunucusu da aynı kuralları uygulamalıdır.
HTTPS, güvenlik başlıkları ve Content-Security-Policy dâhil eksiksiz örnek:
[`deploy/nginx.conf.example`](deploy/nginx.conf.example). Özeti:

```nginx
root /var/www/famsecur/dist;
location /api/ {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;   # istemcinin gönderdiğini ezer
    proxy_set_header X-Forwarded-Proto $scheme;
}
# /django-admin/ aynı proxy ayarlarıyla; /static/ → collectstatic çıktısı
location ~ ^/(panel|yonetim)(/|$) { try_files /spa.html =404; }
location / { try_files $uri $uri/index.html =404; }
error_page 404 /404.html;
```

Bu düzende Django için şu ortam değişkenleri **gereklidir** (bkz. [Üretim notları](#üretim-notları)):

- `DJANGO_NUM_PROXIES=1`: hız sınırı istemcinin adresini nginx'in yazdığı `X-Forwarded-For`'dan okur.
  nginx'in önünde ayrıca bir CDN ya da yük dengeleyici varsa nginx'te `set_real_ip_from` ve
  `real_ip_header` ile `$remote_addr`'ı gerçek istemci adresine çevirin; yoksa bütün ziyaretçiler tek
  adres sayılır.
- `DJANGO_SECURE_PROXY_SSL_HEADER=1`: isteğin HTTPS olduğu `X-Forwarded-Proto`'dan anlaşılır (aksi hâlde
  `SECURE_SSL_REDIRECT` sonsuz yönlendirme döngüsüne girer).
- `DJANGO_ALLOWED_HOSTS=<gerçek alan adı>` (ör. `famsecur.com,www.famsecur.com`): nginx `Host` başlığını
  olduğu gibi iletir; Django yalnızca bu adlara yanıt verir. Örnekteki `default_server` blokları tanımsız
  adlarla gelen istekleri Django'ya ulaşmadan keser.

**Güvenlik başlıkları.** Statik sayfalarda (herkese açık sayfalar, `/panel`, `/yonetim`, 404)
`Strict-Transport-Security`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy` (kamera,
mikrofon, konum kapalı), `X-Frame-Options` ve `Content-Security-Policy` nginx'ten gelir. `/api/` ve
`/django-admin/` yanıtlarında bu başlıkları Django kendisi gönderir; nginx orada yalnızca
`Permissions-Policy` ekler. Böylece başlıklar iki kez gitmez ve uygulamanın CSP'si yönetim paneliyle
Swagger sayfasını bozmaz. nginx `add_header`'ları yalnızca kendi `add_header`'ı olmayan konumlara
devrettiği için statik konumlara yeni bir `add_header` eklerseniz bütün başlık bloğunu oraya kopyalayın.

**Content-Security-Policy ve JSON-LD hash'i.** Politika satır içi betik ve stile izin vermez
(`'unsafe-inline'` yok). Sayfadaki tek satır içi betik, build'de eklenen JSON-LD'dir; onun hash'i
`script-src`'ye yazılır. Hash fiyatlar (`PLANS`) ya da `VITE_SITE_URL` değişince değişir:

1. `npm run build` hash'i `frontend/dist/csp-script-hash.txt` dosyasına yazar ve her HTML sayfasındaki
   satır içi betiğin bu hash'le eşleştiğini doğrular (`scripts/check-csp-hash.mjs`; eşleşmezse build durur).
   Prerender edilen bütün sayfalar aynı JSON-LD'yi kullandığı için tek hash yeterlidir.
2. Dosyanın içeriğini (tırnaklarıyla, ör. `'sha256-AbC...='`) nginx ayarındaki
   `set $famsecur_csp_script_hash "...";` satırına yazın ya da dağıtım betiğinde üretip `include` edin
   (komut örnek dosyada).
3. `sudo nginx -t && sudo systemctl reload nginx`.

JSON-LD bir veri bloğu olduğu için tarayıcılar onu çalıştırmaz ve HTML standardına göre CSP denetimine de
sokmaz; hash'in eskimesi siteyi bozmaz ama politikanın güncel kalması için her fiyat değişikliğinde
yenileyin. Stiller `/assets/*.css` dosyasındadır; prerender edilen HTML'de `style="..."` ya da `<style>`
yoktur, paneldeki çubuk genişlikleri JavaScript ile (`element.style`) verildiği için CSP'ye takılmaz.
Fontlar build'de CSS'e `data:` olarak gömülmez, ayrı dosya olarak çıkar (`vite.config.js`,
`assetsInlineLimit`); bu sayede `font-src 'self'` yeterlidir.
API ayrı bir alan adındaysa (`VITE_API_URL`) o adresi `$famsecur_api_origin` ile `connect-src`'ye ekleyin.

Yayından sonra Google Search Console'da alan adı mülkünü doğrulayın, `https://<alan-adı>/sitemap.xml`
adresini gönderin ve ana sayfayı URL denetimi aracıyla kontrol edin.

## CI ve güvenlik taramaları

Her `main` push'unda, her pull request'te ve elle (**Actions → CI → Run workflow**)
[`.github/workflows/ci.yml`](.github/workflows/ci.yml) çalışır. Aynı dalda yeni bir
commit gelince eski çalışma iptal edilir. İş akışının belirteci yalnızca okuma
yetkisiyle çalışır; SARIF yükleyen iki iş ayrıca `security-events: write` alır.
Üçüncü taraf action'lar tam commit SHA'sına, testlerdeki PostgreSQL ve Redis
servis imajları digest'ine sabitlenmiştir (`postgres:18.7-alpine@sha256:...`,
`redis:7.4.12-alpine@sha256:...`; [`compose.yaml`](compose.yaml) aynı imajları
kullanır. Dependabot servis imajlarını güncellemediği için yeni sürümde elle
güncellenir).

| İş | Ne denetler | Ne zaman kırmızı olur |
| --- | --- | --- |
| `backend-test` (Python 3.11, 3.13; PostgreSQL) ve `backend-test (Python 3.13, sqlite)` | `python manage.py test tests`: ilk ikisi PostgreSQL 18 servisinde (eşzamanlı yenileme testi dâhil), üçüncüsü `DATABASE_URL`'siz SQLite'ta; hepsi Redis servisiyle (Redis entegrasyon testi burada koşar), eksik migration (`makemigrations --check --dry-run`), üretim ayarları (`check --deploy --fail-level WARNING`, anahtarlar iş içinde rastgele üretilir) | Test hatası, eksik migration ya da herhangi bir deploy uyarısı |
| `backend-audit` | `pip-audit --require-hashes --disable-pip -r backend/requirements.txt`: kilit dosyasındaki sabit sürümlerde bilinen açıklar | Herhangi bir bulgu |
| `frontend` (Node 20, 22) | `npm ci`, `npm run build` (prerender dâhil), CSP hash kontrolü, `npm audit --audit-level=high` | Build/CSP hatası ya da high/critical açık |
| `secrets` | gitleaks 8.30.1 ile **tüm git geçmişinde** gizli bilgi (ikili dosya checksum'la doğrulanır) | Allowlist dışında bir bulgu |
| `trivy` | Dosya sisteminde bağımlılık açığı, gizli bilgi ve yanlış yapılandırma (HIGH/CRITICAL, düzeltmesi olanlar); SARIF Security sekmesine yüklenir | HIGH/CRITICAL bulgu |
| `semgrep` | `p/django`, `p/python`, `p/react`, `p/javascript`, `p/secrets` kural setleriyle statik analiz (hesapsız, ölçüm kapalı); SARIF Security sekmesine yüklenir | Herhangi bir bulgu (`--error`) |

Bağımlılıklar [`.github/dependabot.yml`](.github/dependabot.yml) ile haftalık
güncellenir (pip, npm, GitHub Actions; minor/patch güncellemeleri ekosistem
başına tek PR). Açık bildirimi: [`SECURITY.md`](SECURITY.md).

**Bir bulgu çıkınca.** Önce gerçek mi diye bakın; işin logunda kural kimliği,
dosya ve satır yazar, trivy ve semgrep bulguları **Security → Code scanning**
altında da görünür.

1. **Gerçek açıksa** düzeltin: bağımlılıksa sürümü yükseltin (`npm install paket@sürüm`,
   `requirements.in`'de alt sınır ve kilidi yeniden üretme, bkz. [Bağımlılık kilidi](#bağımlılık-kilidi)), koddaysa kodu düzeltip test ekleyin. Gizli
   bilgi sızdıysa önce anahtarı iptal edip yenisini üretin; geçmişten silmek
   tek başına yetmez.
2. **Yanlış pozitifse** yalnızca o bulguyu, gerekçesiyle bastırın (aşağıdaki
   tablo). Bir aracı kapatmak, işe `continue-on-error` eklemek ya da bir kuralı
   tümden devre dışı bırakmak yasaktır.
3. **Düzeltmesi henüz yoksa ve risk kabul ediliyorsa** (ör. kullanılmayan bir
   kod yolundaki bağımlılık açığı) son geçerlilik tarihiyle bastırın; tarih
   geçince iş yeniden kırmızı olur ve karar tekrar gözden geçirilir.

| Araç | Nerede bastırılır | Biçim |
| --- | --- | --- |
| gitleaks | [`.gitleaks.toml`](.gitleaks.toml) | `[[allowlists]]`: `targetRules`, dosya yolu **ve** değerin kendisi (ikisi birden) ile, yanında neden güvenli olduğu. Varsayılan kurallar `useDefault = true` ile açık kalır |
| semgrep | İlgili satırın sonunda | `# nosemgrep: <kural-id>` (JS'te `// nosemgrep: <kural-id>`) ve gerekçe yorumu. [`.semgrepignore`](.semgrepignore) yalnızca veri/çıktı klasörleri içindir |
| trivy | `.trivyignore` (bugün gerek yok, dosya yok) | Her satırda bulgu kimliği, `exp:YYYY-AA-GG` ve bir üstteki yorum satırında gerekçe |
| pip-audit | Bastırılmaz | Sürümü yükseltin; düzeltme yoksa `pip-audit --ignore-vuln <ID>` iş akışına gerekçesiyle eklenir |
| npm audit | Bastırılmaz | Sürümü yükseltin (`npm audit fix`, gerekirse `overrides`) |

## Proje yapısı

```
backend/
  config/      ayarlar, URL'ler, ortak hata biçimi, API şeması, Redis hatasına dayanıklı hız sınırı (throttling.py)
  accounts/    kullanıcı modeli, kayıt/giriş/çıkış, rol izinleri, kullanıcı yönetimi
  shield/      aile, politika, cihaz, beyaz/engel listesi, olay, tehdit kaynağı, onay, günlük özet, karar motoru
    default_sources.py   varsayılan yetişkin içerik ve kumar listeleri
    fetchers.py          kaynakları adresinden indirme ve ayrıştırma
    scheduler.py         günlük otomatik güncelleme
    summary.py           Aile Plus günlük özeti
    ml_risk.py           yapay zekâ modelini yükleyip tahmin yapan yardımcı
    feeds/               resmî kumar havuzunun depodaki yedek kopyası
  content/     SSS, iletişim talepleri, seed_demo ve seed_families komutları
  ml/          yapay zekâ risk modeli: eğitim betiği, ortak ön işleme ve kayıtlı model
  tests/       152 test: test_api, test_security, test_packages, test_production, test_cache, test_gambling_sources, test_adult_sources
frontend/
  src/api.js            REST istemcisi (bellekte erişim anahtarı, çerezle yenileme, hata yönetimi)
  src/auth.jsx          oturum durumu
  src/site.js           iletişim, satıcı, paketler (PLANS), veri envanteri, kaynaklar ve lisanslar (SOURCES)
  src/components/       ortak bileşenler (düzenler, form alanı, tablo sayfalama, bildirim)
  src/pages/public/     tanıtım sitesi, SSS, iletişim, giriş, kayıt, yasal metinler, kaynaklar ve lisanslar
  src/pages/panel/      ebeveyn paneli
  src/pages/admin/      yönetim paneli
  src/seo.js            sayfa başlıkları/açıklamaları, sitemap, robots ve JSON-LD üretimi
  src/entry-server.jsx  build sırasında statik HTML üretimi için sunucu tarafı giriş
  scripts/prerender.mjs herkese açık sayfaları dist'e HTML olarak yazar
  scripts/check-csp-hash.mjs  satır içi JSON-LD'nin dist/csp-script-hash.txt ile eşleştiğini doğrular
deploy/
  nginx.conf.example    HTTPS, ters vekil başlıkları, güvenlik başlıkları ve CSP içeren nginx örneği
  redis.md              hız sınırı için Redis kurulumu: yalnızca 127.0.0.1, şifre/ACL, env dosyası izinleri
  postgresql.md         üretim veritabanı: kurulum, DATABASE_URL, SQLite'tan veri taşıma, yedekleme
compose.yaml            yerel geliştirme için PostgreSQL ve Redis (docker compose up -d)
.github/CODEOWNERS      backend/ml/model/ (yapay zekâ modeli ve özeti) değişiklikleri için depo sahibinin onayı
.github/workflows/ci.yml  testler, build ve güvenlik taramaları (bkz. CI ve güvenlik taramaları)
.github/dependabot.yml  haftalık bağımlılık güncellemeleri
.gitleaks.toml          gitleaks ayarı ve depoda bilerek duran değerlerin dar istisnaları
.semgrepignore          semgrep'in taramadığı veri/çıktı klasörleri
SECURITY.md             güvenlik açığı bildirme
```
