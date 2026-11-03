from django.contrib import admin, messages
from django.urls import reverse
from django.utils.html import format_html

from .models import CreditEntry, CreditGrant, CreditRequest, Subscription


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("organization", "plan", "cycle", "started_at", "paid_until", "status")
    list_filter = ("plan", "cycle", "status")
    search_fields = ("organization__name",)


@admin.register(CreditGrant)
class CreditGrantAdmin(admin.ModelAdmin):
    list_display = ("organization", "source", "amount", "period_start", "expires_at", "note", "created_at")
    list_filter = ("source",)
    search_fields = ("organization__name",)

    def has_add_permission(self, request):
        return False  # начисляем через карточку компании («Изменить кредиты») или действия — так запись попадает в журнал

    def has_change_permission(self, request, obj=None):
        return False  # начисления не редактируются — только новая корректировка

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CreditEntry)
class CreditEntryAdmin(admin.ModelAdmin):
    list_display = ("created_at", "organization", "kind", "delta", "campaign", "note")
    list_filter = ("kind",)
    search_fields = ("organization__name",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CreditRequest)
class CreditRequestAdmin(admin.ModelAdmin):
    list_display = ("created_at", "org_link", "kind", "plan_code", "cycle", "amount", "contact_method", "contact", "user", "done")
    list_filter = ("done", "kind", "contact_method")
    search_fields = ("organization__name", "user__email", "contact")
    readonly_fields = ("organization", "user", "kind", "plan_code", "cycle", "amount", "contact_method", "contact", "comment", "created_at")
    fields = readonly_fields + ("done",)
    actions = ["pay_topup"]

    @admin.display(description="Компания", ordering="organization__name")
    def org_link(self, obj):
        url = reverse("admin:accounts_organization_change", args=[obj.organization_id])
        return format_html('<a href="{}">{}</a>', url, obj.organization)

    def has_add_permission(self, request):
        return False

    @admin.action(description="Оплачено — начислить кредиты по заявке (докупка)")
    def pay_topup(self, request, qs):
        """Докупка оплачена: начисляем пакет из заявки, пишем клиенту, запускаем очередь анкет, отмечаем заявку обработанной."""
        from apps.audit.service import log as audit
        from apps.recruiting.services import notify

        from .service import TOPUPS, BillingError, release_org, topup

        done = skipped = 0
        for r in qs.select_related("organization"):
            if r.done or r.kind != CreditRequest.Kind.TOPUP or r.amount not in TOPUPS:
                skipped += 1
                continue
            try:
                topup(r.organization, r.amount, user=request.user, key=f"request:{r.pk}", note=f"+{r.amount} кредитов по заявке №{r.pk}")
            except BillingError:  # по этой заявке уже начислено — повторно не начисляем
                CreditRequest.objects.filter(pk=r.pk).update(done=True)
                skipped += 1
                continue
            r.done = True
            r.save(update_fields=["done"])
            audit("platform.credits_added", organization=r.organization, user=request.user, obj=r.organization,
                  data={"added": r.amount, "request": r.pk})
            notify.credits_added(r.organization, r.amount)
            release_org(r.organization)
            done += 1
        if done:
            self.message_user(request, f"Начислено по заявкам: {done}. Кредиты действуют до конца текущего периода компании.", messages.SUCCESS)
        if skipped:
            self.message_user(request, f"Пропущено: {skipped} (уже обработаны или это заявка на тариф — тариф подключается в карточке компании, блок «Подписка»).",
                              messages.WARNING)
    list_editable = ("done",)
