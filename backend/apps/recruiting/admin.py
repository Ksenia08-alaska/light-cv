from django.contrib import admin

from .models import Application, Campaign, Candidate, DataRequest, ExportJob, Role


class RoleInline(admin.TabularInline):
    model = Role
    extra = 0
    fields = ("title", "seats", "criteria_confirmed")


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("title", "organization", "kind", "status", "created_at", "deadline")
    list_filter = ("status", "kind", "organization")
    search_fields = ("title", "organization__name")
    inlines = [RoleInline]
    readonly_fields = ("public_token", "created_at", "published_at", "closed_at")


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ("full_name", "organization", "phone", "in_pool", "anonymized", "created_at")
    list_filter = ("organization", "in_pool", "anonymized")
    search_fields = ("full_name", "phone", "email")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("candidate", "campaign", "status", "pipeline", "ai_status", "submitted_at")
    list_filter = ("status", "pipeline", "ai_status", "campaign__organization")
    search_fields = ("candidate__full_name", "campaign__title")
    readonly_fields = [f.name for f in Application._meta.fields]


@admin.register(DataRequest)
class DataRequestAdmin(admin.ModelAdmin):
    list_display = ("candidate_name", "organization", "kind", "status", "created_at")
    list_filter = ("kind", "status")


@admin.register(ExportJob)
class ExportJobAdmin(admin.ModelAdmin):
    list_display = ("campaign", "created_by", "created_at", "expires_at", "downloads", "sent_to")
