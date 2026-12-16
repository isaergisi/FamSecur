"""FamSecur web API ayarları.

Gizli değerler ortam değişkenlerinden okunur; geliştirme için güvenli olmayan
varsayılanlar yalnızca DEBUG açıkken kullanılır.
"""

import os
import re
import sys
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# DEBUG yalnızca açıkça DJANGO_DEBUG=1 verilince açılır; değişken unutulursa site üretim ayarlarıyla açılır
# (ya da gizli anahtarlar eksikse hiç açılmaz). Geliştirme için bkz. backend/.env.example ve README, "Kurulum".
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

# Depoda herkese açık duran geliştirme anahtarları: yalnızca DEBUG açıkken kullanılır, üretimde reddedilir.
DEV_SECRET_KEY = "dev-only-insecure-key-change-me-in-production-0123456789"  # nosec B105
DEV_JWT_SIGNING_KEY = "dev-only-insecure-jwt-signing-key-change-me-in-production-0123456789"
MIN_KEY_LENGTH = 50
KEY_HELP = 'Üretmek için: python -c "import secrets; print(secrets.token_urlsafe(64))"'


def secret_from_env(name, dev_value):
    """Gizli anahtarı ortam değişkeninden okur. DEBUG kapalıyken değişken zorunludur; geliştirme
    anahtarına eşit ya da MIN_KEY_LENGTH karakterden kısa bir değerle sunucu açılmaz. Hata mesajı
    anahtarın kendisini göstermez."""
    value = os.environ.get(name, "")
    if DEBUG:
        return value or dev_value
    if not value.strip():
        raise ImproperlyConfigured(
            f"{name} ortam değişkeni üretimde (DJANGO_DEBUG=0) zorunludur. {KEY_HELP}. "
            "Geliştirme yapıyorsanız DJANGO_DEBUG=1 verin (bkz. backend/.env.example)."
        )
    if value in (DEV_SECRET_KEY, DEV_JWT_SIGNING_KEY):
        raise ImproperlyConfigured(
            f"{name} depodaki geliştirme anahtarıyla aynı; bu anahtar herkese açıktır ve üretimde "
            f"kullanılamaz. {KEY_HELP}."
        )
    if len(value) < MIN_KEY_LENGTH:
        raise ImproperlyConfigured(f"{name} en az {MIN_KEY_LENGTH} karakter olmalıdır. {KEY_HELP}.")
    return value


SECRET_KEY = secret_from_env("DJANGO_SECRET_KEY", DEV_SECRET_KEY)
# JWT'ler SECRET_KEY ile değil ayrı bir anahtarla imzalanır: SECRET_KEY sızsa ya da değiştirilse bile
# oturumlar etkilenmez; JWT anahtarı değiştirilince verilmiş bütün erişim/yenileme anahtarları geçersiz olur.
JWT_SIGNING_KEY = secret_from_env("DJANGO_JWT_SIGNING_KEY", DEV_JWT_SIGNING_KEY)
if not DEBUG and JWT_SIGNING_KEY == SECRET_KEY:
    raise ImproperlyConfigured(
        f"DJANGO_JWT_SIGNING_KEY, DJANGO_SECRET_KEY ile aynı olamaz; ayrı bir anahtar üretin. {KEY_HELP}."
    )

ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")


