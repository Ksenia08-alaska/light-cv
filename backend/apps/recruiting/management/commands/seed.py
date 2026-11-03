from django.core.management.base import BaseCommand

from apps.accounts.models import Plan, User

PLANS = [
    # бесплатный старт: 3 анкеты без срока, 1 вакансия — попробовать, не для крупного бизнеса
    dict(code="trial", name="Бесплатный старт", max_active_campaigns=1, max_candidates_per_month=3, max_users=2, ai_enabled=True, is_trial=True,
         credits_per_month=0, price_month_cents=0, price_year_cents=0, is_public=False, sort=0, price_note="3 бесплатные анкеты"),
    # ТЗ «Тарифы, кредиты и лимиты вакансий», ред. 1.1; квоты пересчитаны 03.11.2026 под себестоимость анализа
    dict(code="start", name="START", max_active_campaigns=1, max_candidates_per_month=350, max_users=1, ai_enabled=True, is_trial=False,
         credits_per_month=350, price_month_cents=7400, price_year_cents=74000, is_public=True, sort=1, price_note="$74 / мес"),
    dict(code="pro", name="PRO", max_active_campaigns=2, max_candidates_per_month=700, max_users=3, ai_enabled=True, is_trial=False,
         credits_per_month=700, price_month_cents=13500, price_year_cents=135000, is_public=True, sort=2, price_note="$135 / мес"),
    dict(code="business", name="BUSINESS", max_active_campaigns=8, max_candidates_per_month=2500, max_users=10, ai_enabled=True, is_trial=False,
         credits_per_month=2500, price_month_cents=42000, price_year_cents=420000, is_public=True, sort=3, price_note="$420 / мес"),
    # индивидуальные условия — только вручную, клиентам не показывается
    dict(code="enterprise", name="Индивидуальный", max_active_campaigns=100, max_candidates_per_month=10000, max_users=200, ai_enabled=True,
         is_trial=False, credits_per_month=10000, price_month_cents=0, price_year_cents=0, is_public=False, sort=9, price_note="индивидуально"),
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
