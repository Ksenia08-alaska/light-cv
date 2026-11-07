from django import forms
from django.contrib import admin, messages
from django.shortcuts import render

from apps.accounts.models import Organization

from .models import Employee, HealthSettings, HelpRequest, PulseCycle, PulsePreview, Signal, Team


@admin.register(HealthSettings)
class HealthSettingsAdmin(admin.ModelAdmin):
    list_display = ("organization", "enabled", "min_group", "cycle_days")
    list_filter = ("enabled",)


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "manager")
    search_fields = ("name", "organization__name")


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("full_name", "email", "organization", "team", "is_active", "hired_at")
    list_filter = ("is_active",)
    search_fields = ("full_name", "email", "organization__name")
    exclude = ("token",)


@admin.register(PulseCycle)
class PulseCycleAdmin(admin.ModelAdmin):
    list_display = ("organization", "number", "block", "status", "starts_at", "closes_at")
    list_filter = ("status",)


@admin.register(HelpRequest)
class HelpRequestAdmin(admin.ModelAdmin):
    """Содержание обращений администратору платформы не показываем — только факт и статус."""

    list_display = ("organization", "topic", "mode", "recipient", "status", "critical", "created_at")
    list_filter = ("status", "critical", "mode")
    fields = ("organization", "topic", "mode", "recipient", "status", "critical", "created_at")
    readonly_fields = fields


@admin.register(Signal)
class SignalAdmin(admin.ModelAdmin):
    list_display = ("organization", "team", "kind", "index", "value", "delta", "status")
    list_filter = ("kind", "status")


class PreviewForm(forms.Form):
    email = forms.EmailField(label="Кому отправить (почта)")
    organization = forms.ModelChoiceField(Organization.objects.all(), required=False, label="От имени компании",
                                          help_text="Если пусто — от Light CV. С компанией в опрос попадут её свои вопросы.")
    block = forms.ChoiceField(label="Сменный блок", choices=[("A", "Задачи и нагрузка"), ("B", "Команда"), ("C", "Развитие"),
                                                             ("D", "Руководство и изменения")])
    language = forms.ChoiceField(label="Язык", choices=[("ru", "Русский"), ("en", "English"), ("id", "Bahasa Indonesia")])


@admin.register(PulsePreview)
class PulsePreviewAdmin(admin.ModelAdmin):
    """Отправить на любую почту тот же опрос, что получают сотрудники. Ответы не сохраняются. Видно только в админке платформы."""

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        from . import notify
        from .public import preview_token

        link = None
        form = PreviewForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            d = form.cleaned_data
            token = preview_token(d["organization"], d["block"], d["language"])
            notify.pulse_preview(d["organization"], d["email"], token, d["language"])
            link = notify.link(f"/p/{token}")
            messages.success(request, f"Пробный опрос отправлен на {d['email']}. Ссылка действует 30 дней.")
        ctx = {**self.admin_site.each_context(request), "title": "Отправить пробный опрос «Пульс команды»", "form": form, "link": link,
               "opts": self.model._meta}
        return render(request, "admin/health/preview.html", ctx)
