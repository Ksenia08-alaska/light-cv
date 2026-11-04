"""Удалить демо-данные с рабочего сервера: учётные записи *@lightcv.local и их демо-компании со всеми данными.

Без --yes только показывает, что будет удалено. Компании, где есть хоть один настоящий сотрудник, не трогаются.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Membership, Organization, User

DEMO_DOMAIN = "@lightcv.local"


class Command(BaseCommand):
    help = "Удалить демо-компании и демо-учётные записи (*@lightcv.local)"

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Действительно удалить (без флага — только показать)")

    def handle(self, *args, yes=False, **opts):
        users = User.objects.filter(email__iendswith=DEMO_DOMAIN)
        org_ids = set(Membership.objects.filter(user__in=users).values_list("organization_id", flat=True))
        orgs, skipped = [], []
        for org in Organization.objects.filter(pk__in=org_ids):
            real = Membership.objects.filter(organization=org).exclude(user__email__iendswith=DEMO_DOMAIN).exists()
            (skipped if real else orgs).append(org)
        self.stdout.write(f"Демо-учётные записи: {', '.join(u.email for u in users) or 'нет'}")
        self.stdout.write(f"Демо-компании: {', '.join(o.name for o in orgs) or 'нет'}")
        for o in skipped:
            self.stdout.write(self.style.WARNING(f"Пропущена «{o.name}»: в ней есть настоящие сотрудники"))
        if not yes:
            self.stdout.write("Ничего не удалено. Чтобы удалить, запустите с --yes")
            return
        with transaction.atomic():
            n_org = len(orgs)
            for o in orgs:
                o.delete()
            n_users = users.filter(is_superuser=False).delete()[0]
        self.stdout.write(self.style.SUCCESS(f"Удалено компаний: {n_org}, записей пользователей и связанных данных: {n_users}"))
