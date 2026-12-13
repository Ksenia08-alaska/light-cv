"""Фоновые задачи. С Redis выполняются Celery-воркером, без Redis — в отдельном потоке."""

import logging
import threading

from celery import shared_task
from django.conf import settings
from django.db import close_old_connections, transaction
from django.utils import timezone

from apps.audit.service import log as audit
from apps.recruiting.models import Application, Campaign, Candidate, Response

log = logging.getLogger(__name__)


def enqueue(task, *args):
    """Запустить задачу после фиксации транзакции."""

    def run():
        if getattr(settings, "TASKS_SYNC", False):
            task(*args)
        elif settings.TASKS_INLINE:
            def target():
                try:
                    task(*args)
                except Exception:  # в фоновом потоке ошибка иначе потеряется — логируем, Sentry её получит
                    log.exception("background task %s failed", getattr(task, "__name__", task))
                finally:
                    close_old_connections()

            threading.Thread(target=target, daemon=True).start()
        else:
            task.delay(*args)

    transaction.on_commit(run)


def _responses(app):
    session = app.sessions.filter(status="submitted").first()
    return {r.qid: r for r in Response.objects.filter(session=session)} if session else {}


def rescore(app: Application, *, save=True):
    from apps.recruiting.services import cv as cv_service
    from apps.recruiting.services import integrity, insights, scoring

    out = scoring.compute(app, _responses(app))
    app.profile = out["profile"]
    app.results = out["results"]
    app.role_scores = out["role_scores"]
    app.recommended_role = out["recommended_role"]
    app.scoring_version = out["scoring_version"]
    app.scored_at = timezone.now()
    app.cv_checks = cv_service.consistency_checks(app)
    app.integrity = integrity.analyze(app)
    if not app.ai_insights or app.ai_insights.get("source") != "ai":
        app.ai_insights = insights.rules_insights(app, app.campaign.language)
    if save:
        app.save()
    return app


@shared_task
def process_application(app_id: int, notify: bool = True):
    """Расчёт баллов → ИИ (резюме, открытые ответы, объяснение) → повторный расчёт."""
    from apps.ai import service as ai
    from apps.ai.client import AIError, is_configured
    from apps.recruiting.services import catalog

    from apps.billing import service as billing

    app = Application.objects.select_related("campaign", "campaign__organization", "candidate").get(pk=app_id)
    if app.status != Application.Status.SUBMITTED:
        return
    # 1 анализ = 1 кредит: без лимита вакансии или баланса анкета ждёт в очереди
    if not billing.reserve(app):
        log.info("application %s queued: no budget", app_id)
        return
    app.refresh_from_db()
    rescore(app)
    org = app.campaign.organization
    if not (is_configured() and org.ai_enabled and org.effective_plan().ai_enabled):
        app.ai_status = "disabled"
        app.save(update_fields=["ai_status"])
        billing.charge(app)  # анализ по баллам сохранён — это и есть результат при выключенном ИИ
        audit("application.scored", organization=org, obj=app, actor="system", data={"version": app.scoring_version, "ai": False})
        if notify:
            _notify_new(app)
        return

    app.ai_status = "pending"
    app.save(update_fields=["ai_status"])
    failed = False
    try:
        if app.cv_text and not app.cv_data:
            app.cv_data = ai.parse_cv(app.cv_text)
            app.save(update_fields=["cv_data"])
    except AIError as e:
        failed = True
        log.warning("parse_cv failed: %s", e)

    items = catalog.item_map(app.campaign)
    for qid, resp in _responses(app).items():
        it = items.get(qid)
        if resp.ai_score or not isinstance(resp.value, str) or not it or it["type"] != "open":
            continue
        question, rubric = it["text"], it.get("rubric") or "Полнота, конкретность, профессиональная корректность."
        try:
            resp.ai_score = ai.score_open_answer(question, rubric, resp.value, app.recommended_role.title if app.recommended_role else "")
            resp.save(update_fields=["ai_score"])
        except AIError as e:
            failed = True
            log.warning("score_open failed: %s", e)

    rescore(app)
    try:
        app.ai_insights = ai.explain(app, app.campaign.language)
    except AIError as e:
        failed = True
        log.warning("explain failed: %s", e)
    app.ai_status = "failed" if failed else "done"
    app.ai_attempts = app.ai_attempts + 1 if failed else 0
    app.save()
    if not failed:
        billing.charge(app)
    elif app.ai_attempts >= AI_MAX_ATTEMPTS:
        log.error("AI analysis failed %s times for application %s — report by scores given without charge", app.ai_attempts, app.pk)
        billing.release(app, final=True)
    else:
        billing.release(app)  # резерв снят; повторим позже и тогда спишем
    audit("application.scored", organization=org, obj=app, actor="system", data={"version": app.scoring_version, "ai": not failed})
    if notify:
        _notify_new(app)


AI_MAX_ATTEMPTS = 4


@shared_task
def retry_failed_ai():
    """Если ИИ-анализ не удался (сбой сети, перегрузка модели, ответ не прошёл проверку) — повторяем позже, до 4 раз."""
    from datetime import timedelta

    from django.core.cache import cache

    cutoff = timezone.now() - timedelta(minutes=10)
    ids = list(Application.objects.filter(ai_status="failed", ai_attempts__lt=AI_MAX_ATTEMPTS, submitted_at__lt=cutoff, credit_state="released")
               .values_list("pk", flat=True)[:20])
    for pk in ids:
        if not cache.add(f"ai-retry:{pk}", 1, 600):  # не чаще раза в 10 минут на заявку
            continue
        try:
            process_application(pk, notify=False)
        except Exception:
            log.exception("retry ai failed for %s", pk)
    return len(ids)


