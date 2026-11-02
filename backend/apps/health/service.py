"""Циклы опроса, агрегаты для кабинета и правила сигналов."""

from __future__ import annotations

import hashlib
import hmac
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import notify
from .models import Assignment, Employee, HealthSettings, HelpRequest, PulseCycle, PulseQuestion, PulseResponse, Signal, Team
from .questions import HELP_URGENCY, INDICES, block_for
from .scoring import aggregate, indices

# Начальные продуктовые пороги (не клинические): калибруются на пилотах
DROP_YELLOW = 10
DROP_RED = 15
WORKLOAD_LOW = 40
SAFETY_LOW = 45
REMIND_AFTER_DAYS = (3, 6)
MAX_CUSTOM = 3


def settings_for(org) -> HealthSettings:
    s, _ = HealthSettings.objects.get_or_create(organization=org)
    return s


def owner_key(employee: Employee) -> str:
    """Ключ, по которому сотрудник видит свои анонимные обращения; работодателю он ничего не говорит."""
    return hmac.new(settings.SECRET_KEY.encode(), f"help:{employee.token}".encode(), hashlib.sha256).hexdigest()


# ---------------- циклы ----------------

def current_cycle(org) -> PulseCycle | None:
    return PulseCycle.objects.filter(organization=org).order_by("-number").first()


def next_start(org):
    s = settings_for(org)
    last = current_cycle(org)
    if not last:
        return None
    return last.starts_at + timedelta(days=s.cycle_days)


@transaction.atomic
def start_cycle(org, now=None) -> PulseCycle | None:
    now = now or timezone.now()
    s = settings_for(org)
    last = current_cycle(org)
    if last and last.status == PulseCycle.Status.OPEN:
        return None
    number = (last.number + 1) if last else 1
    custom = [{"code": q.code, "text": q.text} for q in PulseQuestion.objects.filter(organization=org, active=True)[:MAX_CUSTOM]]
    cycle = PulseCycle.objects.create(organization=org, number=number, block=block_for(number), starts_at=now,
                                      closes_at=now + timedelta(days=s.window_days), custom=custom)
    employees = Employee.objects.filter(organization=org, is_active=True)
    for e in employees:
        a = Assignment.objects.create(cycle=cycle, employee=e, team=e.team, invited_at=now)
        notify.pulse_invite(a)
    return cycle


def remind(cycle: PulseCycle, now=None):
    now = now or timezone.now()
    for a in cycle.assignments.filter(completed_at__isnull=True).select_related("employee", "cycle", "cycle__organization"):
        due = len([d for d in REMIND_AFTER_DAYS if now >= cycle.starts_at + timedelta(days=d)])
        if a.reminders < due:
            a.reminders = due
            a.save(update_fields=["reminders"])
            notify.pulse_remind(a, last=due >= len(REMIND_AFTER_DAYS))


@transaction.atomic
def close_cycle(cycle: PulseCycle):
    if cycle.status == PulseCycle.Status.CLOSED:
        return
    cycle.status = PulseCycle.Status.CLOSED
    cycle.save(update_fields=["status"])
    signals = detect_signals(cycle)
    if not cycle.summary_sent:
        notify.cycle_summary(cycle, signals)
        cycle.summary_sent = True
        cycle.save(update_fields=["summary_sent"])


def plan_reminders(now=None):
    """В день срока плана действий — письмо руководителю команды и HR: пора проверить, что сделано."""
    today = (now or timezone.now()).date()
    for sig in Signal.objects.filter(status="action", due_notified=False, action_due__lte=today).select_related("team", "team__manager", "organization"):
        notify.plan_due(sig)
        sig.due_notified = True
        sig.save(update_fields=["due_notified"])


