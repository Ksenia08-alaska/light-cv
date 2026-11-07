"""API кабинета: «Пульс команды»."""

from __future__ import annotations

from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import Membership
from apps.accounts.permissions import HasOrg, require
from apps.audit.service import log as audit

from . import notify
from rest_framework.decorators import parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from . import importer
from . import adaptation as adapt_mod
from .models import AdaptationCheck, Employee, HelpRequest, PulseCycle, PulseQuestion, Signal, Team
from .questions import HELP_RECIPIENTS, HELP_TOPICS, HELP_URGENCY, INDEX_ORDER, INDICES, index_labels
from .service import MAX_CUSTOM, after_value, current_cycle, cycles_data, history, last_measured, next_start, settings_for, start_cycle

ALL_TEAMS_ROLES = ("owner", "admin", "psychologist")


def _lang(request) -> str:
    lang = getattr(request.user, "language", "ru")
    return lang if lang in ("en", "id") else "ru"


def _visible_teams(request):
    qs = Team.objects.filter(organization=request.org).select_related("manager")
    if request.membership.role in ALL_TEAMS_ROLES:
        return qs
    return qs.filter(manager=request.user)


def _visible_help(request):
    org, m = request.org, request.membership
    qs = HelpRequest.objects.filter(organization=org).select_related("team", "employee", "handled_by")
    from django.db.models import Q

    cond = Q(recipient="manager", team__manager=request.user)
    if m.role in ("owner", "admin"):
        cond |= Q(recipient="hr")
        if not org.memberships.filter(role="psychologist", is_active=True).exists():
            cond |= Q(recipient="trusted")
    if m.role == "psychologist":
        cond |= Q(recipient="trusted")
    return qs.filter(cond)


def _need_access(request):
    if not request.org.pulse_access:
        raise PermissionDenied("Модуль «Пульс команды» подключается по запросу. Напишите нам — включим доступ для вашей компании.")


def _need_view(request):
    _need_access(request)
    require(request, "health_view")


def _team_row(t: Team, lang: str, min_group: int, data=None) -> dict:
    hist = history(t.organization, t.pk, limit=8, data=data)
    # последний завершённый опрос; пока завершённых нет — текущий (для процента прохождения)
    last = next((h for h in reversed(hist) if h["status"] == "closed"), hist[-1] if hist else None)
    return {
        "id": t.pk, "name": t.name, "manager": {"id": t.manager_id, "name": str(t.manager)} if t.manager_id else None,
        "employees": t.employees.filter(is_active=True).count(),
        "latest": last, "trend": [{"cycle": h["cycle"], "date": h["date"], "total": h["total"], "suppressed": h["suppressed"]} for h in hist],
        "signals_open": t.signals.exclude(status="closed").count(),
    }


def _cycle_row(c: PulseCycle | None) -> dict | None:
    if not c:
        return None
    asg = c.assignments
    total, done = asg.count(), asg.filter(completed_at__isnull=False).count()
    return {"number": c.number, "block": c.block, "status": c.status, "starts_at": c.starts_at, "closes_at": c.closes_at,
            "assigned": total, "completed": done, "rate": round(100 * done / total) if total else None}


def _settings_row(s) -> dict:
    return {"enabled": s.enabled, "adaptation_enabled": s.adaptation_enabled, "min_group": s.min_group, "cycle_days": s.cycle_days, "window_days": s.window_days,
            "hr_emails": s.hr_emails, "emergency_note": s.emergency_note}


def _dicts(lang: str) -> dict:
    L = lang
    return {
        "indices": [{"key": k, "label": INDICES[k][L], "scope": INDICES[k]["scope"]} for k in INDEX_ORDER],
        "topics": {k: v[L] for k, v in HELP_TOPICS.items()},
        "recipients": {k: v[L] for k, v in HELP_RECIPIENTS.items()},
        "urgency": {k: v[L] for k, v in HELP_URGENCY.items()},
    }


# ---------------- обзор ----------------

