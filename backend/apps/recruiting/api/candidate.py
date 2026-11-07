"""
Публичный API кандидата: вход по ссылке без регистрации.
Сессия кандидата — случайный токен в заголовке X-Candidate-Token.
"""

import random
import re

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from apps.audit.service import client_ip, log as audit
from apps.recruiting.models import Application, AssessmentSession, Campaign, Candidate, Consent, DataRequest, IntegrityEvent, Response as Resp
from apps.recruiting.services import cv as cv_service
from apps.recruiting.services.insights import candidate_report
from apps.recruiting.services import catalog
from apps.recruiting.services.questions import build_plan, question_payload, section_of, validate_answer
from apps.recruiting.tasks import enqueue, process_application

CONSENT_VERSION = "2026-11-v3"  # редакция согласия от 02.11.2026 (сайт: /legal/candidate-consent)
OPTIONAL_CONSENTS = ["pool", "offers", "references", "research"]


class CandidateThrottle(AnonRateThrottle):
    scope = "candidate"
    rate = "1200/hour"


def _public(view):
    view = authentication_classes([])(view)
    view = permission_classes([AllowAny])(view)
    view = throttle_classes([CandidateThrottle])(view)
    return view


def _campaign_by_token(token) -> Campaign:
    c = Campaign.objects.select_related("organization").prefetch_related("roles").filter(public_token=token).first()
    if not c or c.status == Campaign.Status.DRAFT:
        raise NotFound("Ссылка недействительна")
    return c


def _session(request) -> AssessmentSession:
    token = request.headers.get("X-Candidate-Token", "")
    s = AssessmentSession.objects.select_related("application__campaign__organization", "application__candidate").filter(token=token).first()
    if not s:
        raise PermissionDenied("Сессия не найдена")
    return s


def _estimate_minutes(c: Campaign) -> int:
    m = 3 + (4 if c.include_profile else 0) + (7 if c.include_cognitive else 0) + 4 + (6 if c.include_open else 0)
    m += 2 * c.questions.count()
    return m


def _campaign_info(c: Campaign):
    org = c.organization
    return {
        "title": c.title,
        "description": c.description,
        "organization": org.name,
        "kind": c.kind,
        "roles": [r.title for r in c.roles.all()],
        "language": c.language,
        "is_open": c.is_open and org.can_operate,
        "closed_reason": None if c.is_open else ("deadline" if c.status == "active" else "closed"),
        "deadline": c.deadline,
        "collect_telegram": c.collect_telegram,
        "collect_instagram": c.collect_instagram,
        "strict_mode": c.strict_mode,
        "strict_grace_seconds": settings.STRICT_GRACE_SECONDS,
        "ai_policy": c.ai_policy,
        "require_cv": c.require_cv,
        "estimate_minutes": _estimate_minutes(c),
        "consent_version": CONSENT_VERSION,
    }


@api_view(["GET"])
@_public
def campaign_info(request, token):
    return Response(_campaign_info(_campaign_by_token(token)))


class StartSerializer(serializers.Serializer):
    language = serializers.ChoiceField(choices=["ru", "en", "id"], default="ru")
    full_name = serializers.CharField(max_length=200)
    phone = serializers.CharField(max_length=40)
    email = serializers.EmailField(required=False, allow_blank=True)
    telegram = serializers.CharField(max_length=100, required=False, allow_blank=True)
    no_telegram = serializers.BooleanField(default=False)
    instagram = serializers.CharField(max_length=200, required=False, allow_blank=True)
    no_instagram = serializers.BooleanField(default=False)
    consent_processing = serializers.BooleanField()
    consents = serializers.DictField(child=serializers.BooleanField(), required=False)

    def validate_full_name(self, v):
        v = re.sub(r"\s+", " ", v).strip()
        if len(v) < 2:
            raise ValidationError("Укажите имя и фамилию")
        return v

    def validate_phone(self, v):
        from apps.accounts.contacts import PHONE_MSG

        digits = re.sub(r"\D", "", v)
        if not re.fullmatch(r"\s*\+?[\d\s()\-]+\s*", v) or not 8 <= len(digits) <= 15:
            raise ValidationError(PHONE_MSG)
        return "+" + digits

    def validate_telegram(self, v):
        from apps.accounts import contacts

        if not (v or "").strip():
            return ""
        try:
            return contacts.telegram(v, "telegram")
        except ValidationError as e:
            raise ValidationError(e.detail["telegram"])

    def validate_instagram(self, v):
        from apps.accounts import contacts

        if not (v or "").strip():
            return ""
        try:
            return contacts.instagram(v, "instagram")
        except ValidationError as e:
            raise ValidationError(e.detail["instagram"])

    def validate_consent_processing(self, v):
        if v is not True:
            raise ValidationError("Подтвердите ознакомление с правилами обработки данных")
        return v


