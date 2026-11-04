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
        from apps.accounts.models import Organization as _O

        _O.objects.update(pulse_access=True)  # модуль подключает администратор платформы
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
        call_command("demo", password="Demo-Pass-2026", force=True)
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


@override_settings(TASKS_SYNC=True, REST_FRAMEWORK=NO_THROTTLE, REQUIRE_EMAIL_VERIFICATION=False, OPENROUTER_API_KEY="")
class HealthExtrasTest(HealthTest):
    test_full_cycle_anonymity_and_signals = test_help_routing_and_visibility = test_reminders_close_and_hire = test_hire_from_candidate = None

    def test_import_preview_and_commit(self):
        self.enable()
        self.team("Продажи")
        text = "ФИО;Почта;Должность;Отдел;Дата приёма\nИванов Иван;ivan@acme.test;Менеджер;продажи;01.03.2025\nОлег Склад;;Кладовщик;Склад;\nПовтор;ivan@acme.test;;;"
        r = self.api.post("/api/health/import", {"text": text}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertEqual(d["mapping"]["email"], "Почта")
        self.assertEqual([x["issues"] for x in d["rows"]], [[], ["no_email"], ["dup_file"]])
        # пользователь удалил дубль, исправил строку и подтвердил
        items = [{**x, "team_name": x["team"]} for x in d["rows"][:2]]
        r = self.api.post("/api/health/employees", {"items": items}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(r.json()["created"]), 2)
        self.assertEqual(Employee.objects.get(email="ivan@acme.test").team.name, "Продажи")  # нашлась существующая без учёта регистра
        oleg = Employee.objects.get(full_name="Олег Склад")
        self.assertEqual(oleg.team.name, "Склад")  # новая команда создана
        self.assertEqual(oleg.email, "")
        rows = self.api.get("/api/health/employees").json()
        self.assertTrue(all(x["link"].startswith("http") and "/me/" in x["link"] for x in rows))
        self.assertEqual(self.api.post(f"/api/health/employees/{oleg.pk}/resend").status_code, 400)  # почты нет — только ссылка
        # xlsx
        import io
        from openpyxl import Workbook

        wb = Workbook()
        wb.active.append(["Сотрудник", "Email", "Команда"])
        wb.active.append(["Жуков Павел", "pav@acme.test", "Доставка"])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        buf.name = "staff.xlsx"
        r = self.api.post("/api/health/import", {"file": buf}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["rows"][0]["full_name"], "Жуков Павел")
        # руководитель импортировать не может
        self.assertEqual(self.lead_api.post("/api/health/import", {"text": text}, format="json").status_code, 403)

    def test_custom_questions_plan_reminder_and_after(self):
        self.enable()
        t = self.team("Продажи", manager=self.boss.pk)
        self.staff(t, 7, "s")
        for i in range(4):
            r = self.api.post("/api/health/questions", {"text": f"Мне понятна новая система премий, вариант {i}"}, format="json")
        self.assertEqual(r.status_code, 400)  # не больше 3
        self.api.post("/api/health/start")
        c1 = PulseCycle.objects.get()
        self.assertEqual(len(c1.custom), 3)
        a = c1.assignments.first()
        info = APIClient().get(f"/api/public/p/{a.token}").json()
        self.assertEqual(len(info["survey"]["custom"]), 3)
        codes = codes_for(c1.block) + [q["code"] for q in c1.custom]
        for asg in c1.assignments.all():
            ans = {c: 4 for c in codes}
            ans[c1.custom[0]["code"]] = None  # свой вопрос можно пропустить
            self.assertEqual(APIClient().post(f"/api/public/p/{asg.token}/submit", {"answers": ans}, format="json").status_code, 200)
        service.close_cycle(c1)
        st = self.api.get(f"/api/health/teams/{t}/stats").json()
        self.assertEqual(st["history"][-1]["custom"][c1.custom[1]["code"]], 75.0)
        self.assertNotIn(c1.custom[0]["code"], st["history"][-1]["custom"])  # все пропустили — не раскрываем
        self.assertIn(c1.custom[1]["code"], st["custom"])
        # падение → сигнал → план со сроком сегодня → письмо; потом рост → «стало»
        c1.starts_at -= timedelta(days=14)
        c1.save()
        service.tick()
        c2 = PulseCycle.objects.get(number=2)
        for asg in c2.assignments.all():
            APIClient().post(f"/api/public/p/{asg.token}/submit", {"answers": {c: 2 for c in codes_for(c2.block) + [q["code"] for q in c2.custom]}}, format="json")
        service.close_cycle(c2)
        sig = Signal.objects.filter(kind="drop_red").first()
        self.assertIsNotNone(sig)
        r = self.api.patch(f"/api/health/signals/{sig.pk}", {"action_text": "Разобрать нагрузку", "action_due": timezone.now().date().isoformat()}, format="json")
        self.assertEqual(r.json()["status"], "action")
        mail.outbox.clear()
        service.plan_reminders()
        self.assertTrue(any("срок плана" in m.subject for m in mail.outbox))
        mail.outbox.clear()
        service.plan_reminders()
        self.assertFalse(mail.outbox)  # один раз
        c2.starts_at -= timedelta(days=14)
        c2.save()
        service.tick()
        c3 = PulseCycle.objects.get(number=3)
        for asg in c3.assignments.all():
            APIClient().post(f"/api/public/p/{asg.token}/submit", {"answers": {c: 5 for c in codes_for(c3.block) + [q["code"] for q in c3.custom]}}, format="json")
        service.close_cycle(c3)
        row = next(x for x in self.api.get("/api/health/overview").json()["signals"] if x["id"] == sig.pk)
        self.assertIsNotNone(row["after"])
        self.assertGreater(row["after"]["value"], row["value"])


@override_settings(TASKS_SYNC=True, REST_FRAMEWORK=NO_THROTTLE, REQUIRE_EMAIL_VERIFICATION=False, OPENROUTER_API_KEY="")
class AdaptationReportTest(HealthTest):
    test_full_cycle_anonymity_and_signals = test_help_routing_and_visibility = test_reminders_close_and_hire = test_hire_from_candidate = None

    def test_adaptation_flow(self):
        from apps.health.adaptation import STAGES
        from apps.health.models import AdaptationCheck

        self.enable()
        t = self.team("Продажи", manager=self.boss.pk)
        today = timezone.now().date()
        r = self.api.post("/api/health/employees", {"items": [
            {"full_name": "Новичок Неделя", "email": "n7@acme.test", "team": t, "hired_at": (today - timedelta(days=8)).isoformat()},
            {"full_name": "Старожил", "email": "old@acme.test", "team": t, "hired_at": (today - timedelta(days=900)).isoformat()},
        ]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        mail.outbox.clear()
        service.tick()
        self.assertEqual(AdaptationCheck.objects.count(), 1)  # старожилу не шлём
        c = AdaptationCheck.objects.get()
        self.assertEqual(c.day, 7)
        self.assertTrue(any("адаптация" in m.subject for m in mail.outbox if "n7@acme.test" in m.to))
        service.tick()
        self.assertEqual(AdaptationCheck.objects.count(), 1)  # не дублируем
        info = APIClient().get(f"/api/public/a/{c.token}").json()
        self.assertEqual(info["state"], "sent")
        self.assertIn("не анонимный", info["note"])
        codes = [x[0] for x in STAGES[7][2]]
        answers = {k: 4 for k in codes}
        answers["O07_03"] = 1  # нет доступов
        mail.outbox.clear()
        r = APIClient().post(f"/api/public/a/{c.token}/submit", {"answers": answers, "contact": "manager", "comment": "Нет доступа к CRM"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        c.refresh_from_db()
        self.assertEqual(c.low, ["O07_03"])
        self.assertEqual(HelpRequest.objects.get().topic, "adaptation")
        self.assertTrue(any("нужен разговор" in m.subject for m in mail.outbox))
        # руководитель видит своего новичка и ответы
        rows = self.lead_api.get("/api/health/adaptation").json()["items"]
        self.assertEqual([x["full_name"] for x in rows], ["Новичок Неделя"])
        st = rows[0]["stages"][0]
        self.assertEqual((st["status"], st["low"]), ("done", 1))
        d = self.lead_api.get(f"/api/health/adaptation/{st['id']}").json()
        self.assertEqual(d["comment"], "Нет доступа к CRM")
        self.assertTrue(next(x for x in d["items"] if x["code"] == "O07_03")["low"])
        self.assertEqual(APIClient().post(f"/api/public/a/{c.token}/submit", {"answers": answers}, format="json").status_code, 400)

    def test_report(self):
        self.enable()
        t = self.team("Продажи", manager=self.boss.pk)
        self.team("Склад")
        self.staff(t, 7, "s")
        self.api.post("/api/health/start")
        cycle = PulseCycle.objects.get()
        for a in cycle.assignments.all():
            APIClient().post(f"/api/public/p/{a.token}/submit", {"answers": {c: 4 for c in codes_for(cycle.block)}}, format="json")
        service.close_cycle(cycle)
        r = self.api.get("/api/health/report?file=xlsx")
        self.assertEqual(r.status_code, 200)
        import io
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(r.content))
        self.assertIn("Динамика", wb.sheetnames)
        teams = [row[0] for row in wb["Команды"].iter_rows(min_row=2, values_only=True)]
        self.assertEqual(sorted(teams), ["Продажи", "Склад"])
        self.assertNotIn("s1@acme.test", str([list(ws.values) for ws in wb]))  # ни почт, ни имён в отчёте по пульсу
        lead = self.lead_api.get("/api/health/report").json()
        self.assertEqual([x["name"] for x in lead["teams"]], ["Продажи"])  # руководитель — только своя команда
        self.assertIsNone(lead["org_trend"])


@override_settings(TASKS_SYNC=True, REST_FRAMEWORK=NO_THROTTLE, REQUIRE_EMAIL_VERIFICATION=False, OPENROUTER_API_KEY="")
class PreviewTest(HealthTest):
    test_full_cycle_anonymity_and_signals = test_help_routing_and_visibility = test_reminders_close_and_hire = test_hire_from_candidate = None

    def test_preview_only_in_platform_admin(self):
        from django.test import Client

        self.enable()
        self.api.post("/api/health/questions", {"text": "Мне понятна новая система премий"}, format="json")
        self.assertEqual(self.api.post("/api/health/preview", {"email": "x@y.test"}, format="json").status_code, 404)  # в кабинете нет
        User.objects.create_superuser("root@lightcv.test", "Str0ng-Passw0rd")
        web = Client()
        web.login(email="root@lightcv.test", password="Str0ng-Passw0rd")
        url = "/admin/health/pulsepreview/"
        self.assertEqual(web.get(url).status_code, 200)
        mail.outbox.clear()
        r = web.post(url, {"email": "boss@client.test", "organization": self.org.pk, "block": "B", "language": "ru"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any("пробный опрос" in m.subject for m in mail.outbox if "boss@client.test" in m.to))
        link = r.context["link"]
        token = link.rsplit("/", 1)[-1]
        info = APIClient().get(f"/api/public/p/{token}").json()
        self.assertTrue(info["preview"])
        self.assertEqual(info["survey"]["block"]["code"], "B")
        self.assertEqual(len(info["survey"]["custom"]), 1)
        codes = codes_for("B") + [info["survey"]["custom"][0]["code"]]
        r = APIClient().post(f"/api/public/p/{token}/submit", {"answers": {c: 4 for c in codes}}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(PulseResponse.objects.count(), 0)
        # без компании — от Light CV
        r = web.post(url, {"email": "me@lightcv.test", "block": "A", "language": "en"})
        info = APIClient().get(f"/api/public/p/{r.context['link'].rsplit('/', 1)[-1]}").json()
        self.assertEqual(info["org"], "Light CV")
        # обычный сотрудник платформы без прав суперпользователя страницу не откроет
        c2 = Client()
        c2.login(email="owner@acme.test", password="Str0ng-Passw0rd")
        self.assertNotEqual(c2.get(url).status_code, 200)


@override_settings(TASKS_SYNC=True, REST_FRAMEWORK=NO_THROTTLE, REQUIRE_EMAIL_VERIFICATION=False, OPENROUTER_API_KEY="")
class RetentionTest(HealthTest):
    test_full_cycle_anonymity_and_signals = test_help_routing_and_visibility = test_reminders_close_and_hire = test_hire_from_candidate = None

    def test_kept_while_client_and_wiped_after_contract_end(self):
        from apps.recruiting.tasks import purge_expired_data

        self.enable()
        t = self.team("Продажи")
        self.staff(t, 2, "s")
        self.api.post("/api/health/start")
        PulseCycle.objects.update(starts_at=timezone.now() - timedelta(days=2000), status="closed")
        e = Employee.objects.first()
        h = service.create_help(self.org, employee=e, data={"topic": "workload"}, anonymous=True)
        HelpRequest.objects.filter(pk=h.pk).update(status="closed", updated_at=timezone.now() - timedelta(days=2000))
        self.assertEqual(self.org.data_retention_days, 0)
        purge_expired_data()  # компания с нами — ничего не удаляется, даже старое
        self.assertTrue(PulseCycle.objects.exists())
        self.assertTrue(HelpRequest.objects.filter(pk=h.pk).exists())

        self.org.closed_at = timezone.now() - timedelta(days=10)
        self.org.save()
        purge_expired_data()  # прекращён недавно — 30 дней на выгрузку
        self.assertTrue(Employee.objects.filter(organization=self.org).exists())

        self.org.closed_at = timezone.now() - timedelta(days=31)
        self.org.save()
        purge_expired_data()
        self.assertFalse(PulseCycle.objects.filter(organization=self.org).exists())
        self.assertFalse(HelpRequest.objects.filter(organization=self.org).exists())
        self.assertFalse(Employee.objects.filter(organization=self.org).exists())


@override_settings(TASKS_SYNC=True, REST_FRAMEWORK=NO_THROTTLE, REQUIRE_EMAIL_VERIFICATION=False, OPENROUTER_API_KEY="")
class PlaybookTest(HealthTest):
    test_full_cycle_anonymity_and_signals = test_help_routing_and_visibility = test_reminders_close_and_hire = test_hire_from_candidate = None

    def test_plan_rules_ai_and_apply(self):
        from unittest.mock import patch

        from apps.health import playbook
        from apps.health.models import Team

        t = Team.objects.get(pk=self.team("Продажи"))
        hist = [
            {"cycle": 1, "date": "2026-10-01", "status": "closed", "suppressed": False, "total": 70, "indices": {"workload": 62, "safety": 80, "clarity": 70}},
            {"cycle": 2, "date": "2026-10-15", "status": "closed", "suppressed": False, "total": 60, "indices": {"workload": 45, "safety": 82, "clarity": 58}},
        ]
        with patch.object(playbook, "history", return_value=hist):
            r = playbook.analyze(self.org, t, "ru", use_ai=False)
            self.assertEqual(r["state"], "attention")
            self.assertEqual([p["index"] for p in r["problems"]], ["workload", "clarity"])
            self.assertEqual(r["problems"][0]["delta"], -17)
            self.assertEqual([m["code"] for m in r["measures"]], ["W1", "C1"])
            self.assertTrue(all(m["source"]["url"].startswith("https://") for m in r["measures"]))
            self.assertEqual(r["strengths"][0]["index"], "safety")
            # ИИ может выбрать только меры из списка — чужие коды и выдуманные меры отбрасываются
            with patch("apps.ai.client.is_configured", return_value=True), \
                 patch("apps.ai.client.chat_json", return_value={"picks": [{"code": "XX", "why": "?"}, {"code": "W2", "why": "Нагрузка 45"}, {"code": "P1", "why": "нет такой проблемы"}]}):
                r = playbook.analyze(self.org, t, "ru")
            self.assertEqual(r["source"], "ai")
            self.assertEqual([m["code"] for m in r["measures"]], ["W2"])

        self.enable()
        self.staff(t.pk, 2, "pb")
        self.api.post("/api/health/start")
        res = self.api.post(f"/api/health/teams/{t.pk}/plan/apply", {"code": "W1", "owner": "Руководитель", "due": "2026-12-01"}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.data["status"], "action")
        self.assertIn("Разобрать нагрузку", res.data["action_text"])
        again = self.api.post(f"/api/health/teams/{t.pk}/plan/apply", {"code": "W2"}, format="json")
        self.assertEqual(again.data["id"], res.data["id"])  # та же запись плана, без дублей
        self.assertEqual(self.api.get(f"/api/health/teams/{t.pk}/plan").status_code, 200)

    def test_adaptation_integration(self):
        from types import SimpleNamespace as N

        from apps.health.adaptation import integration

        now = timezone.now()
        self.assertEqual(integration([])["level"], "none")
        ok = integration([N(day=7, completed_at=now, score=80, low=[]), N(day=30, completed_at=now, score=85, low=[])])
        self.assertEqual(ok["level"], "settled")
        self.assertEqual(integration([N(day=7, completed_at=now, score=90, low=[])])["level"], "progress")  # неделя — рано
        risk = integration([N(day=30, completed_at=now, score=78, low=[]), N(day=90, completed_at=now, score=70, low=["O90_08", "O90_05"])])
        self.assertEqual(risk["level"], "risk")
        self.assertEqual(risk["issues"], ["Желание остаться", "Нагрузка"])
        self.assertEqual(len(risk["actions"]), 2)
        drop = integration([N(day=7, completed_at=now, score=90, low=[]), N(day=30, completed_at=now, score=70, low=["O30_02"])])
        self.assertEqual(drop["level"], "risk")
