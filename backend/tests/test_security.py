import email.message
import hashlib
import io
import os
import socket
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from unittest import mock

from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.throttling import ScopedRateThrottle

from accounts.models import User
from shield import fetchers, ml_risk, scheduler
from shield.models import BlockEvent, Family, ThreatSource

from .test_api import BaseAPITest

BACKEND_DIR = Path(__file__).resolve().parent.parent
COOKIE = settings.REFRESH_COOKIE_NAME
# Üretim ayarlarıyla açılan alt süreçler için: DEBUG kapalıyken REDIS_URL zorunludur. Ayarlar yüklenirken
# Redis'e bağlanılmaz; bu testlerde önbellek kullanılmadığından çalışan bir Redis gerekmez.
TEST_REDIS_URL = "redis://127.0.0.1:6379/15"


class LogoutAndBlacklistTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.register()
        self.login_as()

    def test_refresh_is_rejected_after_logout(self):
        token = self.client.cookies[COOKIE].value
        self.assertEqual(self.client.post("/api/auth/logout/", {}, format="json").status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.client.cookies[COOKIE].value, "")  # çerez silindi
        response = self.client.post("/api/auth/refresh/", {"refresh": token}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(set(response.data), {"detail", "errors"})
        self.assertIn("yeniden giriş", response.data["detail"])

    def test_logout_with_invalid_or_missing_token_returns_400(self):
        response = self.client.post("/api/auth/logout/", {"refresh": "gecersiz"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"], {})
        self.assertIn("geçersiz", response.data["detail"])
        self.client.cookies.clear()
        self.assertEqual(self.client.post("/api/auth/logout/", {}, format="json").status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_twice_returns_400(self):
        token = self.client.cookies[COOKIE].value
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": token}, format="json").status_code, 204)
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": token}, format="json").status_code, 400)

    def test_rotated_refresh_token_cannot_be_reused(self):
        old = self.client.cookies[COOKIE].value
        response = self.client.post("/api/auth/refresh/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("refresh", response.data)
        self.assertNotEqual(self.client.cookies[COOKIE].value, old)
        self.client.cookies.clear()
        response = self.client.post("/api/auth/refresh/", {"refresh": old}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_without_cookie_returns_401_in_turkish(self):
        self.client.cookies.clear()
        response = self.client.post("/api/auth/refresh/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("Oturum bulunamadı", response.data["detail"])
        self.assertEqual(response.data["errors"], {})

    def test_password_change_blacklists_all_refresh_tokens(self):
        other_device = self.client.cookies[COOKIE].value
        self.login_as()  # ikinci oturum
        second = self.client.cookies[COOKIE].value
        response = self.client.post(
            "/api/auth/change-password/",
            {"current_password": "Guclu.Sifre123", "new_password": "Yeni.Guclu.456"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        current = self.client.cookies[COOKIE].value
        self.assertNotIn(current, {other_device, second})
        self.client.cookies.clear()
        for token in (other_device, second):
            self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": token}, format="json").status_code, 401)
        # Şifreyi değiştiren oturum yeni anahtarıyla sürer.
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": current}, format="json").status_code, 200)


class RefreshCookieTests(BaseAPITest):
    def assert_refresh_cookie(self, response, secure=False):
        self.assertNotIn("refresh", response.data)
        self.assertIn("access", response.data)
        cookie = response.cookies[COOKIE]
        self.assertTrue(cookie.value)
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")
        self.assertEqual(cookie["path"], "/api/auth/")
        self.assertEqual(bool(cookie["secure"]), secure)
        self.assertEqual(int(cookie["max-age"]), 7 * 24 * 3600)

    def test_register_login_and_refresh_set_httponly_cookie(self):
        response = self.register()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assert_refresh_cookie(response)
        self.assert_refresh_cookie(self.login_as())
        self.assert_refresh_cookie(self.client.post("/api/auth/refresh/", {}, format="json"))

    @override_settings(REFRESH_COOKIE_SECURE=True)
    def test_cookie_is_secure_when_configured(self):
        self.register()
        self.assert_refresh_cookie(self.login_as(), secure=True)

    def test_cors_allows_credentials_for_frontend_origin(self):
        origin = "http://localhost:5173"
        response = self.client.options(
            "/api/auth/refresh/", HTTP_ORIGIN=origin, HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST"
        )
        self.assertEqual(response["Access-Control-Allow-Origin"], origin)
        self.assertEqual(response["Access-Control-Allow-Credentials"], "true")


class ThrottleAndSearchTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        User.objects.create_user("admin@example.com", "Guclu.Sifre123", role=User.Role.ADMIN)
        self.register()
        ThreatSource.objects.create(name="Test USOM", category="phishing", domains="sahte-banka-giris.com")

    def test_rates_are_configured(self):
        rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        for scope in ("blocked_domains", "admin_blocked_domains", "threat_summary"):
            self.assertIn(scope, rates)

    def assert_throttled(self, path, scope):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {scope: "2/minute"}):
            for _ in range(2):
                self.assertEqual(self.client.get(path).status_code, status.HTTP_200_OK)
            response = self.client.get(path)
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(response.data["errors"], {})
        self.assertTrue(response.data["detail"])

    def test_parent_blocked_domains_is_throttled(self):
        self.login_as()
        self.assert_throttled("/api/blocked-domains/", "blocked_domains")

    def test_admin_blocked_domains_is_throttled(self):
        self.login_as("admin@example.com")
        self.assert_throttled("/api/admin/blocked-domains/", "admin_blocked_domains")

    def test_threat_source_summary_is_throttled(self):
        self.assert_throttled("/api/threat-sources/summary/", "threat_summary")

    def test_short_search_is_rejected(self):
        self.login_as("admin@example.com")
        for path in ("/api/admin/blocked-domains/", "/api/blocked-domains/"):
            response = self.client.get(path, {"search": " a "})
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("en az 2 karakter", response.data["detail"])
            self.assertIn("search", response.data["errors"])
            self.assertEqual(self.client.get(path, {"search": "sa"}).status_code, status.HTTP_200_OK)
            self.assertEqual(self.client.get(path, {"search": ""}).status_code, status.HTTP_200_OK)


class SchedulerLockTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.path = os.path.join(tempfile.mkdtemp(), "zamanlayici.lock")

    def test_only_one_holder_at_a_time(self):
        first = scheduler.try_lock(self.path)
        self.assertIsNotNone(first)
        self.assertIsNone(scheduler.try_lock(self.path))  # başka bir worker kilidi alamaz
        first.close()
        second = scheduler.try_lock(self.path)  # sahibi kapanınca kilit devralınır
        self.assertIsNotNone(second)
        second.close()

    def test_runs_without_lock_when_no_lock_module(self):
        with mock.patch.object(scheduler, "fcntl", None), mock.patch.object(scheduler, "msvcrt", None):
            self.assertIs(scheduler.try_lock(self.path), scheduler.NO_LOCK)
            self.assertIs(scheduler.try_lock(self.path), scheduler.NO_LOCK)

    def test_holds_lock_skips_tasks_in_second_process(self):
        other = scheduler.try_lock(self.path)
        try:
            with mock.patch.dict(os.environ, {"FAMSECUR_SCHEDULER_LOCK": self.path}), \
                    mock.patch.object(scheduler, "_lock_handle", None):
                self.assertFalse(scheduler.holds_lock())
                other.close()
                other = None
                self.assertTrue(scheduler.holds_lock())
                scheduler._lock_handle.close()
        finally:
            if other:
                other.close()

    def test_refresh_sources_command_also_prunes_expired_events(self):
        # Worker'larda zamanlayıcı kapalıyken (FAMSECUR_AUTO_UPDATE=0) cron/systemd yalnızca bu komutu çalıştırır.
        self.register()
        family = Family.objects.get(owner__email="veli@example.com")
        old = BlockEvent.objects.create(family=family, domain="a.com", category="gambling", score=90,
                                        reasons=[], enforcement_mode="silent")
        BlockEvent.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(days=family.policy.retention_days + 1)
        )
        ThreatSource.objects.update(auto_update=False)
        call_command("refresh_sources", "--no-prune", stdout=io.StringIO())
        self.assertEqual(family.events.count(), 1)
        out = io.StringIO()
        call_command("refresh_sources", stdout=out)
        self.assertEqual(family.events.count(), 0)
        self.assertIn("1 engel olayı silindi", out.getvalue())


def run_manage(*args, **env):
    """Ayarları verilen ortam değişkenleriyle ayrı bir süreçte yükler."""
    full_env = {key: value for key, value in os.environ.items() if key != "DATABASE_URL"}
    full_env.update(env)
    return subprocess.run(
        [sys.executable, "manage.py", *args], cwd=BACKEND_DIR, env=full_env, capture_output=True, text=True, timeout=120
    )


PRINT_DB = "from django.conf import settings; d = settings.DATABASES['default']; print(d['ENGINE'], d['NAME'], d.get('HOST', ''))"


class DatabaseSettingsTests(BaseAPITest):
    def test_database_url_selects_postgresql(self):
        result = run_manage("shell", "-c", PRINT_DB, DATABASE_URL="postgres://famsecur:gizli@db.example:5432/famsecur")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[-1].split(), ["django.db.backends.postgresql", "famsecur", "db.example"])

    def test_sqlite_is_default(self):
        result = run_manage("shell", "-c", PRINT_DB)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.splitlines()[-1].startswith("django.db.backends.sqlite3 "))

    def test_postgresql_scheme_is_accepted(self):
        result = run_manage("shell", "-c", PRINT_DB, DATABASE_URL="postgresql://famsecur:gizli@db.example/famsecur")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[-1].split()[0], "django.db.backends.postgresql")

    def test_blank_database_url_falls_back_to_sqlite(self):
        # .env dosyasında "DATABASE_URL=" ya da boşluk bırakılması hata değil, SQLite demektir.
        result = run_manage("shell", "-c", PRINT_DB, DATABASE_URL="  ")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.splitlines()[-1].startswith("django.db.backends.sqlite3 "))

    def test_database_url_with_password_is_not_a_django_setting(self):
        # DEBUG açıkken hata sayfası ayarları listeler; DATABASES'teki PASSWORD gizlenir ama ham URL gizlenmezdi.
        code = "from django.conf import settings; print(hasattr(settings, 'DATABASE_URL'))"
        result = run_manage("shell", "-c", code, DATABASE_URL="postgres://famsecur:gizli@db.example/famsecur")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[-1], "False")

    def test_non_postgresql_database_url_is_refused(self):
        # Yalnızca PostgreSQL desteklenir ve testlerden geçer; MySQL vb. açık bir hatayla reddedilir.
        for url in ("mysql://famsecur:gizli@db.example/famsecur", "sqlite:///tmp/famsecur.db", "db.example:5432"):
            with self.subTest(url=url):
                result = run_manage("shell", "-c", PRINT_DB, DATABASE_URL=url)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("ImproperlyConfigured", result.stderr)
                self.assertIn("DATABASE_URL ortam değişkeni postgres://", result.stderr)
                self.assertNotIn("gizli", result.stderr)  # şifre hata mesajına yazılmaz


# Yalnızca ayar testleri için: ayarlar yüklenirken veritabanına bağlanılmaz, çalışan PostgreSQL gerekmez.
TEST_DATABASE_URL = "postgres://famsecur:sahte@127.0.0.1:5432/famsecur"
DEPLOY_ENV = {
    "DJANGO_DEBUG": "0",
    "DJANGO_SECRET_KEY": "sahte-ama-uzun-ve-rastgele-gorunen-anahtar-Qx7!pL2#vN9$kR4^mW8&zT1",
    "DJANGO_JWT_SIGNING_KEY": "baska-bir-sahte-ama-uzun-jwt-imza-anahtari-Hd3!sK8#wB5$yN2^cF6&",
    "DJANGO_ALLOWED_HOSTS": "famsecur.example",
    "CSRF_TRUSTED_ORIGINS": "https://famsecur.example,https://www.famsecur.example",
    "REDIS_URL": TEST_REDIS_URL,
}


class DeploySettingsTests(BaseAPITest):
    def test_check_deploy_has_no_warnings(self):
        result = run_manage("check", "--deploy", "--fail-level", "WARNING", **DEPLOY_ENV, DATABASE_URL=TEST_DATABASE_URL)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no issues", result.stdout)

    def test_check_deploy_warns_about_sqlite(self):
        # DATABASE_URL unutulursa üretim sessizce SQLite'la açılmasın: check --deploy uyarır.
        result = run_manage("check", "--deploy", **DEPLOY_ENV)
        self.assertIn("famsecur.W001", result.stdout + result.stderr)
        self.assertIn("DATABASE_URL", result.stdout + result.stderr)
        strict = run_manage("check", "--deploy", "--fail-level", "WARNING", **DEPLOY_ENV)
        self.assertNotEqual(strict.returncode, 0)

    def test_sqlite_warning_is_only_for_deploy_checks(self):
        # Geliştirmede ve "check" (deploy'suz) çalıştırmada SQLite uyarısı çıkmaz.
        result = run_manage("check", "--fail-level", "WARNING", **DEPLOY_ENV)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("famsecur.W001", result.stdout + result.stderr)

    def test_production_values(self):
        code = (
            "from django.conf import settings as s; "
            "print(s.SECURE_SSL_REDIRECT, s.SECURE_HSTS_SECONDS, s.SECURE_HSTS_INCLUDE_SUBDOMAINS, "
            "s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.SECURE_CONTENT_TYPE_NOSNIFF, "
            "s.SECURE_PROXY_SSL_HEADER, s.CSRF_TRUSTED_ORIGINS, s.REFRESH_COOKIE_SECURE)"
        )
        result = run_manage(
            "shell", "-c", code,
            DJANGO_DEBUG="0", DJANGO_SECRET_KEY="x" * 60, DJANGO_JWT_SIGNING_KEY="y" * 60,
            DJANGO_SECURE_HSTS_SECONDS="31536000",
            DJANGO_SECURE_PROXY_SSL_HEADER="1", CSRF_TRUSTED_ORIGINS="https://famsecur.example",
            REDIS_URL=TEST_REDIS_URL,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines()[-1],
            "True 31536000 True True True True ('HTTP_X_FORWARDED_PROTO', 'https') ['https://famsecur.example'] True",
        )


PRINT_NUM_PROXIES = "from django.conf import settings; print(settings.REST_FRAMEWORK['NUM_PROXIES'])"


class ForwardedForThrottleTests(BaseAPITest):
    """Hız sınırı istemcinin gönderdiği X-Forwarded-For başlığıyla atlatılamamalı."""

    def login_from(self, forwarded_for):
        # Her denemede farklı hesap: hesap bazlı sınır (FS-001) değil, yalnızca IP sınırı ölçülür.
        return self.client.post(
            "/api/auth/login/", {"email": f"yok-{forwarded_for}@example.com", "password": "Yanlis.123"},
            format="json", HTTP_X_FORWARDED_FOR=forwarded_for,
        )

    def test_spoofed_forwarded_for_does_not_bypass_login_limit(self):
        self.assertEqual(settings.REST_FRAMEWORK["NUM_PROXIES"], 0)
        cache.clear()  # hız sınırı sayaçları önbellekte tutulur
        codes = [self.login_from(f"203.0.113.{i}").status_code for i in range(21)]  # auth: 20/dk
        self.assertIn(status.HTTP_429_TOO_MANY_REQUESTS, codes)
        self.assertEqual(codes[-1], status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertNotIn(status.HTTP_429_TOO_MANY_REQUESTS, codes[:20])

    def test_behind_one_proxy_only_the_address_it_appends_counts(self):
        cache.clear()
        with override_settings(REST_FRAMEWORK={**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}), \
                mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"auth": "2/minute"}):
            self.assertEqual(self.login_from("198.51.100.7").status_code, status.HTTP_401_UNAUTHORIZED)
            # İstemcinin başa eklediği sahte adres yok sayılır; vekilin eklediği son adres kimliktir.
            self.assertEqual(self.login_from("1.2.3.4, 198.51.100.7").status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertEqual(self.login_from("5.6.7.8, 198.51.100.7").status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            # Vekilin arkasındaki başka bir istemcinin sınırı ayrıdır.
            self.assertEqual(self.login_from("198.51.100.8").status_code, status.HTTP_401_UNAUTHORIZED)

    def num_proxies(self, value):
        return run_manage("shell", "-c", PRINT_NUM_PROXIES, DJANGO_NUM_PROXIES=value)

    def test_num_proxies_comes_from_environment(self):
        for value, expected in (("1", "1"), (" 2 ", "2"), ("", "0")):
            result = self.num_proxies(value)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip().splitlines()[-1], expected)

    def test_invalid_num_proxies_stops_startup(self):
        for value in ("-1", "iki", "1.5"):
            result = self.num_proxies(value)
            self.assertNotEqual(result.returncode, 0, value)
            self.assertIn("ImproperlyConfigured", result.stderr)
            self.assertIn("DJANGO_NUM_PROXIES", result.stderr)


ALLOWED_URL = "https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/gambling-onlydomains.txt"
PUBLIC_IP = "185.199.108.133"
INTERNAL_IPS = ("10.0.0.5", "169.254.169.254", "127.0.0.1", "192.168.1.10", "100.100.100.200", "0.0.0.0",
                "224.0.0.1", "::1", "fe80::1", "fd00::5", "::ffff:10.0.0.5", "::ffff:169.254.169.254")


def addrinfo(*ips):
    """socket.getaddrinfo yanıtı taklidi."""
    return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ips]


def resolver(table):
    """Sunucu adına göre adres döndüren sahte getaddrinfo; tabloda olmayan ad çözülemez."""
    def getaddrinfo(host, port, *args, **kwargs):
        if host not in table:
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        return addrinfo(*table[host])
    return getaddrinfo


class FakeResponse:
    def __init__(self, url, code=200, body=b"", location=None):
        self.url, self.code, self.body = url, code, body
        self.msg = "OK" if code == 200 else "Found"
        self.headers = email.message.Message()
        if location:
            self.headers["Location"] = location

    def info(self):
        return self.headers

    def geturl(self):
        return self.url

    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_https(routes):
    """Ağa çıkmadan yanıt veren HTTPS işleyicisi. routes: adres → ("body", bayt) ya da ("redirect", hedef).
    Gerçek işleyicinin yerine geçer; açıcıdaki yönlendirme işleyicisi ve denetimler gerçektir."""
    requested = []

    class Handler(urllib.request.BaseHandler):
        def __init__(self, context=None):
            pass

        def https_open(self, req):
            requested.append(req.full_url)
            kind, value = routes[req.full_url]
            if kind == "redirect":
                return FakeResponse(req.full_url, 302, location=value)
            return FakeResponse(req.full_url, 200, body=value)

    return mock.patch("shield.fetchers._PinnedHTTPSHandler", Handler), requested


class SourceUrlCheckTests(SimpleTestCase):
    """Tehdit kaynağı indirmesinde SSRF koruması (ağa çıkılmaz; ad çözümleme ve HTTPS işleyicisi taklit edilir)."""

    def assert_rejected(self, url, message, table=None):
        handler, requested = fake_https({})
        with mock.patch("socket.getaddrinfo", side_effect=resolver(table or {})) as getaddrinfo, handler:
            with self.assertRaises(fetchers.UnsafeSourceURL) as caught:
                fetchers._download(url, timeout=1)
        self.assertIsInstance(caught.exception, ValueError)
        self.assertIn(message, str(caught.exception))
        self.assertEqual(requested, [])  # istek hiç gönderilmedi
        return caught.exception, getaddrinfo

    def test_only_https_is_accepted(self):
        for url in ("http://raw.githubusercontent.com/a.txt", "ftp://raw.githubusercontent.com/a.txt",
                    "file:///etc/passwd"):
            _, getaddrinfo = self.assert_rejected(url, "https:// ile başlamalıdır")
            getaddrinfo.assert_not_called()

    def test_host_must_be_in_allow_list(self):
        for url in ("https://169.254.169.254/latest/meta-data/", "https://127.0.0.1/", "https://intranet.local/l.txt",
                    "https://raw.githubusercontent.com.saldirgan.example/l.txt", "https://githubusercontent.com/l.txt"):
            _, getaddrinfo = self.assert_rejected(url, "izin verilen sunucular arasında değil")
            getaddrinfo.assert_not_called()
        self.assert_rejected("https://raw.githubusercontent.com:8443/l.txt", "bağlantı noktası")

    def test_allowed_host_resolving_to_internal_address_is_rejected(self):
        for ip in INTERNAL_IPS:
            exc, _ = self.assert_rejected(ALLOWED_URL, "iç ağdaki", {"raw.githubusercontent.com": [ip]})
            self.assertNotIn(ip, str(exc))  # çözülen iç adres mesajda gösterilmez
        # Adreslerden yalnızca biri iç adres olsa bile reddedilir.
        self.assert_rejected(ALLOWED_URL, "iç ağdaki", {"raw.githubusercontent.com": [PUBLIC_IP, "10.0.0.5"]})

    def test_allowed_host_with_public_address_is_fetched(self):
        handler, requested = fake_https({ALLOWED_URL: ("body", b"kumar-ornek.example\n")})
        with mock.patch("socket.getaddrinfo", side_effect=resolver({"raw.githubusercontent.com": [PUBLIC_IP]})), handler:
            self.assertEqual(fetchers._download(ALLOWED_URL, timeout=1), b"kumar-ornek.example\n")
        self.assertEqual(requested, [ALLOWED_URL])

    def test_extra_hosts_come_from_settings(self):
        url = "https://liste.ornek.org/kumar.txt"
        self.assert_rejected(url, "izin verilen sunucular arasında değil")
        handler, _ = fake_https({url: ("body", b"a.example\n")})
        with override_settings(FAMSECUR_SOURCE_EXTRA_HOSTS=["Liste.Ornek.org"]), handler, \
                mock.patch("socket.getaddrinfo", side_effect=resolver({"liste.ornek.org": [PUBLIC_IP]})):
            self.assertEqual(fetchers._download(url, timeout=1), b"a.example\n")

    def test_redirect_to_internal_address_is_rejected(self):
        table = {"raw.githubusercontent.com": [PUBLIC_IP], "hazard.mf.gov.pl": ["10.0.0.5"]}
        for target, message in (
            ("https://hazard.mf.gov.pl/api/Register", "iç ağdaki"),  # izinli ad, iç adres
            ("https://169.254.169.254/latest/meta-data/", "izin verilen sunucular arasında değil"),
            ("http://169.254.169.254/latest/meta-data/", "https:// ile başlamalıdır"),
            ("/../../latest", None),  # aynı sunucuya göreli yönlendirme izinlidir (aşağıda gövde döner)
        ):
            routes = {ALLOWED_URL: ("redirect", target), "https://raw.githubusercontent.com/latest": ("body", b"x.example\n")}
            handler, requested = fake_https(routes)
            with mock.patch("socket.getaddrinfo", side_effect=resolver(table)), handler:
                if message is None:
                    self.assertEqual(fetchers._download(ALLOWED_URL, timeout=1), b"x.example\n")
                    continue
                with self.assertRaises(fetchers.UnsafeSourceURL) as caught:
                    fetchers._download(ALLOWED_URL, timeout=1)
            self.assertTrue(str(caught.exception).startswith("Yönlendirme reddedildi."), caught.exception)
            self.assertIn(message, str(caught.exception))
            self.assertNotIn("10.0.0.5", str(caught.exception))
            self.assertEqual(requested, [ALLOWED_URL])  # yönlendirme hedefine istek gitmedi

    def test_at_most_five_redirects_are_followed(self):
        urls = [f"https://raw.githubusercontent.com/{i}" for i in range(7)]

        def chain(length):
            routes = {urls[i]: ("redirect", urls[i + 1]) for i in range(length)}
            routes[urls[length]] = ("body", b"son.example\n")
            return fake_https(routes)

        getaddrinfo = mock.patch("socket.getaddrinfo", side_effect=resolver({"raw.githubusercontent.com": [PUBLIC_IP]}))
        handler, requested = chain(5)
        with getaddrinfo, handler:
            self.assertEqual(fetchers._download(urls[0], timeout=1), b"son.example\n")
        self.assertEqual(len(requested), 6)
        handler, requested = chain(6)
        with getaddrinfo, handler, self.assertRaisesRegex(fetchers.UnsafeSourceURL, "5 kereden fazla"):
            fetchers._download(urls[0], timeout=1)
        self.assertEqual(len(requested), 6)

    def test_connection_is_pinned_to_checked_address(self):
        # Ad bağlanırken bir kez çözülür; TCP bağlantısı denetlenen adrese gider, sertifika ada göre doğrulanır.
        context = mock.Mock()
        connection = fetchers._PinnedHTTPSConnection("raw.githubusercontent.com", timeout=5, context=context)
        with mock.patch("socket.getaddrinfo", side_effect=resolver({"raw.githubusercontent.com": [PUBLIC_IP]})) as gai, \
                mock.patch("socket.create_connection") as create:
            connection.connect()
        gai.assert_called_once()
        create.assert_called_once_with((PUBLIC_IP, 443), 5, None)
        context.wrap_socket.assert_called_once_with(create.return_value, server_hostname="raw.githubusercontent.com")
        # Bağlanma anında ad iç adrese çözülüyorsa (DNS rebinding) bağlantı kurulmaz.
        connection = fetchers._PinnedHTTPSConnection("raw.githubusercontent.com", timeout=5, context=context)
        with mock.patch("socket.getaddrinfo", side_effect=resolver({"raw.githubusercontent.com": ["10.0.0.5"]})), \
                mock.patch("socket.create_connection") as create, self.assertRaises(fetchers.UnsafeSourceURL):
            connection.connect()
        create.assert_not_called()

    def test_default_source_urls_are_allowed(self):
        from content.management.commands.seed_demo import SOURCES as SEED_SOURCES
        from shield.default_sources import ADULT_SOURCES, GAMBLING_SOURCES

        urls = {s["source_url"] for s in ADULT_SOURCES + GAMBLING_SOURCES + list(SEED_SOURCES) if s.get("source_url")}
        urls |= {fetchers.USOM_API, fetchers.UT1_DOWNLOAD.format(name="gambling"), fetchers.HAZARD_REGISTER}
        self.assertGreaterEqual(len(urls), 9)
        for url in urls:
            fetchers.check_source_url(url, resolve=False)

    def test_ut1_archive_member_size_is_limited(self):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            data = b"a.example\n" * 100
            info = tarfile.TarInfo("gambling/domains")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        with mock.patch("shield.fetchers.MAX_BYTES", 500), mock.patch("shield.fetchers._get", return_value=buffer.getvalue()):
            with self.assertRaisesRegex(ValueError, "sınırını aşıyor"):
                fetchers.fetch_ut1()


class ThreatSourceUrlValidationTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        User.objects.create_user("admin@example.com", "Guclu.Sifre123", role=User.Role.ADMIN)
        self.login_as("admin@example.com")

    def create(self, source_url, table=None):
        with mock.patch("socket.getaddrinfo", side_effect=resolver(table or {})):
            return self.client.post("/api/threat-sources/", {
                "name": f"Kaynak {ThreatSource.objects.count()}", "category": "phishing", "source_url": source_url,
            }, format="json")

    def test_bad_source_urls_get_turkish_400(self):
        for url, table, message in (
            ("http://raw.githubusercontent.com/a.txt", None, "https:// ile başlamalıdır"),
            ("https://169.254.169.254/latest/meta-data/", None, "izin verilen sunucular arasında değil"),
            (ALLOWED_URL, {"raw.githubusercontent.com": ["10.0.0.5"]}, "iç ağdaki"),
        ):
            response = self.create(url, table)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, url)
            self.assertIn(message, response.data["errors"]["source_url"][0])
            self.assertNotIn("10.0.0.5", str(response.data))

    def test_empty_and_safe_urls_are_accepted(self):
        self.assertEqual(self.create("").status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.create(ALLOWED_URL, {"raw.githubusercontent.com": [PUBLIC_IP]}).status_code, 201)
        # Ad şu an çözülemiyorsa (internet yok) kayıt engellenmez; indirme sırasında yeniden denetlenir.
        self.assertEqual(self.create(ALLOWED_URL).status_code, status.HTTP_201_CREATED)

    def test_refresh_shows_turkish_error_without_internal_address(self):
        source = ThreatSource.objects.create(name="İç", category="phishing", source_url=ALLOWED_URL, domains="eski.example")
        with mock.patch("socket.getaddrinfo", side_effect=resolver({"raw.githubusercontent.com": ["169.254.169.254"]})):
            response = self.client.post(f"/api/threat-sources/{source.id}/refresh/")
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertIn("iç ağdaki", response.data["detail"])
        source.refresh_from_db()
        self.assertEqual(source.domain_list(), ["eski.example"])
        self.assertIn("güvenlik nedeniyle", source.last_fetch_error)
        self.assertNotIn("169.254.169.254", source.last_fetch_error + response.data["detail"])


