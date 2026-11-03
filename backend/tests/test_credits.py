"""Тарифы, кредиты и лимиты вакансий (ТЗ ред. 1.1)."""
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Organization, Plan
from apps.billing import service as billing
from apps.billing.models import CreditGrant, Subscription
from apps.recruiting.models import Application, Campaign

from .test_flow import FullFlowTest


def admin_request():
    from django.contrib.messages.storage.fallback import FallbackStorage
    from django.test import RequestFactory

    req = RequestFactory().post("/")
    req.user = None
    setattr(req, "session", {})
    setattr(req, "_messages", FallbackStorage(req))
    return req


@override_settings(PLATFORM_NOTIFY_EMAILS=["team@lightcv.test"], FREE_APPLICATIONS=3)
class CreditsTest(FullFlowTest):
    test_end_to_end = test_trial_limits_and_close = test_strict_mode_annuls_attempt = None
    test_roles_and_permissions = test_password_reset_and_suspend = test_criteria_guard_and_leads = None
    test_pool_campaign = test_demo = None

    def setUp(self):
        from django.core.cache import cache

        cache.clear()  # счётчики ограничения частоты регистраций между тестами
        super().setUp()

    def test_free_start_queue_and_topup(self):
        me = self.signup(email="boss@acme.test")
        b = me["organization"]["billing"]
        self.assertEqual((b["balance"]["granted"], b["balance"]["available"], b["is_free"]), (3, 3, True))
        c = self.make_campaign(kind="single")
        self.assertEqual(c["budget"]["limit"], 3)  # на бесплатном старте вакансии сразу назначены все 3 анкеты
        self.publish(c)
        token = Campaign.objects.get(pk=c["id"]).public_token
        for i in range(4):
            self.run_candidate(token, phone=f"+37529000000{i}", name=f"Кандидат {i}")
        states = sorted(Application.objects.values_list("credit_state", flat=True))
        self.assertEqual(states, ["charged", "charged", "charged", "queued"])  # 4-я анкета принята, но ждёт лимита
        queued = Application.objects.get(credit_state="queued")
        self.assertEqual(queued.role_scores, {})  # работодатель не видит результат без анализа
        self.assertTrue(any("закончились" in m.subject for m in mail.outbox))
        self.assertTrue(APIClient().get(f"/api/public/c/{token}").json()["is_open"])  # набор не останавливается

        # повышение лимита без кредитов — понятная ошибка
        r = self.api.put(f"/api/campaigns/{c['id']}/budget", {"limit": 10}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["code"], "INSUFFICIENT_CREDITS")
        r = self.api.put(f"/api/campaigns/{c['id']}/budget", {"limit": 1}, format="json")
        self.assertEqual(r.json()["code"], "BUDGET_BELOW_USED")

        # заявка на докупку уходит команде
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.api.post("/api/billing/request", {"kind": "topup", "amount": 70, "contact_method": "telegram", "contact": "@acme_hr"}, format="json").status_code, 200)
        self.assertTrue(any("+70" in m.subject for m in mail.outbox if "team@lightcv.test" in m.to))

        # администратор начислил пакет → клиент поднимает лимит → анкета из очереди анализируется
        from django.contrib.admin.sites import site

        from apps.accounts.admin import OrganizationAdmin

        with self.captureOnCommitCallbacks(execute=True):
            OrganizationAdmin(Organization, site).topup_70(admin_request(), Organization.objects.filter(name="Acme"))
        self.assertEqual(self.api.get("/api/billing/balance").json()["balance"]["available"], 70)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.put(f"/api/campaigns/{c['id']}/budget", {"limit": 50}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        queued.refresh_from_db()
        self.assertEqual(queued.credit_state, "charged")
        self.assertTrue(queued.role_scores)
        bal = self.api.get("/api/billing/balance").json()["balance"]
        self.assertEqual((bal["used"], bal["available"], bal["allocated"], bal["free"]), (4, 69, 46, 23))
        ledger = self.api.get("/api/billing/ledger").json()
        self.assertEqual(sum(1 for e in ledger if e["kind"] == "charge"), 4)

    def test_subscription_months_do_not_accumulate(self):
        self.signup(email="pro@acme.test")
        org = Organization.objects.get(name="Acme")
        start = timezone.now() - timedelta(days=40)
        Subscription.objects.create(organization=org, plan=Plan.objects.get(code="start"), cycle="year", started_at=start, paid_until=start + timedelta(days=365))
        now = timezone.now()
        bal = billing.balance(org, now)
        # годовая оплата: 350 на текущий месяц, а не 4200; прошлый месяц сгорел; бесплатные 3 остаются
        self.assertEqual(bal.granted, 353)
        self.assertEqual(CreditGrant.objects.filter(organization=org, source="included").count(), 1)
        billing.ensure_grants(org, now)
        billing.ensure_grants(org, now)  # повтор не удваивает
        self.assertEqual(CreditGrant.objects.filter(organization=org, source="included").count(), 1)
        p_start, p_end, _ = billing.period(org, now)
        self.assertEqual(p_start, billing.add_months(start, 1))
        nxt = billing.balance(org, p_end + timedelta(minutes=1))
        self.assertEqual(nxt.granted, 353)  # новый месяц — снова 350, не 700
        self.assertEqual(org.effective_plan().code, "start")

    def test_charge_is_idempotent_and_failed_ai_releases(self):
        self.signup(email="x@acme.test")
        c = self.make_campaign(kind="single")
        self.publish(c)
        token = Campaign.objects.get(pk=c["id"]).public_token
        self.run_candidate(token)
        app = Application.objects.get()
        self.assertEqual(app.credit_state, "charged")
        billing.charge(app)
        billing.reserve(app)  # повтор задачи не резервирует второй кредит
        self.assertEqual(billing.balance(app.campaign.organization).used, 1)
        # сбой ИИ: резерв снимается, кредит не списан
        Application.objects.filter(pk=app.pk).update(credit_state="none", credit_grant=None)
        app.refresh_from_db()
        with mock.patch("apps.ai.client.is_configured", return_value=True), \
             mock.patch("apps.ai.service.explain", side_effect=__import__("apps.ai.client", fromlist=["AIError"]).AIError("down")):
            from apps.recruiting.tasks import process_application

            process_application(app.pk, notify=False)
        app.refresh_from_db()
        self.assertEqual((app.credit_state, app.ai_status), ("released", "failed"))
        self.assertEqual(billing.balance(app.campaign.organization).used, 0)

    def test_pulse_needs_admin_access(self):
        me = self.signup(email="p@acme.test")
        self.assertFalse(me["organization"]["pulse_access"])
        self.assertEqual(self.api.get("/api/health/overview").status_code, 403)
        self.assertEqual(self.api.patch("/api/health/settings", {"enabled": True}, format="json").status_code, 403)
        Organization.objects.update(pulse_access=True)
        self.assertEqual(self.api.get("/api/health/overview").status_code, 200)
        plans = APIClient().get("/api/billing/plans").json()
        self.assertEqual([p["code"] for p in plans["plans"]], ["start", "pro", "business"])
        self.assertEqual([p["price_month"] for p in plans["plans"]], [74, 135, 420])

    def test_admin_fixes(self):
        """Всё, что придётся чинить руками: корректировка, возврат кредита, перезапуск анализа, очередь, отмена подписки."""
        from django.contrib.admin.sites import site

        from apps.accounts.admin import OrganizationAdmin, OrganizationForm
        from apps.billing.models import CreditEntry
        from apps.recruiting.admin import ApplicationAdmin, CampaignAdmin

        self.signup(email="fix@acme.test")
        org = Organization.objects.get(name="Acme")
        c = self.make_campaign(kind="single")
        self.publish(c)
        token = Campaign.objects.get(pk=c["id"]).public_token
        for i in range(4):
            self.run_candidate(token, phone=f"+37529111111{i}", name=f"К {i}")
        self.assertEqual(Application.objects.filter(credit_state="queued").count(), 1)

        # корректировка без причины не проходит, снять больше остатка нельзя
        from django.forms.models import model_to_dict

        oa = OrganizationAdmin(Organization, site)
        req = admin_request()
        req.user = type("U", (), {"is_superuser": True, "has_perm": lambda *a: True, "pk": None, "is_active": True})()
        OrganizationForm_ = oa.get_form(req, org)
        self.assertTrue(issubclass(OrganizationForm_, OrganizationForm))
        base = {k: v for k, v in model_to_dict(org, fields=OrganizationForm_.base_fields.keys()).items() if v is not None}
        base.update(credit_adjust=5, credit_adjust_term="period", credit_adjust_note="")
        self.assertIn("credit_adjust_note", OrganizationForm_(data=base, instance=org).errors)
        self.assertIn("credit_adjust", OrganizationForm_(data={**base, "credit_adjust": -50, "credit_adjust_note": "x"}, instance=org).errors)

        # +5 кредитов с причиной; лимит вакансии поднят в админке — очередь запускается сама
        f = OrganizationForm_(data={**base, "credit_adjust_note": "компенсация"}, instance=org)
        self.assertTrue(f.is_valid(), f.errors)
        with self.captureOnCommitCallbacks(execute=True):
            oa.save_model(admin_request(), f.save(commit=False), f, True)
        self.assertEqual(billing.balance(org).available, 5)
        camp = Campaign.objects.get(pk=c["id"])
        ca = CampaignAdmin(Campaign, site)
        camp.budget_limit = 6
        with self.captureOnCommitCallbacks(execute=True):
            ca.save_model(admin_request(), camp, type("F", (), {"changed_data": ["budget_limit"]})(), True)
        self.assertEqual(Application.objects.filter(credit_state="charged").count(), 4)

        # возврат кредита: анкета остаётся с результатом, кредит снова доступен
        app = Application.objects.filter(credit_state="charged").first()
        before = billing.balance(org).available
        ApplicationAdmin(Application, site).refund_credit(admin_request(), Application.objects.filter(pk=app.pk))
        app.refresh_from_db()
        self.assertEqual(app.credit_state, "free")
        self.assertEqual(billing.balance(org).available, before + 1)
        self.assertTrue(CreditEntry.objects.filter(application=app, kind="adjust").exists())

        # перезапуск анализа не списывает кредит повторно
        used = billing.balance(org).used
        with self.captureOnCommitCallbacks(execute=True):
            ApplicationAdmin(Application, site).rerun_ai(admin_request(), Application.objects.filter(pk=Application.objects.filter(credit_state="charged").first().pk))
        self.assertEqual(billing.balance(org).used, used)

        # отмена подписки в админке закрывает доступ
        start = timezone.now() - timedelta(days=1)
        sub = Subscription.objects.create(organization=org, plan=Plan.objects.get(code="start"), started_at=start, paid_until=start + timedelta(days=30))
        Organization.objects.filter(pk=org.pk).update(status="active", paid_until=sub.paid_until)
        org.refresh_from_db()
        self.assertTrue(org.can_operate)
        sub.status = "cancelled"
        sub.save()
        fs = type("FS", (), {"model": Subscription, "forms": [type("X", (), {"has_changed": lambda self: True})()], "deleted_forms": [],
                             "save": lambda self, *a, **k: None})()
        with mock.patch("django.contrib.admin.ModelAdmin.save_formset"):
            oa.save_formset(admin_request(), type("F", (), {"instance": org})(), fs, True)
        org.refresh_from_db()
        self.assertFalse(org.can_operate)

    @override_settings(PLATFORM_NOTIFY_EMAILS=[])
    def test_plan_request_reaches_admins_without_notify_setting(self):
        from apps.accounts.models import User

        User.objects.create_superuser(email="owner@lightcv.test", password="x-Strong-123", full_name="Root")
        self.signup(email="req@acme.test")
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.post("/api/billing/request", {"kind": "plan", "plan": "pro", "cycle": "year"}, format="json")
        self.assertEqual(r.status_code, 400)  # без контакта для оплаты заявка не принимается
        self.assertIn("contact_method", r.json().get("fields", {}))
        for method, bad in (("phone", "12"), ("phone", "abc12345678"), ("phone", "+375 29 12з-45-67"), ("email", "nope"),
                            ("telegram", "@a"), ("telegram", "company_hr"), ("telegram", "@кирилл"), ("telegram", "+375291234567")):
            r = self.api.post("/api/billing/request", {"kind": "plan", "plan": "pro", "cycle": "year", "contact_method": method, "contact": bad}, format="json")
            self.assertEqual(r.status_code, 400, (method, bad))
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.post("/api/billing/request", {"kind": "plan", "plan": "pro", "cycle": "year", "contact_method": "telegram",
                                                       "contact": "https://t.me/Acme_HR", "comment": "ООО Акме, УНП 123"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        sent = [m for m in mail.outbox if "owner@lightcv.test" in m.to]
        self.assertTrue(sent and "PRO" in sent[0].subject and "за год" in sent[0].subject)
        self.assertEqual(sent[0].reply_to, ["req@acme.test"])
        self.assertIn("@Acme_HR", sent[0].body)
        self.assertIn("https://t.me/Acme_HR", sent[0].body)
        self.assertIn("УНП 123", sent[0].body)
        self.assertTrue(sent[0].extra_headers["Message-ID"].endswith(">"))
        confirm = [m for m in mail.outbox if "req@acme.test" in m.to]
        self.assertTrue(confirm and "@Acme_HR" in confirm[0].body)
        from apps.billing.models import CreditRequest

        self.assertEqual(CreditRequest.objects.get().contact, "@Acme_HR")
        # телефон — в своём поле, с кодом страны
        r = self.api.post("/api/billing/request", {"kind": "topup", "amount": 160, "contact_method": "phone", "contact": "+375 (29) 123-45-67"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_topup_request_paid_in_admin(self):
        """Клиент просит докупку в кабинете → администратор отмечает «Оплачено» → кредиты зачислены один раз."""
        from django.contrib.admin.sites import site

        from apps.billing.admin import CreditRequestAdmin
        from apps.billing.models import CreditRequest

        self.signup(email="pay@acme.test")
        org = Organization.objects.get(name="Acme")
        before = billing.balance(org).available
        plans = APIClient().get("/api/billing/plans").json()
        self.assertEqual([t["credits"] for t in plans["topups"]], [70, 160, 300, 600])
        self.assertEqual([p["credits_per_month"] for p in plans["plans"]], [350, 700, 2500])
        self.assertEqual(self.api.post("/api/billing/request", {"kind": "topup", "amount": 100, "contact_method": "telegram", "contact": "@acme_hr"},
                                       format="json").status_code, 400)  # старого пакета больше нет
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.post("/api/billing/request", {"kind": "topup", "amount": 160, "contact_method": "phone", "contact": "+375 29 123-45-67"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        req = CreditRequest.objects.get()
        self.assertEqual((req.amount, req.contact, req.done), (160, "+375291234567", False))
        ra = CreditRequestAdmin(CreditRequest, site)
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            ra.pay_topup(admin_request(), CreditRequest.objects.all())
        req.refresh_from_db()
        self.assertTrue(req.done)
        self.assertEqual(billing.balance(org).available, before + 160)
        self.assertTrue(any("+160" in m.subject for m in mail.outbox if "pay@acme.test" in m.to))
        # повторное нажатие ничего не начисляет
        CreditRequest.objects.update(done=False)
        ra.pay_topup(admin_request(), CreditRequest.objects.all())
        self.assertEqual(billing.balance(org).available, before + 160)
        self.assertEqual(self.api.get("/api/billing/balance").json()["balance"]["available"], before + 160)
