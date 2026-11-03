"""
Логика кредитов. Источник истины — начисления (CreditGrant) и состояние анкет (Application.credit_state);
журнал CreditEntry — неизменяемая история. Все изменения баланса — под блокировкой строки компании.
"""

from __future__ import annotations

import calendar
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from .models import CreditEntry, CreditGrant, Subscription

log = logging.getLogger(__name__)

TOPUPS = {70: 1900, 160: 4200, 300: 7400, 600: 13500}  # кредитов: цена в центах USD; за анализ дороже, чем в тарифе START
SUGGESTED_LIMITS = [50, 100, 200, 500]
ALERT_LEVELS = (80, 95, 100)


class BillingError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------- периоды ----------------

def add_months(dt: datetime, n: int) -> datetime:
    m = dt.month - 1 + n
    y, m = dt.year + m // 12, m % 12 + 1
    return dt.replace(year=y, month=m, day=min(dt.day, calendar.monthrange(y, m)[1]))


def active_subscription(org, now=None) -> Subscription | None:
    now = now or timezone.now()
    sub = Subscription.objects.filter(organization=org, status=Subscription.Status.ACTIVE).select_related("plan").first()
    if sub and sub.started_at <= now < sub.paid_until:
        return sub
    return None


def period(org, now=None) -> tuple[datetime, datetime | None, Subscription | None]:
    """Текущий расчётный месяц. Без подписки — один бессрочный период с момента регистрации."""
    now = now or timezone.now()
    sub = active_subscription(org, now)
    if not sub:
        return org.created_at, None, None
    n = 0
    while add_months(sub.started_at, n + 1) <= now:
        n += 1
    return add_months(sub.started_at, n), add_months(sub.started_at, n + 1), sub


def ensure_grants(org, now=None) -> None:
    """Идемпотентно: месячное начисление по подписке и бесплатный старт. Повторный вызов ничего не удваивает."""
    now = now or timezone.now()
    start, end, sub = period(org, now)
    if sub:
        g = _grant(org, CreditGrant.Source.INCLUDED, sub.plan.credits_per_month, start, end,
                   key=f"included:{sub.pk}:{start:%Y%m%d%H%M%S}", subscription=sub, note=f"{sub.plan.name}, период с {start:%d.%m.%Y}")
        if g and start > sub.started_at:  # начался новый месяц — напомнить распределить кредиты по вакансиям
            from apps.recruiting.services import notify

            transaction.on_commit(lambda: notify.new_period(org, g))
    if not CreditGrant.objects.filter(organization=org, source=CreditGrant.Source.TRIAL).exists() and org.status == "trial":
        _grant(org, CreditGrant.Source.TRIAL, settings.FREE_APPLICATIONS, org.created_at, None, key=f"trial:{org.pk}", note="Бесплатные анкеты")


def _grant(org, source, amount, start, expires, *, key, subscription=None, price_cents=0, note="", user=None) -> CreditGrant | None:
    if CreditGrant.objects.filter(key=key).exists():
        return None
    try:
        with transaction.atomic():
            g = CreditGrant.objects.create(organization=org, subscription=subscription, source=source, amount=amount, period_start=start,
                                           expires_at=expires, key=key, price_cents=price_cents, note=note, created_by=user)
            CreditEntry.objects.create(organization=org, grant=g, kind=CreditEntry.Kind.GRANT, delta=amount, key=f"grant:{key}", note=note)
            return g
    except IntegrityError:  # параллельный запрос уже начислил
        return None


def topup(org, amount: int, *, user=None, key: str | None = None, note: str = "") -> CreditGrant:
    """Докупка: действует до конца текущего расчётного периода (без подписки — 30 дней)."""
    if amount <= 0:
        raise BillingError("INVALID_AMOUNT", "Количество кредитов должно быть больше нуля")
    now = timezone.now()
    start, end, sub = period(org, now)
    expires = end or now + timedelta(days=30)
    g = _grant(org, CreditGrant.Source.TOPUP, amount, now, expires, key=key or f"topup:{org.pk}:{now.timestamp()}", subscription=sub,
               price_cents=TOPUPS.get(amount, 0), note=note or f"+{amount} кредитов", user=user)
    if g is None:
        raise BillingError("DUPLICATE", "Это пополнение уже проведено")
    return g