class ModelIntegrityTests(SimpleTestCase):
    """Model dosyası (pickle) yüklenmeden önce SHA-256 özetiyle doğrulanır."""

    def setUp(self):
        ml_risk.load_model.cache_clear()
        self.addCleanup(ml_risk.load_model.cache_clear)  # sonraki testler gerçek modeli yeniden yükler
        environ = mock.patch.dict(os.environ)
        environ.start()
        self.addCleanup(environ.stop)
        os.environ.pop("FAMSECUR_MODEL_SHA256", None)
        self.tmp = Path(tempfile.mkdtemp())

    def use_files(self, model_bytes=None, digest=None):
        """Modeli ve özet dosyasını geçici klasörden okutur. digest=None → özet dosyası yok."""
        model = self.tmp / "domain_risk.joblib"
        model.write_bytes(ml_risk.MODEL_PATH.read_bytes() if model_bytes is None else model_bytes)
        sha = self.tmp / "domain_risk.sha256"
        if digest is not None:
            sha.write_text(digest + "\n", encoding="ascii")
        for patcher in (mock.patch.object(ml_risk, "MODEL_PATH", model), mock.patch.object(ml_risk, "MODEL_SHA256_PATH", sha)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_repository_digest_matches_model(self):
        digest = ml_risk.MODEL_SHA256_PATH.read_text(encoding="ascii")
        self.assertRegex(digest, r"^[0-9a-f]{64}\n?$")
        self.assertEqual(digest.strip(), hashlib.sha256(ml_risk.MODEL_PATH.read_bytes()).hexdigest())

    def test_model_loads_with_correct_digest(self):
        model = ml_risk.load_model()
        self.assertIsNotNone(model)
        self.assertTrue(hasattr(model, "predict_proba"))

    def test_single_changed_byte_is_not_loaded(self):
        data = bytearray(ml_risk.MODEL_PATH.read_bytes())
        data[len(data) // 2] ^= 0x01
        self.use_files(bytes(data), ml_risk.MODEL_SHA256_PATH.read_text(encoding="ascii").strip())
        with mock.patch("joblib.load") as load, self.assertLogs("shield.ml_risk", "ERROR") as logs:
            self.assertIsNone(ml_risk.load_model())
        load.assert_not_called()
        self.assertIn("eşleşmiyor", logs.output[0])
        self.assertIsNone(ml_risk.predict_risk("bahis-kazan.com"))  # site tahminsiz çalışır

    def test_missing_digest_file_is_not_loaded(self):
        self.use_files(digest=None)
        with mock.patch("joblib.load") as load, self.assertLogs("shield.ml_risk", "ERROR") as logs:
            self.assertIsNone(ml_risk.load_model())
        load.assert_not_called()
        self.assertIn("özeti yok", logs.output[0])

    def test_environment_digest_takes_precedence(self):
        real = hashlib.sha256(ml_risk.MODEL_PATH.read_bytes()).hexdigest()
        self.use_files(digest=real)
        os.environ["FAMSECUR_MODEL_SHA256"] = "0" * 64
        with mock.patch("joblib.load") as load, self.assertLogs("shield.ml_risk", "ERROR"):
            self.assertIsNone(ml_risk.load_model())
        load.assert_not_called()
        ml_risk.load_model.cache_clear()
        os.environ["FAMSECUR_MODEL_SHA256"] = "geçersiz"
        with self.assertLogs("shield.ml_risk", "ERROR") as logs:
            self.assertIsNone(ml_risk.load_model())
        self.assertIn("geçerli bir SHA-256 özeti değil", logs.output[0])
        ml_risk.load_model.cache_clear()
        os.environ["FAMSECUR_MODEL_SHA256"] = f"  {real.upper()}  "
        (self.tmp / "domain_risk.sha256").unlink()  # özet dosyası olmasa da ortam değişkeni yeterli
        self.assertIsNotNone(ml_risk.load_model())
