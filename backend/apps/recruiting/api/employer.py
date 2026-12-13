"""API кабинета работодателя."""

from django.conf import settings
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.accounts.permissions import HasOrg, PaymentRequired, require, require_operational
from apps.ai import service as ai
from apps.ai.client import AIError, is_configured
from apps.audit.service import log as audit
from apps.recruiting.models import (
    Application, Campaign, Comment, CustomQuestion, DataRequest, ExportJob, HumanDecision, Response as Resp, Role, TeamRun,
)
from apps.recruiting.services import export as export_service
from apps.recruiting.services import scoring, team as team_service
from apps.recruiting.services.insights import COMP_LABELS, lang_index, trait_labels
from apps.recruiting.services import catalog
from apps.recruiting.services.questions import question_payload
from apps.recruiting.tasks import anonymize_candidate, close_campaign, enqueue, maybe_maintenance, process_application, rescore

from .serializers import CampaignSerializer, QuestionSerializer, RoleSerializer


def _campaign(request, pk) -> Campaign:
    c = Campaign.objects.filter(organization=request.org, pk=pk).prefetch_related("roles", "questions").first()
    if not c:
        raise NotFound("Кампания не найдена")
    return c


def _app(request, pk) -> Application:
    a = Application.objects.select_related("candidate", "campaign", "recommended_role").filter(campaign__organization=request.org, pk=pk).first()
    if not a:
        raise NotFound("Кандидат не найден")
    return a


def _bump_version(campaign: Campaign, request, what: str, rescore_all=False):
    if campaign.status == Campaign.Status.DRAFT:
        return
    Campaign.objects.filter(pk=campaign.pk).update(version=F("version") + 1)
    campaign.refresh_from_db(fields=["version"])
    audit("campaign.version", organization=campaign.organization, user=request.user, obj=campaign, data={"version": campaign.version, "change": what}, request=request)
    if rescore_all:
        for app in campaign.applications.filter(status=Application.Status.SUBMITTED, credit_state__in=["charged", "free", "legacy"]):
            rescore(app)


# ---------------- кампании ----------------

@api_view(["GET", "POST"])
@permission_classes([HasOrg])
def campaigns(request):
    maybe_maintenance()
    if request.method == "GET":
        qs = Campaign.objects.filter(organization=request.org).prefetch_related("roles", "questions")
        if request.GET.get("status"):
            qs = qs.filter(status=request.GET["status"])
        if request.GET.get("kind"):
            qs = qs.filter(kind=request.GET["kind"])
        return Response(CampaignSerializer(qs, many=True).data)
    require(request, "edit_campaigns")
    s = CampaignSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    with transaction.atomic():
        c = s.save(organization=request.org, created_by=request.user)
        roles = request.data.get("roles") or []
        if c.kind != Campaign.Kind.POOL and not roles:
            roles = [{"title": c.title}]
        for i, r in enumerate(roles):
            rs = RoleSerializer(data={**r, "order": i})
            rs.is_valid(raise_exception=True)
            rs.save(campaign=c)
        apply_catalog_changes(c, request.data.get("catalog_changes") or {})
        _initial_budget(c, request)
        audit("campaign.created", organization=request.org, user=request.user, obj=c, data={"title": c.title, "kind": c.kind}, request=request)
    return Response(CampaignSerializer(_campaign(request, c.pk)).data, status=201)


def _initial_budget(c, request):
    """Лимит анализов задаёт клиент при создании; если не указал — предлагаемое значение (на бесплатном старте — все анкеты)."""
    from apps.billing import service as billing

    raw = request.data.get("budget_limit")
    try:
        want = int(raw) if raw not in (None, "") else billing.suggested_limit(c.organization)
    except (TypeError, ValueError):
        raise ValidationError({"budget_limit": ["Укажите целое число"]})
    try:
        billing.set_budget(c, max(0, want), auto_renew=bool(request.data.get("budget_auto_renew", False)), user=request.user)
    except billing.BillingError as e:
        raise ValidationError({"budget_limit": [e.message], "code": e.code})