@api_view(["GET"])
@permission_classes([HasOrg])
def overview(request):
    _need_view(request)
    org, lang = request.org, _lang(request)
    s = settings_for(org)
    teams = list(_visible_teams(request))
    all_teams = request.membership.role in ALL_TEAMS_ROLES
    signals = Signal.objects.filter(organization=org, team__in=teams).exclude(status="closed").select_related("team", "cycle")[:50]
    data = cycles_data(org, 8)
    return Response({
        "settings": _settings_row(s),
        "all_teams": all_teams,
        "can_manage": request.membership.role in ("owner", "admin"),
        "cycle": _cycle_row(current_cycle(org)),
        "next_start": next_start(org),
        "org": {"trend": history(org, None, data=data)} if all_teams else None,
        "teams": [_team_row(t, lang, s.min_group, data) for t in teams],
        "no_team": Employee.objects.filter(organization=org, is_active=True, team__isnull=True).count() if all_teams else 0,
        "employees": Employee.objects.filter(organization=org, is_active=True).count(),
        "signals": [_signal_row(x, history(org, x.team_id, data=data)) for x in signals],
        "help_open": _visible_help(request).exclude(status="closed").count(),
        "dicts": _dicts(lang),
    })


@api_view(["GET"])
@permission_classes([HasOrg])
def team_detail_stats(request, pk):
    _need_view(request)
    t = _visible_teams(request).filter(pk=pk).first()
    if not t:
        raise NotFound("Команда не найдена")
    custom = {}
    for c in PulseCycle.objects.filter(organization=request.org).exclude(custom=[]):
        custom.update({q["code"]: q["text"] for q in c.custom})
    return Response({"team": {"id": t.pk, "name": t.name}, "history": history(request.org, t.pk, limit=12), "custom": custom,
                     "min_group": settings_for(request.org).min_group, "dicts": _dicts(_lang(request))})



@api_view(["GET"])
@permission_classes([HasOrg])
def team_plan(request, pk):
    """Разбор команды: что просело, сильные стороны и меры из библиотеки (ИИ выбирает только из неё)."""
    from . import playbook

    _need_view(request)
    t = _visible_teams(request).filter(pk=pk).first()
    if not t:
        raise NotFound("Команда не найдена")
    return Response(playbook.analyze(request.org, t, _lang(request)))


@api_view(["POST"])
@permission_classes([HasOrg])
def team_plan_apply(request, pk):
    """Взять меру в план: попадает в сигналы команды с ответственным и сроком — дальше видно «было → стало»."""
    from . import playbook

    _need_view(request)
    t = _visible_teams(request).filter(pk=pk).first()
    code = str(request.data.get("code", ""))
    if not t or code not in playbook.MEASURES:
        raise NotFound("Мера не найдена")
    m = playbook._measure(code, _lang(request))
    cycle = PulseCycle.objects.filter(organization=request.org).order_by("-number").first()
    if not cycle:
        raise ValidationError({"detail": "Сначала проведите хотя бы один опрос"})
    hist = history(request.org, t.pk, limit=12)
    last = last_measured(hist, m["index"])
    text = m["title"] + "\n" + "\n".join(f"— {s}" for s in m["steps"]) + "\n" + m["check"]
    x = Signal.objects.filter(organization=request.org, team=t, index=m["index"]).exclude(status="closed").order_by("-created_at").first()
    if not x:
        if last:
            cycle = PulseCycle.objects.filter(organization=request.org, number=last["cycle"]).first() or cycle
        x = Signal.objects.filter(team=t, cycle=cycle, kind="plan", index=m["index"]).first() or Signal(
            organization=request.org, team=t, cycle=cycle, kind="plan", index=m["index"],
            value=last["indices"][m["index"]] if last else None)
    x.action_text = text[:2000]
    x.action_owner = str(request.data.get("owner") or x.action_owner or "")[:200]
    x.action_due = _parse_date(request.data.get("due")) or x.action_due
    x.status = "action"
    x.reviewed_by, x.reviewed_at = request.user, timezone.now()
    x.save()
    audit("health.plan_applied", organization=request.org, user=request.user, obj=x, data={"code": code}, request=request)
    return Response(_signal_row(x, hist), status=201)


