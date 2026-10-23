"""Проверка почты: python manage.py check_email you@example.com"""

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.recruiting.services.mail import send


class Command(BaseCommand):
    help = "Отправить тестовое письмо и показать текущие настройки почты"

    def add_arguments(self, parser):
        parser.add_argument("to", nargs="?", help="Куда отправить (по умолчанию — PLATFORM_NOTIFY_EMAILS)")

    def handle(self, *args, to=None, **opts):
        to = to or (settings.PLATFORM_NOTIFY_EMAILS[0] if settings.PLATFORM_NOTIFY_EMAILS else None)
        console = "console" in settings.EMAIL_BACKEND
        self.stdout.write(f"Сервер:      {settings.EMAIL_HOST or '— (не указан)'}:{settings.EMAIL_PORT}  SSL={settings.EMAIL_USE_SSL} TLS={settings.EMAIL_USE_TLS}")
        self.stdout.write(f"Логин:       {settings.EMAIL_HOST_USER or '—'}")
        self.stdout.write(f"Отправитель: {settings.DEFAULT_FROM_EMAIL}")
        self.stdout.write(f"Команда:     {', '.join(settings.PLATFORM_NOTIFY_EMAILS) or '— (PLATFORM_NOTIFY_EMAILS пуст)'}")
        if console:
            self.stdout.write(self.style.WARNING("EMAIL_HOST не указан — письма печатаются в терминал, а не отправляются."))
        if not to:
            self.stderr.write("Укажите адрес: python manage.py check_email you@example.com")
            return
        ok = send("Light CV: проверка почты", [to], title="Почта настроена",
                  lines=["Если вы читаете это письмо, уведомления Light CV будут доходить.", "Проверьте, не попало ли письмо в «Спам»."],
                  button=("Открыть кабинет", f"{settings.APP_URL}/app"))
        if ok and console:
            self.stdout.write(self.style.WARNING("Письмо напечатано выше, но не отправлено: впишите SMTP-настройки в backend/.env."))
        elif ok:
            self.stdout.write(self.style.SUCCESS(f"Готово: письмо отправлено на {to}"))
        else:
            self.stderr.write(self.style.ERROR("Письмо не отправлено — ошибка выше. Чаще всего: неверный пароль приложения, порт или SSL/TLS."))
