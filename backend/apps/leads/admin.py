from django.contrib import admin

from .models import Lead


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("created_at", "company", "name", "email", "team_size", "status")
    list_filter = ("status", "language")
    list_editable = ("status",)
    search_fields = ("company", "name", "email")
