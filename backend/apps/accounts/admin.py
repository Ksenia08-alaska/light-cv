
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db.models import Count, Q

from apps.audit.service import log as audit
from apps.recruiting.services import notify

from .models import Invitation, Membership, Organization, Plan, User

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


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "status_badge", "risk", "plan", "credits_left", "users", "campaigns_n", "candidates_month", "created_at")
    list_filter = ("status", "plan", RiskFilter)
    search_fields = ("name", "memberships__user__email")
    inlines = [MembershipInline, InvitationInline]
    actions = ["add_20", "add_50", "add_100", "gift_3", "end_trial", "suspend", "unsuspend"]
    readonly_fields = ("created_at", "signup_ip", "signup_source", "risk_text", "expiry_notices")

    @admin.display(description="Анкет осталось")
    def credits_left(self, obj):
        return f"{obj.applications_left()} из {obj.application_credits}"

    @admin.display(description="Проверка")
    def risk(self, obj):
        return "⚠ возможный повтор" if obj.risk_flags else ""

    @admin.display(description="Признаки повторной регистрации")
    def risk_text(self, obj):
        return "\n".join(f["text"] for f in obj.risk_flags) if obj.risk_flags else "не найдено"
    fieldsets = (
        (None, {"fields": ("name", "country", "website")}),
        ("Доступ и анкеты", {"fields": ("status", "plan", "application_credits", "paid_until")}),
        ("Данные и письма", {"fields": ("data_retention_days", "closed_at", "ai_enabled", "notify_new_applications", "reply_to_email")}),
        ("Проверка регистрации", {"fields": ("signup_ip", "signup_source", "risk_text")}),
        ("Для администратора", {"fields": ("admin_notes", "expiry_notices", "created_at")}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _users=Count("memberships", filter=Q(memberships__is_active=True), distinct=True),
            _campaigns=Count("campaigns", distinct=True),
        )

    @admin.display(description="Статус")
    def status_badge(self, obj):
        state = obj.access_state
        return {"trial": "Бесплатные анкеты", "active": "Пакет оплачен", "suspended": "⛔ Заблокирована",
                "trial_expired": "⏰ Пробный истёк", "paid_expired": "⏰ Оплата истекла", "no_credits": "⛔ Анкеты закончились"}.get(state, state)

    @admin.display(description="Польз.")
    def users(self, obj):
        return obj._users

    @admin.display(description="Кампаний")
    def campaigns_n(self, obj):
        return obj._campaigns

    @admin.display(description="Анкет в мес.")
    def candidates_month(self, obj):
        return obj.completed_this_month()

    def _add(self, request, qs, n):
        paid = Plan.objects.filter(is_trial=False).order_by("max_candidates_per_month").first()
        for org in qs:
            org.application_credits = max(org.application_credits, org.applications_used()) + n
            if org.status != Organization.Status.SUSPENDED:
                org.status = Organization.Status.ACTIVE
            if not org.plan or org.plan.is_trial:
                org.plan = paid
            org.save()
            audit("platform.credits_added", organization=org, user=request.user, obj=org, data={"added": n})
            notify.credits_added(org, n)
        self.message_user(request, f"Добавлено по {n} анкет: {qs.count()} комп.", messages.SUCCESS)

    @admin.action(description="Добавить пакет: 20 анкет")
    def add_20(self, request, qs):
        self._add(request, qs, 20)

    @admin.action(description="Добавить пакет: 50 анкет")
    def add_50(self, request, qs):
        self._add(request, qs, 50)

    @admin.action(description="Добавить пакет: 100 анкет")
    def add_100(self, request, qs):
        self._add(request, qs, 100)

    @admin.action(description="Подарить ещё 3 бесплатные анкеты")
    def gift_3(self, request, qs):
        for org in qs:
            org.application_credits = max(org.application_credits, org.applications_used()) + 3
            org.save(update_fields=["application_credits"])
            audit("platform.credits_gift", organization=org, user=request.user, obj=org, data={"added": 3})
        self.message_user(request, "Подарено по 3 анкеты", messages.SUCCESS)

    @admin.action(description="Забрать оставшиеся бесплатные анкеты (повторная регистрация)")
    def end_trial(self, request, qs):
        n = 0
        for org in qs.filter(status=Organization.Status.TRIAL):
            org.application_credits = org.applications_used()
            org.save(update_fields=["application_credits"])
            audit("platform.trial_ended", organization=org, user=request.user, obj=org)
            n += 1
        self.message_user(request, f"Бесплатные анкеты обнулены: {n}", messages.SUCCESS)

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
