from datetime import timedelta

from django.conf import settings
from django.contrib.auth import password_validation
from django.core import signing
from django.core.cache import cache
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import AuthenticationFailed, NotFound, PermissionDenied, Throttled, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.audit.models import AuditLog
from apps.audit.service import client_ip
from apps.audit.service import log as audit
from apps.recruiting.services import notify
from apps.recruiting.services.mail import send_mail_safe

from .models import Invitation, Membership, Organization, Plan, User
from .permissions import HasOrg, caps_for, get_membership, require
from .signup_checks import email_key, find_duplicates, is_disposable, mask_email

VERIFY_SALT = "lightcv-email-verify"


class AuthThrottle(AnonRateThrottle):
    scope = "auth"
    rate = "20/min"


def tokens_for(user):
    r = RefreshToken.for_user(user)
    return {"access": str(r.access_token), "refresh": str(r)}


def _health_enabled(org) -> bool:
    from apps.health.models import HealthSettings

    return HealthSettings.objects.filter(organization=org, enabled=True).exists()


def org_payload(org: Organization):
    plan = org.effective_plan()
    return {
        "id": org.pk,
        "name": org.name,
        "status": org.status,
        "access_state": org.access_state,
        "can_operate": org.can_operate,
        "credits": {"total": org.application_credits, "used": org.applications_used(), "left": org.applications_left(),
                    "free": org.is_free, "free_total": settings.FREE_APPLICATIONS},
        "trial_ends_at": org.trial_ends_at,
        "paid_until": org.paid_until,
        "country": org.country,
        "website": org.website,
        "data_retention_days": org.data_retention_days,
        "ai_enabled": org.ai_enabled,
        "notify_new_applications": org.notify_new_applications,
        "reply_to_email": org.reply_to_email,
        "health_enabled": _health_enabled(org),
        "plan": {
            "code": plan.code,
            "name": plan.name,
            "is_trial": plan.is_trial,
            "max_active_campaigns": plan.max_active_campaigns,
            "max_candidates_per_month": plan.max_candidates_per_month,
            "max_users": plan.max_users,
            "ai_enabled": plan.ai_enabled,
        },
        "usage": {
            "active_campaigns": org.campaigns.filter(status="active").count(),
            "candidates_this_month": org.completed_this_month(),
            "users": org.memberships.filter(is_active=True).count() + org.invitations.filter(accepted_at__isnull=True, expires_at__gt=timezone.now()).count(),
        },
    }


def me_payload(user):
    m = get_membership(user)
    return {
        "user": {"id": user.pk, "email": user.email, "full_name": user.full_name, "language": user.language, "is_platform_admin": user.is_superuser,
                 "email_verified": user.email_verified, "verification_required": settings.REQUIRE_EMAIL_VERIFICATION and not user.email_verified},
        "role": m.role if m else None,
        "caps": caps_for(m),
        "organization": org_payload(m.organization) if m else None,
    }


# ---------------- регистрация и вход ----------------

class SignupSerializer(serializers.Serializer):
    company = serializers.CharField(max_length=200)
    full_name = serializers.CharField(max_length=200)
    email = serializers.EmailField()
    password = serializers.CharField(min_length=8, write_only=True)
    language = serializers.ChoiceField(choices=["ru", "en"], default="ru")
    country = serializers.CharField(max_length=60, required=False, allow_blank=True)

    def validate_email(self, v):
        return v.strip().lower()

    def validate(self, attrs):
        password_validation.validate_password(attrs["password"], User(email=attrs["email"], full_name=attrs["full_name"]))
        return attrs



SOURCE_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "ref", "landing", "at")


def _clean_source(raw) -> dict:
    """Метки рассылки из ссылки (сайт передаёт их при регистрации). Только известные ключи, короткие строки."""
    if not isinstance(raw, dict):
        return {}
    return {k: str(raw[k])[:120] for k in SOURCE_KEYS if raw.get(k)}