def _new_session(app: Application, request, attempt: int) -> AssessmentSession:
    seed = random.randint(1, 2**31 - 1)
    return AssessmentSession.objects.create(
        application=app, attempt=attempt, seed=seed, plan=build_plan(app.campaign, seed),
        ip=client_ip(request), user_agent=request.headers.get("User-Agent", "")[:300],
    )


def _check_strict(s: AssessmentSession, request) -> AssessmentSession:
    """Strict Mode: если кандидат отсутствовал дольше grace-периода, попытка аннулируется и создаётся новая."""
    c = s.application.campaign
    if s.status != AssessmentSession.Status.ACTIVE or not c.strict_mode:
        return s
    gap = (timezone.now() - s.last_seen).total_seconds()
    if gap <= settings.STRICT_GRACE_SECONDS:
        return s
    with transaction.atomic():
        s.status = AssessmentSession.Status.ANNULLED
        s.annul_reason = f"away_{int(gap)}s"
        s.save(update_fields=["status", "annul_reason"])
        Resp.objects.filter(session=s).delete()  # незавершённые ответы удаляются
        new = _new_session(s.application, request, s.attempt + 1)
        new.cv_step_done = s.cv_step_done
        new.save(update_fields=["cv_step_done"])
    audit("attempt.annulled", organization=c.organization, obj=s.application, actor="candidate", data={"gap": int(gap), "attempt": s.attempt}, request=request)
    new._was_annulled = True
    return new


@api_view(["POST"])
@_public
def start(request, token):
    c = _campaign_by_token(token)
    org = c.organization
    if not c.is_open:
        raise ValidationError({"detail": "Набор по этой ссылке завершён", "code": "closed"})
    if not org.can_operate:
        raise ValidationError({"detail": "Набор временно приостановлен", "code": "paused"})
    s = StartSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    d = s.validated_data
    if not d["no_telegram"] and c.collect_telegram and not d.get("telegram"):
        raise ValidationError({"telegram": ["Укажите username или отметьте «Не использую Telegram»"]})
    if not d["no_instagram"] and c.collect_instagram and not d.get("instagram"):
        raise ValidationError({"instagram": ["Укажите аккаунт или отметьте «Не использую Instagram»"]})

    with transaction.atomic():
        cand = Candidate.objects.filter(organization=org, phone=d["phone"], anonymized=False).first()
        if cand:
            existing = Application.objects.filter(candidate=cand, campaign=c).first()
            if existing and existing.status == Application.Status.SUBMITTED:
                retry = existing.sessions.filter(retry_allowed=True).first()
                if not retry:
                    return Response({"detail": "Вы уже прошли эту анкету", "code": "already_submitted"}, status=409)
                # работодатель разрешил повторную попытку
                existing.sessions.update(retry_allowed=False)
                existing.status = Application.Status.IN_PROGRESS
                existing.save(update_fields=["status"])
        else:
            cand = Candidate(organization=org, phone=d["phone"])
        cand.full_name = d["full_name"]
        cand.email = d.get("email", "") or cand.email
        cand.telegram = "" if d["no_telegram"] else d.get("telegram", "").lstrip("@")
        cand.no_telegram = d["no_telegram"]
        cand.instagram = "" if d["no_instagram"] else d.get("instagram", "")
        cand.no_instagram = d["no_instagram"]
        cand.language = d["language"]
        opt = d.get("consents") or {}
        cand.in_pool = cand.in_pool or bool(opt.get("pool"))
        cand.future_offers = cand.future_offers or bool(opt.get("offers"))
        cand.save()

        meta = {"campaign": c, "language": d["language"], "text_version": CONSENT_VERSION, "ip": client_ip(request),
                "user_agent": request.headers.get("User-Agent", "")[:300]}
        Consent.objects.create(candidate=cand, kind=Consent.Kind.PROCESSING, accepted=True, **meta)
        for k in OPTIONAL_CONSENTS:
            if k in opt:
                Consent.objects.create(candidate=cand, kind=k, accepted=bool(opt[k]), **meta)

        try:
            app, created = Application.objects.get_or_create(candidate=cand, campaign=c, defaults={"campaign_version": c.version})
        except IntegrityError:
            app, created = Application.objects.get(candidate=cand, campaign=c), False
        session = app.sessions.filter(status=AssessmentSession.Status.ACTIVE).first()
        if session:
            session = _check_strict(session, request)
        else:
            last = app.sessions.first()
            session = _new_session(app, request, (last.attempt + 1) if last else 1)
    audit("candidate.started", organization=org, obj=app, actor="candidate", data={"attempt": session.attempt, "new": created}, request=request)
    return Response({"token": session.token, **_state(session)}, status=201)