def _active_grants(org, now):
    return CreditGrant.objects.filter(organization=org, period_start__lte=now).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))


# ---------------- баланс ----------------

@dataclass
class Balance:
    period_start: datetime
    period_end: datetime | None
    granted: int
    used: int
    reserved: int
    available: int
    allocated: int  # выделено вакансиям и ещё не израсходовано
    free: int  # можно распределить на вакансии
    expiring: int  # сгорает в конце периода
    queued: int

    def as_dict(self):
        return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in self.__dict__.items()}


def balance(org, now=None) -> Balance:
    from apps.recruiting.models import Application, Campaign

    now = now or timezone.now()
    ensure_grants(org, now)
    start, end, _ = period(org, now)
    grants = list(_active_grants(org, now))
    ids = [g.pk for g in grants]
    apps = Application.objects.filter(credit_grant_id__in=ids)
    used = apps.filter(credit_state="charged").count()
    reserved = apps.filter(credit_state="reserved").count()
    granted = sum(g.amount for g in grants)
    available = max(0, granted - used - reserved)
    allocated = sum(max(0, b["remaining"]) for b in (budget(c, now, start=start) for c in
                                                       org.campaigns.exclude(status=Campaign.Status.CLOSED)))
    expiring = 0
    if end:
        expiring = max(0, sum(g.amount for g in grants if g.expires_at and g.expires_at <= end) -
                       apps.filter(credit_grant__expires_at__lte=end, credit_state__in=["charged", "reserved"]).count())
    queued = Application.objects.filter(campaign__organization=org, credit_state="queued").count()
    return Balance(start, end, granted, used, reserved, available, allocated, max(0, available - allocated), expiring, queued)


def _roll_campaign(c, start) -> None:
    """Новый расчётный период: неиспользованное назначение снимается (или восстанавливается, если включено)."""
    if c.budget_period == start:
        return
    c.budget_period = start
    if not c.budget_auto_renew:
        c.budget_limit = 0
    c.budget_alert = 0
    type(c).objects.filter(pk=c.pk).update(budget_period=start, budget_limit=c.budget_limit, budget_alert=0)


def budget(c, now=None, *, start=None) -> dict:
    from apps.recruiting.models import Application

    now = now or timezone.now()
    if start is None:
        start = period(c.organization, now)[0]
    _roll_campaign(c, start)
    used = Application.objects.filter(campaign=c, credit_state="charged", charged_at__gte=start).count()
    reserved = Application.objects.filter(campaign=c, credit_state="reserved").count()
    queued = Application.objects.filter(campaign=c, credit_state="queued").count()
    return {"limit": c.budget_limit, "used": used, "reserved": reserved, "remaining": c.budget_limit - used - reserved,
            "queued": queued, "auto_renew": c.budget_auto_renew, "period_start": start}


@transaction.atomic
def set_budget(c, new_limit: int, *, auto_renew: bool | None = None, user=None) -> dict:
    """Клиент задаёт лимит анализов на вакансию. Проверки — на сервере, под блокировкой компании."""
    from apps.accounts.models import Organization

    if new_limit < 0:
        raise BillingError("INVALID_LIMIT", "Лимит не может быть отрицательным")
    Organization.objects.select_for_update().get(pk=c.organization_id)
    now = timezone.now()
    bal = balance(c.organization, now)
    b = budget(c, now, start=bal.period_start)
    if new_limit < b["used"] + b["reserved"]:
        raise BillingError("BUDGET_BELOW_USED", f"Лимит не может быть меньше уже проанализированных ({b['used'] + b['reserved']})")
    current_unused = max(0, b["remaining"]) if c.status != "closed" else 0
    need = (new_limit - b["used"] - b["reserved"]) - current_unused
    if need > bal.free:
        raise BillingError("INSUFFICIENT_CREDITS", f"Свободно для распределения: {bal.free}. Уменьшите лимит другой вакансии или докупите кредиты.")
    c.budget_limit = new_limit
    fields = ["budget_limit"]
    if auto_renew is not None:
        c.budget_auto_renew = bool(auto_renew)
        fields.append("budget_auto_renew")
    if new_limit > b["limit"]:
        c.budget_alert = 0
        fields.append("budget_alert")
    c.save(update_fields=fields)
    transaction.on_commit(lambda: release_queue(c))
    return budget(c, now, start=bal.period_start)


