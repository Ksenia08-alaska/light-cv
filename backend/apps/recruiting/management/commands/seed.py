from django.core.management.base import BaseCommand

from apps.accounts.models import Plan, User

PLANS = [
    dict(code="trial", name="Пробный", max_active_campaigns=1, max_candidates_per_month=15, max_users=2, ai_enabled=True, is_trial=True, price_note="3 бесплатные анкеты"),
    dict(code="start", name="Старт", max_active_campaigns=3, max_candidates_per_month=150, max_users=5, ai_enabled=True, price_note=""),
    dict(code="business", name="Бизнес", max_active_campaigns=10, max_candidates_per_month=1000, max_users=20, ai_enabled=True, price_note=""),
    dict(code="enterprise", name="Корпоративный", max_active_campaigns=100, max_candidates_per_month=10000, max_users=200, ai_enabled=True, price_note="индивидуально"),
]


class Command(BaseCommand):
    help = "Создать тарифы и (опционально) администратора платформы"

    def add_arguments(self, parser):
        parser.add_argument("--admin-email")
        parser.add_argument("--admin-password")

    def handle(self, *args, admin_email=None, admin_password=None, **opts):
        for p in PLANS:
            Plan.objects.update_or_create(code=p["code"], defaults=p)
        self.stdout.write(self.style.SUCCESS(f"Тарифы: {', '.join(p['name'] for p in PLANS)}"))
        if admin_email and admin_password:
            u, created = User.objects.get_or_create(email=admin_email.lower(), defaults={"is_staff": True, "is_superuser": True, "full_name": "Platform Admin"})
            u.is_staff = u.is_superuser = True
            u.set_password(admin_password)
            u.save()
            self.stdout.write(self.style.SUCCESS(f"Администратор платформы: {u.email}"))
