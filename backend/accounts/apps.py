from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        # Projeye özgü sistem kontrolleri (config/checks.py) bir uygulama yüklenirken kaydedilmelidir.
        from config import checks  # noqa: F401