# ---------------- настройки и запуск ----------------

@api_view(["GET", "PATCH"])
@permission_classes([HasOrg])
def health_settings(request):
    s = settings_for(request.org)
    if request.method == "PATCH":
        _need_access(request)
        require(request, "manage_org")
        d = request.data
        if "enabled" in d:
            s.enabled = bool(d["enabled"])
        if "adaptation_enabled" in d:
            s.adaptation_enabled = bool(d["adaptation_enabled"])
        if "min_group" in d:
            v = int(d["min_group"])
            if not 5 <= v <= 50:
                raise ValidationError({"min_group": ["От 5 до 50 человек"]})
            s.min_group = v
        if "cycle_days" in d:
            v = int(d["cycle_days"])
            if v not in (7, 14, 30):
                raise ValidationError({"cycle_days": ["7, 14 или 30 дней"]})
            s.cycle_days = v
        if "window_days" in d:
            v = int(d["window_days"])
            if not 3 <= v <= min(14, s.cycle_days):
                raise ValidationError({"window_days": ["От 3 дней и не дольше периода опроса"]})
            s.window_days = v
        for f in ("hr_emails", "emergency_note"):
            if f in d:
                setattr(s, f, str(d[f] or "")[:2000])
        s.save()
        audit("health.settings", organization=request.org, user=request.user, data=_settings_row(s), request=request)
    return Response(_settings_row(s))


@api_view(["POST"])
@permission_classes([HasOrg])
def start_now(request):
    _need_access(request)
    require(request, "manage_org")
    s = settings_for(request.org)
    if not s.enabled:
        raise ValidationError({"detail": "Сначала включите «Пульс команды» в настройках"})
    if not Employee.objects.filter(organization=request.org, is_active=True).exists():
        raise ValidationError({"detail": "Добавьте сотрудников — опрос некому отправить"})
    c = start_cycle(request.org)
    if not c:
        raise ValidationError({"detail": "Опрос уже идёт"})
    audit("health.cycle_started", organization=request.org, user=request.user, obj=c, request=request)
    return Response(_cycle_row(c))


# ---------------- команды ----------------

def _member(org, user_id):
    if not user_id:
        return None
    m = Membership.objects.filter(organization=org, user_id=user_id, is_active=True).select_related("user").first()
    if not m:
        raise ValidationError({"manager": ["Руководитель должен быть пользователем кабинета"]})
    return m.user


@api_view(["GET", "POST"])
@permission_classes([HasOrg])
def teams(request):
    _need_view(request)
    if request.method == "POST":
        _need_access(request)
        require(request, "manage_org")
        name = str(request.data.get("name") or "").strip()[:120]
        if not name:
            raise ValidationError({"name": ["Введите название команды"]})
        t = Team.objects.create(organization=request.org, name=name, manager=_member(request.org, request.data.get("manager")))
        audit("health.team_created", organization=request.org, user=request.user, obj=t, request=request)
    managers = [{"id": m.user_id, "name": m.user.full_name or m.user.email, "role": m.role}
                for m in request.org.memberships.filter(is_active=True).select_related("user")]
    return Response({"teams": [{"id": t.pk, "name": t.name, "manager": t.manager_id, "manager_name": str(t.manager) if t.manager_id else "",
                                "employees": t.employees.filter(is_active=True).count()} for t in _visible_teams(request)],
                     "managers": managers})


@api_view(["PATCH", "DELETE"])
@permission_classes([HasOrg])
def team_detail(request, pk):
    _need_access(request)
    require(request, "manage_org")
    t = Team.objects.filter(organization=request.org, pk=pk).first()
    if not t:
        raise NotFound("Команда не найдена")
    if request.method == "DELETE":
        t.delete()
        return Response(status=204)
    if "name" in request.data:
        t.name = str(request.data["name"]).strip()[:120] or t.name
    if "manager" in request.data:
        t.manager = _member(request.org, request.data["manager"])
    t.save()
    return Response({"id": t.pk})


# ---------------- сотрудники ----------------

