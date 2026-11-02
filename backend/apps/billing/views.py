from __future__ import annotations

from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.accounts.models import Plan
from apps.accounts.permissions import HasOrg, require
from apps.audit.service import log as audit

from . import service
from .models import CreditEntry, CreditRequest


def plan_row(p: Plan) -> dict:
    return {"code": p.code, "name": p.name, "credits_per_month": p.credits_per_month, "vacancies": p.max_active_campaigns,
            "users": p.max_users, "price_month": p.price_month_cents / 100, "price_year": p.price_year_cents / 100,
            "is_trial": p.is_trial}


@api_view(["GET"])
@permission_classes([AllowAny])
def plans(request):
    """Тарифы с месячными и годовыми ценами (USD) и пакеты докупки."""
    rows = [plan_row(p) for p in Plan.objects.filter(is_public=True, is_trial=False).order_by("sort", "price_month_cents")]
    return Response({"plans": rows, "topups": [{"credits": k, "price": v / 100} for k, v in service.TOPUPS.items()], "currency": "USD"})


def billing_payload(org) -> dict:
    bal = service.balance(org)
    start, end, sub = service.period(org)
    plan = org.effective_plan()
    now = timezone.now()
    return {
        "balance": bal.as_dict(),
        "plan": plan_row(plan),
        "subscription": {"cycle": sub.cycle, "started_at": sub.started_at, "paid_until": sub.paid_until, "status": sub.status} if sub else None,
        "renews_soon": bool(end and (end - now).days < 3),
        "is_free": not sub,
    }


@api_view(["GET"])
@permission_classes([HasOrg])
def balance(request):
    return Response(billing_payload(request.org))


@api_view(["GET"])
@permission_classes([HasOrg])
def ledger(request):
    rows = CreditEntry.objects.filter(organization=request.org).exclude(kind__in=["reserve", "release"]).select_related(
        "grant", "campaign", "application__candidate")[:200]
    return Response([{
        "id": e.pk, "kind": e.kind, "delta": e.delta, "created_at": e.created_at, "note": e.note,
        "source": e.grant.get_source_display() if e.grant else "", "expires_at": e.grant.expires_at if e.grant else None,
        "campaign": e.campaign.title if e.campaign else "",
        "candidate": e.application.candidate.full_name if e.application and e.application.candidate_id else "",
    } for e in rows])


@api_view(["POST"])
@permission_classes([HasOrg])
def request_payment(request):
    """Заявка на тариф или докупку. Оплата пока вручную — заявку получает команда Light CV."""
    require(request, "manage_org")
    kind = request.data.get("kind")
    if kind == "plan":
        code, cycle = str(request.data.get("plan", "")), str(request.data.get("cycle", "month"))
        p = Plan.objects.filter(code=code, is_public=True, is_trial=False).first()
        if not p or cycle not in ("month", "year"):
            raise ValidationError({"detail": "Выберите тариф"})
        text = f"тариф {p.name}, {'за год' if cycle == 'year' else 'помесячно'}"
        CreditRequest.objects.create(organization=request.org, user=request.user, kind="plan", plan_code=code, cycle=cycle)
    elif kind == "topup":
        n = int(request.data.get("amount") or 0)
        if n not in service.TOPUPS:
            raise ValidationError({"detail": "Выберите пакет"})
        text = f"докупка +{n} кредитов (${service.TOPUPS[n] / 100:g})"
        CreditRequest.objects.create(organization=request.org, user=request.user, kind="topup", amount=n)
    else:
        raise ValidationError({"detail": "Неизвестная заявка"})
    from apps.recruiting.services import notify

    notify.credit_request(request.org, request.user, text)
    audit("billing.requested", organization=request.org, user=request.user, data={"text": text}, request=request)
    return Response({"ok": True})