@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def signup(request):
    raw = str(request.data.get("email", "")).strip().lower()
    if raw and "@" in raw:
        if is_disposable(raw):
            raise ValidationError({"detail": "Одноразовые почтовые ящики не подходят — укажите рабочую почту.", "code": "email_disposable",
                                   "email": ["Одноразовые почтовые ящики не подходят"]})
        existing = User.objects.filter(email_key=email_key(raw)).first()
        if existing:
            same = existing.email == raw
            msg = ("Этот email уже зарегистрирован. Войдите или восстановите пароль." if same else
                   f"Этот почтовый ящик уже зарегистрирован под адресом {mask_email(existing.email)}. Войдите с ним или восстановите пароль.")
            raise ValidationError({"detail": msg, "code": "email_taken", "email": [msg]})
    # ловушка для ботов: скрытое поле, которое человек не видит и не заполняет
    if str(request.data.get("hp", "")).strip():
        raise ValidationError({"detail": "Не удалось создать аккаунт. Обновите страницу и попробуйте ещё раз."})
    ip_key = f"signups-ip:{client_ip(request)}"
    if cache.get(ip_key, 0) >= settings.SIGNUPS_PER_IP_DAY:
        raise Throttled(detail="С этого адреса сегодня уже создано много аккаунтов. Попробуйте завтра или напишите нам.")
    s = SignupSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    d = s.validated_data
    with transaction.atomic():
        trial = Plan.objects.filter(is_trial=True).first()
        org = Organization.objects.create(
            name=d["company"], country=d.get("country", ""), plan=trial,
            status=Organization.Status.TRIAL, application_credits=settings.FREE_APPLICATIONS,
            signup_ip=client_ip(request), signup_source=_clean_source(request.data.get("source")),
        )
        user = User.objects.create_user(email=d["email"], password=d["password"], full_name=d["full_name"], language=d["language"])
        Membership.objects.create(user=user, organization=org, role=Membership.Role.OWNER)
        org.risk_flags = find_duplicates(org, user, org.signup_ip)
        org.save(update_fields=["risk_flags"])
        audit("org.signup", organization=org, user=user, obj=org, request=request)
        notify.welcome(user, org, verify_link(user) if settings.REQUIRE_EMAIL_VERIFICATION else None)
        notify.platform_new_org(user, org)
    cache.set(ip_key, cache.get(ip_key, 0) + 1, 60 * 60 * 24)
    return Response({**tokens_for(user), **me_payload(user)}, status=status.HTTP_201_CREATED)


# ---------------- подтверждение почты ----------------

def verify_link(user) -> str:
    token = signing.dumps({"u": user.pk, "e": user.email}, salt=VERIFY_SALT)
    return f"{settings.APP_URL}/verify/{token}"


def require_verified(request):
    if settings.REQUIRE_EMAIL_VERIFICATION and not request.user.email_verified:
        raise ValidationError({"detail": f"Сначала подтвердите почту {request.user.email}: откройте ссылку из письма. "
                                         "Письмо можно отправить ещё раз — кнопка в жёлтой плашке сверху.", "code": "email_unverified"})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def verify_email(request):
    try:
        data = signing.loads(str(request.data.get("token", "")), salt=VERIFY_SALT, max_age=settings.EMAIL_VERIFY_DAYS * 86400)
    except signing.SignatureExpired:
        raise ValidationError({"detail": "Ссылка устарела. Войдите в кабинет и нажмите «Отправить письмо ещё раз».", "code": "expired"})
    except signing.BadSignature:
        raise ValidationError({"detail": "Ссылка недействительна. Скопируйте её из письма целиком.", "code": "invalid"})
    user = User.objects.filter(pk=data.get("u"), email=data.get("e"), is_active=True).first()
    if not user:
        raise ValidationError({"detail": "Ссылка недействительна: адрес почты в учётной записи изменился.", "code": "invalid"})
    if not user.email_verified:
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        m = get_membership(user)
        audit("user.email_verified", organization=m.organization if m else None, user=user, request=request)
    return Response({"ok": True, "email": user.email})


class ResendThrottle(UserRateThrottle):
    scope = "resend"
    rate = "5/hour"


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([ResendThrottle])
def resend_verification(request):
    u = request.user
    if u.email_verified:
        return Response({"ok": True, "already": True})
    notify.verify_email(u, verify_link(u))
    return Response({"ok": True})


