"""Регистрация, вход, подтверждение почты, повторные регистрации и напоминания об окончании доступа."""

import re
from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, Organization, User
from apps.recruiting.services import notify

NO_THROTTLE = {
    **__import__("django.conf").conf.settings.REST_FRAMEWORK,
    "DEFAULT_THROTTLE_CLASSES": [],
}


@override_settings(TASKS_SYNC=True, REQUIRE_EMAIL_VERIFICATION=True, PLATFORM_NOTIFY_EMAILS=["team@lightcv.test"], REST_FRAMEWORK=NO_THROTTLE)
class AuthTest(TestCase):
    def setUp(self):
        call_command("seed")
        cache.clear()
        self.api = APIClient()

    def signup(self, email="owner@acme.test", company="Acme", expect=201, client=None):
        c = client or APIClient()
        with self.captureOnCommitCallbacks(execute=True):
            r = c.post("/api/auth/signup", {"company": company, "full_name": "Owner One", "email": email, "password": "Str0ng-Passw0rd"},
                       format="json", REMOTE_ADDR="10.0.0.7")
        self.assertEqual(r.status_code, expect, r.content)
        if expect == 201:
            c.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        return c, r.json()

    def login(self, email, password="Str0ng-Passw0rd"):
        return APIClient().post("/api/auth/login", {"email": email, "password": password}, format="json")

    def verify_link(self, email):
        body = [m for m in mail.outbox if email in m.to][-1].body
        return re.search(r"/verify/([^\s]+)", body).group(1)

    # ---------- регистрация ----------
    def test_signup_and_email_verification(self):
        c, me = self.signup()
        self.assertFalse(me["user"]["email_verified"])
        self.assertTrue(me["user"]["verification_required"])
        self.assertTrue(any("Добро пожаловать" in m.subject for m in mail.outbox))

        camp = c.post("/api/campaigns", {"kind": "single", "title": "Менеджер", "roles": [{"title": "Менеджер"}]}, format="json").json()
        c.patch(f"/api/roles/{camp['roles'][0]['id']}", {"criteria_confirmed": True}, format="json")
        r = c.post(f"/api/campaigns/{camp['id']}/publish")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["code"], "email_unverified")
        r = c.post("/api/org/invitations", {"email": "hr@acme.test", "role": "recruiter"}, format="json")
        self.assertEqual(r.json().get("code"), "email_unverified")

        # повторная отправка письма
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(c.post("/api/auth/resend-verification").status_code, 200)
        token = self.verify_link("owner@acme.test")

        self.assertEqual(APIClient().post("/api/auth/verify-email", {"token": token + "x"}, format="json").status_code, 400)
        r = APIClient().post("/api/auth/verify-email", {"token": token}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(c.get("/api/auth/me").json()["user"]["email_verified"])
        self.assertEqual(c.post(f"/api/campaigns/{camp['id']}/publish").status_code, 200)
        # повторное открытие ссылки не ломается
        self.assertEqual(APIClient().post("/api/auth/verify-email", {"token": token}, format="json").status_code, 200)

    def test_duplicate_emails(self):
        self.signup("ivan.petrov@gmail.com")
        for email in ["ivan.petrov@gmail.com", "  IVAN.PETROV@gmail.com ", "ivanpetrov@gmail.com", "ivan.petrov+jobs@gmail.com", "ivanpetrov@googlemail.com"]:
            _, r = self.signup(email, expect=400)
            self.assertEqual(r["code"], "email_taken", email)
        _, r = self.signup("ivanpetrov@gmail.com", expect=400)
        self.assertIn("iv***@gmail.com", r["detail"])
        _, r = self.signup("someone@mailinator.com", expect=400)
        self.assertEqual(r["code"], "email_disposable")
        # другой реальный ящик — можно
        self.signup("ivan.petrov@yandex.ru", company="Другая")

    def test_repeat_company_is_flagged_not_blocked(self):
        self.signup("a@firm.by", company="ООО «Ромашка»")
        mail.outbox.clear()
        self.signup("b@firm.by", company="Ромашка")
        org = Organization.objects.get(memberships__user__email="b@firm.by")
        codes = {f["code"] for f in org.risk_flags}
        self.assertTrue({"same_company", "same_domain", "same_ip"} <= codes, codes)
        self.assertTrue(any("возможный повтор" in m.subject for m in mail.outbox if "team@lightcv.test" in m.to))
        # публичный домен (gmail) не считается общим корпоративным доменом
        self.signup("x1@gmail.com", company="Альфа")
        self.signup("x2@gmail.com", company="Бета")
        org = Organization.objects.get(memberships__user__email="x2@gmail.com")
        self.assertNotIn("same_domain", {f["code"] for f in org.risk_flags})

    # ---------- вход ----------
    def test_login_variants(self):
        self.signup()
        self.assertEqual(self.login("  Owner@Acme.test ").status_code, 200)
        r = self.login("owner@acme.test", "wrong")
        self.assertEqual(r.status_code, 401)
        self.assertIn("Неверный email или пароль", r.json()["detail"])
        self.assertEqual(self.login("nobody@acme.test").status_code, 401)

        cache.clear()
        for _ in range(10):
            self.login("owner@acme.test", "wrong")
        r = self.login("owner@acme.test")  # даже верный пароль — пока блокировка
        self.assertEqual(r.status_code, 429)
        self.assertIn("Слишком много", r.json()["detail"])
        cache.clear()
        self.assertEqual(self.login("owner@acme.test").status_code, 200)

    def test_removed_member_and_invitation(self):
        c, _ = self.signup()
        User.objects.filter(email="owner@acme.test").update(email_verified=True)
        with self.captureOnCommitCallbacks(execute=True):
            r = c.post("/api/org/invitations", {"email": "hr@acme.test", "role": "recruiter"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        token = r.json()["link"].rsplit("/", 1)[1]
        r = APIClient().post(f"/api/auth/invite/{token}/accept", {"password": "Another-Str0ng1", "full_name": "HR"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        hr = User.objects.get(email="hr@acme.test")
        self.assertTrue(hr.email_verified)  # приглашение пришло на почту — она настоящая

        Membership.objects.filter(user=hr).update(is_active=False)
        r = self.login("hr@acme.test", "Another-Str0ng1")
        self.assertEqual(r.status_code, 403)
        self.assertIn("отключили от команды", r.json()["detail"])

        # тот, у кого уже своя компания, не может принять приглашение в чужую
        self.signup("boss@other.test", company="Other")
        with self.captureOnCommitCallbacks(execute=True):
            r = c.post("/api/org/invitations", {"email": "boss@other.test", "role": "recruiter"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_password_reset_verifies_and_unlocks(self):
        self.signup()
        cache.clear()
        for _ in range(10):
            self.login("owner@acme.test", "wrong")
        with self.captureOnCommitCallbacks(execute=True):
            APIClient().post("/api/auth/password-reset", {"email": " owner@acme.test "}, format="json")
        body = [m for m in mail.outbox if "восстановление" in m.subject.lower()][-1].body
        uid, token = re.search(r"/reset/([^/\s]+)/([^\s]+)", body).groups()
        r = APIClient().post("/api/auth/password-reset/confirm", {"uid": uid, "token": token, "password": "New-Str0ng-Pass1"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(User.objects.get(email="owner@acme.test").email_verified)
        self.assertEqual(self.login("owner@acme.test", "New-Str0ng-Pass1").status_code, 200)
        # ссылка одноразовая
        r = APIClient().post("/api/auth/password-reset/confirm", {"uid": uid, "token": token, "password": "Other-Str0ng-Pass1"}, format="json")
        self.assertEqual(r.status_code, 400)

    # ---------- напоминания об окончании доступа ----------
    def run_expiry(self):
        with self.captureOnCommitCallbacks(execute=True):
            notify.check_expiry()

    def subjects(self, to):
        return [m.subject for m in mail.outbox if to in m.to]

    def test_expiry_notices_trial_and_paid(self):
        self.signup()
        org = Organization.objects.get(name="Acme")
        mail.outbox.clear()

        org.trial_ends_at = timezone.now() + timedelta(days=2, hours=12)
        org.save()
        self.run_expiry()
        self.run_expiry()  # второй запуск не дублирует письмо
        self.assertEqual(sum("через 3 дня" in s for s in self.subjects("owner@acme.test")), 1)

        Organization.objects.filter(pk=org.pk).update(trial_ends_at=timezone.now() + timedelta(hours=20))
        self.run_expiry()
        self.assertTrue(any("заканчивается завтра" in s for s in self.subjects("owner@acme.test")))

        Organization.objects.filter(pk=org.pk).update(trial_ends_at=timezone.now() - timedelta(minutes=5))
        self.run_expiry()
        self.assertTrue(any("Пробный период закончился" in s for s in self.subjects("owner@acme.test")))
        self.assertTrue(any("закончился" in s for s in self.subjects("team@lightcv.test")))

        # оплатили на 30 дней — за 3 дня до конца снова придут напоминания (и команде тоже)
        mail.outbox.clear()
        org.refresh_from_db()
        org.status = Organization.Status.ACTIVE
        org.paid_until = timezone.now() + timedelta(days=2, hours=1)
        org.save()
        self.run_expiry()
        self.assertTrue(any("Подписка" in s and "через 3 дня" in s for s in self.subjects("owner@acme.test")))
        self.assertTrue(any("через 3 дня" in s for s in self.subjects("team@lightcv.test")))
        Organization.objects.filter(pk=org.pk).update(paid_until=timezone.now() - timedelta(hours=1))
        org.refresh_from_db()
        # дата окончания та же → это продолжение того же периода
        self.run_expiry()
        self.assertTrue(any("Подписка" in s and "закончилась" in s for s in self.subjects("owner@acme.test")))


from django.core.cache import cache as _cache
from django.test import TestCase as _TC, override_settings as _ov


@_ov(REST_FRAMEWORK={"DEFAULT_THROTTLE_CLASSES": [], "DEFAULT_THROTTLE_RATES": {"anon": None, "auth": None, "candidate": None, "user": None}}, REQUIRE_EMAIL_VERIFICATION=False)
class SignupGuardTest(_TC):
    def setUp(self):
        _cache.clear()
        from django.core.management import call_command
        call_command("seed", verbosity=0)

    def body(self, n, **extra):
        return {"company": f"Co {n}", "full_name": "Иван Петров", "email": f"u{n}@acme-corp.by", "password": "Strong-Pass-2026", **extra}

    def test_honeypot_blocks_bots(self):
        r = self.client.post("/api/auth/signup", self.body(1, hp="http://spam"), content_type="application/json")
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/auth/signup", self.body(2, source={"utm_source": "email", "utm_campaign": "nov", "evil": "x" * 500}), content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        from apps.accounts.models import Organization
        self.assertEqual(Organization.objects.get(name="Co 2").signup_source, {"utm_source": "email", "utm_campaign": "nov"})

    @_ov(SIGNUPS_PER_IP_DAY=2)
    def test_signups_per_ip_limit(self):
        for n in (3, 4):
            self.assertEqual(self.client.post("/api/auth/signup", self.body(n), content_type="application/json").status_code, 201)
        self.assertEqual(self.client.post("/api/auth/signup", self.body(5), content_type="application/json").status_code, 429)

    def test_admin_login_lockout(self):
        from apps.accounts import security
        for _ in range(security.ADMIN_MAX_FAILS):
            self.client.post("/admin/login/", {"username": "x@y.by", "password": "bad"})
        r = self.client.post("/admin/login/", {"username": "x@y.by", "password": "bad"})
        self.assertEqual(r.status_code, 429)
