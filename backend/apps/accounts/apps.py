from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    label = "accounts"
    verbose_name = "Аккаунты и организации"

    def ready(self):
        from . import security  # noqa: F401 — сигналы защиты входа в админку
