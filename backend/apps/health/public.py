"""Публичная часть для сотрудника: опрос по личной ссылке и личная страница. Без регистрации."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from . import adaptation as adapt_mod
from .models import AdaptationCheck, Assignment, Employee, HelpRequest
from .questions import HELP_RECIPIENTS, HELP_TOPICS, INDICES, ITEMS, codes_for, index_labels, lang_of, survey
from .service import create_help, owner_key, settings_for, submit


class PulseThrottle(AnonRateThrottle):
    scope = "candidate"
    rate = "600/hour"


def _public(view):
    view = authentication_classes([])(view)
    view = permission_classes([AllowAny])(view)
    view = throttle_classes([PulseThrottle])(view)
    return view


PRIVACY = {
    "ru": ["Компания видит только обобщённые результаты команды — и только если ответило не меньше {n} человек.",
           "Ваши ответы хранятся отдельно от вашего имени: по ним нельзя узнать, кто что ответил.",
           "Чувствительные вопросы можно пропустить. Пропуск и участие не влияют на оценку вашей работы.",
           "Это не медицинская и не психологическая диагностика."],
    "en": ["The company sees only team summaries — and only when at least {n} people answered.",
           "Your answers are stored separately from your name: no one can tell who answered what.",
           "Sensitive questions can be skipped. Skipping or taking part does not affect how your work is assessed.",
           "This is not a medical or psychological diagnosis."],
    "id": ["Perusahaan hanya melihat ringkasan tim — dan hanya jika setidaknya {n} orang menjawab.",
           "Jawaban Anda disimpan terpisah dari nama Anda: tidak ada yang bisa mengetahui siapa menjawab apa.",
           "Pertanyaan sensitif boleh dilewati. Melewati atau ikut serta tidak memengaruhi penilaian pekerjaan Anda.",
           "Ini bukan diagnosis medis atau psikologis."],
}
EMERGENCY = {
    "ru": "Если есть угроза жизни или здоровью — сразу звоните в экстренную службу вашей страны. Light CV — не экстренная и не медицинская служба.",
    "en": "If there is a threat to life or health, call your local emergency number right away. Light CV is not an emergency or medical service.",
    "id": "Jika ada ancaman terhadap nyawa atau kesehatan, segera hubungi nomor darurat setempat. Light CV bukan layanan darurat atau medis.",
}


def _assignment(token) -> Assignment:
    a = Assignment.objects.select_related("cycle", "cycle__organization", "employee", "employee__team").filter(token=token).first()
    if not a or not a.employee.is_active:
        raise NotFound("Ссылка недействительна")
    return a


def _employee(token) -> Employee:
    e = Employee.objects.select_related("organization", "team").filter(token=token, is_active=True).first()
    if not e:
        raise NotFound("Ссылка недействительна")
    return e


def _privacy(org, lang):
    n = settings_for(org).min_group
    return [x.format(n=n) for x in PRIVACY[lang]]


PREVIEW_PREFIX = "pv_"
PREVIEW_SALT = "lightcv.pulse.preview"


def preview_token(org, block: str, lang: str) -> str:
    from django.core import signing

    return PREVIEW_PREFIX + signing.dumps({"o": org.pk if org else None, "b": block, "l": lang}, salt=PREVIEW_SALT, compress=True)


def _preview(token):
    from django.core import signing

    from apps.accounts.models import Organization

    try:
        data = signing.loads(token[len(PREVIEW_PREFIX):], salt=PREVIEW_SALT, max_age=30 * 86400)
    except signing.BadSignature:
        raise NotFound("Ссылка недействительна или устарела")
    from .models import PulseQuestion
    from .service import MAX_CUSTOM

    if data.get("o") is None:  # пробный опрос от Light CV без компании
        return None, data["b"], data.get("l", "ru"), []
    org = Organization.objects.filter(pk=data["o"]).first()
    if not org:
        raise NotFound("Ссылка недействительна")
    custom = [{"code": q.code, "text": q.text} for q in PulseQuestion.objects.filter(organization=org, active=True)[:MAX_CUSTOM]]
    return org, data["b"], data.get("l", "ru"), custom


@api_view(["GET"])
@_public
def pulse(request, token):
    if token.startswith(PREVIEW_PREFIX):
        org, block, dl, custom = _preview(token)
        lang = lang_of(request.GET.get("lang") or dl)
        return Response({
            "state": "open", "preview": True, "language": lang, "default_language": lang_of(dl), "org": org.name if org else "Light CV", "name": "",
            "cycle": 0, "closes_at": timezone.now() + timedelta(days=30), "survey": survey(block, lang, custom),
            "privacy": [x.format(n=settings_for(org).min_group if org else 7) for x in PRIVACY[lang]], "emergency": EMERGENCY[lang],
            "emergency_note": settings_for(org).emergency_note if org else "", "me": None, "has_manager": True,
        })
    a = _assignment(token)
    lang = lang_of(request.GET.get("lang") or a.employee.language)
    c = a.cycle
    state = "done" if a.completed_at else ("closed" if c.status == "closed" or c.closes_at < timezone.now() else "open")
    s = settings_for(c.organization)
    return Response({
        "state": state, "language": lang, "default_language": lang_of(a.employee.language), "org": c.organization.name, "name": a.employee.full_name.split()[0],
        "cycle": c.number, "closes_at": c.closes_at, "survey": survey(c.block, lang, c.custom), "privacy": _privacy(c.organization, lang),
        "emergency": EMERGENCY[lang], "emergency_note": s.emergency_note, "me": a.employee.token,
        "has_manager": bool(a.employee.team and a.employee.team.manager_id),
    })


def _clean_answers(block: str, raw: dict, custom: list | None = None) -> dict:
    out = {}
    custom_codes = [c["code"] for c in (custom or [])]
    for code in codes_for(block) + custom_codes:
        v = raw.get(code, "__missing__")
        if v == "__missing__":
            raise ValidationError({"answers": [f"Нет ответа на вопрос {code}"]})
        if v is None:
            if code in ITEMS and not ITEMS[code][3]:
                raise ValidationError({"answers": [f"Вопрос {code} нельзя пропустить"]})
            out[code] = None
            continue
        try:
            v = int(v)
        except (TypeError, ValueError):
            raise ValidationError({"answers": [f"Неверный ответ на {code}"]})
        if not 1 <= v <= 5:
            raise ValidationError({"answers": [f"Неверный ответ на {code}"]})
        out[code] = v
    return out


def _help_data(raw) -> dict | None:
    if not isinstance(raw, dict) or raw.get("need") not in ("anonymous", "contact"):
        return None
    if raw.get("topic") not in HELP_TOPICS:
        raise ValidationError({"help": ["Выберите, с чем нужна помощь"]})
    return raw


@api_view(["POST"])
@_public
def pulse_submit(request, token):
    if token.startswith(PREVIEW_PREFIX):  # пробный опрос: проверяем ответы и показываем результат, но ничего не сохраняем
        org, block, dl, custom = _preview(token)
        answers = _clean_answers(block, request.data.get("answers") or {}, custom)
        _help_data(request.data.get("help"))
        from .scoring import indices as ix

        return Response({"ok": True, "preview": True, "personal": ix(answers, scope="personal"), "labels": index_labels(lang_of(dl)), "me": None})
    a = _assignment(token)
    c = a.cycle
    if a.completed_at:
        raise ValidationError({"detail": "Вы уже прошли этот опрос. Спасибо!", "code": "done"})
    if c.status == "closed" or c.closes_at < timezone.now():
        raise ValidationError({"detail": "Опрос уже закрыт. Следующий придёт на почту.", "code": "closed"})
    answers = _clean_answers(c.block, request.data.get("answers") or {}, c.custom)
    help_ = _help_data(request.data.get("help"))
    try:
        personal = submit(a, answers)
    except ValueError:
        raise ValidationError({"detail": "Вы уже прошли этот опрос.", "code": "done"})
    if help_:
        create_help(c.organization, employee=a.employee, data=help_, anonymous=help_["need"] == "anonymous")
    lang = lang_of(a.employee.language)
    return Response({"ok": True, "personal": personal, "labels": index_labels(lang), "me": a.employee.token})


@api_view(["GET"])
@_public
def me(request, token):
    e = _employee(token)
    lang = lang_of(request.GET.get("lang") or e.language)
    asg = e.assignments.select_related("cycle").order_by("cycle__number")
    open_a = next((a for a in asg if not a.completed_at and a.cycle.status == "open" and a.cycle.closes_at > timezone.now()), None)
    helps = HelpRequest.objects.filter(organization=e.organization, owner_key=owner_key(e)).order_by("-created_at")[:20]
    s = settings_for(e.organization)
    return Response({
        "language": lang, "default_language": lang_of(e.language), "org": e.organization.name, "name": e.full_name, "team": e.team.name if e.team_id else "",
        "position": e.position, "hired_at": e.hired_at, "enabled": s.enabled,
        "open_survey": open_a.token if open_a else None, "open_closes_at": open_a.cycle.closes_at if open_a else None,
        "open_adaptation": next((c.token for c in e.adaptation_checks.filter(completed_at__isnull=True) if adapt_mod.status(c) == "sent"), None),
        "history": [{"cycle": a.cycle.number, "date": a.cycle.starts_at.date().isoformat(), "indices": a.personal} for a in asg if a.completed_at],
        "labels": {k: v[lang] for k, v in INDICES.items() if v["scope"] == "personal"},
        "help": [{"id": h.pk, "topic": HELP_TOPICS.get(h.topic, {}).get(lang, h.topic), "mode": h.mode, "status": h.status,
                  "recipient": HELP_RECIPIENTS.get(h.recipient, {}).get(lang, ""), "reply": h.reply, "created_at": h.created_at} for h in helps],
        "help_options": survey("A", lang)["help"], "has_manager": bool(e.team and e.team.manager_id),
        "privacy": _privacy(e.organization, lang), "emergency": EMERGENCY[lang], "emergency_note": s.emergency_note,
    })


@api_view(["POST"])
@_public
def me_help(request, token):
    e = _employee(token)
    data = _help_data(request.data)
    if not data:
        raise ValidationError({"need": ["Выберите: анонимно или со связью"]})
    h = create_help(e.organization, employee=e, data=data, anonymous=data["need"] == "anonymous")
    return Response({"ok": True, "id": h.pk}, status=201)


ADAPT_NOTE = {
    "ru": "Этот опрос не анонимный: ответы увидят HR и ваш руководитель. Он нужен, чтобы вовремя помочь вам освоиться — "
          "не для оценки вашей работы.",
    "en": "This check-in is not anonymous: HR and your manager will see the answers. It exists to help you settle in — "
          "not to assess your work.",
    "id": "Survei ini tidak anonim: HR dan atasan Anda akan melihat jawabannya. Tujuannya membantu Anda beradaptasi tepat waktu — "
          "bukan untuk menilai pekerjaan Anda.",
}


def _check(token) -> AdaptationCheck:
    c = AdaptationCheck.objects.select_related("employee", "employee__team", "organization").filter(token=token).first()
    if not c or not c.employee.is_active:
        raise NotFound("Ссылка недействительна")
    return c


@api_view(["GET"])
@_public
def adapt(request, token):
    c = _check(token)
    e = c.employee
    lang = lang_of(request.GET.get("lang") or e.language)
    st = adapt_mod.status(c)
    return Response({"state": st, "language": lang, "default_language": lang_of(e.language), "org": c.organization.name,
                     "name": e.full_name.split()[0], "form": adapt_mod.form(c.day, lang), "note": ADAPT_NOTE[lang], "me": e.token,
                     "has_manager": bool(e.team and e.team.manager_id)})


@api_view(["POST"])
@_public
def adapt_submit(request, token):
    c = _check(token)
    st = adapt_mod.status(c)
    if st == "done":
        raise ValidationError({"detail": "Вы уже прошли этот опрос. Спасибо!", "code": "done"})
    if st == "expired":
        raise ValidationError({"detail": "Срок опроса прошёл.", "code": "closed"})
    raw = request.data.get("answers") or {}
    answers = {}
    for code, _ru, _en, sk in adapt_mod.STAGES[c.day][2]:
        v = raw.get(code, "__missing__")
        if v is None and sk:
            answers[code] = None
            continue
        try:
            v = int(v)
        except (TypeError, ValueError):
            raise ValidationError({"answers": [f"Нет ответа на вопрос {code}"]})
        if not 1 <= v <= 5:
            raise ValidationError({"answers": [f"Неверный ответ на {code}"]})
        answers[code] = v
    contact = request.data.get("contact") if request.data.get("contact") in adapt_mod.CONTACT else "none"
    c.answers, c.comment, c.contact = answers, str(request.data.get("comment") or "")[:1500], contact
    c.score, c.low = adapt_mod.score(c.day, answers)
    c.completed_at = timezone.now()
    c.save()
    if contact != "none":
        create_help(c.organization, employee=c.employee, data={"topic": "adaptation", "recipient": contact, "urgency": "3days",
                                                               "comment": c.comment}, anonymous=False)
    from .notify import adaptation_done

    adaptation_done(c)
    return Response({"ok": True, "me": c.employee.token})