def suggested_limit(org, kind_free: bool = False) -> int:
    bal = balance(org)
    if org.status == "trial":
        return bal.free
    return min(bal.free, 100)


# ---------------- резерв и списание ----------------

def reserve(app) -> bool:
    """Атомарно резервирует 1 кредит под анализ анкеты. Повторный вызов не резервирует второй раз."""
    from apps.accounts.models import Organization
    from apps.recruiting.models import Application

    with transaction.atomic():
        Organization.objects.select_for_update().get(pk=app.campaign.organization_id)
        app = Application.objects.select_related("campaign", "campaign__organization").get(pk=app.pk)
        if app.credit_state in ("reserved", "charged", "free"):
            return True
        org, c = app.campaign.organization, app.campaign
        now = timezone.now()
        bal = balance(org, now)
        b = budget(c, now, start=bal.period_start)
        grant = _pick_grant(org, now) if (b["remaining"] > 0 and bal.available > 0) else None
        if not grant:
            Application.objects.filter(pk=app.pk).update(credit_state="queued", ai_status="queued")
            transaction.on_commit(lambda: _alerts(c))
            return False
        Application.objects.filter(pk=app.pk).update(credit_state="reserved", credit_grant=grant)
        CreditEntry.objects.create(organization=org, grant=grant, campaign=c, application=app, kind=CreditEntry.Kind.RESERVE, delta=0,
                                   key=f"reserve:{app.pk}:{grant.pk}:{now.timestamp()}")
    return True


def _pick_grant(org, now) -> CreditGrant | None:
    """Сначала включённые и бесплатные, затем докупленные с более ранним сроком (BR-14)."""
    from apps.recruiting.models import Application

    order = {"trial": 0, "legacy": 0, "included": 1, "manual": 2, "topup": 3}
    grants = sorted(_active_grants(org, now), key=lambda g: (order.get(g.source, 9), g.expires_at or now + timedelta(days=36500), g.pk))
    for g in grants:
        spent = Application.objects.filter(credit_grant=g, credit_state__in=["charged", "reserved"]).count()
        if spent < g.amount:
            return g
    return None


def charge(app) -> None:
    """Успешный анализ сохранён — резерв превращается в списание (идемпотентно)."""
    from apps.recruiting.models import Application

    with transaction.atomic():
        app = Application.objects.select_for_update().select_related("campaign").get(pk=app.pk)
        if app.credit_state != "reserved":
            return
        app.credit_state, app.charged_at = "charged", timezone.now()
        app.save(update_fields=["credit_state", "charged_at"])
        CreditEntry.objects.get_or_create(key=f"charge:{app.pk}", defaults=dict(
            organization_id=app.campaign.organization_id, grant_id=app.credit_grant_id, campaign=app.campaign, application=app,
            kind=CreditEntry.Kind.CHARGE, delta=-1))
    transaction.on_commit(lambda: _alerts(app.campaign))


def release(app, *, final: bool = False) -> None:
    """Анализ не удался — резерв снимается. final=True: попытки исчерпаны, отчёт по баллам отдаём без списания."""
    from apps.recruiting.models import Application

    with transaction.atomic():
        app = Application.objects.select_for_update().get(pk=app.pk)
        if app.credit_state != "reserved":
            return
        CreditEntry.objects.create(organization_id=app.campaign.organization_id, grant_id=app.credit_grant_id, campaign_id=app.campaign_id,
                                   application=app, kind=CreditEntry.Kind.RELEASE, delta=0, key=f"release:{app.pk}:{timezone.now().timestamp()}")
        app.credit_state = "free" if final else "released"
        app.credit_grant = None
        app.save(update_fields=["credit_state", "credit_grant"])


def release_queue(c, limit: int | None = None) -> int:
    """После увеличения лимита запускаем анкеты из очереди этой вакансии (не больше свободного места)."""
    from apps.recruiting.models import Application
    from apps.recruiting.tasks import enqueue, process_application

    b = budget(c)
    n = max(0, b["remaining"]) if limit is None else limit
    ids = list(Application.objects.filter(campaign=c, credit_state="queued").order_by("submitted_at").values_list("pk", flat=True)[:n])
    for pk in ids:
        enqueue(process_application, pk)
    return len(ids)


