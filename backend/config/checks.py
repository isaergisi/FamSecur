"""FamSecur'a özgü Django sistem kontrolleri ("manage.py check")."""

from django.conf import settings
from django.core.checks import Tags, Warning, register


# "database" etiketi kullanılmaz: o etiketli kontroller yalnızca --database verilince çalışır.
@register(Tags.security, deploy=True)
def sqlite_in_production(app_configs, **kwargs):
    """famsecur.W001: üretimde SQLite. SQLite tek dosyadır ve aynı anda tek yazmaya izin verir; gunicorn'un
    birden fazla worker'ı yoğun anda yazınca istekler "database is locked" hatasıyla düşer, yedekleme ve
    taşıma da zorlaşır. Yalnızca "check --deploy" ile denetlenir; geliştirmede SQLite olağandır."""
    if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
        return []
    return [
        Warning(
            "Üretimde SQLite kullanılıyor.",
            hint="DATABASE_URL ortam değişkenine PostgreSQL adresini verin, "
            "ör. postgres://famsecur:sifre@127.0.0.1:5432/famsecur (README, \"PostgreSQL\").",
            id="famsecur.W001",
        )
    ]
