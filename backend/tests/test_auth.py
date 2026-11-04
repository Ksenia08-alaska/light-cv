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

def AuthCodeLatest():
    from apps.accounts.models import AuthCode

    return str(AuthCode.objects.order_by("-created_at").first().pk)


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

    def device(self, email):
        return ("dev-" + email.strip().lower() + "-" + "x" * 16)[:100]

    def code_from_mail(self, email):
        body = [m for m in mail.outbox if email.strip().lower() in m.to][-1].body
        return re.search(r"(?:Ваш код|Your code): (\d{6})", body).group(1), re.search(r"/confirm/([^\s]+)", body).group(1)

    def signup(self, email="owner@acme.test", company="Acme", expect=201, client=None, verify=True):
        c = client or APIClient()
        with self.captureOnCommitCallbacks(execute=True):
            r = c.post("/api/auth/signup", {"company": company, "full_name": "Owner One", "email": email, "password": "Str0ng-Passw0rd",
                                            "device": self.device(email)}, format="json", REMOTE_ADDR="10.0.0.7")
        self.assertEqual(r.status_code, expect, r.content)
        if expect != 201:
            return c, r.json()
        ch = r.json()["challenge"]
        self.assertNotIn("access", r.json())  # до подтверждения почты в кабинет не пускаем
        if not verify:
            return c, r.json()
        code, _ = self.code_from_mail(email)
        with self.captureOnCommitCallbacks(execute=True):
            r = c.post("/api/auth/code/verify", {"id": ch["id"], "code": code, "device": self.device(email)}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        return c, r.json()

    def login(self, email, password="Str0ng-Passw0rd", device=None):
        with self.captureOnCommitCallbacks(execute=True):
            return APIClient().post("/api/auth/login", {"email": email, "password": password, "device": device or self.device(email)}, format="json")

    # ---------- регистрация ----------
    def test_signup_requires_code(self):
        c, r = self.signup(verify=False)
        ch = r["challenge"]
        self.assertEqual(ch["purpose"], "signup")
        self.assertFalse(any("Добро пожаловать" in m.subject for m in mail.outbox))  # приветствие — после подтверждения
        code, _ = self.code_from_mail("owner@acme.test")
        self.assertTrue(any(code in m.subject for m in mail.outbox))
        dev = self.device("owner@acme.test")
        # пока почта не подтверждена — вход тоже требует код
        r2 = self.login("owner@acme.test")
        self.assertEqual(r2.json()["challenge"]["purpose"], "signup")
        # неверный код: счётчик попыток, на чужом устройстве код не принимается
        bad = c.post("/api/auth/code/verify", {"id": ch["id"], "code": "000000" if code != "000000" else "111111", "device": dev}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertIn("Осталось попыток", bad.json()["detail"])
        other = APIClient().post("/api/auth/code/verify", {"id": ch["id"], "code": code, "device": "another-device-123456789"}, format="json")
        self.assertEqual(other.json()["code"], "code_expired")
        with self.captureOnCommitCallbacks(execute=True):
            ok = c.post("/api/auth/code/verify", {"id": ch["id"], "code": code, "device": dev}, format="json")
        self.assertEqual(ok.status_code, 200, ok.content)
        self.assertTrue(ok.json()["user"]["email_verified"])
        self.assertTrue(any("Добро пожаловать" in m.subject for m in mail.outbox))
        self.assertTrue(any("новая компания" in m.subject for m in mail.outbox if "team@lightcv.test" in m.to))
        # код одноразовый
        again = c.post("/api/auth/code/verify", {"id": ch["id"], "code": code, "device": dev}, format="json")
        self.assertEqual(again.status_code, 400)
        # теперь можно публиковать: почта подтверждена
        c.credentials(HTTP_AUTHORIZATION="Bearer " + ok.json()["access"])
        camp = c.post("/api/campaigns", {"kind": "single", "title": "Менеджер", "roles": [{"title": "Менеджер"}]}, format="json").json()
        c.patch(f"/api/roles/{camp['roles'][0]['id']}", {"criteria_confirmed": True}, format="json")
        self.assertEqual(c.post(f"/api/campaigns/{camp['id']}/publish").status_code, 200)

    def test_demo_account_logs_in_without_code(self):
        from apps.accounts.models import Membership, Organization

        demo = User.objects.create_user("demo@lightcv.local", "Str0ng-Passw0rd", email_verified=True)
        Membership.objects.create(user=demo, organization=Organization.objects.create(name="Демо"), role="owner")
        mail.outbox.clear()
        r = self.login("demo@lightcv.local", device="new-device-0123456789abcd")
        self.assertIn("access", r.json())  # сразу в кабинет, письмо с кодом не отправляется
        self.assertFalse(mail.outbox)
        # остальные — по-прежнему с кодом
        self.signup()
        self.assertIn("challenge", self.login("owner@acme.test", device="other-device-0123456789ab").json())

    def test_five_wrong_codes_burn_the_code(self):
        c, r = self.signup(verify=False)
        ch, dev = r["challenge"], self.device("owner@acme.test")
        code, _ = self.code_from_mail("owner@acme.test")
        wrong = "123456" if code != "123456" else "654321"
        for _ in range(5):
            c.post("/api/auth/code/verify", {"id": ch["id"], "code": wrong, "device": dev}, format="json")
        r = c.post("/api/auth/code/verify", {"id": ch["id"], "code": code, "device": dev}, format="json")
        self.assertEqual(r.json()["code"], "code_expired")
        # новый код можно запросить через минуту
        r = c.post("/api/auth/code/resend", {"id": ch["id"], "device": dev}, format="json")
        self.assertEqual(r.status_code, 429)
        from apps.accounts.models import AuthCode

        AuthCode.objects.filter(pk=ch["id"]).update(sent_at=timezone.now() - timedelta(minutes=2))
        with self.captureOnCommitCallbacks(execute=True):
            r = c.post("/api/auth/code/resend", {"id": ch["id"], "device": dev}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        code2, _ = self.code_from_mail("owner@acme.test")
        r = c.post("/api/auth/code/verify", {"id": ch["id"], "code": code2, "device": dev}, format="json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_signup_again_before_confirmation(self):
        self.signup(verify=False)
        # человек не дождался письма и регистрируется ещё раз — не «email занят», а новый код
        _, r = self.signup(company="Acme 2", verify=False)
        self.assertEqual(Organization.objects.filter(memberships__user__email="owner@acme.test").get().name, "Acme 2")
        self.assertEqual(User.objects.filter(email="owner@acme.test").count(), 1)

    def test_new_device_login_confirmed_from_phone(self):
        """Вход на компьютере, подтверждение кнопкой из письма на телефоне — компьютер входит сам."""
        self.signup()
        pc = "pc-browser-0123456789abcdef"
        r = self.login("owner@acme.test", device=pc)
        ch = r.json()["challenge"]
        self.assertEqual(ch["purpose"], "login")
        self.assertNotIn("access", r.json())
        mail_ = [m for m in mail.outbox if "owner@acme.test" in m.to][-1]
        self.assertIn("Вход с нового устройства", mail_.alternatives[0][0])
        _, link = self.code_from_mail("owner@acme.test")
        # компьютер ждёт
        self.assertEqual(APIClient().post("/api/auth/code/status", {"id": ch["id"], "device": pc}, format="json").json(), {"pending": True})
        # телефон открывает ссылку: подтверждает, но сам не входит
        phone = APIClient().post("/api/auth/code/link", {"token": link, "device": "phone-browser-0123456789"}, format="json")
        self.assertEqual(phone.status_code, 200, phone.content)
        self.assertFalse(phone.json()["same_device"])
        self.assertNotIn("access", phone.json())
        # чужое устройство по id не войдёт
        self.assertEqual(APIClient().post("/api/auth/code/status", {"id": ch["id"], "device": "hacker-device-0123456789"}, format="json").json(),
                         {"pending": True})
        r = APIClient().post("/api/auth/code/status", {"id": ch["id"], "device": pc}, format="json")
        self.assertIn("access", r.json())
        self.assertEqual(APIClient().post("/api/auth/code/status", {"id": ch["id"], "device": pc}, format="json").json(), {"used": True})
        # теперь это устройство знакомое — вход без кода
        self.assertIn("access", self.login("owner@acme.test", device=pc).json())

    def test_devices_logout_and_revoke(self):
        c, me = self.signup()
        self.assertEqual(c.get("/api/auth/devices").status_code, 200)
        pc = "pc-browser-0123456789abcdef"
        self.login("owner@acme.test", device=pc)
        ch = AuthCodeLatest()
        code, _ = self.code_from_mail("owner@acme.test")
        r = APIClient().post("/api/auth/code/verify", {"id": ch, "code": code, "device": pc}, format="json")
        pc_api = APIClient()
        pc_api.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        refresh = r.json()["refresh"]
        devs = c.get("/api/auth/devices").json()
        self.assertEqual(len(devs), 2)
        self.assertEqual(sum(d["current"] for d in devs), 1)
        # выход на компьютере: токены компьютера больше не работают, но следующий вход там — без кода
        self.assertEqual(APIClient().post("/api/auth/logout", {"refresh": refresh}, format="json").status_code, 200)
        self.assertEqual(pc_api.get("/api/auth/me").status_code, 401)
        self.assertEqual(APIClient().post("/api/auth/refresh", {"refresh": refresh}, format="json").status_code, 401)
        r = self.login("owner@acme.test", device=pc)
        self.assertIn("access", r.json())
        pc_api.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        # «выйти на всех других устройствах» с первого устройства
        self.assertEqual(c.post("/api/auth/devices/revoke-others").json()["count"], 1)
        self.assertEqual(pc_api.get("/api/auth/me").status_code, 401)
        self.assertEqual(c.get("/api/auth/me").status_code, 200)
        self.assertIn("challenge", self.login("owner@acme.test", device=pc).json())  # снова нужен код

    def test_password_reset_by_code_signs_out_everywhere(self):
        c, _ = self.signup()
        cache.clear()
        for _ in range(10):
            self.login("owner@acme.test", "wrong")
        # несуществующая почта — такой же ответ
        r = APIClient().post("/api/auth/password-reset", {"email": "ghost@acme.test", "device": "x" * 20}, format="json")
        self.assertIn("challenge", r.json())
        dev = "reset-device-0123456789ab"
        with self.captureOnCommitCallbacks(execute=True):
            r = APIClient().post("/api/auth/password-reset", {"email": " owner@acme.test ", "device": dev}, format="json")
        ch = r.json()["challenge"]
        self.assertEqual(ch["purpose"], "reset")
        code, link = self.code_from_mail("owner@acme.test")
        # без подтверждения пароль не сменить
        r = APIClient().post("/api/auth/code/password", {"id": ch["id"], "device": dev, "password": "New-Str0ng-Pass1"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = APIClient().post("/api/auth/code/verify", {"id": ch["id"], "code": code, "device": dev}, format="json")
        self.assertEqual(r.json(), {"confirmed": True, "purpose": "reset"})
        with self.captureOnCommitCallbacks(execute=True):
            r = APIClient().post("/api/auth/code/password", {"id": ch["id"], "device": dev, "password": "New-Str0ng-Pass1"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("access", r.json())
        self.assertTrue(any("Пароль изменён" in m.subject for m in mail.outbox))
        self.assertEqual(c.get("/api/auth/me").status_code, 401)  # старое устройство вышло
        self.assertEqual(self.login("owner@acme.test", "New-Str0ng-Pass1", device=dev).status_code, 200)
        # повторно тем же кодом пароль не сменить
        r = APIClient().post("/api/auth/code/password", {"id": ch["id"], "device": dev, "password": "Other-Str0ng-Pass1"}, format="json")
        self.assertEqual(r.status_code, 400)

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


class RefreshDeletedUserTest(TestCase):
    """Пользователя удалили, а в браузере остался токен — ответ 401 «войдите снова», а не ошибка 500."""

    def test_refresh_after_user_deleted(self):
        from rest_framework_simplejwt.tokens import RefreshToken

        u = User.objects.create_user("gone@acme.test", "Str0ng-Passw0rd")
        legacy = str(RefreshToken.for_user(u))  # токен без устройства (выдан до обновления)
        from apps.accounts.devices import issue_tokens
        from apps.accounts.models import Device

        d = Device.objects.create(user=u, key_hash="x" * 64, name="Chrome")
        bound = issue_tokens(u, d)["refresh"]
        u.delete()
        for tok in (legacy, bound):
            r = APIClient().post("/api/auth/refresh", {"refresh": tok}, format="json")
            self.assertEqual(r.status_code, 401, r.content)
        # отключённый пользователь — тоже 401
        u2 = User.objects.create_user("off@acme.test", "Str0ng-Passw0rd")
        tok = str(RefreshToken.for_user(u2))
        User.objects.filter(pk=u2.pk).update(is_active=False)
        self.assertEqual(APIClient().post("/api/auth/refresh", {"refresh": tok}, format="json").status_code, 401)