def _notify_new(app):
    from apps.recruiting.services import notify

    try:
        notify.new_application(app)
    except Exception:
        log.exception("new_application notify failed")


@shared_task
def send_email_task(subject: str, to: list, kwargs: dict):
    from apps.recruiting.services.mail import send

    send(subject, to, **kwargs)


@shared_task
def check_trials():
    from apps.recruiting.services.notify import check_trials as run

    run()


def close_campaign(campaign: Campaign, user=None, reason="manual"):
    from apps.recruiting.services.export import create_export

    from apps.recruiting import db_functions

    submitted = db_functions.close_in_db(campaign, user)  # функция fn_close_campaign в PostgreSQL
    if submitted is None:  # SQLite или функции в БД ещё нет
        campaign.status = Campaign.Status.CLOSED
        campaign.closed_at = timezone.now()
        campaign.save(update_fields=["status", "closed_at"])
    else:
        campaign.refresh_from_db(fields=["status", "closed_at"])
        if not campaign.closed_at:
            campaign.closed_at = timezone.now()
            campaign.save(update_fields=["closed_at"])
    audit("campaign.closed", organization=campaign.organization, user=user, obj=campaign, actor="" if user else "system", data={"reason": reason, "submitted": submitted})
    from apps.recruiting.services.notify import campaign_emails

    emails = campaign_emails(campaign)
    if emails:
        create_export(campaign, user=user, emails=emails)


@shared_task
def close_due_campaigns():
    for c in Campaign.objects.filter(status=Campaign.Status.ACTIVE, deadline__lt=timezone.now()):
        close_campaign(c, reason="deadline")


def anonymize_candidate(candidate: Candidate, user=None, reason="request"):
    for app in candidate.applications.all():
        if app.cv_file:
            app.cv_file.delete(save=False)
        app.cv_file = None
        app.cv_text = ""
        app.cv_data = {}
        app.cv_filename = ""
        app.ai_insights = {}
        app.save()
        Response.objects.filter(session__application=app, qid__startswith="op:").update(value="[удалено]")
        Response.objects.filter(session__application=app, qid__startswith="cq:").update(value="[удалено]")
    candidate.full_name = f"Кандидат #{candidate.pk} (данные удалены)"
    candidate.phone = ""
    candidate.email = ""
    candidate.telegram = ""
    candidate.instagram = ""
    candidate.in_pool = False
    candidate.future_offers = False
    candidate.anonymized = True
    candidate.save()
    audit("candidate.anonymized", organization=candidate.organization, user=user, obj=candidate, actor="" if user else "system", data={"reason": reason})


@shared_task
def purge_expired_data():
    from datetime import timedelta

    from apps.accounts.models import AuthCode, Device, Organization

    now = timezone.now()
    # служебные данные входа: коды старше 30 дней, отключённые устройства старше 180 дней
    AuthCode.objects.filter(created_at__lt=now - timedelta(days=30)).delete()
    Device.objects.filter(revoked_at__lt=now - timedelta(days=180)).delete()
    for org in Organization.objects.all():
        if org.closed_at and org.closed_at < now - timedelta(days=30):
            wipe_closed_org(org)
            continue
        if not org.data_retention_days:  # 0 — хранить, пока компания работает с нами
            continue
        cutoff = timezone.now() - timedelta(days=org.data_retention_days)
        pool_cutoff = timezone.now() - timedelta(days=org.data_retention_days * 2)
        qs = Candidate.objects.filter(organization=org, anonymized=False, updated_at__lt=cutoff)
        for cand in qs:
            if cand.in_pool and cand.updated_at > pool_cutoff:
                continue
            anonymize_candidate(cand, reason="retention")


def wipe_closed_org(org):
    """Договор прекращён более 30 дней назад: обезличиваем кандидатов, удаляем данные «Пульса» и журнал."""
    from apps.audit.models import AuditLog
    from apps.health.service import wipe_org

    for cand in Candidate.objects.filter(organization=org, anonymized=False):
        anonymize_candidate(cand, reason="contract_closed")
    wipe_org(org)
    AuditLog.objects.filter(organization=org).delete()


def run_inline_maintenance():
    """Без Celery beat: лениво закрываем кампании с истёкшим дедлайном при обращении к API."""
    try:
        close_old_connections()
        close_due_campaigns()
        check_trials()
        retry_failed_ai()
        from apps.billing.service import tick as billing_tick

        billing_tick()
        from apps.health.service import tick

        tick()
    except Exception:
        log.exception("maintenance failed")


_lock = threading.Lock()
_last = {"t": None}


def maybe_maintenance():
    if not settings.TASKS_INLINE:
        return
    now = timezone.now()
    with _lock:
        if _last["t"] and (now - _last["t"]).total_seconds() < 300:
            return
        _last["t"] = now
    run_inline_maintenance()


@shared_task
def billing_tick():
    from apps.billing.service import tick

    return tick()