def _employee_row(e: Employee) -> dict:
    return {"id": e.pk, "full_name": e.full_name, "email": e.email, "position": e.position, "team": e.team_id,
            "team_name": e.team.name if e.team_id else "", "hired_at": e.hired_at, "is_active": e.is_active, "language": e.language,
            "application": e.application_id, "days": (date.today() - e.hired_at).days if e.hired_at else None,
            "link": notify.me_link(e)}


def _team_of(org, team_id):
    if not team_id:
        return None
    t = Team.objects.filter(organization=org, pk=team_id).first()
    if not t:
        raise ValidationError({"team": ["Команда не найдена"]})
    return t


def _parse_date(v):
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise ValidationError({"hired_at": ["Дата в формате ГГГГ-ММ-ДД"]})


def _create_employee(request, d: dict, application=None) -> Employee:
    name, email = str(d.get("full_name") or "").strip()[:200], str(d.get("email") or "").strip().lower()
    if not name:
        raise ValidationError({"full_name": ["Введите имя"]})
    if email and not importer.EMAIL_RE.match(email):
        raise ValidationError({"email": ["Проверьте почту"]})
    raw_team = d.get("team")
    numeric = isinstance(raw_team, int) or (isinstance(raw_team, str) and raw_team.isdigit())
    team = _team_of(request.org, raw_team) if numeric else None
    team_name = str(d.get("team_name") or ("" if numeric else raw_team or "")).strip()[:120]
    if not team and team_name:  # команда из файла: находим по названию или создаём
        key = team_name.casefold()  # без учёта регистра и для кириллицы (в SQLite iexact этого не умеет)
        team = next((t for t in Team.objects.filter(organization=request.org) if t.name.casefold() == key), None) \
            or Team.objects.create(organization=request.org, name=team_name)
    try:
        with transaction.atomic():
            e = Employee.objects.create(organization=request.org, full_name=name, email=email, position=str(d.get("position") or "")[:200],
                                        team=team, hired_at=_parse_date(d.get("hired_at")) or date.today(),
                                        language=d.get("language") if d.get("language") in ("ru", "en", "id") else _lang(request), application=application)
    except IntegrityError:
        raise ValidationError({"email": [f"Сотрудник с почтой {email} уже есть"]})
    if settings_for(request.org).enabled and e.email:
        notify.employee_welcome(e)
    audit("health.employee_added", organization=request.org, user=request.user, obj=e, request=request)
    return e


@api_view(["GET", "POST"])
@permission_classes([HasOrg])
def employees(request):
    _need_view(request)
    if request.method == "POST":
        _need_access(request)
        require(request, "manage_org")
        rows = request.data.get("items") if isinstance(request.data.get("items"), list) else [request.data]
        created, errors = [], []
        for i, row in enumerate(rows[:500]):
            try:
                created.append(_employee_row(_create_employee(request, row)))
            except ValidationError as ex:
                if len(rows) == 1:
                    raise
                errors.append({"row": i + 1, "email": row.get("email"), "error": ex.detail})
        return Response({"created": created, "errors": errors}, status=201)
    qs = Employee.objects.filter(organization=request.org).select_related("team")
    if request.membership.role not in ALL_TEAMS_ROLES:
        qs = qs.filter(team__manager=request.user)
    return Response([_employee_row(e) for e in qs])


@api_view(["PATCH", "DELETE"])
@permission_classes([HasOrg])
def employee_detail(request, pk):
    _need_access(request)
    require(request, "manage_org")
    e = Employee.objects.filter(organization=request.org, pk=pk).first()
    if not e:
        raise NotFound("Сотрудник не найден")
    if request.method == "DELETE":
        e.delete()
        return Response(status=204)
    d = request.data
    if "full_name" in d:
        e.full_name = str(d["full_name"]).strip()[:200] or e.full_name
    if "position" in d:
        e.position = str(d["position"] or "")[:200]
    if "team" in d:
        e.team = _team_of(request.org, d["team"])
    if "hired_at" in d:
        e.hired_at = _parse_date(d["hired_at"])
    if "is_active" in d:
        e.is_active = bool(d["is_active"])
    if "language" in d:
        e.language = d["language"] if d["language"] in ("en", "id") else "ru"
    if "email" in d:
        e.email = str(d["email"] or "").strip().lower()
        if e.email and not importer.EMAIL_RE.match(e.email):
            raise ValidationError({"email": ["Проверьте почту"]})
    try:
        e.save()
    except IntegrityError:
        raise ValidationError({"email": ["Эта почта уже у другого сотрудника"]})
    return Response(_employee_row(e))