def _state(s: AssessmentSession) -> dict:
    app = s.application
    c = app.campaign
    lang = app.candidate.language
    total = len(s.plan)
    out = {
        "status": s.status,
        "attempt": s.attempt,
        "annulled": getattr(s, "_was_annulled", False),
        "index": s.index,
        "total": total,
        "strict_mode": c.strict_mode,
        "language": lang,
        "campaign": {"title": c.title, "organization": c.organization.name, "ai_policy": c.ai_policy},
        "sections": _sections(s),
    }
    if s.status == AssessmentSession.Status.ACTIVE and s.index < total:
        out["question"] = question_payload(s.plan[s.index], lang, c, s.seed)
    elif s.status == AssessmentSession.Status.ACTIVE:
        out["ready_to_submit"] = True
    return out


def _sections(s: AssessmentSession):
    order, counts = [], {}
    items = catalog.item_map(s.application.campaign)
    for qid in s.plan:
        sec = section_of(qid, items)
        if sec not in counts:
            order.append(sec)
            counts[sec] = 0
        counts[sec] += 1
    done = {}
    for qid in s.plan[: s.index]:
        sec = section_of(qid, items)
        done[sec] = done.get(sec, 0) + 1
    return [{"key": k, "total": counts[k], "done": done.get(k, 0)} for k in order]


def _active(request) -> AssessmentSession:
    s = _check_strict(_session(request), request)
    if s.status == AssessmentSession.Status.SUBMITTED:
        raise ValidationError({"detail": "Анкета уже отправлена", "code": "submitted"})
    if s.status != AssessmentSession.Status.ACTIVE:
        raise ValidationError({"detail": "Попытка завершена", "code": "annulled"})
    return s


@api_view(["GET"])
@_public
def state(request):
    s = _session(request)
    if s.status == AssessmentSession.Status.ANNULLED:
        newer = s.application.sessions.filter(status=AssessmentSession.Status.ACTIVE).first()
        if newer:
            newer._was_annulled = True
            return Response({"token": newer.token, **_state(newer)})
    s = _check_strict(s, request)
    s.last_seen = timezone.now()
    s.save(update_fields=["last_seen"])
    return Response({"token": s.token, **_state(s)})


@api_view(["POST"])
@_public
def answer(request):
    s = _active(request)
    if s.index >= len(s.plan):
        raise ValidationError({"detail": "Вопросы закончились", "code": "done"})
    qid = request.data.get("qid")
    current = s.plan[s.index]
    if qid != current:
        return Response({"detail": "Вопрос устарел", "code": "out_of_order", "token": s.token, **_state(s)}, status=409)
    if current.startswith("cv:"):
        raise ValidationError({"detail": "Загрузите резюме или пропустите шаг", "code": "cv_step"})
    payload = question_payload(current, s.application.candidate.language, s.application.campaign, s.seed)
    try:
        value = validate_answer(payload, request.data.get("value"))
    except (ValueError, TypeError):
        raise ValidationError({"value": ["Некорректный ответ"]})
    time_ms = max(0, min(int(request.data.get("time_ms") or 0), 3_600_000))
    Resp.objects.update_or_create(session=s, qid=current, defaults={"value": value, "time_ms": time_ms})
    s.index += 1
    s.last_seen = timezone.now()
    s.save(update_fields=["index", "last_seen"])
    return Response({"token": s.token, **_state(s)})


@api_view(["POST"])
@_public
@parser_classes([MultiPartParser, FormParser, JSONParser])
def upload_cv(request):
    s = _active(request)
    if s.index >= len(s.plan) or not s.plan[s.index].startswith("cv:"):
        return Response({"detail": "Сейчас не шаг загрузки резюме", "code": "out_of_order", "token": s.token, **_state(s)}, status=409)
    app = s.application
    if request.data.get("skip") in (True, "true", "1"):
        if app.campaign.require_cv and not app.cv_text:
            raise ValidationError({"detail": "Для этой вакансии резюме обязательно"})
    else:
        f = request.FILES.get("file")
        if not f:
            raise ValidationError({"file": ["Выберите файл"]})
        ext = "." + f.name.rsplit(".", 1)[-1].lower() if "." in f.name else ""
        if ext not in cv_service.ALLOWED_EXT:
            raise ValidationError({"file": ["Поддерживаются PDF, DOCX и TXT"]})
        if f.size > settings.MAX_CV_SIZE:
            raise ValidationError({"file": ["Файл больше 10 МБ"]})
        data = f.read()
        if ext == ".pdf" and not data.startswith(b"%PDF"):
            raise ValidationError({"file": ["Файл повреждён или не является PDF"]})
        if ext == ".docx" and not data.startswith(b"PK"):
            raise ValidationError({"file": ["Файл повреждён или не является DOCX"]})
        if app.cv_file:
            app.cv_file.delete(save=False)
        app.cv_file.save(f"{app.pk}-{random.randint(1000, 9999)}{ext}", ContentFile(data), save=False)
        app.cv_filename = f.name[:255]
        app.cv_text = cv_service.extract_text(f.name, data)[:60000]
        app.cv_data = {}
        app.save()
    s.index += 1
    s.cv_step_done = True
    s.last_seen = timezone.now()
    s.save(update_fields=["index", "cv_step_done", "last_seen"])
    return Response({"token": s.token, "cv_text_found": bool(app.cv_text), **_state(s)})


