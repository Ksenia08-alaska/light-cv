import io
from datetime import timedelta

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, Organization, Plan, User
from apps.recruiting.models import Application, AssessmentSession, Campaign


def best_option(qid, good=True):
    from apps.recruiting.bank import v1 as bank
    from apps.recruiting.models import CustomQuestion

    pre, key = qid.split(":", 1)
    if pre == "cg":
        q = bank.COG_INDEX[key]
        return q[6] if good else (q[6] + 1) % len(q[4])
    if pre == "sj":
        scores = [o[2] for o in bank.SJT_INDEX[key][4]]
    elif pre == "mv":
        scores = [o[2] for o in bank.MV_INDEX[key][3]]
    else:
        scores = [o["score"] for o in CustomQuestion.objects.get(pk=int(key)).options]
    pick = max if good else min
    return scores.index(pick(scores))


@override_settings(TASKS_SYNC=True, OPENROUTER_API_KEY="", REQUIRE_EMAIL_VERIFICATION=False, REST_FRAMEWORK={
    **__import__("django.conf").conf.settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": [], "DEFAULT_THROTTLE_RATES": {"anon": None, "auth": None, "candidate": None}})
class FullFlowTest(TestCase):
    def setUp(self):
        call_command("seed")
        self.api = APIClient()

    # ---------- helpers ----------
    def signup(self, email="owner@acme.test", company="Acme"):
        r = self.api.post("/api/auth/signup", {"company": company, "full_name": "Owner One", "email": email, "password": "Str0ng-Passw0rd"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        return r.json()

    def make_campaign(self, kind="team"):
        r = self.api.post("/api/campaigns", {
            "kind": kind, "title": "Команда запуска", "description": "desc", "strict_mode": True, "require_cv": False,
            "roles": [{"title": "Аналитик", "required_skills": ["SQL", "Excel"], "nice_skills": ["Power BI"], "profile_targets": {"organization": "high"}},
                      {"title": "Backend", "required_skills": ["Python", "Django"]}],
        }, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        c = r.json()
        q = self.api.post(f"/api/campaigns/{c['id']}/questions", {"kind": "choice", "role": c["roles"][0]["id"], "text": "Задание",
                                                                  "options": [{"text": "хорошо", "score": 3}, {"text": "плохо", "score": 0}]}, format="json")
        self.assertEqual(q.status_code, 201, q.content)
        q2 = self.api.post(f"/api/campaigns/{c['id']}/questions", {"kind": "open", "text": "Опишите подход", "rubric": "конкретика"}, format="json")
        self.assertEqual(q2.status_code, 201, q2.content)
        return c

    def publish(self, c):
        r = self.api.post(f"/api/campaigns/{c['id']}/publish")
        self.assertEqual(r.status_code, 400)  # критерии не подтверждены
        for role in c["roles"]:
            rr = self.api.patch(f"/api/roles/{role['id']}", {"criteria_confirmed": True}, format="json")
            self.assertEqual(rr.status_code, 200, rr.content)
        r = self.api.post(f"/api/campaigns/{c['id']}/publish")
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def run_candidate(self, token, phone="+375291112233", name="Иван Петров", good=True, cv=True):
        cand = APIClient()
        info = cand.get(f"/api/public/c/{token}")
        self.assertEqual(info.status_code, 200)
        self.assertTrue(info.json()["is_open"])
        r = cand.post(f"/api/public/c/{token}/start", {"language": "ru", "full_name": name, "phone": phone, "telegram": "",
                                                       "no_telegram": False, "consent_processing": True}, format="json")
        self.assertEqual(r.status_code, 400)  # нет telegram и не отмечено «не использую»
        for field, bad in (("phone", "abc12345678"), ("phone", "12-34"), ("telegram", "ivan petrov"), ("telegram", "@ab")):
            body = {"language": "ru", "full_name": name, "phone": phone, "no_telegram": field != "telegram", "consent_processing": True, field: bad}
            r = cand.post(f"/api/public/c/{token}/start", body, format="json")
            self.assertEqual(r.status_code, 400, (field, bad))
            self.assertIn(field, r.json()["fields"])
        r = cand.post(f"/api/public/c/{token}/start", {"language": "ru", "full_name": name, "phone": phone, "no_telegram": True,
                                                       "consent_processing": True, "consents": {"pool": True}}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        st = r.json()
        cand.credentials(HTTP_X_CANDIDATE_TOKEN=st["token"])
        steps = 0
        while "question" in st:
            q = st["question"]
            steps += 1
            if q["type"] == "cv":
                if cv:
                    f = io.BytesIO(f"{name}\nНавыки: SQL, Excel, Python, Django, Power BI\nОпыт 5 лет".encode())
                    f.name = "cv.txt"
                    r = cand.post("/api/public/session/cv", {"file": f}, format="multipart")
                else:
                    r = cand.post("/api/public/session/cv", {"skip": True}, format="json")
            else:
                if q["type"] == "likert":
                    v = 4
                elif q["type"] == "choice":
                    v = best_option(q["qid"], good)
                else:
                    v = "Я сделал(а) конкретные шаги и получил(а) измеримый результат: +20% к скорости."
                r = cand.post("/api/public/session/answer", {"qid": q["qid"], "value": v, "time_ms": 5000}, format="json")
            self.assertEqual(r.status_code, 200, r.content)
            st = r.json()
        self.assertTrue(st.get("ready_to_submit"))
        cand.post("/api/public/session/event", {"kind": "tab_hidden", "detail": {"ms": 40000}}, format="json")
        with self.captureOnCommitCallbacks(execute=True):
            r = cand.post("/api/public/session/submit")
        self.assertEqual(r.status_code, 200, r.content)
        rep = cand.get("/api/public/session/report")
        self.assertEqual(rep.status_code, 200, rep.content)
        self.assertIn("strengths", rep.json())
        return cand, steps

    # ---------- tests ----------
    def test_end_to_end(self):
        me = self.signup()
        self.assertEqual(me["organization"]["plan"]["code"], "trial")
        self.assertIn("edit_campaigns", me["caps"])
        c = self.make_campaign()
        self.publish(c)
        token = Campaign.objects.get(pk=c["id"]).public_token

        cand, steps = self.run_candidate(token)
        self.assertGreater(steps, 30)
        self.run_candidate(token, phone="+375297776655", name="Мария Смирнова", good=False, cv=False)

        # повторная попытка тем же телефоном запрещена
        r = APIClient().post(f"/api/public/c/{token}/start", {"full_name": "Иван Петров", "phone": "+375291112233", "no_telegram": True, "consent_processing": True}, format="json")
        self.assertEqual(r.status_code, 409)

        rows = self.api.get(f"/api/campaigns/{c['id']}/applications").json()["results"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["candidate"], "Иван Петров")  # сильный кандидат выше
        self.assertGreater(rows[0]["fit"], rows[1]["fit"] or 0)

        app_id = rows[0]["id"]
        d = self.api.get(f"/api/applications/{app_id}").json()
        self.assertIn("profile", d)
        self.assertEqual(d["integrity"]["level"] in {"low", "review", "high"}, True)
        self.assertTrue(any(a["section"] == "open" for a in d["answers"]))
        comp = d["roles"][0]["score"]["components"]
        self.assertIn("work_sample", comp)
        self.assertEqual(d["insights"]["source"], "rules")

        # ручная оценка открытого ответа пересчитывает балл
        open_q = next(a for a in d["answers"] if a["type"] == "open")
        r = self.api.post(f"/api/applications/{app_id}/open-score", {"qid": open_q["qid"], "score": 5}, format="json")
        self.assertEqual(r.status_code, 200)

        # отказ без причины запрещён
        r = self.api.post(f"/api/applications/{app_id}/decision", {"decision": "reject"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.api.post(f"/api/applications/{app_id}/decision", {"decision": "override", "reason": "Опыт подтверждён рекомендацией"}, format="json")
        self.assertEqual(r.status_code, 200)
        r = self.api.post(f"/api/applications/{app_id}/decision", {"decision": "shortlist"}, format="json")
        self.assertEqual(r.json()["pipeline"], "shortlist")

        team = self.api.get(f"/api/campaigns/{c['id']}/team").json()
        self.assertEqual(len(team["variants"]), 3)
        ids = [m["application_id"] for m in team["variants"][0]["members"]]
        self.assertEqual(len(ids), len(set(ids)))  # один человек — одна роль

        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.post(f"/api/campaigns/{c['id']}/export", {"emails": ["boss@acme.test"]}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        url = r.json()["url"].split("/api/", 1)[1]
        dl = APIClient().get("/api/" + url)
        self.assertEqual(dl.status_code, 200)
        self.assertTrue(any("итоги кампании" in m.subject.lower() for m in mail.outbox))

        pool = self.api.get(f"/api/pool?role={c['roles'][1]['id']}").json()
        self.assertGreaterEqual(len(pool["results"]), 1)

        stats = self.api.get(f"/api/campaigns/{c['id']}/stats").json()
        self.assertEqual(stats["submitted"], 2)
        dash = self.api.get("/api/dashboard").json()
        self.assertEqual(dash["candidates"]["submitted"], 2)

        # запрос кандидата на удаление → анонимизация
        r = cand.post("/api/public/session/request", {"kind": "deletion", "message": "Удалите мои данные"}, format="json")
        self.assertEqual(r.status_code, 201)
        reqs = self.api.get("/api/org/data-requests").json()
        self.assertEqual(reqs[0]["kind"], "deletion")
        r = self.api.post(f"/api/applications/{reqs[0]['application_id']}/anonymize", {"reason": "запрос"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(Application.objects.get(pk=reqs[0]["application_id"]).candidate.anonymized)

        audit = self.api.get("/api/org/audit").json()
        actions = {r["action"] for r in audit["results"]}
        self.assertTrue({"campaign.published", "candidate.submitted", "decision.override", "campaign.exported"} <= actions)

    def test_trial_limits_and_close(self):
        self.signup()
        c1 = self.make_campaign()
        self.publish(c1)
        c2 = self.make_campaign()
        for role in c2["roles"]:
            self.api.patch(f"/api/roles/{role['id']}", {"criteria_confirmed": True}, format="json")
        r = self.api.post(f"/api/campaigns/{c2['id']}/publish")
        self.assertEqual(r.status_code, 402)
        org = Organization.objects.get()
        org.trial_ends_at = timezone.now() - timedelta(days=1)
        org.save()
        r = APIClient().post(f"/api/public/c/{Campaign.objects.get(pk=c1['id']).public_token}/start",
                             {"full_name": "Тест Тестов", "phone": "+375291234567", "no_telegram": True, "consent_processing": True}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["code"], "paused")
        r = self.api.post(f"/api/campaigns/{c1['id']}/close")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "closed")

    def test_strict_mode_annuls_attempt(self):
        self.signup()
        c = self.make_campaign()
        self.publish(c)
        token = Campaign.objects.get(pk=c["id"]).public_token
        cand = APIClient()
        r = cand.post(f"/api/public/c/{token}/start", {"full_name": "Анна Иванова", "phone": "+375290000001", "no_telegram": True, "consent_processing": True}, format="json")
        st = r.json()
        cand.credentials(HTTP_X_CANDIDATE_TOKEN=st["token"])
        q = st["question"]
        cand.post("/api/public/session/answer", {"qid": q["qid"], "value": q["options"][0]["value"]}, format="json")
        AssessmentSession.objects.update(last_seen=timezone.now() - timedelta(minutes=5))
        r = cand.get("/api/public/session")
        body = r.json()
        self.assertTrue(body["annulled"])
        self.assertEqual(body["attempt"], 2)
        self.assertEqual(body["index"], 0)
        self.assertNotEqual(body["token"], st["token"])
        self.assertEqual(AssessmentSession.objects.filter(status="annulled").count(), 1)

    def test_roles_and_permissions(self):
        self.signup()
        c = self.make_campaign()
        r = self.api.post("/api/org/invitations", {"email": "int@acme.test", "role": "interviewer"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        token = r.json()["link"].rsplit("/", 1)[1]
        r = self.api.post("/api/org/invitations", {"email": "third@acme.test", "role": "recruiter"}, format="json")
        self.assertEqual(r.status_code, 402)  # лимит пробного тарифа: 2 пользователя
        guest = APIClient()
        info = guest.get(f"/api/auth/invite/{token}").json()
        self.assertEqual(info["organization"], "Acme")
        r = guest.post(f"/api/auth/invite/{token}/accept", {"full_name": "Интервьюер", "password": "An0ther-Passw0rd"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        guest.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        self.assertEqual(guest.get("/api/campaigns").status_code, 200)
        self.assertEqual(guest.patch(f"/api/campaigns/{c['id']}", {"title": "x"}, format="json").status_code, 403)
        self.assertEqual(guest.get("/api/org/audit").status_code, 403)
        login = APIClient().post("/api/auth/login", {"email": "INT@acme.test", "password": "An0ther-Passw0rd"}, format="json")
        self.assertEqual(login.status_code, 200, login.content)
        self.assertEqual(login.json()["role"], "interviewer")

    def test_password_reset_and_suspend(self):
        self.signup()
        with self.captureOnCommitCallbacks(execute=True):
            r = APIClient().post("/api/auth/password-reset", {"email": "owner@acme.test", "device": "d" * 20}, format="json")
        self.assertEqual(r.status_code, 200)
        import re as _re

        code = _re.search(r"Ваш код: (\d{6})", mail.outbox[-1].body).group(1)
        cid = r.json()["challenge"]["id"]
        APIClient().post("/api/auth/code/verify", {"id": cid, "code": code, "device": "d" * 20}, format="json")
        r = APIClient().post("/api/auth/code/password", {"id": cid, "device": "d" * 20, "password": "N3w-Strong-Pass"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        Organization.objects.update(status="suspended")
        r = APIClient().post("/api/auth/login", {"email": "owner@acme.test", "password": "N3w-Strong-Pass"}, format="json")
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        self.assertEqual(api.get("/api/campaigns").status_code, 403)

    def test_criteria_guard_and_leads(self):
        self.signup()
        r = self.api.post("/api/ai/suggest-criteria", {"title": "Менеджер", "note": "Нужна девушка до 30 лет без детей"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["available"])
        self.assertGreaterEqual(len(r.json()["flagged"]), 2)
        r = APIClient().post("/api/public/leads", {"name": "A", "company": "B", "email": "a@b.test", "team_size": "10–50"}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_pool_campaign(self):
        self.signup()
        r = self.api.post("/api/campaigns", {"kind": "pool", "title": "Резерв"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        cid = r.json()["id"]
        self.assertEqual(r.json()["roles"], [])
        r = self.api.post(f"/api/campaigns/{cid}/publish")
        self.assertEqual(r.status_code, 200, r.content)
        self.run_candidate(Campaign.objects.get(pk=cid).public_token)
        c = self.make_campaign()
        pool = self.api.get(f"/api/pool?role={c['roles'][0]['id']}").json()
        self.assertEqual(len(pool["results"]), 1)
        self.assertIsNotNone(pool["results"][0]["fit"])


class DemoCommandTest(TestCase):
    def test_demo(self):
        call_command("demo", candidates=6, force=True)
        self.assertEqual(Application.objects.filter(status="submitted").count(), 6)
        self.assertTrue(User.objects.filter(email="demo@lightcv.local").exists())
        self.assertTrue(Membership.objects.filter(role="owner").exists())
        self.assertTrue(Plan.objects.filter(is_trial=True).exists())

    def test_demo_blocked_on_production_and_removed(self):
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("demo", candidates=2)  # в тестах DEBUG=False, как на рабочем сервере
        call_command("demo", candidates=3, force=True)
        real = User.objects.create_user("owner@real.by", "Str0ng-Passw0rd")
        org = Organization.objects.create(name="Настоящая")
        Membership.objects.create(user=real, organization=org, role="owner")
        out = io.StringIO()
        call_command("remove_demo", stdout=out)
        self.assertTrue(User.objects.filter(email="demo@lightcv.local").exists())  # без --yes ничего не удаляется
        call_command("remove_demo", yes=True, stdout=out)
        self.assertFalse(User.objects.filter(email__endswith="@lightcv.local").exists())
        self.assertFalse(Organization.objects.filter(name="Демо-компания").exists())
        self.assertFalse(Application.objects.exists())
        self.assertTrue(Organization.objects.filter(name="Настоящая").exists())
        self.assertTrue(User.objects.filter(email="owner@real.by").exists())
