from django.core import mail
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import Organization
from apps.recruiting.models import Campaign

from .test_flow import FullFlowTest


@override_settings(PLATFORM_NOTIFY_EMAILS=["team@lightcv.test"], FREE_APPLICATIONS=3)
class CreditsTest(FullFlowTest):
    test_end_to_end = test_trial_limits_and_close = test_strict_mode_annuls_attempt = None
    test_roles_and_permissions = test_password_reset_and_suspend = test_criteria_guard_and_leads = None
    test_pool_campaign = test_demo = None

    def test_three_free_questionnaires(self):
        me = self.signup(email="boss@acme.test")
        self.assertEqual(me["organization"]["credits"], {"total": 3, "used": 0, "left": 3, "free": True, "free_total": 3})
        self.assertIsNone(me["organization"]["trial_ends_at"])  # без срока
        c = self.make_campaign(kind="single")
        self.publish(c)
        token = Campaign.objects.get(pk=c["id"]).public_token
        for i in range(3):
            self.run_candidate(token, phone=f"+37529000000{i}", name=f"Кандидат {i}")
        subjects = [m.subject for m in mail.outbox]
        self.assertTrue(any("Осталась 1 бесплатная анкета" in s for s in subjects))
        self.assertTrue(any("Бесплатные анкеты закончились" in s for s in subjects))
        self.assertTrue(any("закончились" in m.subject for m in mail.outbox if "team@lightcv.test" in m.to))

        me = self.api.get("/api/auth/me").json()
        self.assertEqual(me["organization"]["credits"]["left"], 0)
        self.assertEqual(me["organization"]["access_state"], "no_credits")
        r = APIClient().post(f"/api/public/c/{token}/start", {"full_name": "Четвёртый", "phone": "+375290000009", "no_telegram": True, "consent_processing": True}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["code"], "limit")
        self.assertFalse(APIClient().get(f"/api/public/c/{token}").json()["is_open"])

        # заявка на пакет уходит команде
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.api.post("/api/org/package-request", {"size": "50 анкет"}, format="json").status_code, 200)
        self.assertTrue(any("пакет" in m.subject for m in mail.outbox if "team@lightcv.test" in m.to))

        # администратор добавил пакет — набор снова открыт
        from django.contrib.admin.sites import site
        from apps.accounts.admin import OrganizationAdmin
        from django.test import RequestFactory
        from django.contrib.messages.storage.fallback import FallbackStorage
        from apps.accounts.models import User

        req = RequestFactory().post("/")
        req.user = User.objects.get(email="admin@lightcv.local") if User.objects.filter(is_superuser=True).exists() else None
        setattr(req, "session", {})
        setattr(req, "_messages", FallbackStorage(req))
        with self.captureOnCommitCallbacks(execute=True):
            OrganizationAdmin(Organization, site).add_20(req, Organization.objects.filter(name="Acme"))
        org = Organization.objects.get(name="Acme")
        self.assertEqual(org.applications_left(), 20)
        self.assertEqual(org.status, "active")
        self.assertTrue(any("Пакет анкет пополнен" in m.subject for m in mail.outbox))
        self.run_candidate(token, phone="+375290000010", name="Пятый")
