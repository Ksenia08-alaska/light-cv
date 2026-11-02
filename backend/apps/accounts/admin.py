
from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db.models import Count, Q

from apps.audit.service import log as audit
from apps.recruiting.services import notify

from .models import AuthCode, Device, Invitation, Membership, Organization, Plan, User

admin.site.site_header = "Light CV — администрирование платформы"
admin.site.site_title = "Light CV Admin"
admin.site.index_title = "Платформа"


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("email",)
    list_display = ("email", "full_name", "organization", "email_verified", "is_active", "is_superuser", "last_login")
    search_fields = ("email", "full_name")
    list_filter = ("is_active", "email_verified", "is_superuser")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Профиль", {"fields": ("full_name", "language", "email_verified")}),
        ("Права", {"fields": ("is_active", "is_staff", "is_superuser")}),
        ("Даты", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "full_name", "password1", "password2")}),)
    actions = ["verify_email", "deactivate"]

    @admin.action(description="Подтвердить email вручную")
    def verify_email(self, request, qs):
        n = qs.update(email_verified=True)
        self.message_user(request, f"Email подтверждён: {n}", messages.SUCCESS)

    @admin.action(description="Отключить вход (без удаления данных)")
    def deactivate(self, request, qs):
        n = qs.exclude(pk=request.user.pk).update(is_active=False)
        self.message_user(request, f"Вход отключён: {n}", messages.SUCCESS)

    @admin.display(description="Организация")
    def organization(self, obj):
        m = Membership.objects.filter(user=obj).select_related("organization").first()
        return m.organization if m else "—"


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "max_active_campaigns", "max_candidates_per_month", "max_users", "ai_enabled", "is_trial", "price_note")
    prepopulated_fields = {"code": ("name",)}


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    autocomplete_fields = ["user"]
    fields = ("user", "role", "is_active", "created_at")
    readonly_fields = ("created_at",)


class InvitationInline(admin.TabularInline):
    model = Invitation
    extra = 0
    fields = ("email", "role", "created_at", "expires_at", "accepted_at")
    readonly_fields = ("created_at", "accepted_at")


class RiskFilter(admin.SimpleListFilter):
    title = "проверка регистрации"
    parameter_name = "risk"

    def lookups(self, request, model_admin):
        return [("yes", "Возможный повтор"), ("no", "Без замечаний")]

    def queryset(self, request, qs):
        if self.value() == "yes":
            return qs.exclude(risk_flags=[])
        if self.value() == "no":
            return qs.filter(risk_flags=[])
        return qs


class SubscriptionForm(forms.ModelForm):
    def clean(self):
        data = super().clean()
        a, b = data.get("started_at"), data.get("paid_until")
        if a and b and b <= a:
            self.add_error("paid_until", "Дата «Оплачено до» должна быть позже даты активации")
        return data


class SubscriptionInline(admin.StackedInline):
    from apps.billing.models import Subscription as _S

    model = _S
    form = SubscriptionForm
    extra = 0
    max_num = 1
    fields = ("plan", "cycle", "started_at", "paid_until", "status", "note")
    verbose_name = "Подписка (оплата вручную)"
    verbose_name_plural = "Подписка (оплата вручную)"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "plan":
            kwargs["queryset"] = Plan.objects.filter(is_trial=False)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class GrantInline(admin.TabularInline):
    from apps.billing.models import CreditGrant as _G

    model = _G
    extra = 0
    can_delete = False
    fields = ("source", "amount", "period_start", "expires_at", "note", "created_at")
    readonly_fields = fields
    verbose_name_plural = "Начисления кредитов"
    show_change_link = False

    def has_add_permission(self, request, obj=None):
        return False