@api_view(["POST"])
@permission_classes([HasOrg])
def employee_resend(request, pk):
    _need_access(request)
    require(request, "manage_org")
    e = Employee.objects.filter(organization=request.org, pk=pk).first()
    if not e:
        raise NotFound("Сотрудник не найден")
    if not e.email:
        raise ValidationError({"detail": "У сотрудника нет почты — скопируйте ссылку и отправьте её в мессенджере"})
    notify.employee_welcome(e)
    return Response({"ok": True})


@api_view(["POST"])
@permission_classes([HasOrg])
def hire(request, application_id):
    """Кандидат нанят → сотрудник. Данные кандидата не копируются, кроме имени, почты и роли."""
    _need_access(request)
    require(request, "manage_org")
    from apps.recruiting.models import Application

    a = Application.objects.select_related("candidate", "recommended_role").filter(campaign__organization=request.org, pk=application_id).first()
    if not a:
        raise NotFound("Кандидат не найден")
    existing = Employee.objects.filter(organization=request.org, application=a).first()
    if existing:
        return Response(_employee_row(existing))
    d = {"full_name": a.candidate.full_name, "email": a.candidate.email, "position": a.recommended_role.title if a.recommended_role else "",
         "language": a.candidate.language, **{k: v for k, v in request.data.items() if v not in (None, "")}}
    return Response(_employee_row(_create_employee(request, d, application=a)), status=201)


# ---------------- запросы помощи ----------------

def _help_row(h: HelpRequest, lang: str) -> dict:
    return {
        "id": h.pk, "mode": h.mode, "topic": h.topic, "topic_label": HELP_TOPICS.get(h.topic, {}).get(lang, h.topic),
        "recipient": h.recipient, "urgency": h.urgency, "comment": h.comment, "critical": h.critical, "status": h.status,
        "reply": h.reply, "team": h.team.name if h.team_id else "",
        "employee": {"id": h.employee_id, "name": h.employee.full_name, "email": h.employee.email} if h.employee_id else None,
        "handled_by": str(h.handled_by) if h.handled_by_id else "", "due_at": h.due_at,
        "overdue": bool(h.due_at and h.status != "closed" and h.due_at < timezone.now()), "created_at": h.created_at,
    }


@api_view(["GET"])
@permission_classes([HasOrg])
def help_list(request):
    _need_view(request)
    return Response([_help_row(h, _lang(request)) for h in _visible_help(request)[:200]])


@api_view(["PATCH"])
@permission_classes([HasOrg])
def help_detail(request, pk):
    _need_view(request)
    h = _visible_help(request).filter(pk=pk).first()
    if not h:
        raise NotFound("Запрос не найден")
    d = request.data
    if d.get("status") in HelpRequest.Status.values:
        h.status = d["status"]
    new_reply = "reply" in d and str(d["reply"] or "").strip() != h.reply
    if "reply" in d:
        h.reply = str(d["reply"] or "")[:2000]
    h.handled_by = request.user
    h.save()
    audit("health.help_updated", organization=request.org, user=request.user, obj=h, data={"status": h.status}, request=request)
    if new_reply:
        notify.help_replied(h)
    return Response(_help_row(h, _lang(request)))


# ---------------- сигналы ----------------

def _signal_row(x: Signal, hist: list | None = None) -> dict:
    after = after_value(hist, x.index, x.cycle.number) if hist and x.index else None
    return {"after": {"value": after["indices"][x.index], "cycle": after["cycle"]} if after else None, "id": x.pk, "team": x.team_id, "team_name": x.team.name, "cycle": x.cycle.number, "kind": x.kind, "index": x.index,
            "value": x.value, "delta": x.delta, "status": x.status, "note": x.note, "action_text": x.action_text,
            "action_owner": x.action_owner, "action_due": x.action_due, "created_at": x.created_at}


