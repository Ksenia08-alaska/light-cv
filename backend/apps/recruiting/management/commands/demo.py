"""Демо-данные: компания, кампания «Команда» и кандидаты, прошедшие анкету через настоящий механизм."""

import random
from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Membership, Organization, Plan, User
from apps.recruiting.bank import v1 as bank
from apps.recruiting.models import Application, AssessmentSession, Campaign, Candidate, Consent, CustomQuestion, IntegrityEvent, Response, Role
from apps.recruiting.services.questions import build_plan
from apps.recruiting.tasks import rescore

FIRST = ["Анна", "Илья", "Мария", "Дмитрий", "Ольга", "Сергей", "Елена", "Павел", "Наталья", "Артём", "Ксения", "Максим",
         "Татьяна", "Никита", "Дарья", "Егор", "Алина", "Кирилл", "Вера", "Глеб"]
LAST = ["Иванова", "Петров", "Смирнова", "Кузнецов", "Попова", "Соколов", "Лебедева", "Козлов", "Новикова", "Морозов",
        "Волкова", "Зайцев", "Павлова", "Семёнов", "Голубева", "Виноградов", "Богданова", "Воробьёв", "Фёдорова", "Михайлов"]
SKILLS = ["SQL", "Python", "Excel", "Power BI", "Figma", "UX-исследования", "Django", "PostgreSQL", "REST API", "Docker",
          "Jira", "Scrum", "управление проектами", "тест-кейсы", "Postman", "автотесты", "A/B-тесты", "Tableau", "TypeScript", "React"]


