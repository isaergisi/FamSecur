# Resmi kumar alan adi havuzu

FamSecur, anahtar kelime tabanli risk degerlendirmesine ek olarak surumlenmis
bir alan adi havuzu kullanir. Bu havuz, DNS istegi listedeki alan adiyla ayniysa
veya onun alt alan adiyla bitiyorsa engel karari uretir.

## Mevcut surum

- Dosya: `backend/feeds/poland_official_gambling_domains_20260723.txt`
- Benzersiz normalize alan adi: 36.282
- Kaynak: Polonya Maliye Bakanligi aktif yasa disi kumar alan adi sicili
  (`https://hazard.mf.gov.pl/`)
- Kaynak anlik goruntusu: 21 Temmuz 2026, 12:08 UTC
- FamSecur'a aktarim: 23 Temmuz 2026

## Sinirlar

Kaynak bir ulkenin resmi sicilidir; alan adlarinin Turkiye'deki hukuki durumu
icin bagimsiz hukum olusturmaz. FamSecur bu veriyi koruma sinyali olarak
kullanir. Turkiye icin makinece okunabilir resmi bir kaynak saglanirsa ona
oncelik verilmelidir.

## Guncelleme ilkesi

Yeni surum, eski dosyanin uzerine yazilmadan tarih iceren yeni bir dosya olarak
eklenmelidir. Boylece bir engel kararinin hangi veri surumune dayandigi
denetlenebilir.