@api_view(["GET", "PUT"])
@permission_classes([HasOrg])
def campaign_budget(request, pk):
    """Лимит анализов вакансии на текущий месяц (ТЗ, раздел 4)."""
    from apps.billing import service as billing

    c = _campaign(request, pk)
    if request.method == "PUT":
        require(request, "edit_campaigns")
        try:
            limit = int(request.data.get("limit"))
        except (TypeError, ValueError):
            raise ValidationError({"limit": ["Укажите целое число"]})
        try:
            before = billing.budget(c)["limit"]
            billing.set_budget(c, limit, auto_renew=request.data.get("auto_renew"), user=request.user)
        except billing.BillingError as e:
            raise ValidationError({"detail": e.message, "code": e.code})
        audit("campaign.budget", organization=request.org, user=request.user, obj=c, data={"from": before, "to": limit}, request=request)
    bal = billing.balance(request.org)
    return Response({**billing.budget(c), "org": bal.as_dict(), "suggested": billing.SUGGESTED_LIMITS})


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([HasOrg])
def campaign_detail(request, pk):
    c = _campaign(request, pk)
    if request.method == "GET":
        return Response(CampaignSerializer(c).data)
    require(request, "edit_campaigns")
    if request.method == "DELETE":
        if c.applications.exists():
            raise ValidationError({"detail": "В кампании уже есть кандидаты — её можно только завершить"})
        audit("campaign.deleted", organization=request.org, user=request.user, obj=c, data={"title": c.title}, request=request)
        c.delete()
        return Response(status=204)
    before = c.get_weights()
    s = CampaignSerializer(c, data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    c = s.save()
    changed = list(s.validated_data.keys())
    audit("campaign.updated", organization=request.org, user=request.user, obj=c, data={"fields": changed}, request=request)
    if "weights" in changed and c.get_weights() != before:
        _bump_version(c, request, "weights", rescore_all=True)
    elif any(k in changed for k in ("include_cognitive", "include_profile", "include_open")):
        _bump_version(c, request, "assessment")
    return Response(CampaignSerializer(_campaign(request, pk)).data)


@api_view(["POST"])
@permission_classes([HasOrg])
def campaign_publish(request, pk):
    require(request, "edit_campaigns")
    c = _campaign(request, pk)
    org = request.org
    from apps.accounts.views import require_verified

    require_verified(request)
    require_operational(org)
    plan = org.effective_plan()
    active = org.campaigns.filter(status=Campaign.Status.ACTIVE).exclude(pk=c.pk).count()
    if active >= plan.max_active_campaigns:
        raise PaymentRequired(f"На тарифе «{plan.name}» можно вести одновременно {plan.max_active_campaigns} активн. кампаний. Завершите одну из кампаний или смените тариф.")
    if c.kind != Campaign.Kind.POOL and not c.roles.exists():
        raise ValidationError({"detail": "Добавьте хотя бы одну роль"})
    unconfirmed = [r.title for r in c.roles.all() if not r.criteria_confirmed]
    if unconfirmed:
        raise ValidationError({"detail": "Подтвердите критерии и веса для ролей: " + ", ".join(unconfirmed), "code": "criteria_unconfirmed"})
    c.status = Campaign.Status.ACTIVE
    c.published_at = c.published_at or timezone.now()
    c.closed_at = None
    c.save()
    audit("campaign.published", organization=org, user=request.user, obj=c, request=request)
    return Response(CampaignSerializer(c).data)


@api_view(["POST"])
@permission_classes([HasOrg])
def campaign_close(request, pk):
    require(request, "edit_campaigns")
    c = _campaign(request, pk)
    if c.status != Campaign.Status.ACTIVE:
        raise ValidationError({"detail": "Кампания не активна"})
    close_campaign(c, user=request.user, reason="manual")
    return Response(CampaignSerializer(_campaign(request, pk)).data)


@api_view(["POST"])
@permission_classes([HasOrg])
def campaign_duplicate(request, pk):
    require(request, "edit_campaigns")
    src = _campaign(request, pk)
    with transaction.atomic():
        roles = list(src.roles.all())
        qs = list(src.questions.all())
        src.pk = None
        src.title = f"{src.title} (копия)"
        src.status = Campaign.Status.DRAFT
        src.public_token = Campaign._meta.get_field("public_token").default()
        src.version = 1
        src.published_at = src.closed_at = None
        src.created_by = request.user
        src.save()
        role_map = {}
        for r in roles:
            old = r.pk
            r.pk = None
            r.campaign = src
            r.save()
            role_map[old] = r
        for q in qs:
            q.pk = None
            q.campaign = src
            q.role = role_map.get(q.role_id) if q.role_id else None
            q.save()
    audit("campaign.duplicated", organization=request.org, user=request.user, obj=src, request=request)
    return Response(CampaignSerializer(_campaign(request, src.pk)).data, status=201)


# ---------------- роли и вопросы ----------------

@api_view(["POST"])
@permission_classes([HasOrg])
def role_create(request, pk):
    require(request, "edit_campaigns")
    c = _campaign(request, pk)
    if c.kind == Campaign.Kind.SINGLE and c.roles.count() >= 1:
        raise ValidationError({"detail": "В кампании «Один сотрудник» только одна роль"})
    s = RoleSerializer(data={**request.data, "order": c.roles.count()})
    s.is_valid(raise_exception=True)
    r = s.save(campaign=c)
    audit("role.created", organization=request.org, user=request.user, obj=r, data={"campaign": c.pk, "title": r.title}, request=request)
    _bump_version(c, request, "roles", rescore_all=True)
    return Response(RoleSerializer(r).data, status=201)


@api_view(["PATCH", "DELETE"])
@permission_classes([HasOrg])
def role_detail(request, pk):
    require(request, "edit_campaigns")
    r = get_object_or_404(Role, pk=pk, campaign__organization=request.org)
    c = r.campaign
    if request.method == "DELETE":
        if c.roles.count() <= 1 and c.kind != Campaign.Kind.POOL:
            raise ValidationError({"detail": "Должна остаться хотя бы одна роль"})
        audit("role.deleted", organization=request.org, user=request.user, obj=r, data={"title": r.title}, request=request)
        r.delete()
        _bump_version(c, request, "roles", rescore_all=True)
        return Response(status=204)
    data = dict(request.data)
    criteria_keys = {"required_skills", "nice_skills", "criteria", "profile_targets"}
    if criteria_keys & set(data) and "criteria_confirmed" not in data:
        data["criteria_confirmed"] = False  # изменили критерии — нужно подтвердить заново
    s = RoleSerializer(r, data=data, partial=True)
    s.is_valid(raise_exception=True)
    r = s.save()
    audit("role.updated", organization=request.org, user=request.user, obj=r, data={"fields": list(data.keys())}, request=request)
    if criteria_keys & set(data) or "criteria_confirmed" in data:
        _bump_version(c, request, "criteria", rescore_all=True)
    return Response(RoleSerializer(r).data)


@api_view(["POST"])
@permission_classes([HasOrg])
def question_create(request, pk):
    require(request, "edit_campaigns")
    c = _campaign(request, pk)
    s = QuestionSerializer(data={**request.data, "order": c.questions.count()})
    s.is_valid(raise_exception=True)
    role = s.validated_data.get("role")
    if role and role.campaign_id != c.pk:
        raise ValidationError({"role": ["Роль из другой кампании"]})
    q = s.save(campaign=c)
    audit("question.created", organization=request.org, user=request.user, obj=q, data={"campaign": c.pk}, request=request)
    _bump_version(c, request, "questions")
    return Response(QuestionSerializer(q).data, status=201)


@api_view(["PATCH", "DELETE"])
@permission_classes([HasOrg])
def question_detail(request, pk):
    require(request, "edit_campaigns")
    q = get_object_or_404(CustomQuestion, pk=pk, campaign__organization=request.org)
    c = q.campaign
    if request.method == "DELETE":
        if Resp.objects.filter(qid=f"cq:{q.pk}", session__application__campaign=c).exists():
            raise ValidationError({"detail": "На этот вопрос уже отвечали кандидаты — удалить его нельзя"})
        q.delete()
        _bump_version(c, request, "questions")
        return Response(status=204)
    s = QuestionSerializer(q, data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    q = s.save()
    _bump_version(c, request, "questions", rescore_all=True)
    return Response(QuestionSerializer(q).data)


# ---------------- каталог вопросов по категориям ----------------

def _public_item(it: dict) -> dict:
    return {k: v for k, v in it.items() if k != "text_alt"} | {"options": [{"text": o["text"], "score": o["score"]} for o in it["options"]]}


def _catalog_payload(c: Campaign) -> dict:
    from apps.recruiting.bank import v1 as bank

    all_items = catalog.items(c)
    cats = []
    for key in catalog.CATEGORIES:
        cats.append({
            "key": key,
            "enabled": catalog.category_enabled(c, key),
            "types": catalog.CATEGORY_TYPES[key],
            "items": [_public_item(i) for i in all_items if i["category"] == key],
        })
    return {
        "categories": cats,
        "warnings": catalog.warnings(c, all_items),
        "per_attempt": {"cognitive": bank.COGNITIVE_PER_ATTEMPT, "sjt": bank.SJT_PER_ATTEMPT},
        "editable_after_answers": c.applications.exists(),
    }


def _item_error(e: catalog.ItemError):
    raise ValidationError({e.field: [e.message], "detail": e.message})


def _catalog_changed(c: Campaign, request, what: str):
    audit("campaign.questions", organization=c.organization, user=request.user, obj=c, data={"change": what}, request=request)
    _bump_version(c, request, "questions", rescore_all=True)


def _custom_from_clean(c: Campaign, category: str, cleaned: dict, role) -> dict:
    return {
        "campaign": c, "role": role, "component": catalog.CATEGORY_COMPONENT[category], "kind": cleaned["type"],
        "text": cleaned["text"], "options": cleaned["options"], "rubric": cleaned.get("rubric", ""),
        "trait": cleaned.get("trait") or "", "reverse": cleaned.get("reverse", False),
    }


def _role_of(c: Campaign, role_id):
    if not role_id:
        return None
    role = c.roles.filter(pk=role_id).first()
    if not role:
        raise ValidationError({"role": ["Роль из другой кампании"]})
    return role


def apply_catalog_changes(c: Campaign, changes: dict):
    """Изменения вопросов, сделанные в мастере до создания кампании."""
    if not isinstance(changes, dict):
        return
    base = {i["qid"]: i for i in catalog.items(c)}
    overrides = {}
    for qid, ch in (changes.get("overrides") or {}).items():
        it = base.get(qid)
        if not it or it["source"] != "bank" or not isinstance(ch, dict):
            continue
        ov = {}
        if any(k in ch for k in catalog.EDITABLE):
            try:
                ov = catalog.override_from(it, catalog.clean(it["category"], {**ch, "type": it["type"]}, it))
            except catalog.ItemError as e:
                _item_error(e)
        if ch.get("hidden"):
            ov["hidden"] = True
        if ov:
            overrides[qid] = ov
    c.bank_overrides = overrides
    c.save(update_fields=["bank_overrides"])
    for i, data in enumerate((changes.get("custom") or [])[:60]):
        if not isinstance(data, dict):
            continue
        category = data.get("category")
        try:
            cleaned = catalog.clean(category, data)
        except catalog.ItemError as e:
            _item_error(e)
        CustomQuestion.objects.create(order=i, **_custom_from_clean(c, category, cleaned, None))


@api_view(["GET"])
@permission_classes([HasOrg])
def catalog_default(request):
    lang = request.GET.get("lang") if request.GET.get("lang") in ("en", "id") else "ru"
    from apps.recruiting.bank import v1 as bank

    all_items = catalog.default_items(lang)
    return Response({
        "categories": [
            {"key": k, "types": catalog.CATEGORY_TYPES[k], "items": [_public_item(i) for i in all_items if i["category"] == k]}
            for k in catalog.CATEGORIES
        ],
        "per_attempt": {"cognitive": bank.COGNITIVE_PER_ATTEMPT, "sjt": bank.SJT_PER_ATTEMPT},
    })


@api_view(["GET", "POST"])
@permission_classes([HasOrg])
def campaign_catalog(request, pk):
    c = _campaign(request, pk)
    if request.method == "GET":
        return Response(_catalog_payload(c))
    require(request, "edit_campaigns")
    category = request.data.get("category")
    try:
        cleaned = catalog.clean(category, request.data)
    except catalog.ItemError as e:
        _item_error(e)
    role = _role_of(c, request.data.get("role")) if category == "work" else None
    CustomQuestion.objects.create(order=c.questions.count(), **_custom_from_clean(c, category, cleaned, role))
    _catalog_changed(c, request, "added")
    return Response(_catalog_payload(_campaign(request, pk)), status=201)


def _visible_sjt_after_hide(c: Campaign, qid: str) -> int:
    return len([i for i in catalog.items(c) if i["category"] == "sjt" and not i["hidden"] and i["qid"] != qid])


@api_view(["PATCH", "DELETE"])
@permission_classes([HasOrg])
def campaign_catalog_item(request, pk, qid):
    require(request, "edit_campaigns")
    c = _campaign(request, pk)
    current = catalog.item_map(c).get(qid)
    if not current:
        raise NotFound("Вопрос не найден")

    if request.method == "DELETE":
        if current["category"] == "sjt" and not current["hidden"] and _visible_sjt_after_hide(c, qid) < 3:
            raise ValidationError({"detail": "В «Рабочих ситуациях» должно остаться минимум 3 вопроса — по ним считается основная часть оценки."})
        if current["source"] == "bank":
            ov = dict((c.bank_overrides or {}).get(qid) or {})
            ov["hidden"] = True
            c.bank_overrides = {**(c.bank_overrides or {}), qid: ov}
            c.save(update_fields=["bank_overrides"])
        else:
            cq = c.questions.get(pk=current["id"])
            if Resp.objects.filter(qid=qid, session__application__campaign=c).exists():
                cq.hidden = True  # на вопрос уже отвечали — скрываем, чтобы не потерять ответы
                cq.save(update_fields=["hidden"])
            else:
                cq.delete()
        _catalog_changed(c, request, "removed")
        return Response(_catalog_payload(_campaign(request, pk)))

    # PATCH: restore=true — вернуть вопрос (и исходную формулировку для вопросов банка)
    if request.data.get("restore"):
        if current["source"] == "bank":
            ov = dict(c.bank_overrides or {})
            ov.pop(qid, None)
            c.bank_overrides = ov
            c.save(update_fields=["bank_overrides"])
        else:
            c.questions.filter(pk=current["id"]).update(hidden=False)
        _catalog_changed(c, request, "restored")
        return Response(_catalog_payload(_campaign(request, pk)))

    try:
        cleaned = catalog.clean(current["category"], {**request.data, "type": request.data.get("type") or current["type"]}, current)
    except catalog.ItemError as e:
        _item_error(e)
    if current["source"] == "bank":
        if cleaned["type"] != current["type"]:
            raise ValidationError({"type": ["Тип вопроса банка менять нельзя"]})
        original = catalog.default_items(c.language)
        orig = next(i for i in original if i["qid"] == qid)
        ov = catalog.override_from(orig, cleaned)
        if (c.bank_overrides or {}).get(qid, {}).get("hidden"):
            ov["hidden"] = True
        new = dict(c.bank_overrides or {})
        if ov:
            new[qid] = ov
        else:
            new.pop(qid, None)
        c.bank_overrides = new
        c.save(update_fields=["bank_overrides"])
    else:
        cq = c.questions.get(pk=current["id"])
        fields = _custom_from_clean(c, current["category"], cleaned, _role_of(c, request.data.get("role", current["role"])) if current["category"] == "work" else None)
        for k, v in fields.items():
            setattr(cq, k, v)
        cq.save()
    _catalog_changed(c, request, "edited")
    return Response(_catalog_payload(_campaign(request, pk)))


@api_view(["POST"])
@permission_classes([HasOrg])
def suggest_criteria(request):
    require(request, "edit_campaigns")
    title = str(request.data.get("title", ""))[:200]
    description = str(request.data.get("description", ""))[:4000]
    note = str(request.data.get("note", ""))[:4000]
    lang = request.data.get("language", "ru")
    org = request.org
    if not (org.ai_enabled and org.effective_plan().ai_enabled and is_configured()):
        return Response({"available": False, "flagged": ai.find_discriminatory(" ".join([title, description, note]))})
    try:
        data = ai.suggest_criteria(title, description, note, lang)
    except AIError as e:
        return Response({"available": False, "error": str(e)[:200], "flagged": ai.find_discriminatory(" ".join([title, description, note]))})
    audit("ai.suggest_criteria", organization=org, user=request.user, data={"title": title}, request=request)
    return Response(data)


# ---------------- кандидаты кампании ----------------

def _row(a: Application, role_id: str | None):
    rs = (a.role_scores or {}).get(role_id) if role_id else None
    if rs is None and a.recommended_role_id:
        rs = (a.role_scores or {}).get(str(a.recommended_role_id))
    last = next(iter(a.decisions.all()), None)
    skills = (rs or {}).get("skills") or {}
    req_total = len(skills.get("matched_required", [])) + len(skills.get("missing_required", []))
    return {
        "id": a.pk,
        "candidate": a.candidate.full_name,
        "status": a.status,
        "pipeline": a.pipeline,
        "started_at": a.started_at,
        "submitted_at": a.submitted_at,
        "recommended_role": a.recommended_role.title if a.recommended_role else None,
        "recommended_role_id": a.recommended_role_id,
        "fit": (rs or {}).get("fit"),
        "low": (rs or {}).get("low"),
        "high": (rs or {}).get("high"),
        "confidence": (rs or {}).get("confidence"),
        "insufficient": (rs or {}).get("insufficient", True),
        "components": {k: v.get("score") for k, v in ((rs or {}).get("components") or {}).items()},
        "required_met": f"{len(skills.get('matched_required', []))}/{req_total}" if req_total else None,
        "cognitive": ((a.results or {}).get("cognitive") or {}).get("score"),
        "integrity": (a.integrity or {}).get("level"),
        "cv_checks": len([c for c in (a.cv_checks or []) if c.get("severity") == "check"]),
        "decision": last.decision if last else None,
        "version": a.campaign_version,
        "ai_status": a.ai_status, "credit_state": a.credit_state,
        "anonymized": a.candidate.anonymized,
    }


@api_view(["GET"])
@permission_classes([HasOrg])
def campaign_applications(request, pk):
    c = _campaign(request, pk)
    role_id = request.GET.get("role") or (str(c.roles.first().pk) if c.roles.exists() else None)
    qs = c.applications.select_related("candidate", "recommended_role").prefetch_related("decisions")
    if request.GET.get("status"):
        qs = qs.filter(status=request.GET["status"])
    if request.GET.get("pipeline"):
        qs = qs.filter(pipeline=request.GET["pipeline"])
    if request.GET.get("q"):
        qs = qs.filter(candidate__full_name__icontains=request.GET["q"])
    if request.GET.get("integrity"):
        qs = qs.filter(integrity__level=request.GET["integrity"])
    rows = [_row(a, role_id) for a in qs]
    # сортировка только внутри выбранной роли
    rows.sort(key=lambda r: (r["status"] != "submitted", r["insufficient"], -(r["fit"] or -1)))
    return Response({"role": role_id, "results": rows})


@api_view(["GET"])
@permission_classes([HasOrg])
def campaign_stats(request, pk):
    c = _campaign(request, pk)
    apps = c.applications.all()
    submitted = apps.filter(status="submitted")
    durations = [(a.submitted_at - a.started_at).total_seconds() / 60 for a in submitted.only("started_at", "submitted_at") if a.submitted_at]
    pipeline = dict(apps.values_list("pipeline").annotate(n=Count("id")))
    integrity = {}
    for a in submitted.only("integrity"):
        lvl = (a.integrity or {}).get("level", "low")
        integrity[lvl] = integrity.get(lvl, 0) + 1
    roles = []
    for r in c.roles.all():
        fits = [((a.role_scores or {}).get(str(r.pk)) or {}) for a in submitted.only("role_scores")]
        ok = [f["fit"] for f in fits if f.get("fit") is not None and not f.get("insufficient")]
        roles.append({"id": r.pk, "title": r.title, "seats": r.seats, "eligible": len(ok), "top_fit": max(ok) if ok else None,
                      "strong": len([x for x in ok if x >= 70])})
    return Response({
        "started": apps.count(),
        "submitted": submitted.count(),
        "in_progress": apps.filter(status="in_progress").count(),
        "avg_minutes": round(sum(durations) / len(durations), 1) if durations else None,
        "pipeline": pipeline,
        "integrity": integrity,
        "roles": roles,
        "link": f"{settings.APP_URL}/c/{c.public_token}",
    })


@api_view(["GET", "POST"])
@permission_classes([HasOrg])
def campaign_team(request, pk):
    c = _campaign(request, pk)
    data = team_service.build(c)
    if request.method == "POST":
        require(request, "decide")
        TeamRun.objects.create(campaign=c, variants=data["variants"], created_by=request.user)
        audit("team.saved", organization=request.org, user=request.user, obj=c, request=request)
    return Response(data)


@api_view(["POST"])
@permission_classes([HasOrg])
def campaign_export(request, pk):
    require(request, "export")
    c = _campaign(request, pk)
    emails = request.data.get("emails") or []
    if isinstance(emails, str):
        emails = [e.strip() for e in emails.split(",") if e.strip()]
    from rest_framework import serializers as drf_s

    for e in emails:
        drf_s.EmailField().run_validation(e)
    job = export_service.create_export(c, user=request.user, emails=emails)
    audit("campaign.exported", organization=request.org, user=request.user, obj=c, data={"emails": emails, "export": job.pk}, request=request)
    return Response({"url": export_service.download_url(job), "expires_at": job.expires_at, "sent_to": emails})


@api_view(["GET"])
@permission_classes([AllowAny])
def export_download(request, token):
    job = ExportJob.objects.filter(token=token).select_related("campaign").first()
    if not job or not job.is_valid:
        raise Http404("Ссылка недействительна или устарела")
    ExportJob.objects.filter(pk=job.pk).update(downloads=F("downloads") + 1)
    audit("export.downloaded", organization=job.campaign.organization, obj=job.campaign, actor="link", data={"export": job.pk}, request=request)
    return FileResponse(job.file.open("rb"), as_attachment=True, filename=job.file.name.rsplit("/", 1)[-1])


# ---------------- карточка кандидата ----------------

def _answers(app: Application, lang: str):
    session = app.sessions.filter(status="submitted").first()
    if not session:
        return []
    items = catalog.item_map(app.campaign)
    out = []
    for r in Resp.objects.filter(session=session):
        try:
            p = question_payload(r.qid, lang, app.campaign, session.seed, items)
        except Exception:
            continue
        it = items[r.qid]
        item = {"qid": r.qid, "section": p["section"], "type": p["type"], "text": p.get("text"), "time_ms": r.time_ms, "own": it["source"] == "custom" or it["edited"]}
        if p["type"] == "open":
            item.update(answer=r.value, ai_score=r.ai_score or None, manual_score=r.manual_score, rubric=it.get("rubric") or "")
        elif p["type"] in {"choice", "likert"}:
            labels = {o["value"]: o["label"] for o in p["options"]}
            item["answer"] = labels.get(r.value, r.value)
            if p["type"] == "choice":
                sc = catalog.option_score(it, r.value)
                if it["category"] == "cognitive":
                    item["correct"] = bool(sc and sc[1] > 0 and sc[0] == sc[1])
                elif sc and it["category"] in ("sjt", "work", "motivation"):
                    item["score"], item["max"] = sc
        out.append(item)
    return out


@api_view(["GET"])
@permission_classes([HasOrg])
def application_detail(request, pk):
    a = _app(request, pk)
    m = request.membership
    from apps.accounts.permissions import CAPS

    psy = m.role in CAPS["view_psychometrics"]
    lang = request.user.language
    roles = list(a.campaign.roles.all())
    data = {
        "id": a.pk,
        "campaign": {"id": a.campaign_id, "title": a.campaign.title, "kind": a.campaign.kind, "version": a.campaign.version},
        "candidate": {
            "id": a.candidate_id, "full_name": a.candidate.full_name, "phone": a.candidate.phone, "email": a.candidate.email,
            "telegram": a.candidate.telegram, "no_telegram": a.candidate.no_telegram, "instagram": a.candidate.instagram,
            "no_instagram": a.candidate.no_instagram, "language": a.candidate.language, "in_pool": a.candidate.in_pool,
            "anonymized": a.candidate.anonymized,
        },
        "status": a.status, "pipeline": a.pipeline, "started_at": a.started_at, "submitted_at": a.submitted_at,
        "campaign_version": a.campaign_version, "scoring_version": a.scoring_version, "scored_at": a.scored_at, "ai_status": a.ai_status, "credit_state": a.credit_state,
        "roles": [{"id": r.pk, "title": r.title, "score": (a.role_scores or {}).get(str(r.pk))} for r in roles],
        "recommended_role_id": a.recommended_role_id,
        "component_labels": {k: v[lang_index(lang)] for k, v in COMP_LABELS.items()},
        "insights": a.ai_insights,
        "cv": {"filename": a.cv_filename, "has_file": bool(a.cv_file), "data": a.cv_data, "checks": a.cv_checks,
               "employment_checks": a.employment_checks, "text_preview": (a.cv_text or "")[:6000]},
        "integrity": a.integrity,
        "decisions": [{"id": d.pk, "decision": d.decision, "role": d.role.title if d.role else None, "reason": d.reason,
                       "user": str(d.user) if d.user else None, "at": d.created_at} for d in a.decisions.select_related("user", "role")],
        "comments": [{"id": c.pk, "text": c.text, "user": str(c.user) if c.user else None, "at": c.created_at} for c in a.comments.select_related("user")],
        "consents": [{"kind": c.kind, "accepted": c.accepted, "version": c.text_version, "language": c.language, "at": c.created_at}
                     for c in a.candidate.consents.all()],
        "attempts": [{"attempt": s.attempt, "status": s.status, "started_at": s.started_at, "submitted_at": s.submitted_at,
                      "annul_reason": s.annul_reason} for s in a.sessions.all()],
        "data_requests": [{"id": r.pk, "kind": r.kind, "status": r.status, "message": r.message, "at": r.created_at} for r in a.data_requests.all()],
        "can_view_psychometrics": psy,
        "employee_id": a.employees.values_list("pk", flat=True).first(),
    }
    if psy:
        data["profile"] = a.profile
        data["trait_labels"] = trait_labels(lang)
        data["results"] = a.results
        data["answers"] = _answers(a, a.candidate.language)
    audit("application.viewed", organization=request.org, user=request.user, obj=a, request=request)
    return Response(data)


PIPELINE_BY_DECISION = {
    "advance": Application.Pipeline.REVIEW, "shortlist": Application.Pipeline.SHORTLIST, "interview": Application.Pipeline.INTERVIEW,
    "offer": Application.Pipeline.OFFER, "hire": Application.Pipeline.HIRED, "reject": Application.Pipeline.REJECTED,
}


@api_view(["POST"])
@permission_classes([HasOrg])
def application_decision(request, pk):
    require(request, "decide")
    a = _app(request, pk)
    decision = request.data.get("decision")
    if decision not in HumanDecision.Decision.values:
        raise ValidationError({"decision": ["Неизвестное решение"]})
    reason = str(request.data.get("reason", "")).strip()
    if decision in {"reject", "override"} and len(reason) < 5:
        raise ValidationError({"reason": ["Укажите причину (обязательно для отказа и несогласия с рекомендацией)"]})
    role = None
    if request.data.get("role_id"):
        role = get_object_or_404(Role, pk=request.data["role_id"], campaign=a.campaign)
    snap_role = str(a.recommended_role_id) if a.recommended_role_id else None
    d = HumanDecision.objects.create(
        application=a, role=role, decision=decision, reason=reason, user=request.user,
        ai_snapshot={"recommended_role": snap_role, "score": (a.role_scores or {}).get(snap_role, {}).get("fit") if snap_role else None,
                     "integrity": (a.integrity or {}).get("level"), "scoring_version": a.scoring_version},
    )
    if decision in PIPELINE_BY_DECISION:
        a.pipeline = PIPELINE_BY_DECISION[decision]
        a.save(update_fields=["pipeline"])
    audit(f"decision.{decision}", organization=request.org, user=request.user, obj=a, data={"reason": reason, "role": role.title if role else None}, request=request)
    notified = False
    if request.data.get("notify_candidate"):
        from apps.recruiting.services import notify

        notified = notify.candidate_decision(a, decision, str(request.data.get("message", ""))[:3000], request.user)
    return Response({"id": d.pk, "pipeline": a.pipeline, "notified": notified})


@api_view(["POST"])
@permission_classes([HasOrg])
def application_comment(request, pk):
    require(request, "comment")
    a = _app(request, pk)
    text = str(request.data.get("text", "")).strip()
    if not text:
        raise ValidationError({"text": ["Пустой комментарий"]})
    c = Comment.objects.create(application=a, user=request.user, text=text[:4000])
    audit("comment.added", organization=request.org, user=request.user, obj=a, request=request)
    return Response({"id": c.pk, "text": c.text, "user": str(request.user), "at": c.created_at}, status=201)


@api_view(["POST"])
@permission_classes([HasOrg])
def application_open_score(request, pk):
    require(request, "score_open")
    a = _app(request, pk)
    session = a.sessions.filter(status="submitted").first()
    r = Resp.objects.filter(session=session, qid=request.data.get("qid")).first() if session else None
    if not r or not isinstance(r.value, str):
        raise ValidationError({"qid": ["Открытый ответ не найден"]})
    score = request.data.get("score")
    if score is None:
        r.manual_score = None
    else:
        score = float(score)
        if not 1 <= score <= 5:
            raise ValidationError({"score": ["Оценка от 1 до 5"]})
        r.manual_score = score
    r.save(update_fields=["manual_score"])
    if a.credit_state in ("charged", "free", "legacy"):
        rescore(a)
    audit("open_answer.scored", organization=request.org, user=request.user, obj=a, data={"qid": r.qid, "score": score}, request=request)
    return Response({"ok": True})


@api_view(["POST"])
@permission_classes([HasOrg])
def application_rescore(request, pk):
    require(request, "edit_campaigns")
    a = _app(request, pk)
    if a.status != Application.Status.SUBMITTED:
        raise ValidationError({"detail": "Кандидат ещё не завершил анкету"})
    if a.credit_state not in ("charged", "free", "legacy"):
        raise ValidationError({"detail": "Анкета ещё не проанализирована: увеличьте лимит анализов вакансии", "code": "queued"})
    if request.data.get("with_ai"):
        a.ai_insights = {}
        a.save(update_fields=["ai_insights"])
        Resp.objects.filter(session__application=a).update(ai_score={})
        enqueue(process_application, a.pk)
    else:
        rescore(a)
    audit("application.rescored", organization=request.org, user=request.user, obj=a, request=request)
    return Response({"ok": True})


@api_view(["POST"])
@permission_classes([HasOrg])
def application_employment_check(request, pk):
    require(request, "decide")
    a = _app(request, pk)
    idx = str(request.data.get("index"))
    status_ = request.data.get("status")
    if status_ not in {"verified", "not_found", "unknown"}:
        raise ValidationError({"status": ["verified | not_found | unknown"]})
    checks = dict(a.employment_checks or {})
    checks[idx] = {"status": status_, "note": str(request.data.get("note", ""))[:500], "source": str(request.data.get("source", ""))[:300],
                   "by": str(request.user), "at": timezone.now().isoformat()}
    a.employment_checks = checks
    a.save(update_fields=["employment_checks"])
    audit("cv.employment_checked", organization=request.org, user=request.user, obj=a, data=checks[idx], request=request)
    return Response(checks)


@api_view(["POST"])
@permission_classes([HasOrg])
def application_allow_retry(request, pk):
    require(request, "edit_campaigns")
    a = _app(request, pk)
    s = a.sessions.first()
    if not s:
        raise ValidationError({"detail": "Попыток нет"})
    s.retry_allowed = True
    s.save(update_fields=["retry_allowed"])
    audit("attempt.retry_allowed", organization=request.org, user=request.user, obj=a, request=request)
    return Response({"ok": True})


@api_view(["POST"])
@permission_classes([HasOrg])
def application_anonymize(request, pk):
    require(request, "delete_candidate_data")
    a = _app(request, pk)
    anonymize_candidate(a.candidate, user=request.user, reason=str(request.data.get("reason", "request"))[:200])
    DataRequest.objects.filter(application__candidate=a.candidate, kind="deletion", status="open").update(
        status="done", resolved_by=request.user, resolved_at=timezone.now())
    return Response({"ok": True})


@api_view(["GET"])
@permission_classes([HasOrg])
def application_cv(request, pk):
    a = _app(request, pk)
    if not a.cv_file:
        raise Http404()
    audit("cv.downloaded", organization=request.org, user=request.user, obj=a, request=request)
    return FileResponse(a.cv_file.open("rb"), as_attachment=True, filename=a.cv_filename or "cv")


# ---------------- кадровый резерв ----------------

@api_view(["GET"])
@permission_classes([HasOrg])
def pool(request):
    org = request.org
    role = None
    if request.GET.get("role"):
        role = get_object_or_404(Role, pk=request.GET["role"], campaign__organization=org)
    apps = Application.objects.filter(campaign__organization=org, status="submitted", candidate__anonymized=False).filter(
        Q(campaign__kind=Campaign.Kind.POOL) | Q(candidate__in_pool=True)
    ).select_related("candidate", "campaign").order_by("-submitted_at")
    seen, rows = set(), []
    for a in apps:
        if a.candidate_id in seen:
            continue
        seen.add(a.candidate_id)
        row = {"id": a.pk, "candidate": a.candidate.full_name, "campaign": a.campaign.title, "submitted_at": a.submitted_at,
               "in_pool": a.candidate.in_pool, "future_offers": a.candidate.future_offers,
               "cognitive": ((a.results or {}).get("cognitive") or {}).get("score"),
               "interview": ((a.results or {}).get("interview") or {}).get("score"),
               "stale": (timezone.now() - a.submitted_at).days > 180 if a.submitted_at else False}
        if role:
            rf = scoring.fit_for_role(a, role)
            row.update(fit=rf["fit"], low=rf["low"], high=rf["high"], confidence=rf["confidence"], insufficient=rf["insufficient"])
        rows.append(row)
    if role:
        rows.sort(key=lambda r: (r["insufficient"], -(r["fit"] or -1)))
    roles = [{"id": r.pk, "title": r.title, "campaign": r.campaign.title} for r in Role.objects.filter(campaign__organization=org).select_related("campaign").exclude(campaign__kind=Campaign.Kind.POOL)]
    return Response({"results": rows, "roles": roles})


# ---------------- дашборд и запросы кандидатов ----------------

@api_view(["GET"])
@permission_classes([HasOrg])
def dashboard(request):
    maybe_maintenance()
    org = request.org
    camps = Campaign.objects.filter(organization=org)
    apps = Application.objects.filter(campaign__organization=org)
    submitted = apps.filter(status="submitted")
    active = []
    for c in camps.filter(status="active").prefetch_related("roles"):
        ca = c.applications.all()
        roles = []
        for r in c.roles.all():
            best = None
            for a in ca.filter(status="submitted").select_related("candidate").only("id", "role_scores", "candidate__full_name"):
                rs = (a.role_scores or {}).get(str(r.pk)) or {}
                if rs.get("fit") is not None and not rs.get("insufficient") and (best is None or rs["fit"] > best["fit"]):
                    best = {"application_id": a.pk, "candidate": a.candidate.full_name, "fit": rs["fit"]}
            filled = ca.filter(pipeline__in=["offer", "hired"], decisions__role=r).distinct().count()
            roles.append({"id": r.pk, "title": r.title, "seats": r.seats, "best": best, "filled": filled})
        active.append({"id": c.pk, "title": c.title, "kind": c.kind, "deadline": c.deadline, "started": ca.count(),
                       "submitted": ca.filter(status="submitted").count(), "roles": roles})
    durations = [(a.submitted_at - a.started_at).total_seconds() / 60 for a in submitted.only("started_at", "submitted_at")[:500] if a.submitted_at]
    return Response({
        "campaigns": {"active": camps.filter(status="active").count(), "draft": camps.filter(status="draft").count(), "closed": camps.filter(status="closed").count()},
        "candidates": {"started": apps.count(), "submitted": submitted.count(), "review": submitted.filter(pipeline__in=["new", "review"]).count(),
                       "integrity_review": submitted.filter(integrity__level__in=["review", "high"]).count()},
        "conversion": round(submitted.count() / apps.count() * 100) if apps.count() else None,
        "avg_minutes": round(sum(durations) / len(durations), 1) if durations else None,
        "active": active,
        "open_requests": DataRequest.objects.filter(organization=org, status="open").count(),
        "ai_failed": submitted.filter(ai_status="failed").count(),
    })


@api_view(["GET"])
@permission_classes([HasOrg])
def data_requests(request):
    require(request, "data_requests")
    qs = DataRequest.objects.filter(organization=request.org).select_related("application", "resolved_by")
    return Response([{"id": r.pk, "kind": r.kind, "status": r.status, "candidate": r.candidate_name, "contact": r.contact, "message": r.message,
                      "response": r.response, "application_id": r.application_id, "at": r.created_at, "resolved_at": r.resolved_at,
                      "resolved_by": str(r.resolved_by) if r.resolved_by else None} for r in qs])


@api_view(["PATCH"])
@permission_classes([HasOrg])
def data_request_detail(request, pk):
    require(request, "data_requests")
    r = get_object_or_404(DataRequest, pk=pk, organization=request.org)
    st = request.data.get("status")
    if st not in DataRequest.Status.values:
        raise ValidationError({"status": ["Неизвестный статус"]})
    r.status = st
    r.response = str(request.data.get("response", r.response))[:2000]
    if st != "open":
        r.resolved_by, r.resolved_at = request.user, timezone.now()
    r.save()
    audit("data_request.updated", organization=request.org, user=request.user, obj=r, data={"status": st}, request=request)
    return Response({"ok": True})


@api_view(["GET"])
@permission_classes([HasOrg])
def campaign_report(request, pk):
    """Воронка кампании по этапам (хранимая функция fn_campaign_report в PostgreSQL)."""
    from apps.recruiting import db_functions

    c = _campaign(request, pk)
    source, rows = db_functions.campaign_report(c.pk)
    return Response({"campaign": c.pk, "source": source, "rows": rows})