class OrganizationForm(forms.ModelForm):
    credit_adjust = forms.IntegerField(
        label="Изменить кредиты", required=False,
        help_text="Любое число: 40 — начислить, −10 — снять с доступного остатка. Пусто — без изменений.")
    credit_adjust_term = forms.ChoiceField(
        label="Срок действия", required=False, initial="period",
        choices=[("period", "До конца текущего периода (как докупка)"), ("forever", "Без срока")])
    credit_adjust_note = forms.CharField(label="Причина", required=False, max_length=200,
                                         help_text="Обязательно при изменении: «оплата счёта №…», «компенсация сбоя» и т. п.")

    class Meta:
        model = Organization
        fields = "__all__"

    def clean(self):
        data = super().clean()
        if data.get("credit_adjust") and not (data.get("credit_adjust_note") or "").strip():
            self.add_error("credit_adjust_note", "Укажите причину изменения кредитов")
        if data.get("credit_adjust") and data["credit_adjust"] < 0 and self.instance.pk:
            from apps.billing.service import balance

            left = balance(self.instance).available
            if -data["credit_adjust"] > left:
                self.add_error("credit_adjust", f"Можно снять не больше доступного остатка: {left}")
        return data


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    form = OrganizationForm
    list_display = ("name", "status_badge", "risk", "tariff", "credits_left", "pulse_access", "users", "campaigns_n", "candidates_month", "created_at")
    list_filter = ("status", "pulse_access", RiskFilter)
    search_fields = ("name", "memberships__user__email")
    inlines = [SubscriptionInline, MembershipInline, InvitationInline, GrantInline]
    actions = ["topup_100", "topup_250", "topup_500", "topup_1000", "gift_3", "end_trial", "pulse_on", "pulse_off", "suspend", "unsuspend"]
    readonly_fields = ("created_at", "signup_ip", "signup_source", "risk_text", "expiry_notices", "credits_summary")

    @admin.display(description="Сейчас")
    def credits_summary(self, obj):
        if not obj.pk:
            return "—"
        from apps.billing.service import balance

        b = balance(obj)
        end = f" · период до {b.period_end:%d.%m.%Y}" if b.period_end else " · без срока"
        return (f"Доступно {b.available} · начислено {b.granted} · использовано {b.used} · в обработке {b.reserved} · "
                f"выделено вакансиям {b.allocated} · в очереди {b.queued}{end}")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        n = form.cleaned_data.get("credit_adjust")
        if not n:
            return
        from apps.billing.service import BillingError, adjust, release_org

        note = form.cleaned_data.get("credit_adjust_note", "").strip()
        try:
            adjust(obj, n, user=request.user, note=note, until_period_end=form.cleaned_data.get("credit_adjust_term") != "forever")
        except BillingError as e:
            self.message_user(request, f"Кредиты не изменены: {e.message}", messages.ERROR)
            return
        audit("platform.credits_adjusted", organization=obj, user=request.user, obj=obj, data={"delta": n, "note": note})
        if n > 0:
            notify.credits_added(obj, n)
            release_org(obj)
        self.message_user(request, f"Кредиты изменены: {n:+d}", messages.SUCCESS)

    @admin.display(description="Кредитов доступно")
    def credits_left(self, obj):
        from apps.billing.service import balance

        b = balance(obj)
        return f"{b.available} из {b.granted}" + (f" · в очереди {b.queued}" if b.queued else "")

    @admin.display(description="Тариф")
    def tariff(self, obj):
        return obj.effective_plan().name

    @admin.display(description="Проверка")
    def risk(self, obj):
        return "⚠ возможный повтор" if obj.risk_flags else ""

    @admin.display(description="Признаки повторной регистрации")
    def risk_text(self, obj):
        return "\n".join(f["text"] for f in obj.risk_flags) if obj.risk_flags else "не найдено"
    fieldsets = (
        (None, {"fields": ("name", "country", "website")}),
        ("Доступ", {"fields": ("status", "pulse_access"),
                    "description": "Тариф и оплата — в блоке «Подписка» ниже. Пакеты кредитов — действиями в списке компаний."}),
        ("Кредиты", {"fields": ("credits_summary", "credit_adjust", "credit_adjust_term", "credit_adjust_note"),
                     "description": "Ручная корректировка баланса. Каждое изменение попадает в журнал кредитов и журнал действий."}),
        ("Данные и письма", {"fields": ("data_retention_days", "closed_at", "ai_enabled", "notify_new_applications", "reply_to_email")}),
        ("Проверка регистрации", {"fields": ("signup_ip", "signup_source", "risk_text")}),
        ("Для администратора", {"fields": ("admin_notes", "expiry_notices", "created_at")}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _users=Count("memberships", filter=Q(memberships__is_active=True), distinct=True),
            _campaigns=Count("campaigns", distinct=True),
        )

    def save_formset(self, request, form, formset, change):
        super().save_formset(request, form, formset, change)
        from apps.billing.models import Subscription

        if formset.model is Subscription:
            org = form.instance
            sub = Subscription.objects.filter(organization=org).first()
            if (not sub or sub.status != Subscription.Status.ACTIVE) and (any(f.has_changed() for f in formset.forms) or bool(formset.deleted_forms)):
                # подписка завершена или удалена — доступ по ней закрывается сразу
                from django.utils import timezone as tz

                if org.status == Organization.Status.ACTIVE and (not org.paid_until or org.paid_until > tz.now()):
                    org.paid_until = tz.now()
                    org.save(update_fields=["paid_until"])
                audit("platform.subscription_ended", organization=org, user=request.user, obj=org)
                self.message_user(request, "Подписка завершена: создание и запуск вакансий закрыты до новой оплаты.", messages.WARNING)
            if sub and sub.status == Subscription.Status.ACTIVE:
                if org.status != Organization.Status.SUSPENDED:
                    org.status = Organization.Status.ACTIVE
                org.paid_until, org.plan = sub.paid_until, sub.plan
                org.save(update_fields=["status", "paid_until", "plan"])
                from apps.billing.service import ensure_grants

                ensure_grants(org)
                from apps.billing.service import release_org

                release_org(org)
                if any(f.has_changed() for f in formset.forms):
                    notify.subscription_activated(org, sub)
                audit("platform.subscription", organization=org, user=request.user, obj=org,
                      data={"plan": sub.plan.code, "cycle": sub.cycle, "paid_until": sub.paid_until.isoformat()})

    @admin.display(description="Статус")
    def status_badge(self, obj):
        state = obj.access_state
        return {"trial": "Бесплатный старт", "active": "Подписка", "suspended": "⛔ Заблокирована",
                "trial_expired": "⏰ Пробный истёк", "paid_expired": "⏰ Оплата истекла", "no_credits": "⚠ Кредиты закончились"}.get(state, state)

    @admin.display(description="Польз.")
    def users(self, obj):
        return obj._users

    @admin.display(description="Кампаний")
    def campaigns_n(self, obj):
        return obj._campaigns

    @admin.display(description="Анкет в мес.")
    def candidates_month(self, obj):
        return obj.completed_this_month()

    def _topup(self, request, qs, n):
        from apps.billing.service import topup

        for org in qs:
            topup(org, n, user=request.user, note=f"+{n} кредитов (оформлено вручную)")
            audit("platform.credits_added", organization=org, user=request.user, obj=org, data={"added": n})
            notify.credits_added(org, n)
            from apps.billing.service import release_org

            release_org(org)
        self.message_user(request, f"Начислено по {n} кредитов: {qs.count()} комп. Действуют до конца текущего периода.", messages.SUCCESS)

    @admin.action(description="Начислить пакет: +100 кредитов ($19)")
    def topup_100(self, request, qs):
        self._topup(request, qs, 100)

    @admin.action(description="Начислить пакет: +250 кредитов ($42)")
    def topup_250(self, request, qs):
        self._topup(request, qs, 250)

    @admin.action(description="Начислить пакет: +500 кредитов ($74)")
    def topup_500(self, request, qs):
        self._topup(request, qs, 500)

    @admin.action(description="Начислить пакет: +1000 кредитов ($135)")
    def topup_1000(self, request, qs):
        self._topup(request, qs, 1000)

    @admin.action(description="Подарить ещё 3 бесплатные анкеты")
    def gift_3(self, request, qs):
        from apps.billing.models import CreditGrant
        from apps.billing.service import _grant

        from django.utils import timezone as tz

        for org in qs:
            _grant(org, CreditGrant.Source.MANUAL, 3, tz.now(), None, key=f"gift:{org.pk}:{tz.now().timestamp()}", note="Подарок: 3 анкеты", user=request.user)
            audit("platform.credits_gift", organization=org, user=request.user, obj=org, data={"added": 3})
            from apps.billing.service import release_org

            release_org(org)
        self.message_user(request, "Подарено по 3 анкеты", messages.SUCCESS)

    @admin.action(description="Забрать оставшиеся бесплатные анкеты (повторная регистрация)")
    def end_trial(self, request, qs):
        from apps.billing.models import CreditEntry, CreditGrant
        from apps.billing.service import balance

        from django.utils import timezone as tz

        n = 0
        for org in qs.filter(status=Organization.Status.TRIAL):
            left = balance(org).available
            if left:
                g = CreditGrant.objects.create(organization=org, source=CreditGrant.Source.MANUAL, amount=-left, period_start=tz.now(),
                                               key=f"revoke:{org.pk}:{tz.now().timestamp()}", note="Бесплатные анкеты отозваны", created_by=request.user)
                CreditEntry.objects.create(organization=org, grant=g, kind=CreditEntry.Kind.ADJUST, delta=-left, key=f"adjust:{g.key}", note=g.note)
            audit("platform.trial_ended", organization=org, user=request.user, obj=org)
            n += 1
        self.message_user(request, f"Бесплатные анкеты обнулены: {n}", messages.SUCCESS)

    @admin.action(description="Открыть доступ к «Пульсу команды»")
    def pulse_on(self, request, qs):
        qs.update(pulse_access=True)
        self.message_user(request, "Доступ к «Пульсу команды» открыт", messages.SUCCESS)

    @admin.action(description="Закрыть доступ к «Пульсу команды»")
    def pulse_off(self, request, qs):
        qs.update(pulse_access=False)
        self.message_user(request, "Доступ к «Пульсу команды» закрыт", messages.SUCCESS)

    @admin.action(description="Заблокировать доступ")
    def suspend(self, request, qs):
        for org in qs:
            org.status = Organization.Status.SUSPENDED
            org.save(update_fields=["status"])
            audit("platform.org_suspended", organization=org, user=request.user, obj=org)

    @admin.action(description="Снять блокировку (вернуть пробный/активный)")
    def unsuspend(self, request, qs):
        for org in qs:
            org.status = Organization.Status.ACTIVE if org.paid_until else Organization.Status.TRIAL
            org.save(update_fields=["status"])
            audit("platform.org_unsuspended", organization=org, user=request.user, obj=org)


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("user", "name", "ip", "created_at", "last_seen", "state")
    search_fields = ("user__email", "ip", "name")
    list_filter = ("revoked_at",)
    readonly_fields = ("user", "name", "ip", "created_at", "last_seen", "revoked_at")
    fields = readonly_fields
    actions = ["revoke"]

    @admin.display(description="Состояние")
    def state(self, obj):
        return "отключено" if obj.revoked_at else "активно"

    def has_add_permission(self, request):
        return False

    @admin.action(description="Отключить устройство (выйти и требовать код при следующем входе)")
    def revoke(self, request, qs):
        from django.utils import timezone

        n = qs.filter(revoked_at__isnull=True).update(revoked_at=timezone.now())
        for d in qs:
            audit("platform.device_revoked", user=request.user, obj=d.user, data={"device": d.name, "email": d.user.email})
        self.message_user(request, f"Отключено устройств: {n}", messages.SUCCESS)


@admin.register(AuthCode)
class AuthCodeAdmin(admin.ModelAdmin):
    """Только для разбора обращений «не приходит код»: сами коды хранятся в виде хеша и здесь не видны."""

    list_display = ("created_at", "user", "purpose", "device_name", "ip", "sends", "attempts", "confirmed_via", "confirmed_at", "used_at", "expires_at")
    list_filter = ("purpose", "confirmed_via")
    search_fields = ("user__email", "ip")
    fields = ("user", "purpose", "device_name", "ip", "created_at", "sent_at", "sends", "attempts", "confirmed_at", "confirmed_via", "used_at", "expires_at")
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
