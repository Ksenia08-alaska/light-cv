from django.contrib import admin, messages

from apps.audit.service import log as audit

from .models import Application, Campaign, Candidate, DataRequest, ExportJob, Role


class RoleInline(admin.TabularInline):
    model = Role
    extra = 0
    fields = ("title", "seats", "criteria_confirmed")


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("title", "organization", "kind", "status", "budget_info", "created_at", "deadline")
    list_filter = ("status", "kind", "organization")
    search_fields = ("title", "organization__name")
    inlines = [RoleInline]
    readonly_fields = ("public_token", "created_at", "published_at", "closed_at")
    actions = ["run_queue"]

    @admin.display(description="Лимит анализов")
    def budget_info(self, obj):
        from apps.billing.service import budget

        b = budget(obj)
        q = obj.applications.filter(credit_state="queued").count()
        return f"{b['used'] + b['reserved']} из {b['limit']}" + (f" · в очереди {q}" if q else "")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and "budget_limit" in form.changed_data:
            from apps.billing.service import release_queue

            audit("platform.budget_changed", organization=obj.organization, user=request.user, obj=obj, data={"limit": obj.budget_limit})
            n = release_queue(obj)
            if n:
                self.message_user(request, f"Запущен анализ анкет из очереди: {n}", messages.SUCCESS)

    @admin.action(description="Запустить анализ анкет из очереди (в пределах лимита и баланса)")
    def run_queue(self, request, qs):
        from apps.billing.service import release_queue

        n = sum(release_queue(c) for c in qs)
        self.message_user(request, f"Отправлено на анализ: {n}. Если 0 — увеличьте лимит вакансии или начислите кредиты.", messages.INFO)


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ("full_name", "organization", "phone", "in_pool", "anonymized", "created_at")
    list_filter = ("organization", "in_pool", "anonymized")
    search_fields = ("full_name", "phone", "email")


CREDIT_STATES = {"none": "—", "queued": "⏳ в очереди", "reserved": "в обработке", "charged": "списан", "released": "резерв снят",
                 "free": "без списания", "legacy": "старый пакет"}


class CreditStateFilter(admin.SimpleListFilter):
    title = "кредит"
    parameter_name = "credit"

    def lookups(self, request, model_admin):
        return list(CREDIT_STATES.items())

    def queryset(self, request, qs):
        return qs.filter(credit_state=self.value()) if self.value() else qs


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("candidate", "campaign", "status", "pipeline", "ai_status", "credit", "ai_attempts", "submitted_at")
    list_filter = ("status", "ai_status", CreditStateFilter, "pipeline", "campaign__organization")
    search_fields = ("candidate__full_name", "campaign__title", "campaign__organization__name")
    readonly_fields = [f.name for f in Application._meta.fields]
    actions = ["rerun_ai", "refund_credit"]

    @admin.display(description="Кредит")
    def credit(self, obj):
        return CREDIT_STATES.get(obj.credit_state, obj.credit_state)

    @admin.action(description="Перезапустить анализ (повторно кредит не списывается)")
    def rerun_ai(self, request, qs):
        from .tasks import enqueue, process_application

        n = 0
        for app in qs.filter(status=Application.Status.SUBMITTED):
            Application.objects.filter(pk=app.pk).update(ai_attempts=0)
            if app.credit_state in ("released", "none"):
                Application.objects.filter(pk=app.pk).update(credit_state="none")
            enqueue(process_application, app.pk)
            audit("platform.ai_rerun", organization=app.campaign.organization, user=request.user, obj=app)
            n += 1
        self.message_user(request, f"Отправлено на анализ: {n}. Анкеты в очереди без кредитов останутся ждать.", messages.SUCCESS)

    @admin.action(description="Вернуть кредит за анализ (анкета останется проанализированной)")
    def refund_credit(self, request, qs):
        from apps.billing.service import refund

        n = 0
        for app in qs:
            if refund(app, user=request.user):
                audit("platform.credit_refund", organization=app.campaign.organization, user=request.user, obj=app)
                n += 1
        self.message_user(request, f"Возвращено кредитов: {n}" + ("" if n == qs.count() else " (вернуть можно только списанные)"), messages.SUCCESS)


@admin.register(DataRequest)
class DataRequestAdmin(admin.ModelAdmin):
    list_display = ("candidate_name", "organization", "kind", "status", "created_at")
    list_filter = ("kind", "status")


@admin.register(ExportJob)
class ExportJobAdmin(admin.ModelAdmin):
    list_display = ("campaign", "created_by", "created_at", "expires_at", "downloads", "sent_to")
