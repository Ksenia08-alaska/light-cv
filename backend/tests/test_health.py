from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, User
from apps.health import service
from apps.health.models import Assignment, Employee, HelpRequest, PulseCycle, PulseResponse, Signal
from apps.health.questions import codes_for

NO_THROTTLE = {**__import__("django.conf").conf.settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": [],
               "DEFAULT_THROTTLE_RATES": {"anon": None, "auth": None, "candidate": None}}


@override_settings(TASKS_SYNC=True, REST_FRAMEWORK=NO_THROTTLE, REQUIRE_EMAIL_VERIFICATION=False)
class HealthTest(TestCase):
    def setUp(self):
        # письма уходят после фиксации транзакции — в тестах отправляем сразу
        p = mock.patch("apps.recruiting.tasks.transaction.on_commit", side_effect=lambda f: f())
        p.start()
        self.addCleanup(p.stop)
        from django.core.cache import cache

        cache.clear()  # счётчики ограничения частоты входа
        call_command("seed")
        self.api = APIClient()
        r = self.api.post("/api/auth/signup", {"company": "Acme", "full_name": "Owner One", "email": "owner@acme.test", "password": "Str0ng-Passw0rd"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        self.org = Membership.objects.get(user__email="owner@acme.test").organization
        # руководитель команды — отдельный пользователь кабинета
        self.boss = User.objects.create_user("lead@acme.test", "Str0ng-Passw0rd", full_name="Team Lead", email_verified=True)
        Membership.objects.create(user=self.boss, organization=self.org, role="hiring_manager")
        self.lead_api = APIClient()
        tok = self.lead_api.post("/api/auth/login", {"email": "lead@acme.test", "password": "Str0ng-Passw0rd"}, format="json").json()["access"]
        self.lead_api.credentials(HTTP_AUTHORIZATION="Bearer " + tok)

    def enable(self):
        r = self.api.patch("/api/health/settings", {"enabled": True}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(self.api.get("/api/org").json()["health_enabled"])

    def team(self, name, manager=None):
        r = self.api.post("/api/health/teams", {"name": name, "manager": manager}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        return next(t for t in r.json()["teams"] if t["name"] == name)["id"]

    def staff(self, team_id, n, prefix):
        items = [{"full_name": f"{prefix} {i}", "email": f"{prefix}{i}@acme.test", "team": team_id} for i in range(n)]
        r = self.api.post("/api/health/employees", {"items": items}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(r.json()["created"]), n)

    def answer_all(self, cycle, value=4, limit=None, help_=None):
        done = 0
        for a in cycle.assignments.all():
            if limit is not None and done >= limit:
                break
            info = APIClient().get(f"/api/public/p/{a.token}").json()
            self.assertEqual(info["state"], "open")
            answers = {c: value for c in codes_for(cycle.block)}
            answers["P05"] = None  # чувствительный вопрос можно пропустить
            r = APIClient().post(f"/api/public/p/{a.token}/submit", {"answers": answers, "help": help_ if done == 0 else None}, format="json")
            self.assertEqual(r.status_code, 200, r.content)
            done += 1

    def test_full_cycle_anonymity_and_signals(self):
        self.enable()
        sales = self.team("Продажи", manager=self.boss.pk)
        dev = self.team("Разработка")
        self.staff(sales, 8, "s")
        self.staff(dev, 4, "d")
        self.assertTrue(any("Пульс команды" in m.subject for m in mail.outbox))  # личная страница сотрудника

        mail.outbox.clear()
        r = self.api.post("/api/health/start")
        self.assertEqual(r.status_code, 200, r.content)
        cycle = PulseCycle.objects.get(organization=self.org)
        self.assertEqual(cycle.block, "A")
        self.assertEqual(len([m for m in mail.outbox if "две недели" in m.subject]), 12)

        # пропускать нечувствительный вопрос нельзя
        a = cycle.assignments.first()
        bad = {c: 3 for c in codes_for("A")}
        bad["P03"] = None
        self.assertEqual(APIClient().post(f"/api/public/p/{a.token}/submit", {"answers": bad}, format="json").status_code, 400)

        self.answer_all(cycle, value=4)
        # повторно пройти нельзя
        self.assertEqual(APIClient().post(f"/api/public/p/{a.token}/submit", {"answers": {c: 4 for c in codes_for('A')}}, format="json").status_code, 400)
        # ответы не связаны с сотрудником
        self.assertEqual(PulseResponse.objects.count(), 12)
        self.assertFalse(any(f.name in ("employee", "assignment", "created_at", "submitted_at") for f in PulseResponse._meta.fields))

        service.close_cycle(cycle)
        ov = self.api.get("/api/health/overview").json()
        rows = {t["name"]: t for t in ov["teams"]}
        self.assertFalse(rows["Продажи"]["latest"]["suppressed"])
        self.assertEqual(rows["Продажи"]["latest"]["rate"], 100)
        self.assertTrue(rows["Разработка"]["latest"]["suppressed"])  # 4 ответа < 7 — не раскрываем
        self.assertEqual(rows["Разработка"]["latest"]["indices"], {})
        self.assertFalse(any("personal" in t or "personal" in (t["latest"] or {}) for t in ov["teams"]))

        # руководитель видит только свою команду
        lov = self.lead_api.get("/api/health/overview").json()
        self.assertEqual([t["name"] for t in lov["teams"]], ["Продажи"])
        self.assertIsNone(lov["org"])

        # второй цикл: нагрузка резко упала → сигналы
        cycle.starts_at -= timedelta(days=14)
        cycle.save()
        service.tick()
        c2 = PulseCycle.objects.get(organization=self.org, number=2)
        self.assertEqual(c2.block, "B")
        self.answer_all(c2, value=2)
        service.close_cycle(c2)
        kinds = set(Signal.objects.filter(team_id=sales).values_list("kind", flat=True))
        self.assertIn("drop_red", kinds)
        self.assertIn("workload", kinds)
        self.assertFalse(Signal.objects.filter(team_id=dev).exclude(kind="participation").exists())
        sig = Signal.objects.filter(team_id=sales).first()
        r = self.lead_api.patch(f"/api/health/signals/{sig.pk}", {"action_text": "Пересмотреть сроки", "action_owner": "Team Lead"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["status"], "action")

        # личная страница: своя динамика есть, командных шкал нет
        e = Employee.objects.get(email="s1@acme.test")
        me = APIClient().get(f"/api/public/me/{e.token}").json()
        self.assertEqual(len(me["history"]), 2)
        self.assertNotIn("safety", me["history"][0]["indices"])
        self.assertIn("energy", me["history"][0]["indices"])

    def test_help_routing_and_visibility(self):
        self.enable()
        sales = self.team("Продажи", manager=self.boss.pk)
        self.staff(sales, 2, "s")
        e = Employee.objects.get(email="s0@acme.test")
        mail.outbox.clear()
        # анонимно руководителю
        r = APIClient().post(f"/api/public/me/{e.token}/help", {"need": "anonymous", "topic": "workload", "recipient": "manager", "comment": "Слишком много задач"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        h = HelpRequest.objects.get()
        self.assertIsNone(h.employee)
        self.assertTrue(any("lead@acme.test" in m.to for m in mail.outbox))
        self.assertFalse(any("Слишком много" in m.body for m in mail.outbox))  # текст только в кабинете
        self.assertEqual(len(self.lead_api.get("/api/health/help").json()), 1)
        self.assertEqual(len(self.api.get("/api/health/help").json()), 0)  # HR не видит обращение руководителю
        # сотрудник видит свой анонимный запрос
        me = APIClient().get(f"/api/public/me/{e.token}").json()
        self.assertEqual(len(me["help"]), 1)
        # с контактом в HR — HR видит имя
        APIClient().post(f"/api/public/me/{e.token}/help", {"need": "contact", "topic": "safety", "recipient": "hr", "urgency": "today"}, format="json")
        rows = self.api.get("/api/health/help").json()
        self.assertEqual(rows[0]["employee"]["name"], e.full_name)
        self.assertTrue(rows[0]["critical"])
        self.assertTrue(any(m.subject.startswith("СРОЧНО") for m in mail.outbox))
        r = self.api.patch(f"/api/health/help/{rows[0]['id']}", {"status": "in_progress", "reply": "Свяжусь сегодня"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any("Ответ на ваш запрос" in m.subject for m in mail.outbox))

    def test_reminders_close_and_hire(self):
        self.enable()
        t = self.team("Поддержка")
        self.staff(t, 3, "p")
        self.api.post("/api/health/start")
        cycle = PulseCycle.objects.get()
        mail.outbox.clear()
        service.tick(now=cycle.starts_at + timedelta(days=3, hours=1))
        self.assertEqual(len([m for m in mail.outbox if "напоминание" in m.subject.lower()]), 3)
        service.tick(now=cycle.starts_at + timedelta(days=3, hours=5))
        self.assertEqual(len([m for m in mail.outbox if "напоминание" in m.subject.lower()]), 3)  # не дублируем
        service.tick(now=cycle.starts_at + timedelta(days=6, hours=1))
        self.assertTrue(any("закрывается завтра" in m.subject for m in mail.outbox))
        service.tick(now=cycle.closes_at + timedelta(minutes=1))
        cycle.refresh_from_db()
        self.assertEqual(cycle.status, "closed")
        self.assertTrue(any("итоги" in m.subject.lower() for m in mail.outbox))
        # закрытый опрос нельзя пройти
        a = cycle.assignments.first()
        r = APIClient().post(f"/api/public/p/{a.token}/submit", {"answers": {c: 3 for c in codes_for('A')}}, format="json")
        self.assertEqual(r.status_code, 400)
        # без прав руководитель не может менять настройки и добавлять людей
        self.assertEqual(self.lead_api.patch("/api/health/settings", {"enabled": False}, format="json").status_code, 403)
        self.assertEqual(self.lead_api.post("/api/health/employees", {"full_name": "X", "email": "x@a.test"}, format="json").status_code, 403)

    def test_hire_from_candidate(self):
        call_command("demo", password="Demo-Pass-2026")
        from apps.accounts.models import Organization
        from apps.recruiting.models import Application

        api = APIClient()
        tok = api.post("/api/auth/login", {"email": "demo@lightcv.local", "password": "Demo-Pass-2026"}, format="json").json()["access"]
        api.credentials(HTTP_AUTHORIZATION="Bearer " + tok)
        app = Application.objects.filter(campaign__organization__name="Демо-компания", status="submitted").exclude(candidate__email="").first()
        if not app:
            app = Application.objects.filter(campaign__organization__name="Демо-компания", status="submitted").first()
            app.candidate.email = "hired@demo.test"
            app.candidate.save()
        r = api.post(f"/api/health/hire/{app.pk}", {}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["full_name"], app.candidate.full_name)
        self.assertEqual(api.post(f"/api/health/hire/{app.pk}", {}, format="json").status_code, 200)  # повтор не создаёт дубль
        self.assertEqual(Employee.objects.filter(application=app).count(), 1)
