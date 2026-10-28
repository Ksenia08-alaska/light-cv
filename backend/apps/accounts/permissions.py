from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import BasePermission

from .models import Membership

R = Membership.Role
ALL = set(R.values)

CAPS = {
    "manage_org": {R.OWNER, R.ADMIN},
    "manage_team": {R.OWNER, R.ADMIN},
    "edit_campaigns": {R.OWNER, R.ADMIN, R.RECRUITER},
    "view_candidates": ALL,
    "view_psychometrics": {R.OWNER, R.ADMIN, R.RECRUITER, R.HIRING_MANAGER, R.PSYCHOLOGIST, R.AUDITOR},
    "decide": {R.OWNER, R.ADMIN, R.RECRUITER, R.HIRING_MANAGER},
    "comment": ALL - {R.AUDITOR},
    "score_open": {R.OWNER, R.ADMIN, R.RECRUITER, R.PSYCHOLOGIST},
    "export": {R.OWNER, R.ADMIN, R.RECRUITER, R.AUDITOR},
    "view_audit": {R.OWNER, R.ADMIN, R.AUDITOR},
    "data_requests": {R.OWNER, R.ADMIN, R.RECRUITER, R.AUDITOR},
    "delete_candidate_data": {R.OWNER, R.ADMIN},
    # «Пульс команды»: руководители видят только свои команды, HR (владелец, администратор, психолог) — все
    "health_view": {R.OWNER, R.ADMIN, R.HIRING_MANAGER, R.PSYCHOLOGIST},
}


class PaymentRequired(APIException):
    status_code = 402
    default_detail = "Доступ ограничен тарифом"
    default_code = "plan_limit"


def get_membership(user):
    if not user or not user.is_authenticated:
        return None
    cached = getattr(user, "_lcv_membership", None)
    if cached is not None:
        return cached
    m = Membership.objects.select_related("organization", "organization__plan").filter(user=user, is_active=True).first()
    user._lcv_membership = m
    return m


def caps_for(membership) -> list[str]:
    if not membership:
        return []
    return sorted(k for k, roles in CAPS.items() if membership.role in roles)


class HasOrg(BasePermission):
    """Пользователь состоит в активной организации, и она не заблокирована."""

    message = "Нет доступа к организации"

    def has_permission(self, request, view):
        m = get_membership(request.user)
        if not m:
            return False
        if m.organization.status == "suspended":
            raise PermissionDenied("Доступ организации приостановлен. Свяжитесь с поддержкой Light CV.")
        request.membership = m
        request.org = m.organization
        need = getattr(view, "required_cap", None)
        if isinstance(need, dict):
            need = need.get(request.method, need.get("*"))
        if need and m.role not in CAPS[need]:
            raise PermissionDenied("Недостаточно прав для этого действия")
        return True


def require(request, cap: str):
    m = getattr(request, "membership", None) or get_membership(request.user)
    if not m or m.role not in CAPS[cap]:
        raise PermissionDenied("Недостаточно прав для этого действия")


def require_operational(org):
    if not org.can_operate:
        state = org.access_state
        msg = {
            "trial_expired": "Пробный период закончился. Чтобы продолжить, свяжитесь с нами для подключения тарифа.",
            "paid_expired": "Срок оплаты тарифа истёк. Продлите доступ, чтобы запускать кампании.",
            "suspended": "Доступ приостановлен.",
            "no_credits": "Анкеты закончились. Пополните пакет анкет, чтобы принимать новых кандидатов.",
        }.get(state, "Доступ ограничен")
        raise PaymentRequired(msg)