def release_org(org) -> int:
    """Запустить очередь по всем открытым вакансиям компании — после начисления кредитов или нового периода."""
    from apps.recruiting.models import Application, Campaign

    n = 0
    ids = Application.objects.filter(campaign__organization=org, credit_state="queued").values_list("campaign_id", flat=True).distinct()
    for c in Campaign.objects.filter(pk__in=list(ids)).exclude(status=Campaign.Status.CLOSED):
        try:
            n += release_queue(c)
        except Exception:  # noqa: BLE001
            log.exception("release queue failed for campaign %s", c.pk)
    return n


def adjust(org, amount: int, *, user=None, note: str, until_period_end: bool = True) -> CreditGrant:
    """Ручная корректировка администратором: плюс — начисление, минус — списание с доступного остатка."""
    if not amount:
        raise BillingError("INVALID_AMOUNT", "Укажите количество кредитов")
    from apps.accounts.models import Organization

    now = timezone.now()
    with transaction.atomic():
        Organization.objects.select_for_update().get(pk=org.pk)
        if amount < 0:
            left = balance(org, now).available
            if -amount > left:
                raise BillingError("INSUFFICIENT_CREDITS", f"Можно снять не больше доступного остатка: {left}")
        start, end, sub = period(org, now)
        expires = (end or now + timedelta(days=30)) if until_period_end else None
        g = _grant(org, CreditGrant.Source.MANUAL, amount, now, expires, key=f"adjust:{org.pk}:{now.timestamp()}", subscription=sub,
                   note=note, user=user)
    if g is None:
        raise BillingError("DUPLICATE", "Корректировка уже проведена")
    return g


def refund(app, *, user=None, note: str = "") -> bool:
    """Вернуть кредит за анкету (например, анализ оказался некорректным): анкета остаётся проанализированной без списания."""
    from apps.recruiting.models import Application

    with transaction.atomic():
        app = Application.objects.select_for_update().select_related("campaign").get(pk=app.pk)
        if app.credit_state != "charged":
            return False
        CreditEntry.objects.create(organization_id=app.campaign.organization_id, grant_id=app.credit_grant_id, campaign_id=app.campaign_id,
                                   application=app, kind=CreditEntry.Kind.ADJUST, delta=1, key=f"refund:{app.pk}:{timezone.now().timestamp()}",
                                   note=note or "Кредит возвращён администратором")
        app.credit_state, app.credit_grant = "free", None
        app.save(update_fields=["credit_state", "credit_grant"])
    return True


def is_analyzed(app) -> bool:
    return app.credit_state in ("charged", "free", "legacy")


# ---------------- предупреждения ----------------

def _alerts(c) -> None:
    """80% / 95% / 100% бюджета вакансии — письмо владельцу один раз на уровень за период."""
    try:
        b = budget(c)
        if not b["limit"]:
            return
        pct = (b["used"] + b["reserved"]) * 100 // b["limit"]
        level = max([lv for lv in ALERT_LEVELS if pct >= lv], default=0)
        if level and level > c.budget_alert:
            type(c).objects.filter(pk=c.pk).update(budget_alert=level)
            from apps.recruiting.services import notify

            notify.budget_alert(c, level, b)
    except Exception:  # noqa: BLE001 — уведомление не должно ломать анализ
        log.exception("budget alert failed")


def tick() -> int:
    """Раз в час: открыть новые месячные периоды у действующих подписок (даже если в кабинет никто не заходил)."""
    from apps.accounts.models import Organization
    from apps.recruiting.models import Application

    n = 0
    for sub in Subscription.objects.filter(status=Subscription.Status.ACTIVE).select_related("organization"):
        try:
            ensure_grants(sub.organization)
            n += 1
        except Exception:  # noqa: BLE001
            log.exception("billing tick failed for org %s", sub.organization_id)
    # страховка: анкеты в очереди, для которых уже есть кредиты и место в лимите вакансии
    org_ids = Application.objects.filter(credit_state="queued").values_list("campaign__organization_id", flat=True).distinct()
    for org in Organization.objects.filter(pk__in=list(org_ids)).exclude(status=Organization.Status.SUSPENDED):
        try:
            if balance(org).available > 0:
                release_org(org)
        except Exception:  # noqa: BLE001
            log.exception("queue release failed for org %s", org.pk)
    return n