class EmailTokenSerializer(TokenObtainPairSerializer):
    default_error_messages = {"no_active_account": "Неверный email или пароль"}

    def validate(self, attrs):
        email = (attrs.get("email") or "").strip().lower()
        attrs["email"] = email
        key = f"login-fails:{email}"
        if cache.get(key, 0) >= settings.LOGIN_MAX_FAILS:
            raise Throttled(detail=f"Слишком много неудачных попыток входа. Подождите {settings.LOGIN_LOCK_MINUTES} минут или восстановите пароль.")
        try:
            data = super().validate(attrs)
        except AuthenticationFailed:
            cache.set(key, cache.get(key, 0) + 1, settings.LOGIN_LOCK_MINUTES * 60)
            raise
        cache.delete(key)
        m = get_membership(self.user)
        if not m and not self.user.is_superuser:
            if Membership.objects.filter(user=self.user).exists():
                raise PermissionDenied("Доступ к компании закрыт: вас отключили от команды. Обратитесь к владельцу компании.")
            raise PermissionDenied("Учётная запись не привязана к компании. Зарегистрируйте компанию или примите приглашение коллеги.")
        data.update(me_payload(self.user))
        return data


class LoginView(TokenObtainPairView):
    serializer_class = EmailTokenSerializer
    throttle_classes = [AuthThrottle]

    def post(self, request, *args, **kwargs):
        resp = super().post(request, *args, **kwargs)
        if resp.status_code == 200:
            user = User.objects.get(email=str(request.data.get("email", "")).strip().lower())
            m = get_membership(user)
            audit("user.login", organization=m.organization if m else None, user=user, request=request)
        return resp


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def me(request):
    if request.method == "PATCH":
        u = request.user
        if "full_name" in request.data:
            u.full_name = str(request.data["full_name"])[:200]
        if request.data.get("language") in {"ru", "en"}:
            u.language = request.data["language"]
        u.save()
    return Response(me_payload(request.user))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def change_password(request):
    u = request.user
    if not u.check_password(request.data.get("old_password", "")):
        raise ValidationError({"old_password": ["Неверный текущий пароль"]})
    new = request.data.get("new_password", "")
    password_validation.validate_password(new, u)
    u.set_password(new)
    u.save()
    audit("user.password_changed", user=u, request=request)
    return Response(tokens_for(u))


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def password_reset(request):
    email = str(request.data.get("email", "")).strip().lower()
    user = User.objects.filter(email=email, is_active=True).first()
    if user:
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        link = f"{settings.APP_URL}/reset/{uid}/{token}"
        ru = user.language != "en"
        send_mail_safe(
            "Light CV: восстановление пароля" if ru else "Light CV: password reset",
            (f"Чтобы задать новый пароль, перейдите по ссылке:\n{link}\n\nЕсли вы не запрашивали восстановление, просто проигнорируйте письмо."
             if ru else f"To set a new password, open:\n{link}\n\nIf you didn't request this, ignore this email."),
            [user.email],
        )
    return Response({"ok": True})  # одинаковый ответ, чтобы не раскрывать наличие email


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def password_reset_confirm(request):
    try:
        uid = force_str(urlsafe_base64_decode(request.data.get("uid", "")))
        user = User.objects.get(pk=uid)
    except Exception:
        raise ValidationError({"detail": "Ссылка недействительна"})
    if not default_token_generator.check_token(user, request.data.get("token", "")):
        raise ValidationError({"detail": "Ссылка недействительна или устарела"})
    pw = request.data.get("password", "")
    password_validation.validate_password(pw, user)
    user.set_password(pw)
    user.email_verified = True  # ссылка пришла на эту почту — значит, ящик настоящий
    user.save()
    cache.delete(f"login-fails:{user.email}")
    audit("user.password_reset", user=user, request=request)
    return Response({**tokens_for(user), **me_payload(user)})


# ---------------- пакеты анкет ----------------

@api_view(["POST"])
@permission_classes([HasOrg])
def package_request(request):
    size = str(request.data.get("size", ""))[:40] or "не указан"
    notify.package_request(request.org, request.user, size)
    audit("org.package_request", organization=request.org, user=request.user, data={"size": size}, request=request)
    return Response({"ok": True})