@api_view(["PATCH"])
@permission_classes([HasOrg])
def signal_detail(request, pk):
    _need_view(request)
    x = Signal.objects.filter(organization=request.org, team__in=_visible_teams(request), pk=pk).select_related("team", "cycle").first()
    if not x:
        raise NotFound("Сигнал не найден")
    d = request.data
    if d.get("status") in Signal.Status.values:
        x.status = d["status"]
    for f in ("note", "action_text", "action_owner"):
        if f in d:
            setattr(x, f, str(d[f] or "")[:2000])
    if "action_due" in d:
        x.action_due = _parse_date(d["action_due"])
    if x.action_text and x.status in ("new", "reviewed"):
        x.status = "action"
    x.reviewed_by, x.reviewed_at = request.user, timezone.now()
    x.save()
    audit("health.signal_reviewed", organization=request.org, user=request.user, obj=x, data={"status": x.status}, request=request)
    return Response(_signal_row(x))


# ---------------- импорт из файла ----------------

@api_view(["POST"])
@permission_classes([HasOrg])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def import_preview(request):
    """Разобрать Excel/CSV или вставленный текст. Ничего не сохраняет — возвращает строки для проверки и правки."""
    _need_access(request)
    require(request, "manage_org")
    f = request.FILES.get("file")
    if f and f.size > 5 * 1024 * 1024:
        raise ValidationError({"detail": "Файл больше 5 МБ"})
    try:
        rows = importer.read_rows(f.name if f else "", f.read() if f else None, None if f else str(request.data.get("text") or ""))
        existing = set(Employee.objects.filter(organization=request.org).exclude(email="").values_list("email", flat=True))
        out = importer.build(rows, existing)
    except importer.ImportError_ as e:
        raise ValidationError({"detail": str(e)})
    out["teams"] = list(Team.objects.filter(organization=request.org).values_list("name", flat=True))
    audit("health.import_preview", organization=request.org, user=request.user, data={"rows": len(out["rows"]), "ai": out["ai_used"]}, request=request)
    return Response(out)


# ---------------- свои вопросы ----------------

def _q_row(q: PulseQuestion) -> dict:
    return {"id": q.pk, "code": q.code, "text": q.text, "active": q.active}


@api_view(["GET", "POST"])
@permission_classes([HasOrg])
def questions(request):
    _need_view(request)
    qs = PulseQuestion.objects.filter(organization=request.org)
    if request.method == "POST":
        _need_access(request)
        require(request, "manage_org")
        text = str(request.data.get("text") or "").strip()[:300]
        if len(text) < 8:
            raise ValidationError({"text": ["Сформулируйте утверждение полностью"]})
        if qs.filter(active=True).count() >= MAX_CUSTOM:
            raise ValidationError({"text": [f"Не больше {MAX_CUSTOM} своих вопросов — иначе опрос станет длинным"]})
        PulseQuestion.objects.create(organization=request.org, text=text)
    return Response({"items": [_q_row(q) for q in qs], "max": MAX_CUSTOM})


@api_view(["PATCH", "DELETE"])
@permission_classes([HasOrg])
def question_detail(request, pk):
    _need_access(request)
    require(request, "manage_org")
    q = PulseQuestion.objects.filter(organization=request.org, pk=pk).first()
    if not q:
        raise NotFound("Вопрос не найден")
    if request.method == "DELETE":
        q.delete()
        return Response(status=204)
    if "text" in request.data:
        text = str(request.data["text"] or "").strip()[:300]
        if len(text) < 8:
            raise ValidationError({"text": ["Сформулируйте утверждение полностью"]})
        q.text = text
    if "active" in request.data:
        if request.data["active"] and not q.active and PulseQuestion.objects.filter(organization=request.org, active=True).count() >= MAX_CUSTOM:
            raise ValidationError({"detail": f"Включено уже {MAX_CUSTOM} вопроса"})
        q.active = bool(request.data["active"])
    q.save()
    return Response(_q_row(q))


