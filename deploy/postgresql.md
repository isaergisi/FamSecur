# PostgreSQL (üretim veritabanı)

Üretimde FamSecur PostgreSQL ile çalışır: `DATABASE_URL` verilince Django PostgreSQL'e, verilmeyince
`backend/db.sqlite3` dosyasına bağlanır. SQLite yalnızca yerel geliştirme ve değerlendirme içindir: aynı anda
tek yazmaya izin verir, gunicorn'un birden fazla worker'ı yoğun anda yazınca istekler "database is locked"
hatasıyla düşer. Eşzamanlı yenileme isteklerinde satır kilidi de (README, "Oturum yönetimi") PostgreSQL'de
kullanılır. `DATABASE_URL` unutulursa
`python manage.py check --deploy` `famsecur.W001` uyarısı verir. Testler CI'da PostgreSQL 18 ile koşar;
desteklenen en eski sürüm Django'nun istediği PostgreSQL 14'tür.

## Kurulum (Debian / Ubuntu)

PostgreSQL'i Django ile aynı sunucuda çalıştırın ve dışarıya açmayın:

```bash
sudo apt install postgresql
# Şifre: python -c "import secrets; print(secrets.token_urlsafe(32))"
sudo -u postgres psql -c "CREATE ROLE famsecur LOGIN PASSWORD '<uzun-rastgele-sifre>';"
sudo -u postgres createdb --owner famsecur --encoding UTF8 famsecur
```

`famsecur` rolü süper kullanıcı değildir ve yalnızca kendi veritabanının sahibidir; migration'lar için bu
yeterlidir. Debian'ın varsayılan ayarında PostgreSQL yalnızca `localhost`'ta dinler
(`/etc/postgresql/<sürüm>/main/postgresql.conf` içinde `listen_addresses = 'localhost'`); bunu `'*'` yapmayın.

## Ortam dosyası

```bash
# /srv/famsecur/.env
DATABASE_URL=postgres://famsecur:<uzun-rastgele-sifre>@127.0.0.1:5432/famsecur

sudo chown root:root /srv/famsecur/.env
sudo chmod 600 /srv/famsecur/.env
```

Şifrede `@`, `:`, `/`, `#`, `?` ya da `%` varsa URL kodlamasıyla yazın (ör. `@` → `%40`); `token_urlsafe`
bu karakterleri üretmez. Veritabanı başka bir sunucudaysa bağlantıyı TLS ile kurun
(`...famsecur?sslmode=require`) ve güvenlik duvarında 5432'ye yalnızca uygulama sunucusundan izin verin.
Unix soketiyle bağlanmak için soket dizini URL kodlamasıyla host yerine yazılır:
`postgres://famsecur:<sifre>@%2Fvar%2Frun%2Fpostgresql/famsecur`.

Sonra tabloları oluşturun ve bağlantıyı deneyin:

```bash
cd /srv/famsecur/backend
set -a && . /srv/famsecur/.env && set +a
.venv/bin/python manage.py migrate
.venv/bin/python manage.py check --deploy    # famsecur.W001 çıkmamalı
```

Django bağlantıyı istekler arasında 10 dakika açık tutar (`conn_max_age=600`) ve kullanmadan önce kopup
kopmadığını denetler; PostgreSQL yeniden başlatılsa da uygulamayı yeniden başlatmak gerekmez. gunicorn'un
her worker'ı bir bağlantı açar; varsayılan `max_connections = 100` birkaç worker için fazlasıyla yeter.

## SQLite'tan veri taşımak

Daha önce SQLite ile çalışan bir kurulumun verisi Django'nun kendi araçlarıyla taşınır. İçerik türleri ve
izinler `migrate` sırasında yeniden oluşturulduğu için dışarıda bırakılır:

```bash
cd backend
umask 077    # dışa aktarılan dosya yalnızca size okunur olsun (şifre özetleri ve e-postalar içerir)
# 1) SQLite'taki veriyi dışa aktar (DATABASE_URL tanımsızken)
python manage.py dumpdata --natural-foreign --natural-primary \
    -e contenttypes -e auth.permission -e admin.logentry -e sessions \
    -o /tmp/famsecur-veri.json
# 2) Boş PostgreSQL veritabanında tabloları kur ve veriyi yükle
export DATABASE_URL=postgres://famsecur:<sifre>@127.0.0.1:5432/famsecur
python manage.py migrate
python manage.py loaddata /tmp/famsecur-veri.json
# 3) İşiniz bitince dosyayı silin
rm /tmp/famsecur-veri.json
```

`loaddata` kimlik sayaçlarını (sequence) kendisi günceller; taşıma sonrasında yeni kayıtlar çakışmadan eklenir.
Taşımadan önce siteyi durdurun ki arada yazılan kayıtlar kaybolmasın.

## Yedekleme

```bash
# Günlük yedek (cron ya da systemd timer ile). Dosya şifre özetleri ve e-postalar içerir: ">" yönlendirmesi
# komutu çalıştıran kullanıcı (ör. root) adına dosyayı açar, umask 077 onu yalnızca o kullanıcıya okunur yapar.
umask 077
sudo -u postgres pg_dump --format=custom famsecur > /var/backups/famsecur-$(date +%F).dump
# Geri yükleme (boş veritabanına). Dosyayı postgres kullanıcısı okuyamadığı için standart girdiden verilir:
sudo -u postgres pg_restore --dbname famsecur --no-owner --role famsecur < /var/backups/famsecur-AAAA-GG-AA.dump
```
