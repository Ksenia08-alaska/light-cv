from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import path

from apps.billing import views as billing_views
from django.views.static import serve

from apps.accounts import views as acc
from apps.accounts.jwt_refresh import DeviceRefreshView
from apps.health import public as pulse
from apps.health import views as hv
from apps.leads.views import create_lead
from apps.recruiting.api import candidate as cand
from apps.recruiting.api import employer as emp


def health(_request):
    return JsonResponse({"ok": True})


api = [
    path("health", health),
    # авторизация
    path("auth/signup", acc.signup),
    path("org/package-request", acc.package_request),
    path("billing/plans", billing_views.plans),
    path("billing/balance", billing_views.balance),
    path("billing/ledger", billing_views.ledger),
    path("billing/request", billing_views.request_payment),
    path("auth/verify-email", acc.verify_email),
    path("auth/resend-verification", acc.resend_verification),
    path("auth/login", acc.login),
    path("auth/refresh", DeviceRefreshView.as_view()),
    path("auth/logout", acc.logout),
    path("auth/code/verify", acc.code_verify),
    path("auth/code/status", acc.code_status),
    path("auth/code/resend", acc.code_resend),
    path("auth/code/link", acc.code_link),
    path("auth/code/password", acc.code_password),
    path("auth/devices", acc.devices),
    path("auth/devices/revoke-others", acc.devices_revoke_others),
    path("auth/devices/<int:pk>", acc.device_detail),
    path("auth/me", acc.me),
    path("auth/change-password", acc.change_password),
    path("auth/password-reset", acc.password_reset),
    path("auth/password-reset/confirm", acc.password_reset_confirm),
    path("auth/invite/<str:token>", acc.invitation_info),
    path("auth/invite/<str:token>/accept", acc.invitation_accept),
    # организация
    path("org", acc.organization),
    path("org/members", acc.members),
    path("org/members/<int:pk>", acc.member_detail),
    path("org/invitations", acc.invite),
    path("org/invitations/<int:pk>", acc.invitation_detail),
    path("org/audit", acc.audit_log),
    path("org/data-requests", emp.data_requests),
    path("org/data-requests/<int:pk>", emp.data_request_detail),
    # кабинет
    path("dashboard", emp.dashboard),
    path("campaigns", emp.campaigns),
    path("campaigns/<int:pk>", emp.campaign_detail),
    path("campaigns/<int:pk>/publish", emp.campaign_publish),
    path("campaigns/<int:pk>/budget", emp.campaign_budget),
    path("campaigns/<int:pk>/close", emp.campaign_close),
    path("campaigns/<int:pk>/duplicate", emp.campaign_duplicate),
    path("campaigns/<int:pk>/roles", emp.role_create),
    path("campaigns/<int:pk>/questions", emp.question_create),
    path("campaigns/<int:pk>/catalog", emp.campaign_catalog),
    path("campaigns/<int:pk>/catalog/<str:qid>", emp.campaign_catalog_item),
    path("catalog/default", emp.catalog_default),
    path("campaigns/<int:pk>/applications", emp.campaign_applications),
    path("campaigns/<int:pk>/stats", emp.campaign_stats),
    path("campaigns/<int:pk>/report", emp.campaign_report),
    path("campaigns/<int:pk>/team", emp.campaign_team),
    path("campaigns/<int:pk>/export", emp.campaign_export),
    path("roles/<int:pk>", emp.role_detail),
    path("questions/<int:pk>", emp.question_detail),
    path("ai/suggest-criteria", emp.suggest_criteria),
    path("applications/<int:pk>", emp.application_detail),
    path("applications/<int:pk>/decision", emp.application_decision),
    path("applications/<int:pk>/comments", emp.application_comment),
    path("applications/<int:pk>/open-score", emp.application_open_score),
    path("applications/<int:pk>/rescore", emp.application_rescore),
    path("applications/<int:pk>/employment-check", emp.application_employment_check),
    path("applications/<int:pk>/allow-retry", emp.application_allow_retry),
    path("applications/<int:pk>/anonymize", emp.application_anonymize),
    path("applications/<int:pk>/cv", emp.application_cv),
    path("pool", emp.pool),
    path("exports/<str:token>/download", emp.export_download),
    # публичное: кандидат и лендинг
    path("public/c/<str:token>", cand.campaign_info),
    path("public/c/<str:token>/start", cand.start),
    path("public/session", cand.state),
    path("public/session/answer", cand.answer),
    path("public/session/cv", cand.upload_cv),
    path("public/session/heartbeat", cand.heartbeat),
    path("public/session/event", cand.event),
    path("public/session/submit", cand.submit),
    path("public/session/report", cand.report),
    path("public/session/request", cand.data_request),
    path("public/leads", create_lead),
    # «Пульс команды»
    path("health/overview", hv.overview),
    path("health/settings", hv.health_settings),
    path("health/start", hv.start_now),
    path("health/teams", hv.teams),
    path("health/teams/<int:pk>", hv.team_detail),
    path("health/teams/<int:pk>/stats", hv.team_detail_stats),
    path("health/teams/<int:pk>/plan", hv.team_plan),
    path("health/teams/<int:pk>/plan/apply", hv.team_plan_apply),
    path("health/employees", hv.employees),
    path("health/employees/<int:pk>", hv.employee_detail),
    path("health/employees/<int:pk>/resend", hv.employee_resend),
    path("health/hire/<int:application_id>", hv.hire),
    path("health/help", hv.help_list),
    path("health/help/<int:pk>", hv.help_detail),
    path("health/signals/<int:pk>", hv.signal_detail),
    path("health/import", hv.import_preview),
    path("health/report", hv.report),
    path("health/adaptation", hv.adaptation_list),
    path("health/adaptation/<int:pk>", hv.adaptation_detail),
    path("public/a/<str:token>", pulse.adapt),
    path("public/a/<str:token>/submit", pulse.adapt_submit),
    path("health/questions", hv.questions),
    path("health/questions/<int:pk>", hv.question_detail),
    path("public/p/<str:token>", pulse.pulse),
    path("public/p/<str:token>/submit", pulse.pulse_submit),
    path("public/me/<str:token>", pulse.me),
    path("public/me/<str:token>/help", pulse.me_help),
]

urlpatterns = [path("admin/", admin.site.urls)] + [path(f"api/{p.pattern}", p.callback, name=p.name) for p in api]

if settings.DEBUG:
    urlpatterns += [path("media/<path:path>", serve, {"document_root": settings.MEDIA_ROOT})]