# ---------------- адаптация ----------------

def _visible_employees(request):
    qs = Employee.objects.filter(organization=request.org).select_related("team")
    if request.membership.role not in ALL_TEAMS_ROLES:
        qs = qs.filter(team__manager=request.user)
    return qs


def adaptation_rows(request) -> list[dict]:
    from datetime import date as _d, timedelta as _td

    today = _d.today()
    emps = _visible_employees(request).filter(is_active=True, hired_at__isnull=False, hired_at__gte=today - _td(days=max(adapt_mod.DAYS) + 30))
    checks = {}
    for c in AdaptationCheck.objects.filter(employee__in=emps):
        checks.setdefault(c.employee_id, {})[c.day] = c
    out = []
    for e in emps.order_by("-hired_at"):
        stages = []
        for day in adapt_mod.DAYS:
            c = checks.get(e.pk, {}).get(day)
            due = adapt_mod.due_date(e, day)
            stages.append({"day": day, "due": due, "id": c.pk if c else None,
                           "status": adapt_mod.status(c) if c else ("planned" if due > today else "missed"),
                           "score": c.score if c else None, "low": len(c.low) if c else 0, "contact": c.contact if c else ""})
        # сотрудники, вышедшие до включения адаптации, без единого опроса — не показываем, чтобы не было пустых строк
        if not checks.get(e.pk) and (today - e.hired_at).days > 21:
            continue
        out.append({"id": e.pk, "full_name": e.full_name, "team": e.team.name if e.team_id else "", "position": e.position,
                    "hired_at": e.hired_at, "days": (today - e.hired_at).days, "stages": stages, "application": e.application_id,
                    "summary": adapt_mod.integration(list(checks.get(e.pk, {}).values()), _lang(request))})
    return out


@api_view(["GET"])
@permission_classes([HasOrg])
def adaptation_list(request):
    _need_view(request)
    return Response({"enabled": settings_for(request.org).adaptation_enabled, "items": adaptation_rows(request)})


@api_view(["GET"])
@permission_classes([HasOrg])
def adaptation_detail(request, pk):
    _need_view(request)
    c = AdaptationCheck.objects.filter(organization=request.org, pk=pk, employee__in=_visible_employees(request)).select_related("employee").first()
    if not c:
        raise NotFound("Опрос не найден")
    lang = _lang(request)
    texts = adapt_mod.item_texts(c.day, lang)
    audit("health.adaptation_viewed", organization=request.org, user=request.user, obj=c, request=request)
    return Response({"id": c.pk, "day": c.day, "employee": c.employee.full_name, "completed_at": c.completed_at, "score": c.score,
                     "items": [{"code": k, "text": texts[k], "value": c.answers.get(k), "low": k in c.low} for k in texts],
                     "open": adapt_mod.form(c.day, lang)["open"], "comment": c.comment,
                     "contact": adapt_mod.CONTACT.get(c.contact, {}).get(lang, "") if c.contact else ""})


# ---------------- отчёт ----------------

@api_view(["GET"])
@permission_classes([HasOrg])
def report(request):
    """?file=xlsx — файл Excel (не format: это имя занято DRF); без параметра — данные для печатной (PDF) версии."""
    _need_view(request)
    from django.http import HttpResponse

    from . import report as rep_mod

    cycles = max(2, min(26, int(request.GET.get("cycles") or 6)))
    rep = rep_mod.build(request.org, list(_visible_teams(request)), cycles=cycles, help_qs=_visible_help(request),
                        adaptation=adaptation_rows(request) if settings_for(request.org).adaptation_enabled else [],
                        lang="ru" if request.GET.get("file") == "xlsx" else _lang(request))
    audit("health.report", organization=request.org, user=request.user, data={"format": request.GET.get("file") or "pdf", "cycles": cycles},
          request=request)
    if request.GET.get("file") == "xlsx":
        resp = HttpResponse(rep_mod.xlsx(rep), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="team-pulse-{timezone.now():%Y-%m-%d}.xlsx"'
        return resp
    return Response(rep)
