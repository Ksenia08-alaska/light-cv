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

from . import devices as dev
from . import lockout
from .models import AuthCode, Device, Invitation, Membership, Organization, Plan, User
from .permissions import HasOrg, caps_for, get_membership, require
from .signup_checks import email_key, find_duplicates, is_disposable, mask_email

VERIFY_SALT = "lightcv-email-verify"


class AuthThrottle(AnonRateThrottle):
    scope = "auth"
    rate = "20/min"


def tokens_for(user, request=None, device=None):
    """Токены входа, привязанные к устройству (без устройства — создаётся запись для текущего браузера)."""
    if device is None:
        device = dev.trust(user, request) if request is not None else None
    if device is None:
        r = RefreshToken.for_user(user)
        return {"access": str(r.access_token), "refresh": str(r)}
    return dev.issue_tokens(user, device, request)


class PollThrottle(AnonRateThrottle):
    scope = "authpoll"
    rate = "40/min"


def _health_enabled(org) -> bool:
    from apps.health.models import HealthSettings

    return HealthSettings.objects.filter(organization=org, enabled=True).exists()


def _billing(org):
    from apps.billing.views import billing_payload

    return billing_payload(org)


def org_payload(org: Organization):
    plan = org.effective_plan()
    return {
        "id": org.pk,
        "name": org.name,
        "status": org.status,
        "access_state": org.access_state,
        "can_operate": org.can_operate,
        "billing": _billing(org),
        "pulse_access": org.pulse_access,
        "trial_ends_at": org.trial_ends_at,
        "paid_until": org.paid_until,
        "country": org.country,
        "website": org.website,
        "data_retention_days": org.data_retention_days,
        "ai_enabled": org.ai_enabled,
        "notify_new_applications": org.notify_new_applications,
        "reply_to_email": org.reply_to_email,
        "health_enabled": org.pulse_access and _health_enabled(org),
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
    language = serializers.ChoiceField(choices=["ru", "en", "id"], default="ru")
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

def _reusable_unverified(user) -> bool:
    """Аккаунт создан, но почта так и не подтверждена и в него ни разу не входили — регистрацию можно начать заново."""
    return not user.email_verified and user.last_login is None and user.is_active


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def signup(request):
    """Шаг 1 регистрации: данные компании → письмо с кодом. Вход в кабинет — только после подтверждения почты."""
    raw = str(request.data.get("email", "")).strip().lower()
    existing = None
    if raw and "@" in raw:
        if is_disposable(raw):
            raise ValidationError({"detail": "Одноразовые почтовые ящики не подходят — укажите рабочую почту.", "code": "email_disposable",
                                   "email": ["Одноразовые почтовые ящики не подходят"]})
        existing = User.objects.filter(email_key=email_key(raw)).first()
        if existing and not (existing.email == raw and _reusable_unverified(existing)):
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
        if existing:
            # повторная попытка регистрации до подтверждения почты — обновляем данные и шлём новый код
            user = existing
            user.set_password(d["password"])
            user.full_name, user.language = d["full_name"], d["language"]
            user.save()
            m = Membership.objects.filter(user=user).select_related("organization").first()
            org = m.organization if m else None
            if org:
                org.name, org.country = d["company"], d.get("country", "") or org.country
                org.save(update_fields=["name", "country"])
        else:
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
        if not settings.REQUIRE_EMAIL_VERIFICATION:  # почта не настроена (локальная разработка) — сразу в кабинет
            user.email_verified = True
            user.save(update_fields=["email_verified"])
            _after_verified(user, request, first=True)
            out = {**tokens_for(user, request), **me_payload(user)}
        else:
            ac = dev.start(user, AuthCode.Purpose.SIGNUP, request)
            out = dev.payload(ac, user.email, ac.purpose)
    cache.set(ip_key, cache.get(ip_key, 0) + 1, 60 * 60 * 24)
    return Response(out, status=status.HTTP_201_CREATED)


def _after_verified(user, request, first: bool):
    """Почта подтверждена кодом или кнопкой из письма. Первое подтверждение — приветствие и уведомление команде."""
    if not user.email_verified:
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        first = True
    # приветствие и уведомление команде — только для новых регистраций (старые аккаунты без подтверждённой почты их не получают)
    if first and user.date_joined > timezone.now() - timedelta(days=3):
        m = get_membership(user)
        if m:
            audit("user.email_verified", organization=m.organization, user=user, request=request)
            notify.welcome(user, m.organization, None)
            notify.platform_new_org(user, m.organization)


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


def _check_access(user):
    """Сотрудник должен состоять в компании (администратор платформы — без кабинета, только админка)."""
    m = get_membership(user)
    if not m and not user.is_superuser:
        if Membership.objects.filter(user=user).exists():
            raise PermissionDenied("Доступ к компании закрыт: вас отключили от команды. Обратитесь к владельцу компании.")
        raise PermissionDenied("Учётная запись не привязана к компании. Зарегистрируйте компанию или примите приглашение коллеги.")
    return m


def _skip_code(user) -> bool:
    """Без кода: почта не настроена (локальная разработка), демо-аккаунты *.local в режиме разработки
    и адреса из CODE_EXEMPT_EMAILS (демо-кабинет — такого ящика не существует, код до него не дойдёт)."""
    if not settings.REQUIRE_EMAIL_VERIFICATION or (settings.DEBUG and user.email.endswith(".local")):
        return True
    return user.email.lower() in {e.lower() for e in settings.CODE_EXEMPT_EMAILS}


def _login_done(user, request, device=None) -> dict:
    User.objects.filter(pk=user.pk).update(last_login=timezone.now())
    m = get_membership(user)
    audit("user.login", organization=m.organization if m else None, user=user, request=request)
    return {**tokens_for(user, request, device), **me_payload(user)}


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def login(request):
    """Вход: пароль → (если устройство новое или почта не подтверждена) код из письма → кабинет."""
    email = str(request.data.get("email") or "").strip().lower()
    password = str(request.data.get("password") or "")
    left = lockout.seconds_left(email)
    if left:
        minutes = max(1, -(-left // 60))
        return Response(
            {"detail": f"Слишком много неудачных попыток входа. Подождите {minutes} мин. или восстановите пароль.", "retry_after": left},
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    user = User.objects.filter(email=email, is_active=True).first()
    if not user or not user.check_password(password):
        lockout.register_failure(email)
        return Response({"detail": "Неверный email или пароль"}, status=status.HTTP_401_UNAUTHORIZED)
    lockout.reset(email)
    m = _check_access(user)
    if not m:  # администратор платформы без компании — кабинет ему не нужен
        return Response(me_payload(user))
    if _skip_code(user):
        return Response(_login_done(user, request))
    d = dev.find_device(user, dev.device_key(request)) if user.email_verified else None
    if d:
        return Response(_login_done(user, request, d))
    purpose = AuthCode.Purpose.LOGIN if user.email_verified else AuthCode.Purpose.SIGNUP
    ac = dev.start(user, purpose, request)
    return Response(dev.payload(ac, user.email, purpose))


# ---------------- коды подтверждения ----------------

def _code_for(request) -> AuthCode:
    """Код этого же устройства: подтвердить вход можно только там, где его начали."""
    try:
        ac = AuthCode.objects.select_related("user").get(pk=str(request.data.get("id") or ""))
    except (AuthCode.DoesNotExist, ValueError, Exception):
        raise ValidationError({"detail": "Код устарел. Начните заново.", "code": "code_expired"})
    if not hmac_eq(ac.device_hash, dev.h(dev.device_key(request))):
        raise ValidationError({"detail": "Код устарел. Начните заново.", "code": "code_expired"})
    return ac


def hmac_eq(a: str, b: str) -> bool:
    import hmac as _h

    return _h.compare_digest(a, b)


def _finish(ac: AuthCode, request) -> dict:
    """Код подтверждён: регистрация/вход — выдаём токены этому устройству; восстановление — ждём новый пароль."""
    if ac.purpose == AuthCode.Purpose.RESET:
        return {"confirmed": True, "purpose": "reset"}
    with transaction.atomic():
        locked = AuthCode.objects.select_for_update().get(pk=ac.pk)
        if locked.used_at:
            raise ValidationError({"detail": "Вход уже выполнен. Обновите страницу.", "code": "code_used"})
        locked.used_at = timezone.now()
        locked.save(update_fields=["used_at"])
        user = ac.user
        _check_access(user)
        _after_verified(user, request, first=False)
        d = dev.trust(user, request)
        return _login_done(user, request, d)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def code_verify(request):
    ac = _code_for(request)
    now = timezone.now()
    if ac.used_at or ac.expires_at < now or ac.attempts >= dev.MAX_ATTEMPTS:
        raise ValidationError({"detail": "Код устарел. Отправьте новый.", "code": "code_expired"})
    if not ac.confirmed_at:
        code = dev.clean_code(request.data.get("code"))
        if len(code) != 6 or not hmac_eq(ac.code_hash, dev.h(code)):
            AuthCode.objects.filter(pk=ac.pk).update(attempts=ac.attempts + 1)
            left = dev.MAX_ATTEMPTS - ac.attempts - 1
            if left <= 0:
                raise ValidationError({"detail": "Слишком много неверных попыток. Отправьте новый код.", "code": "code_expired"})
            raise ValidationError({"detail": f"Неверный код. Осталось попыток: {left}.", "code": "code_invalid",
                                   "code_field": [f"Неверный код. Осталось попыток: {left}."]})
        ac.confirmed_at, ac.confirmed_via = now, "code"
        if ac.purpose == AuthCode.Purpose.RESET:
            ac.expires_at = now + dev.RESET_TTL_AFTER_CONFIRM
        ac.save(update_fields=["confirmed_at", "confirmed_via", "expires_at"])
    return Response(_finish(ac, request))


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([PollThrottle])
def code_status(request):
    """Опрос со страницы, где начат вход: подтвердили ли кнопкой в письме (в т. ч. с телефона)."""
    rid = str(request.data.get("id") or "")
    ac = AuthCode.objects.select_related("user").filter(pk=rid).first() if _is_uuid(rid) else None
    if not ac or not hmac_eq(ac.device_hash, dev.h(dev.device_key(request))):
        return Response({"pending": True})  # в т. ч. «фиктивный» код восстановления для несуществующей почты
    if ac.used_at:
        return Response({"used": True})
    if ac.expires_at < timezone.now():
        return Response({"expired": True})
    if not ac.confirmed_at:
        return Response({"pending": True})
    return Response(_finish(ac, request))


def _is_uuid(v: str) -> bool:
    import uuid

    try:
        uuid.UUID(v)
        return True
    except ValueError:
        return False


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def code_resend(request):
    rid = str(request.data.get("id") or "")
    ac = AuthCode.objects.select_related("user").filter(pk=rid).first() if _is_uuid(rid) else None
    if not ac or not hmac_eq(ac.device_hash, dev.h(dev.device_key(request))):
        return Response({"challenge": {"id": rid, "resend_in": dev.RESEND_AFTER}})  # не раскрываем, существует ли аккаунт
    if ac.used_at:
        raise ValidationError({"detail": "Вход уже выполнен. Обновите страницу.", "code": "code_used"})
    wait = dev.RESEND_AFTER - int((timezone.now() - ac.sent_at).total_seconds())
    if wait > 0:
        raise Throttled(wait=wait, detail=f"Новый код можно отправить через {wait} с.")
    if ac.sends >= dev.MAX_SENDS:
        raise Throttled(detail="Слишком много писем для этого входа. Начните заново через несколько минут.")
    dev.resend(ac)
    return Response(dev.payload(ac, ac.user.email, ac.purpose))


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def code_link(request):
    """Кнопка «Это я» из письма — на любом устройстве. Само устройство не входит: вход продолжается там, где его начали."""
    token = str(request.data.get("token") or "")[:100]
    ac = AuthCode.objects.select_related("user").filter(link_hash=dev.h(token)).first() if token else None
    now = timezone.now()
    if not ac or ac.expires_at < now:
        raise ValidationError({"detail": "Ссылка устарела. Начните вход заново и откройте новое письмо.", "code": "link_expired"})
    if ac.used_at:
        return Response({"ok": True, "purpose": ac.purpose, "already": True, "same_device": False})
    if not ac.confirmed_at:
        ac.confirmed_at, ac.confirmed_via = now, "link"
        if ac.purpose == AuthCode.Purpose.RESET:
            ac.expires_at = now + dev.RESET_TTL_AFTER_CONFIRM
        ac.save(update_fields=["confirmed_at", "confirmed_via", "expires_at"])
        audit("user.code_link", user=ac.user, request=request, data={"purpose": ac.purpose})
    same = hmac_eq(ac.device_hash, dev.h(dev.device_key(request)))
    return Response({"ok": True, "purpose": ac.purpose, "same_device": same, "id": str(ac.id) if same else None,
                     "email": ac.user.email if same else None})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def code_password(request):
    """Восстановление: код подтверждён → новый пароль. Все остальные устройства выходят из аккаунта."""
    ac = _code_for(request)
    now = timezone.now()
    if ac.purpose != AuthCode.Purpose.RESET or not ac.confirmed_at or ac.used_at or ac.expires_at < now:
        raise ValidationError({"detail": "Подтверждение устарело. Запросите восстановление ещё раз.", "code": "code_expired"})
    user = ac.user
    pw = str(request.data.get("password") or "")
    password_validation.validate_password(pw, user)
    with transaction.atomic():
        locked = AuthCode.objects.select_for_update().get(pk=ac.pk)
        if locked.used_at:
            raise ValidationError({"detail": "Пароль уже изменён. Войдите с новым паролем.", "code": "code_used"})
        locked.used_at = now
        locked.save(update_fields=["used_at"])
        user.set_password(pw)
        user.save()
        Device.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=now)
        cache.delete(f"login-fails:{user.email}")
        audit("user.password_reset", user=user, request=request)
        notify.password_changed(user, dev.device_name(request), client_ip(request))
        _check_access(user)
        _after_verified(user, request, first=False)
        d = dev.trust(user, request)
        return Response(_login_done(user, request, d))


# ---------------- устройства ----------------

def _current_sid(request):
    tok = getattr(request, "auth", None)
    try:
        return tok.get("sid") if tok is not None else None
    except Exception:
        return None


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def devices(request):
    sid = _current_sid(request)
    rows = Device.objects.filter(user=request.user, revoked_at__isnull=True).order_by("-last_seen")
    return Response([{"id": d.pk, "name": d.name or "Устройство", "ip": d.ip, "created_at": d.created_at, "last_seen": d.last_seen,
                      "current": d.pk == sid} for d in rows])


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def device_detail(request, pk):
    d = Device.objects.filter(user=request.user, pk=pk, revoked_at__isnull=True).first()
    if not d:
        raise NotFound("Устройство не найдено")
    d.revoked_at = timezone.now()
    d.save(update_fields=["revoked_at"])
    audit("user.device_revoked", user=request.user, request=request, data={"device": d.name})
    return Response({"ok": True})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def devices_revoke_others(request):
    sid = _current_sid(request)
    n = Device.objects.filter(user=request.user, revoked_at__isnull=True).exclude(pk=sid).update(revoked_at=timezone.now())
    audit("user.devices_revoked", user=request.user, request=request, data={"count": n})
    return Response({"ok": True, "count": n})


@api_view(["POST"])
@permission_classes([AllowAny])
def logout(request):
    """Выход: токены этого устройства перестают действовать; устройство остаётся знакомым (код при следующем входе не нужен)."""
    from rest_framework_simplejwt.tokens import RefreshToken as _R

    try:
        tok = _R(str(request.data.get("refresh") or ""))
        sid = tok.get("sid")
        if sid:
            from django.db.models import F

            Device.objects.filter(pk=sid, user_id=tok.get("user_id")).update(epoch=F("epoch") + 1)
    except Exception:  # noqa: BLE001 — токен уже недействителен, выходить и так нечем
        pass
    return Response({"ok": True})


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def me(request):
    if request.method == "PATCH":
        u = request.user
        if "full_name" in request.data:
            u.full_name = str(request.data["full_name"])[:200]
        if request.data.get("language") in {"ru", "en", "id"}:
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
    sid = _current_sid(request)
    Device.objects.filter(user=u, revoked_at__isnull=True).exclude(pk=sid).update(revoked_at=timezone.now())
    audit("user.password_changed", user=u, request=request)
    notify.password_changed(u, dev.device_name(request), client_ip(request))
    current = Device.objects.filter(pk=sid, user=u, revoked_at__isnull=True).first() if sid else None
    return Response(tokens_for(u, request, current))


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def password_reset(request):
    """Восстановление: код и кнопка «Подтвердить» в письме. Ответ одинаковый, есть такой email или нет."""
    import uuid

    email = str(request.data.get("email", "")).strip().lower()
    user = User.objects.filter(email=email, is_active=True).first()
    if user:
        ac = dev.start(user, AuthCode.Purpose.RESET, request)
        return Response(dev.payload(ac, email, "reset"))
    return Response(dev.payload(None, email, "reset", fake_id=str(uuid.uuid4())))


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
    Device.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())
    cache.delete(f"login-fails:{user.email}")
    audit("user.password_reset", user=user, request=request)
    notify.password_changed(user, dev.device_name(request), client_ip(request))
    return Response({**tokens_for(user, request), **me_payload(user)})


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
                                            language=request.data.get("language", "ru") if request.data.get("language") in {"ru", "en", "id"} else "ru")
        if not user.email_verified:
            user.email_verified = True  # приглашение пришло на эту почту
            user.save(update_fields=["email_verified"])
        Membership.objects.update_or_create(user=user, defaults={"organization": inv.organization, "role": inv.role, "is_active": True})
        inv.accepted_at = timezone.now()
        inv.save(update_fields=["accepted_at"])
        audit("team.invite_accepted", organization=inv.organization, user=user, obj=inv, request=request)
    return Response({**tokens_for(user, request), **me_payload(user)})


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