def tick(now=None):
    """Раз в час: закрыть истёкшие опросы, разослать напоминания, начать новый цикл в срок."""
    now = now or timezone.now()
    plan_reminders(now)
    for s in HealthSettings.objects.filter(enabled=True, organization__pulse_access=True).select_related("organization"):
        org = s.organization
        if org.status == "suspended":
            continue
        if s.adaptation_enabled:
            from . import adaptation

            adaptation.tick(org, now)
        cycle = current_cycle(org)
        if cycle and cycle.status == PulseCycle.Status.OPEN:
            if now >= cycle.closes_at:
                close_cycle(cycle)
            else:
                remind(cycle, now)
            continue
        if cycle and now >= cycle.starts_at + timedelta(days=s.cycle_days):
            start_cycle(org, now)


# ---------------- ответы ----------------

@transaction.atomic
def submit(assignment: Assignment, answers: dict) -> dict:
    a = Assignment.objects.select_for_update().get(pk=assignment.pk)
    if a.completed_at:
        raise ValueError("already")
    PulseResponse.objects.create(cycle=a.cycle, team=a.team, answers=answers)
    a.completed_at = timezone.now()
    a.personal = indices(answers, scope="personal")
    a.save(update_fields=["completed_at", "personal"])
    return a.personal


def create_help(org, *, employee: Employee | None, data: dict, anonymous: bool) -> HelpRequest:
    urgency = data.get("urgency") if data.get("urgency") in HELP_URGENCY else "week"
    hours = HELP_URGENCY[urgency]["hours"]
    team = employee.team if employee else None
    recipient = data.get("recipient") if data.get("recipient") in ("manager", "hr", "trusted") else "hr"
    if recipient == "manager" and not (team and team.manager_id):
        recipient = "hr"
    h = HelpRequest.objects.create(
        organization=org, team=team, employee=None if anonymous else employee, owner_key=owner_key(employee) if employee else "",
        mode=HelpRequest.Mode.ANONYMOUS if anonymous else HelpRequest.Mode.CONTACT, topic=data.get("topic") or "other",
        recipient=recipient, urgency=urgency if not anonymous else "none", comment=str(data.get("comment") or "")[:1000],
        critical=data.get("topic") == "safety", due_at=timezone.now() + timedelta(hours=hours) if hours and not anonymous else None)
    notify.help_created(h)
    return h


# ---------------- агрегаты для кабинета ----------------

def _team_cycle(cycle: PulseCycle, team_id: int | None, min_group: int, responses=None, assignments=None) -> dict:
    rs = responses if responses is not None else list(cycle.responses.values("team_id", "answers"))
    asg = assignments if assignments is not None else list(cycle.assignments.values("team_id", "completed_at"))
    if team_id is not None:
        rs = [r for r in rs if r["team_id"] == team_id]
        asg = [a for a in asg if a["team_id"] == team_id]
    agg = aggregate([r["answers"] for r in rs], len(asg), len([a for a in asg if a["completed_at"]]), min_group)
    return {"cycle": cycle.number, "block": cycle.block, "date": cycle.starts_at.date().isoformat(), "status": cycle.status, **agg}


def cycles_data(org, limit: int = 12) -> list[tuple]:
    """Ответы и приглашения последних опросов одним заходом — чтобы обзор не делал запрос на каждую команду."""
    cycles = list(PulseCycle.objects.filter(organization=org).order_by("-number")[:limit])
    ids = [c.pk for c in cycles]
    rs, asg = {i: [] for i in ids}, {i: [] for i in ids}
    for r in PulseResponse.objects.filter(cycle_id__in=ids).values("cycle_id", "team_id", "answers"):
        rs[r["cycle_id"]].append(r)
    for a in Assignment.objects.filter(cycle_id__in=ids).values("cycle_id", "team_id", "completed_at"):
        asg[a["cycle_id"]].append(a)
    return [(c, rs[c.pk], asg[c.pk]) for c in reversed(cycles)]


def history(org, team_id: int | None = None, limit: int = 12, data=None) -> list[dict]:
    s = settings_for(org)
    data = data if data is not None else cycles_data(org, limit)
    return [_team_cycle(c, team_id, s.min_group, rs, asg) for c, rs, asg in data[-limit:]]