class Command(BaseCommand):
    help = "Создать демо-компанию с кампанией и кандидатами"

    def add_arguments(self, parser):
        parser.add_argument("--email", default="demo@lightcv.local")
        parser.add_argument("--password", default="LightDemo2026!")
        parser.add_argument("--candidates", type=int, default=18)
        parser.add_argument("--ai", action="store_true", help="Прогнать ИИ-анализ по кандидатам демо-компании (без писем)")
        parser.add_argument("--force", action="store_true", help="Разрешить создание демо на рабочем сервере (DEBUG=0)")
        parser.add_argument("--health", action="store_true", help="Добавить «Пульс команды»: команды, сотрудники, история опросов (без писем)")

    def handle(self, *args, ai=False, health=False, **opts):
        from django.conf import settings
        from django.core.management.base import CommandError

        if not settings.DEBUG and not opts.get("force"):
            raise CommandError("Это рабочий сервер: демо-данные здесь не создаются. Если очень нужно — добавьте --force.")
        opts.pop("force", None)
        self._create(**opts)
        if health:
            from apps.health.demo import create as create_health

            for line in create_health(opts["email"]):
                self.stdout.write(line)
        if ai:
            self._run_ai()

    def _run_ai(self):
        from apps.ai.client import is_configured
        from apps.recruiting.tasks import process_application

        if not is_configured():
            self.stdout.write(self.style.WARNING("ИИ не настроен (нет OPENROUTER_API_KEY) — пропускаю"))
            return
        apps = list(Application.objects.filter(campaign__organization__name="Демо-компания").exclude(ai_status="done").values_list("pk", flat=True))
        for i, pk in enumerate(apps, 1):
            process_application(pk, notify=False)
            st = Application.objects.get(pk=pk).ai_status
            self.stdout.write(f"ИИ-анализ {i}/{len(apps)}: {st}")
        self.stdout.write(self.style.SUCCESS("ИИ-анализ демо-кандидатов готов"))

    @transaction.atomic
    def _create(self, *, email, password, candidates, **opts):
        call_command("seed")
        rnd = random.Random(2026)
        org, _ = Organization.objects.get_or_create(
            name="Демо-компания", defaults={"status": "active", "plan": Plan.objects.get(code="business"), "application_credits": 500, "pulse_access": True})
        Organization.objects.filter(pk=org.pk).update(pulse_access=True)
        from datetime import timedelta

        from django.utils import timezone as tz

        from apps.billing.models import Subscription
        from apps.billing.service import ensure_grants

        Subscription.objects.update_or_create(organization=org, defaults={
            "plan": Plan.objects.get(code="business"), "cycle": "month", "started_at": tz.now() - timedelta(days=3),
            "paid_until": tz.now() + timedelta(days=27), "status": "active", "note": "демо"})
        ensure_grants(org)
        user, created = User.objects.get_or_create(email=email, defaults={"full_name": "Демо Владелец"})
        user.set_password(password)
        user.email_verified = True  # демо-вход без письма-подтверждения
        user.save()
        Membership.objects.update_or_create(user=user, defaults={"organization": org, "role": "owner", "is_active": True})

        if org.campaigns.filter(title="Новая продуктовая команда").exists():
            self.stdout.write("Демо уже создано")
            return

        c = Campaign.objects.create(
            organization=org, kind="team", title="Новая продуктовая команда", status="active", published_at=timezone.now(),
            description="Собираем команду для запуска нового цифрового продукта: аналитик, дизайнер, backend-разработчик, менеджер проекта и QA.",
            deadline=timezone.now() + timedelta(days=21), created_by=user, notify_emails=email,
        )
        roles_def = [
            ("Аналитик данных", ["SQL", "Excel", "Python"], ["Power BI", "A/B-тесты"], {"organization": "high", "openness": "high"}),
            ("Продуктовый дизайнер", ["Figma", "UX-исследования"], ["A/B-тесты"], {"openness": "high", "cooperation": "high"}),
            ("Backend-разработчик", ["Python", "Django", "PostgreSQL"], ["Docker", "REST API"], {"organization": "high"}),
            ("Менеджер проекта", ["Jira", "управление проектами"], ["Scrum"], {"social": "high", "stability": "high"}),
            ("QA-инженер", ["тест-кейсы", "Postman"], ["автотесты"], {"organization": "high"}),
        ]
        roles = []
        for i, (t, req, nice, prof) in enumerate(roles_def):
            roles.append(Role.objects.create(campaign=c, title=t, required_skills=req, nice_skills=nice, profile_targets=prof,
                                             criteria_confirmed=True, order=i, seats=1))
        CustomQuestion.objects.create(campaign=c, role=roles[0], kind="choice", text="В таблице продаж 3% строк с пустой датой. Что вы сделаете перед расчётом месячной выручки?",
                                           options=[{"text": "Удалю эти строки без проверки", "score": 0}, {"text": "Проверю источник пропусков и решу, как их учесть, зафиксировав допущение", "score": 3},
                                                    {"text": "Заполню датой первого числа месяца", "score": 1}, {"text": "Посчитаю без них и не буду упоминать", "score": 0}])
        CustomQuestion.objects.create(campaign=c, role=roles[2], kind="choice", text="API отвечает 2 секунды на списке из 50 записей. Что проверите первым?",
                                           options=[{"text": "Количество SQL-запросов (N+1) и индексы", "score": 3}, {"text": "Увеличу мощность сервера", "score": 1},
                                                    {"text": "Добавлю кэш на весь ответ", "score": 2}, {"text": "Перепишу на другом языке", "score": 0}])
        CustomQuestion.objects.create(campaign=c, role=None, kind="choice", text="Как вы ставите задачи себе на неделю?",
                                           options=[{"text": "Список приоритетов с оценкой времени и контрольными точками", "score": 3},
                                                    {"text": "Делаю то, что срочнее в моменте", "score": 1}, {"text": "Ориентируюсь на просьбы коллег", "score": 1}])


        for n in range(candidates):
            ability = rnd.uniform(0.25, 0.95)
            role_bias = rnd.randrange(len(roles))
            name = f"{FIRST[n % len(FIRST)]} {LAST[(n * 7) % len(LAST)]}"
            cand = Candidate.objects.create(organization=org, full_name=name, phone=f"+37529{1000000 + n * 7919:07d}"[:13],
                                            telegram=f"user{n}", language="ru", in_pool=rnd.random() < 0.4)
            Consent.objects.create(candidate=cand, campaign=c, kind="processing", text_version="2026-10-v1", language="ru")
            started = timezone.now() - timedelta(days=rnd.randint(0, 9), minutes=rnd.randint(0, 600))
            app = Application.objects.create(candidate=cand, campaign=c, status="submitted", submitted_at=started + timedelta(minutes=rnd.randint(18, 34)))
            Application.objects.filter(pk=app.pk).update(started_at=started)
            app.started_at = started
            skills = set(roles_def[role_bias][1] + rnd.sample(SKILLS, 3))
            if rnd.random() < ability:
                skills |= set(roles_def[role_bias][2])
            app.cv_text = (f"{name}\nОпыт работы: {rnd.randint(1, 9)} лет. Последняя должность: {roles[role_bias].title}.\n"
                           f"Навыки: {', '.join(sorted(skills))}.\nОбразование: высшее.")
            app.cv_filename = f"cv_{n}.txt"
            app.save()
            seed = rnd.randint(1, 10**9)
            s = AssessmentSession.objects.create(application=app, seed=seed, plan=build_plan(c, seed), status="submitted", submitted_at=app.submitted_at, cv_step_done=True)
            s.index = len(s.plan)
            s.save()
            for qid in s.plan:
                pre, key = qid.split(":", 1)
                if pre == "cv":
                    continue
                if pre == "bf":
                    v = max(1, min(5, round(rnd.gauss(3.4 if not bank.BF_INDEX[key][2] else 2.6, 1))))
                elif pre == "cg":
                    q = bank.COG_INDEX[key]
                    v = q[6] if rnd.random() < ability else rnd.choice([i for i in range(len(q[4])) if i != q[6]])
                elif pre == "sj":
                    opts = bank.SJT_INDEX[key][4]
                    best = max(range(len(opts)), key=lambda i: opts[i][2])
                    v = best if rnd.random() < ability else rnd.randrange(len(opts))
                elif pre == "mv":
                    v = 0 if rnd.random() < 0.7 else 1
                elif pre == "op":
                    good = ["Я лично собрал(а) требования у трёх отделов и договорился(ась) о едином формате.",
                            f"Настроил(а) автоматическую выгрузку и сократил(а) подготовку отчёта с {rnd.randint(2, 5)} дней до {rnd.randint(2, 6)} часов.",
                            "Провёл(а) пилот на одной команде, затем раскатили решение на всю компанию.",
                            f"В результате количество ошибок снизилось примерно на {rnd.randint(20, 60)}%.",
                            "Самым сложным было согласовать приоритеты, помог еженедельный короткий созвон.",
                            "Сейчас хочу развивать это направление глубже и брать на себя больше ответственности."]
                    weak = ["Работал(а) над разными задачами.", "Всё получилось хорошо.", "Хочу развиваться.", "Команда была отличная.", "Было интересно."]
                    pool = good if rnd.random() < ability else weak
                    v = " ".join(rnd.sample(pool, min(len(pool), rnd.randint(2, 4))))
                    Response.objects.create(session=s, qid=qid, value=v, time_ms=rnd.randint(60000, 240000),
                                            ai_score={"score": min(5, 2 + len(v) // 90), "evidence": [], "rationale": "демо", "prompt_version": "demo"})
                    continue
                elif pre == "cq":
                    cq = CustomQuestion.objects.get(pk=int(key))
                    best = max(range(len(cq.options)), key=lambda i: cq.options[i]["score"])
                    v = best if rnd.random() < ability else rnd.randrange(len(cq.options))
                else:
                    continue
                Response.objects.create(session=s, qid=qid, value=v, time_ms=rnd.randint(3000, 40000))
            if rnd.random() < 0.15:
                for _ in range(rnd.randint(2, 5)):
                    IntegrityEvent.objects.create(session=s, kind="tab_hidden", detail={"ms": rnd.randint(2000, 60000)})
            app.ai_status = "disabled"
            app.credit_state = "legacy"  # демо-анкеты показываются без списания кредитов
            app.save()
            rescore(app)
        self.stdout.write(self.style.SUCCESS(f"Демо готово: {email} / {password}, кандидатов: {candidates}"))