# ---------------- приглашения ----------------

@api_view(["GET"])
@permission_classes([AllowAny])
def invitation_info(request, token):
    inv = Invitation.objects.select_related("organization").filter(token=token).first()
    if not inv or not inv.is_valid:
        raise NotFound("Приглашение недействительно или устарело")
    return Response({"email": inv.email, "organization": inv.organization.name, "role": inv.role,
                     "user_exists": User.objects.filter(email=inv.email).exists()})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def invitation_accept(request, token):
    inv = Invitation.objects.select_related("organization").filter(token=token).first()
    if not inv or not inv.is_valid:
        raise NotFound("Приглашение недействительно или устарело")
    pw = request.data.get("password", "")
    with transaction.atomic():
        user = User.objects.filter(email=inv.email).first()
        if user:
            if not user.check_password(pw):
                raise ValidationError({"password": ["Неверный пароль от существующей учётной записи"]})
            if Membership.objects.filter(user=user, is_active=True).exclude(organization=inv.organization).exists():
                raise ValidationError({"detail": "Этот email уже состоит в другой организации"})
        else:
            password_validation.validate_password(pw, User(email=inv.email))
            user = User.objects.create_user(email=inv.email, password=pw, full_name=str(request.data.get("full_name", ""))[:200],
                                            language=request.data.get("language", "ru") if request.data.get("language") in {"ru", "en"} else "ru")
        if not user.email_verified:
            user.email_verified = True  # приглашение пришло на эту почту
            user.save(update_fields=["email_verified"])
        Membership.objects.update_or_create(user=user, defaults={"organization": inv.organization, "role": inv.role, "is_active": True})
        inv.accepted_at = timezone.now()
        inv.save(update_fields=["accepted_at"])
        audit("team.invite_accepted", organization=inv.organization, user=user, obj=inv, request=request)
    return Response({**tokens_for(user), **me_payload(user)})


# ---------------- организация и команда ----------------

class OrgSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["name", "country", "website", "data_retention_days", "ai_enabled", "notify_new_applications", "reply_to_email"]

    def validate_data_retention_days(self, v):
        if v != 0 and not 30 <= v <= 1095:
            raise ValidationError("0 (пока работаем вместе) или от 30 до 1095 дней")
        return v