def after_value(hist: list[dict], key: str, since: int):
    """Последнее раскрытое значение шкалы в опросах после сигнала — «стало» для плана действий."""
    for h in reversed(hist):
        if h["cycle"] > since and h["status"] == "closed" and not h["suppressed"] and key in h["indices"]:
            return h
    return None


def last_measured(hist: list[dict], key: str, before: int | None = None):
    """Последнее раскрытое значение индекса (сменные шкалы измеряются раз в 8 недель)."""
    for h in reversed(hist):
        if before is not None and h["cycle"] >= before:
            continue
        if not h["suppressed"] and key in h["indices"]:
            return h
    return None


def detect_signals(cycle: PulseCycle) -> list[Signal]:
    org = cycle.organization
    s = settings_for(org)
    created = []
    data = cycles_data(org, 10)
    for team in Team.objects.filter(organization=org):
        hist = history(org, team.pk, data=data)
        cur = next((h for h in hist if h["cycle"] == cycle.number), None)
        if not cur:
            continue
        if cur["assigned"] >= s.min_group and cur["rate_status"] == "low":
            created += _signal(cycle, team, "participation", "", cur["rate"], None)
        if cur["suppressed"]:
            continue
        ix = cur["indices"]
        if "workload" in ix and ix["workload"] < WORKLOAD_LOW:
            created += _signal(cycle, team, "workload", "workload", ix["workload"], None)
        if "safety" in ix and ix["safety"] < SAFETY_LOW:
            created += _signal(cycle, team, "safety", "safety", ix["safety"], None)
        # Падения: один сигнал на команду за опрос — по самой просевшей шкале, чтобы не засыпать руководителя уведомлениями.
        # Красный — минус 15 и больше к прошлому замеру; жёлтый — минус 10–14 при снижении и в прошлый раз (два периода подряд).
        worst = None
        for key, val in ix.items():
            prev = last_measured(hist, key, before=cycle.number)
            if not prev:
                continue
            delta = round(val - prev["indices"][key], 1)
            if delta <= -DROP_RED:
                level = 2
            elif delta <= -DROP_YELLOW:
                before = last_measured(hist, key, before=prev["cycle"])
                level = 1 if before and prev["indices"][key] < before["indices"][key] else 0
            else:
                level = 0
            if level and (not worst or (level, -delta) > (worst[0], -worst[3])):
                worst = (level, key, val, delta)
        if worst:
            created += _signal(cycle, team, "drop_red" if worst[0] == 2 else "drop_yellow", worst[1], worst[2], worst[3])
    return created


def _signal(cycle, team, kind, index, value, delta) -> list[Signal]:
    sig, new = Signal.objects.get_or_create(organization=cycle.organization, team=team, cycle=cycle, kind=kind, index=index,
                                            defaults={"value": value, "delta": delta})
    return [sig] if new else []


# ---------------- хранение данных (см. Политику обработки персональных данных) ----------------
# Пока компания работает с Light CV, данные «Пульса», адаптации и обращений не удаляются автоматически.
# Через CLOSED_GRACE_DAYS после прекращения договора (Organization.closed_at) удаляются все данные модуля.

CLOSED_GRACE_DAYS = 30


def wipe_org(org) -> dict:
    from .models import AdaptationCheck, Employee, Signal, Team

    out = {}
    out["cycles"] = PulseCycle.objects.filter(organization=org).delete()[0]
    out["adaptation"] = AdaptationCheck.objects.filter(organization=org).delete()[0]
    out["help"] = HelpRequest.objects.filter(organization=org).delete()[0]
    out["signals"] = Signal.objects.filter(organization=org).delete()[0]
    out["employees"] = Employee.objects.filter(organization=org).delete()[0]
    out["teams"] = Team.objects.filter(organization=org).delete()[0]
    return out
