from django.contrib import admin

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
    list_display = ("created_at", "organization", "kind", "plan_code", "cycle", "amount", "contact_method", "contact", "user", "done")
    list_filter = ("done", "kind", "contact_method")
    search_fields = ("organization__name", "user__email", "contact")
    readonly_fields = ("organization", "user", "kind", "plan_code", "cycle", "amount", "contact_method", "contact", "comment", "created_at")
    fields = readonly_fields + ("done",)
    list_editable = ("done",)