@api_view(["GET", "PATCH"])
@permission_classes([HasOrg])
def organization(request):
    org = request.org
    if request.method == "PATCH":
        require(request, "manage_org")
        s = OrgSerializer(org, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        audit("org.updated", organization=org, user=request.user, obj=org, data=s.validated_data, request=request)
    return Response(org_payload(org))


def member_row(m: Membership):
    return {"id": m.pk, "user_id": m.user_id, "email": m.user.email, "full_name": m.user.full_name, "role": m.role,
            "is_active": m.is_active, "last_login": m.user.last_login, "created_at": m.created_at}


@api_view(["GET"])
@permission_classes([HasOrg])
def members(request):
    ms = request.org.memberships.select_related("user").order_by("created_at")
    invites = request.org.invitations.filter(accepted_at__isnull=True).order_by("-created_at")
    return Response({
        "members": [member_row(m) for m in ms],
        "invitations": [{"id": i.pk, "email": i.email, "role": i.role, "expires_at": i.expires_at, "expired": not i.is_valid,
                         "link": f"{settings.APP_URL}/invite/{i.token}"} for i in invites],
        "roles": [{"value": v, "label": l} for v, l in Membership.Role.choices],
    })


@api_view(["PATCH", "DELETE"])
@permission_classes([HasOrg])
def member_detail(request, pk):
    require(request, "manage_team")
    m = request.org.memberships.select_related("user").filter(pk=pk).first()
    if not m:
        raise NotFound()
    if m.user_id == request.user.pk:
        raise ValidationError({"detail": "Нельзя изменить собственную роль или доступ"})
    if m.role == Membership.Role.OWNER and request.membership.role != Membership.Role.OWNER:
        raise PermissionDenied("Изменить владельца может только владелец")
    if request.method == "DELETE":
        m.is_active = False
        m.save(update_fields=["is_active"])
        audit("team.member_disabled", organization=request.org, user=request.user, obj=m, data={"email": m.user.email}, request=request)
    else:
        role = request.data.get("role")
        if role:
            if role not in Membership.Role.values:
                raise ValidationError({"role": ["Неизвестная роль"]})
            if role == Membership.Role.OWNER and request.membership.role != Membership.Role.OWNER:
                raise PermissionDenied("Назначить владельца может только владелец")
            m.role = role
        if "is_active" in request.data:
            m.is_active = bool(request.data["is_active"])
        m.save()
        audit("team.member_updated", organization=request.org, user=request.user, obj=m, data={"email": m.user.email, "role": m.role, "active": m.is_active}, request=request)
    return Response(member_row(m))


def _send_invite(inv: Invitation, inviter):
    link = f"{settings.APP_URL}/invite/{inv.token}"
    send_mail_safe(
        f"Приглашение в Light CV — {inv.organization.name}",
        f"{inviter.full_name or inviter.email} приглашает вас в рабочее пространство «{inv.organization.name}» в Light CV "
        f"(роль: {inv.get_role_display()}).\n\nПринять приглашение: {link}\n\nСсылка действует 7 дней.",
        [inv.email],
    )


@api_view(["POST"])
@permission_classes([HasOrg])
def invite(request):
    require(request, "manage_team")
    require_verified(request)
    org = request.org
    email = str(request.data.get("email", "")).strip().lower()
    role = request.data.get("role", Membership.Role.RECRUITER)
    serializers.EmailField().run_validation(email)
    if role not in Membership.Role.values or role == Membership.Role.OWNER:
        raise ValidationError({"role": ["Недопустимая роль"]})
    plan = org.effective_plan()
    used = org.memberships.filter(is_active=True).count() + org.invitations.filter(accepted_at__isnull=True, expires_at__gt=timezone.now()).count()
    if used >= plan.max_users:
        from .permissions import PaymentRequired

        raise PaymentRequired(f"Лимит пользователей тарифа: {plan.max_users}")
    if org.memberships.filter(user__email=email, is_active=True).exists():
        raise ValidationError({"email": ["Этот пользователь уже в команде"]})
    if Membership.objects.filter(user__email=email, is_active=True).exclude(organization=org).exists():
        raise ValidationError({"email": ["Этот email уже используется в другой организации"]})
    org.invitations.filter(email=email, accepted_at__isnull=True).delete()
    inv = Invitation.objects.create(organization=org, email=email, role=role, invited_by=request.user)
    _send_invite(inv, request.user)
    audit("team.invited", organization=org, user=request.user, obj=inv, data={"email": email, "role": role}, request=request)
    return Response({"id": inv.pk, "link": f"{settings.APP_URL}/invite/{inv.token}"}, status=201)


@api_view(["DELETE", "POST"])
@permission_classes([HasOrg])
def invitation_detail(request, pk):
    require(request, "manage_team")
    inv = request.org.invitations.filter(pk=pk, accepted_at__isnull=True).first()
    if not inv:
        raise NotFound()
    if request.method == "DELETE":
        inv.delete()
        audit("team.invite_revoked", organization=request.org, user=request.user, data={"email": inv.email}, request=request)
        return Response(status=204)
    inv.expires_at = timezone.now() + timedelta(days=7)
    inv.save(update_fields=["expires_at"])
    _send_invite(inv, request.user)
    return Response({"ok": True})


@api_view(["GET"])
@permission_classes([HasOrg])
def audit_log(request):
    require(request, "view_audit")
    qs = AuditLog.objects.filter(organization=request.org).select_related("user")
    if request.GET.get("action"):
        qs = qs.filter(action__startswith=request.GET["action"])
    page = max(1, int(request.GET.get("page", 1)))
    size = 50
    total = qs.count()
    rows = qs[(page - 1) * size: page * size]
    return Response({
        "total": total, "page": page, "pages": (total + size - 1) // size,
        "results": [{"id": l.pk, "at": l.created_at, "actor": l.actor_label, "action": l.action, "object_type": l.object_type,
                     "object_id": l.object_id, "data": l.data, "ip": l.ip} for l in rows],
    })
