"""Переход со старых пакетов анкет: отправленные анкеты считаются проанализированными, неиспользованный остаток
становится бессрочным начислением; у компаний, где «Пульс» уже включён, доступ к нему сохраняется."""

from django.db import migrations


def forward(apps, schema_editor):
    Organization = apps.get_model("accounts", "Organization")
    Application = apps.get_model("recruiting", "Application")
    CreditGrant = apps.get_model("billing", "CreditGrant")
    CreditEntry = apps.get_model("billing", "CreditEntry")
    HealthSettings = apps.get_model("health", "HealthSettings")
    Application.objects.filter(status="submitted").update(credit_state="legacy")
    for org in Organization.objects.all():
        used = Application.objects.filter(campaign__organization=org, status="submitted").count()
        left = max(0, org.application_credits - used)
        source = "trial" if org.status == "trial" else "legacy"
        key = f"trial:{org.pk}" if source == "trial" else f"legacy:{org.pk}"
        g = CreditGrant.objects.create(organization=org, source=source, amount=left, period_start=org.created_at, expires_at=None, key=key,
                                       note="Остаток анкет на момент перехода на кредиты")
        CreditEntry.objects.create(organization=org, grant=g, kind="grant", delta=left, key=f"grant:{key}", note=g.note)
        # открытым кампаниям сразу назначаем весь остаток, чтобы приём анкет не остановился
        camp = org.campaigns.filter(status="active").order_by("-published_at").first()
        if camp and left:
            camp.budget_limit = left
            camp.budget_period = org.created_at  # период «без подписки» начинается с регистрации
            camp.save(update_fields=["budget_limit", "budget_period"])
    for hs in HealthSettings.objects.filter(enabled=True):
        Organization.objects.filter(pk=hs.organization_id).update(pulse_access=True)


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0001_initial"),
        ("recruiting", "0006_application_charged_at_application_credit_grant_and_more"),
        ("accounts", "0007_organization_pulse_access_plan_credits_per_month_and_more"),
        ("health", "0004_pulse_preview_admin"),
    ]
    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
