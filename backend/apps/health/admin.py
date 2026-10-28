from django.contrib import admin

from .models import Employee, HealthSettings, HelpRequest, PulseCycle, Signal, Team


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