@api_view(["POST"])
@_public
def heartbeat(request):
    s = _session(request)
    if s.status == AssessmentSession.Status.ACTIVE:
        s = _check_strict(s, request)
        if s.status == AssessmentSession.Status.ACTIVE:
            s.last_seen = timezone.now()
            s.save(update_fields=["last_seen"])
    return Response({"status": s.status, "token": s.token, "annulled": getattr(s, "_was_annulled", False)})


ALLOWED_EVENTS = {"tab_hidden", "paste", "fullscreen_exit", "reload", "copy"}


@api_view(["POST"])
@_public
def event(request):
    s = _session(request)
    kind = request.data.get("kind")
    if s.status != AssessmentSession.Status.ACTIVE or kind not in ALLOWED_EVENTS:
        return Response({"ok": False})
    if s.events.count() > 500:
        return Response({"ok": False})
    detail = request.data.get("detail") or {}
    if not isinstance(detail, dict):
        detail = {}
    detail = {k: v for k, v in detail.items() if k in {"ms", "length"} and isinstance(v, (int, float))}
    IntegrityEvent.objects.create(session=s, kind=kind, qid=str(request.data.get("qid", ""))[:40], detail=detail)
    return Response({"ok": True})


@api_view(["POST"])
@_public
def submit(request):
    s = _active(request)
    if s.index < len(s.plan):
        raise ValidationError({"detail": "Ответьте на все вопросы", "code": "incomplete"})
    app = s.application
    with transaction.atomic():
        s.status = AssessmentSession.Status.SUBMITTED
        s.submitted_at = timezone.now()
        s.save(update_fields=["status", "submitted_at"])
        app.status = Application.Status.SUBMITTED
        app.submitted_at = s.submitted_at
        app.campaign_version = app.campaign.version
        app.save(update_fields=["status", "submitted_at", "campaign_version"])
        audit("candidate.submitted", organization=app.campaign.organization, obj=app, actor="candidate", data={"attempt": s.attempt}, request=request)
        enqueue(process_application, app.pk)
        from apps.recruiting.services import notify

        notify.candidate_submitted(app)
        transaction.on_commit(lambda: notify.credits_check(app.campaign.organization))
    return Response({"status": "submitted", "report_available": True})


@api_view(["GET"])
@_public
def report(request):
    s = _session(request)
    app = s.application
    if app.status != Application.Status.SUBMITTED:
        raise ValidationError({"detail": "Анкета ещё не отправлена"})
    if not app.scored_at:
        from apps.recruiting.tasks import rescore

        # пока анализ ждёт лимита работодателя, кандидат всё равно видит свои результаты; работодателю они откроются после анализа
        rescore(app, save=app.credit_state not in ("queued", "none", "released"))
    lang = app.candidate.language
    return Response({"candidate": app.candidate.full_name, "organization": app.campaign.organization.name,
                     "response_time": app.campaign.response_time, **candidate_report(app, lang)})


@api_view(["POST"])
@_public
def data_request(request):
    s = _session(request)
    app = s.application
    kind = request.data.get("kind")
    if kind not in DataRequest.Kind.values:
        raise ValidationError({"kind": ["Неизвестный тип запроса"]})
    r = DataRequest.objects.create(
        organization=app.campaign.organization, application=app, candidate_name=app.candidate.full_name,
        contact=str(request.data.get("contact", "") or app.candidate.phone)[:200], kind=kind, message=str(request.data.get("message", ""))[:2000],
    )
    audit("data_request.created", organization=app.campaign.organization, obj=app, actor="candidate", data={"kind": kind, "id": r.pk}, request=request)
    from apps.recruiting.services import notify

    notify.data_request(r, app)
    return Response({"ok": True}, status=201)