def env_list(name, default=""):
    """Virgülle ayrılmış ortam değişkenini boş öğeler olmadan listeye çevirir."""
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def env_positive_int(name, default):
    """Pozitif tam sayı ortam değişkeni; tanımsız ya da boşsa varsayılan. Geçersizse sunucu açılmaz."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if value < 1:
        raise ImproperlyConfigured(f"{name} ortam değişkeni pozitif bir tam sayı olmalıdır (verilen: {raw!r}).")
    return value

def env_rate(name, default):
    """DRF hız sınırı biçiminde ortam değişkeni (ör. "60/minute"); geçersizse sunucu açılmaz."""
    value = os.environ.get(name, "").strip() or default
    if not re.fullmatch(r"[1-9][0-9]*/(s|sec|second|m|min|minute|h|hour|d|day)", value):
        raise ImproperlyConfigured(
            f"{name} ortam değişkeni geçersiz: {value!r}. Biçim: <sayı>/<second|minute|hour|day>, ör. {default}."
        )
    return value


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "accounts",
    "shield",
    "content",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "config.middleware.RejectNullCharactersMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Veritabanı: üretimde PostgreSQL, yerel geliştirme ve değerlendirme için kurulum gerektirmeyen SQLite.
#   DATABASE_URL verilmişse → PostgreSQL, ör. postgres://kullanici:sifre@127.0.0.1:5432/famsecur
#                             (TLS için sonuna ?sslmode=require; Unix soketi için host yerine URL kodlu
#                             dizin: postgres://famsecur:sifre@%2Fvar%2Frun%2Fpostgresql/famsecur)
#   verilmemişse ya da boşsa → SQLite (backend/db.sqlite3; yolu DJANGO_DB_PATH değiştirir)
# Yalnızca PostgreSQL desteklenir ve CI'da testlerden geçer; başka bir şema (mysql://, sqlite:// ...)
# sunucuyu açmaz. DATABASE_URL unutulup üretim SQLite'la açılırsa "check --deploy" famsecur.W001 uyarısı
# verir (config/checks.py). Ayarlar yüklenirken veritabanına bağlanılmaz.
# Küçük harfli ad bilerek: büyük harfli olsaydı django.conf.settings'e girer ve DEBUG açıkken hata sayfasında
# şifresiyle görünürdü (DATABASES içindeki PASSWORD orada gizlenir).
database_url = os.environ.get("DATABASE_URL", "").strip()
if database_url:
    if not database_url.startswith(("postgres://", "postgresql://")):
        # Adres şifre içerebileceği için hata mesajına yazılmaz.
        raise ImproperlyConfigured(
            "DATABASE_URL ortam değişkeni postgres:// veya postgresql:// ile başlamalıdır, "
            "ör. postgres://famsecur:sifre@127.0.0.1:5432/famsecur. SQLite için değişkeni boş bırakın."
        )
    import dj_database_url

    DATABASES = {
        # conn_max_age: bağlantı her istekte yeniden açılmaz; conn_health_checks: kopmuş bağlantı
        # (ör. PostgreSQL yeniden başlatıldıysa) kullanılmadan önce fark edilip yenilenir.
        "default": dj_database_url.parse(database_url, conn_max_age=600, conn_health_checks=True)
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("DJANGO_DB_PATH", BASE_DIR / "db.sqlite3"),
        }
    }

# Önbellek: DRF hız sınırı sayaçları burada tutulur. Bellek içi önbellek (LocMemCache) her gunicorn
# worker'ında ayrıdır ve yeniden başlatmada sıfırlanır; 4 worker'da gerçek sınır 4 katına çıkar. Bu yüzden
# üretimde bütün worker'ların paylaştığı Redis gerekir: REDIS_URL, ör. redis://127.0.0.1:6379/0
# (TLS için rediss://, Unix soketi için unix:///run/redis/redis.sock?db=0).
#   REDIS_URL verilmişse      → Redis (testler hariç)
#   testlerde, DEBUG açıkken  → LocMemCache
#   DEBUG kapalı, REDIS_URL yok → sunucu açılmaz; tek süreçli kurulumda FAMSECUR_ALLOW_LOCAL_CACHE=1
# Testler REDIS_URL verilmiş olsa da LocMemCache kullanır: testler cache.clear() çağırır, bu Redis'te
# FLUSHDB demektir ve paylaşılan bir Redis'teki üretim sayaçlarını silerdi.
# Redis çalışırken erişilemez olursa istekler 500 vermez, hız sınırı geçici olarak devre dışı kalır
# (config/throttling.py).
TESTING = sys.argv[1:2] == ["test"]
REDIS_URL = os.environ.get("REDIS_URL", "").strip()
REDIS_URL_SCHEMES = ("redis://", "rediss://", "unix://")
# Redis yanıt vermezse istek bu sürelerden fazla beklemez (saniye).
REDIS_CONNECT_TIMEOUT = 1
REDIS_SOCKET_TIMEOUT = 2
LOCAL_CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
if TESTING:
    CACHES = LOCAL_CACHE
elif REDIS_URL:
    if not REDIS_URL.startswith(REDIS_URL_SCHEMES):
        raise ImproperlyConfigured(
            "REDIS_URL ortam değişkeni redis://, rediss:// veya unix:// ile başlamalıdır, "
            "ör. redis://127.0.0.1:6379/0."
        )
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "KEY_PREFIX": "famsecur",
            "OPTIONS": {
                "socket_connect_timeout": REDIS_CONNECT_TIMEOUT,
                "socket_timeout": REDIS_SOCKET_TIMEOUT,
            },
        }
    }
elif DEBUG or os.environ.get("FAMSECUR_ALLOW_LOCAL_CACHE") == "1":
    CACHES = LOCAL_CACHE
else:
    raise ImproperlyConfigured(
        "REDIS_URL ortam değişkeni üretimde (DJANGO_DEBUG=0) zorunludur, ör. redis://127.0.0.1:6379/0. "
        "Bellek içi önbellekte hız sınırı sayaçları her worker'da ayrı tutulur ve yeniden başlatmada "
        "sıfırlanır. Sunucu tek süreçle çalışıyorsa (ör. tek worker'lı gunicorn) bilerek "
        "FAMSECUR_ALLOW_LOCAL_CACHE=1 verin (bkz. README, \"Üretim notları\")."
    )

# Loglar standart hataya (stderr) yazılır; gunicorn/systemd bunları journal'a ya da log dosyasına taşır.
# "config" hız sınırının Redis hatalarını (config.throttling), "shield" zamanlayıcıyı ve yapay zekâ modelini,
# "django.security" ALLOWED_HOSTS, CSRF gibi güvenlik olaylarını, "famsecur.audit" yönetici işlemlerini ve
# oturum güvenliği olaylarını (ör. yenileme anahtarının yeniden kullanımı) kapsar. Seviye DJANGO_LOG_LEVEL ile.
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
DJANGO_LOG_LEVEL = os.environ.get("DJANGO_LOG_LEVEL", "").strip().upper() or "INFO"
if DJANGO_LOG_LEVEL not in LOG_LEVELS:
    raise ImproperlyConfigured(
        f"DJANGO_LOG_LEVEL ortam değişkeni geçersiz: {os.environ.get('DJANGO_LOG_LEVEL')!r}. "
        f"Geçerli değerler: {', '.join(LOG_LEVELS)} (ya da tanımsız bırakın, varsayılan INFO)."
    )
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
    },
    "loggers": {
        **{
            name: {"handlers": ["console"], "level": DJANGO_LOG_LEVEL, "propagate": False}
            for name in ("config", "shield", "django.security", "famsecur.audit")
        },
        # Yakalanmayan istisnalar (500) traceback'iyle. Django'nun varsayılanında DEBUG kapalıyken bu kayıtlar
        # yalnızca mail_admins'e gider; ADMINS boş olduğu için hiçbir yere yazılmıyordu (FS-009). 4xx
        # uyarıları (WARNING) gürültü olmasın diye yazılmaz.
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "tr"
TIME_ZONE = "Europe/Istanbul"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Hız sınırında istemcinin kimliği (IP adresi) için önünde kaç ters vekil (nginx, Caddy) olduğu.
# Tanımsız bırakılırsa DRF istemcinin gönderdiği X-Forwarded-For başlığını olduğu gibi kimlik sayar ve
# her istekte farklı bir değer gönderen sınırı tamamen atlatır.
#   0 (varsayılan) → X-Forwarded-For yok sayılır, bağlantının adresi (REMOTE_ADDR) kullanılır
#   1              → tek bir ters vekil arkasında; vekil X-Forwarded-For'u $remote_addr ile ezmelidir
#                    (bkz. README, "Hız sınırları")
_num_proxies_env = os.environ.get("DJANGO_NUM_PROXIES", "").strip() or "0"
try:
    _num_proxies = int(_num_proxies_env)
except ValueError:
    _num_proxies = -1
if _num_proxies < 0:
    raise ImproperlyConfigured(
        f"DJANGO_NUM_PROXIES ortam değişkeni geçersiz: {_num_proxies_env!r}. "
        "Önünüzdeki ters vekil sayısını 0 veya pozitif bir tam sayı olarak verin (nginx arkasında 1)."
    )

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # JWTAuthentication + token_version denetimi (şifre değişince erişim anahtarları da hemen düşer).
        "accounts.authentication.VersionedJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "config.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Yalnızca JSON gövde kabul edilir (projede dosya yükleme yok). Form ve multipart gövdeler CORS ön-uçuşu
    # gerektirmediği için karşı siteden gönderilebiliyordu (giriş CSRF'si, FS-002); artık 415 döner.
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    # Gezinilebilir API (HTML form arayüzü) yalnızca geliştirmede; üretimde uçların alanlarını ve metotlarını
    # sergilemesin, CSP'siz HTML ve csrftoken çerezi üretmesin (FS-010). API belgesi kendi renderer'larını kullanır.
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    # Redis hatasında istek 500 yerine sınırlanmadan geçer ve ERROR logu yazılır; Redis düşükken hız
    # sınırı (parola denemesi koruması dâhil) çalışmaz. Gerekçe ve izleme: config/throttling.py, README.
    "DEFAULT_THROTTLE_CLASSES": ["config.throttling.FailOpenScopedRateThrottle"],
    "NUM_PROXIES": _num_proxies,
    "DEFAULT_THROTTLE_RATES": {
        "public_analyze": "30/minute",
        "contact": "5/hour",
        "auth": "20/minute",
        "register": "5/hour",
        "password_change": "5/hour",
        "blocked_domains": "60/minute",
        "admin_blocked_domains": "120/minute",
        "threat_summary": "30/minute",
        # Ebeveynin /api/check/ uç noktası (kullanıcı başına). Her riskli istek kalıcı bir olay satırı yazar.
        "check": env_rate("FAMSECUR_CHECK_RATE", "60/minute"),
    },
}

# Aile başına kayıt sınırları (FS-006). Aşılınca ekleme 400 ve Türkçe mesaj döner.
FAMSECUR_MAX_DEVICES = env_positive_int("FAMSECUR_MAX_DEVICES", 50)
FAMSECUR_MAX_WHITELIST = env_positive_int("FAMSECUR_MAX_WHITELIST", 1000)
FAMSECUR_MAX_BLOCKLIST = env_positive_int("FAMSECUR_MAX_BLOCKLIST", 1000)

# Hesap bazlı giriş sınırı (config.throttling.LoginFailureLimiter): aynı e-postaya bu kadar dakikada bu
# kadar başarısız denemeden sonra, pencere kayana kadar giriş 429 döner. IP sınırından (auth) bağımsızdır.
FAMSECUR_LOGIN_MAX_FAILURES = env_positive_int("FAMSECUR_LOGIN_MAX_FAILURES", 10)
FAMSECUR_LOGIN_FAILURE_WINDOW_MINUTES = env_positive_int("FAMSECUR_LOGIN_FAILURE_WINDOW_MINUTES", 15)

# Oturumun mutlak ömrü (gün): şifreyle girişten bu kadar gün sonra yenileme reddedilir, yeniden giriş gerekir.
FAMSECUR_SESSION_MAX_DAYS = env_positive_int("FAMSECUR_SESSION_MAX_DAYS", 30)

SIMPLE_JWT = {
    "SIGNING_KEY": JWT_SIGNING_KEY,
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
}

# Yenileme (refresh) anahtarı JavaScript'in okuyamadığı bir çerezde taşınır; yalnızca /api/auth/
# altındaki isteklerle gönderilir. Erişim (access) anahtarı istemcide yalnızca bellekte tutulur.
REFRESH_COOKIE_NAME = "famsecur_refresh"
REFRESH_COOKIE_PATH = "/api/auth/"
REFRESH_COOKIE_SAMESITE = "Strict"
REFRESH_COOKIE_SECURE = not DEBUG

# Demo hesap bilgileri yalnızca geliştirmede (DEBUG açıkken) API belgesinde görünür.
DEMO_LOGIN_HINT = (
    "demo hesabıyla giriş yapın "
    "(ebeveyn: `ebeveyn@famsecur.com` / `Ebeveyn.12345`, yönetici: `admin@famsecur.com` / `Admin.12345`)"
)
API_LOGIN_HINT = DEMO_LOGIN_HINT if DEBUG else "kendi hesabınızın e-posta adresi ve şifresiyle giriş yapın"

# API belgesi (/api/schema/, /api/docs/, /api/redoc/) kime açık:
#   tanımsız → DEBUG açıksa "public", kapalıysa "off"
#   public   → herkese açık
#   admin    → yalnızca yönetici (role=admin); tarayıcıda /django-admin/ girişiyle açılan Django oturumu
#              ya da JWT Bearer başlığı kabul edilir
#   off      → her durumda kapalı (404)
API_DOCS_MODES = ("public", "admin", "off")
FAMSECUR_API_DOCS = os.environ.get("FAMSECUR_API_DOCS", "").strip().lower() or ("public" if DEBUG else "off")
if FAMSECUR_API_DOCS not in API_DOCS_MODES:
    raise ImproperlyConfigured(
        f"FAMSECUR_API_DOCS ortam değişkeni geçersiz: {os.environ.get('FAMSECUR_API_DOCS')!r}. "
        "Geçerli değerler: public, admin, off (ya da tanımsız bırakın)."
    )

SPECTACULAR_SETTINGS = {
    "TITLE": "FamSecur API",
    "DESCRIPTION": (
        "FamSecur ebeveyn koruma sisteminin REST API belgesi.\n\n"
        "**Nasıl denenir?**\n"
        f"1. `POST /api/auth/login/` uç noktasını açın, *Try it out* ile {API_LOGIN_HINT}.\n"
        "2. Yanıttaki `access` değerini kopyalayın.\n"
        "3. Sağ üstteki **Authorize** düğmesine basıp yapıştırın. Artık kilitli uç noktaları deneyebilirsiniz.\n"
        "4. Erişim anahtarının süresi (30 dk) dolunca `POST /api/auth/refresh/` uç noktasını gövdesi boş "
        "(`{}`) gönderin: yenileme anahtarı girişte tarayıcıya httpOnly çerez olarak kaydedildiği için "
        "otomatik gider. Dönen yeni `access` değerini yeniden **Authorize**'a yapıştırın.\n\n"
        "Yenileme anahtarı yanıt gövdesinde dönmez; `famsecur_refresh` çerezinde taşınır. Tarayıcı dışı "
        "istemciler (curl, Postman) bu çerezi saklayıp göndermeli ya da anahtarı gövdede `refresh` alanıyla "
        "göndermelidir.\n\n"
        "Tüm hatalar `{\"detail\": \"...\", \"errors\": {alan: [mesaj]}}` biçiminde Türkçe döner."
    ),
    "VERSION": "1.0.0",
    "ENUM_NAME_OVERRIDES": {
        "EventActionEnum": "shield.models.BlockEvent.Action",
        "DecisionActionEnum": ["allow", "block"],
    },
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    "SWAGGER_UI_SETTINGS": {"persistAuthorization": True, "displayRequestDuration": True, "filter": True},
    "TAGS": [
        {"name": "Kimlik doğrulama", "description": "Kayıt, giriş, oturum yenileme ve profil."},
        {"name": "Aile ve politika", "description": "Ebeveynin ailesi ve koruma politikası."},
        {"name": "Cihazlar", "description": "Ailenin cihazları (CRUD)."},
        {"name": "Beyaz liste", "description": "Ailenin her zaman izin verdiği alan adları (CRUD)."},
        {"name": "Engel olayları", "description": "Karar motorunun engellediği istekler: okuma, silme, istatistik."},
        {"name": "Karar motoru", "description": "Alan adını değerlendirme (ebeveyn) ve sitedeki canlı demo (herkese açık)."},
        {"name": "Tehdit kaynakları", "description": "Tüm ailelerde geçerli engel listeleri; yönetimi yöneticidedir."},
        {"name": "SSS", "description": "Sıkça sorulan sorular; yönetimi yöneticidedir."},
        {"name": "İletişim talepleri", "description": "Ziyaretçi talep gönderir, yönetici yönetir."},
        {"name": "Yönetim", "description": "Yalnızca yönetici: kullanıcı yönetimi ve platform istatistikleri."},
    ],
}

# Tehdit kaynaklarının indirilebileceği ek sunucular (virgülle ayrılmış alan adları, ör. "liste.ornek.org").
# Varsayılan kaynakların, USOM'un, UT1'in ve resmî kumar sicilinin sunucuları zaten izinlidir (shield/fetchers.py).
FAMSECUR_SOURCE_EXTRA_HOSTS = env_list("FAMSECUR_SOURCE_EXTRA_HOSTS")

# Varsayılan: geliştirmede (DEBUG açık) Vite'in adresleri, üretimde boş liste. Üretimde arayüz ile API aynı
# adresteyse CORS gerekmez; farklı adresteyse arayüzün adresi açıkça yazılmalıdır.
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173" if DEBUG else "")
# Yenileme çerezinin farklı adresteki arayüzden gelen isteklerle de gönderilebilmesi için.
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

# Üretim güvenlik ayarları (DEBUG kapalıyken). Ters vekil (nginx, Caddy) arkasında HTTPS
# sonlandırılıyorsa DJANGO_SECURE_PROXY_SSL_HEADER=1 ile X-Forwarded-Proto başlığına güvenilir.
if os.environ.get("DJANGO_SECURE_PROXY_SSL_HEADER") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

if not DEBUG:
    SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SECURE_SSL_REDIRECT", "1") == "1"
    # HSTS kısa bir süreyle başlar; site HTTPS'te sorunsuz çalıştığı görülünce ortam değişkeniyle
    # artırılır (ör. 31536000 = 1 yıl). Tarayıcı bu süre boyunca siteye yalnızca HTTPS ile gider.
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "3600"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = os.environ.get("DJANGO_SECURE_HSTS_PRELOAD") == "1"
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    # HSTS preload listesine girmek geri alınması aylar süren bir karardır ve en az 1 yıllık HSTS
    # ister; bu yüzden varsayılan kapalıdır ve check --deploy'un bu konudaki uyarısı susturulur.
    if not SECURE_HSTS_PRELOAD:
        SILENCED_SYSTEM_CHECKS = ["security.W021"]
