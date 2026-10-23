from django.core import mail
from django.test import override_settings
from rest_framework.test import APIClient

from apps.recruiting.models import Application, Campaign

from .test_flow import FullFlowTest, best_option


@override_settings(PLATFORM_NOTIFY_EMAILS=["team@lightcv.test"])
class NotifyTest(FullFlowTest):
    test_end_to_end = test_trial_limits_and_close = test_strict_mode_annuls_attempt = None
    test_roles_and_permissions = test_password_reset_and_suspend = test_criteria_guard_and_leads = None
    test_pool_campaign = test_demo = None

    def subjects(self, to):
        return [m.subject for m in mail.outbox if to in m.to]

    def test_all_parties_get_emails(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.signup(email="boss@acme.test")
        self.assertTrue(any("Добро пожаловать" in s for s in self.subjects("boss@acme.test")))
        self.assertTrue(any("новая компания" in s for s in self.subjects("team@lightcv.test")))

        c = self.make_campaign(kind="single")
        self.publish(c)
        token = Campaign.objects.get(pk=c["id"]).public_token
        cand = APIClient()
        r = cand.post(f"/api/public/c/{token}/start", {"language": "ru", "full_name": "Анна Ли", "phone": "+375291234567", "email": "anna@cand.test",
                                                       "no_telegram": True, "consent_processing": True}, format="json")
        st = r.json()
        cand.credentials(HTTP_X_CANDIDATE_TOKEN=st["token"])
        while "question" in st:
            q = st["question"]
            if q["type"] == "cv":
                r = cand.post("/api/public/session/cv", {"skip": True}, format="json")
            else:
                v = 4 if q["type"] == "likert" else best_option(q["qid"]) if q["type"] == "choice" else "Конкретный ответ с результатом."
                r = cand.post("/api/public/session/answer", {"qid": q["qid"], "value": v, "time_ms": 3000}, format="json")
            st = r.json()
        with self.captureOnCommitCallbacks(execute=True):
            cand.post("/api/public/session/submit")
        self.assertTrue(any("Анкета отправлена" in s for s in self.subjects("anna@cand.test")))
        self.assertTrue(any("Новый кандидат: Анна Ли" in s for s in self.subjects("boss@acme.test")))

        with self.captureOnCommitCallbacks(execute=True):
            cand.post("/api/public/session/request", {"kind": "review", "message": "Пересмотрите, пожалуйста"}, format="json")
        self.assertTrue(any("Запрос кандидата" in s for s in self.subjects("boss@acme.test")))
        self.assertTrue(any("запрос получен" in s for s in self.subjects("anna@cand.test")))

        app = Application.objects.get(campaign_id=c["id"])
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.post(f"/api/applications/{app.pk}/decision", {"decision": "interview", "notify_candidate": True}, format="json")
        self.assertTrue(r.json()["notified"])
        self.assertTrue(any("Приглашение на интервью" in s for s in self.subjects("anna@cand.test")))
        m = [m for m in mail.outbox if "Приглашение на интервью" in m.subject][-1]
        self.assertIn("Acme (через Light CV)", m.from_email)  # от имени компании
        self.assertEqual(m.reply_to, ["boss@acme.test"])  # ответ кандидата уйдёт рекрутеру, а не платформе
        self.assertIn("ответьте на это письмо", m.body)

        with self.captureOnCommitCallbacks(execute=True):
            APIClient().post("/api/public/leads", {"name": "Пётр", "company": "Beta", "email": "p@beta.test", "team_size": "10–50"}, format="json")
        self.assertTrue(any("заявка с сайта" in s for s in self.subjects("team@lightcv.test")))
        html = [m for m in mail.outbox if "anna@cand.test" in m.to][0].alternatives[0][0]
        self.assertIn("LIGHT", html)
