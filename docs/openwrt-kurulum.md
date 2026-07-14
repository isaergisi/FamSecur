# Router / DNS kurulumu

Bu kılavuz ev ağına sahip bir yönetici içindir. Önce masaüstü ya da Raspberry
Pi/mini PC üzerinde MVP'yi test edin; doğrudan router'a kurulum ancak cihazda
uygun Python ortamı ve kalıcı depolama varsa önerilir.

## 1. FamSecur sunucusunu başlatma

Sunucunun LAN IP'sini sabitleyin; örneğin `192.168.1.2`.

```powershell
# Panel (ilk kurulumda yalnızca bu makinede açılır)
cd backend
python app.py

# Ayrı terminal: DNS proxy
cd backend
python dns_proxy.py --listen 0.0.0.0 --port 53
```

53 numaralı port Linux'ta ayrıcalıklı olabilir. Üretimde servisi root olarak
çalıştırmak yerine yalnızca port bağlama yetkisi verin veya router üzerinde
53'ü bu sunucunun daha yüksek bir portuna yönlendirin. Paneli LAN'a açmak
gerekiyorsa `FAMSECUR_HOST=0.0.0.0` kullanın ve ters proxy + HTTPS + yalnızca
ebeveyn cihazları için firewall kuralı ekleyin.

Görünür engel sayfası isteniyorsa sunucuda ayrıca HTTP engel sayfası çalışır.
Varsayılanı `0.0.0.0:8081`'dir. Portal IP'sini panelden sunucunun LAN IP'si
olarak ayarlayın; ardından ters proxy ile bu hizmeti **yalnızca bu IP üzerinde**
80 numaralı porta yayınlayın veya ayrıcalıklı port bağlama izni vererek
`FAMSECUR_BLOCK_PORT=80` kullanın. DNS ile bu IP'ye giden HTTPS için temiz
uyarı gösterilemeyeceğini unutmayın.

## 2. OpenWrt: DHCP ile DNS sunucusunu duyurma

OpenWrt'de SSH ile aşağıdaki örnek uygulanabilir. IP'yi kendi FamSecur
sunucunuza göre değiştirin. Mevcut DHCP seçeneklerinizi önce yedekleyin.

```sh
uci add_list dhcp.lan.dhcp_option='6,192.168.1.2'
uci commit dhcp
/etc/init.d/dnsmasq restart
```

Yeni DHCP alan cihazlar DNS olarak FamSecur'u kullanır. Eski kiralamaların
yenilenmesi için cihazı Wi-Fi'dan çıkarıp tekrar bağlayın.

## 3. OpenWrt: port 53'ü zorla yönlendirme

Bir cihaz kendi DNS'ini seçse bile, LAN'dan çıkan klasik UDP/TCP 53 trafiğini
FamSecur'a yönlendirmek için örnek firewall kuralı:

```sh
uci add firewall redirect
uci set firewall.@redirect[-1].name='Force-DNS-to-FamSecur'
uci set firewall.@redirect[-1].src='lan'
uci set firewall.@redirect[-1].proto='tcp udp'
uci set firewall.@redirect[-1].src_dport='53'
uci set firewall.@redirect[-1].dest='lan'
uci set firewall.@redirect[-1].dest_ip='192.168.1.2'
uci set firewall.@redirect[-1].dest_port='53'
uci commit firewall
/etc/init.d/firewall restart
```

OpenWrt sürümü ve firewall yapılandırması farklı olabilir. Kuraldan sonra bir
LAN cihazında hem normal DNS çözümlemesini hem de `casino-sample.invalid`
sorgusunun NXDOMAIN döndüğünü doğrulayın. Router'ın kendi DNS'i veya misafir
ağı için ayrı zone kullanıyorsanız kuralı ilgili zone'a uyarlayın.

## 4. Pi-hole ve BIND9 ile birlikte kullanma

FamSecur ve başka bir DNS sunucusu aynı IP/port üzerinde dinleyemez. Uygun
zincirlerden birini seçin:

- **Pi-hole → FamSecur → upstream:** Pi-hole reklam filtresi ve yerel kayıtları
  korur; Pi-hole özel dnsmasq yapılandırmasına `server=192.168.1.2#53` eklenir.
  FamSecur'un `upstream_dns` ayarı güvenilen resolver'a gider.
- **FamSecur → Pi-hole → upstream:** FamSecur `data/config.json` içindeki
  `upstream_dns` değerini Pi-hole IP'si yapar. Bu yol FamSecur kararını önce
  verir, sonra Pi-hole ek filtre uygular.
- **BIND9 → FamSecur:** BIND9 `options` içine `forward only;` ve FamSecur
  sunucusunu `forwarders` olarak ekleyin. BIND9 yerel zone'ları çözer, dış DNS
  sorgularını FamSecur'a iletir.

Örnek BIND9 parçası:

```conf
options {
  forward only;
  forwarders { 192.168.1.2; };
};
```

## 5. DoH/DoT ve VPN için gerçekçi politika

Port 53 yönlendirmesi şifreli DNS'i veya VPN tünelini kapsamaz. Router'da
istenirse DoT için 853 çıkışı, yönetilmeyen DoH resolver alan adları ve bilinen
VPN uçları kısıtlanabilir; ancak bu tam koruma değildir ve okul/iş VPN'lerini
de etkileyebilir. HTTPS trafiğini kırarak içerik incelemesi yapmak FamSecur'un
gizlilik yaklaşımının dışında tutulmalıdır. Ayrıntılı sınırlar
`gizlilik-guvenlik.md` belgesindedir.
