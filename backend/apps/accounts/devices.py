"""
Устройства и коды подтверждения из письма.

* Регистрация, вход с нового устройства и восстановление пароля подтверждаются 6-значным кодом из письма
  или кнопкой «Это я» в том же письме — её можно нажать на любом устройстве (например, на телефоне),
  а страница на компьютере, где начат вход, обновится сама (опрос статуса).
* Код и ссылка хранятся только в виде хеша; 5 неверных попыток — код сгорает; срок — 15 минут.
* Токены входа привязаны к устройству (claims sid/se), поэтому выход и отключение устройства действуют сразу.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import Throttled
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.service import client_ip

from .models import AuthCode, Device

CODE_TTL = timedelta(minutes=15)
RESET_TTL_AFTER_CONFIRM = timedelta(minutes=15)
MAX_ATTEMPTS = 5
MAX_SENDS = 5
RESEND_AFTER = 60  # секунд
CODES_PER_USER_HOUR = 10


def h(value: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def device_key(request) -> str:
    """Случайный идентификатор браузера, который кабинет хранит у себя. Без него каждое устройство считается новым."""
    raw = str(request.data.get("device") or "") if hasattr(request, "data") else ""
    raw = raw.strip()[:100]
    return raw if len(raw) >= 16 else "anon:" + secrets.token_hex(16)


def device_name(request) -> str:
    ua = (request.META.get("HTTP_USER_AGENT") or "")[:400] if request else ""
    browser = next((n for p, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("YaBrowser", "Яндекс Браузер"), ("Firefox/", "Firefox"),
                                   ("Chrome/", "Chrome"), ("Safari/", "Safari")) if p in ua), "Браузер")
    os = next((n for p, n in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"),
                              ("Mac OS X", "macOS"), ("Linux", "Linux")) if p in ua), "")
    return f"{browser} · {os}" if os else browser


def find_device(user, key: str) -> Device | None:
    return Device.objects.filter(user=user, key_hash=h(key), revoked_at__isnull=True).first()


def trust(user, request) -> Device:
    key = device_key(request)
    d = find_device(user, key)
    if not d:
        d = Device.objects.create(user=user, key_hash=h(key), name=device_name(request), ip=client_ip(request))
    return d


def issue_tokens(user, device: Device, request=None) -> dict:
    Device.objects.filter(pk=device.pk).update(last_seen=timezone.now(), ip=client_ip(request) or device.ip)
    r = RefreshToken.for_user(user)
    r["sid"] = device.pk
    r["se"] = device.epoch
    return {"access": str(r.access_token), "refresh": str(r)}


def session_ok(token) -> bool:
    """Проверка токена: устройство не отключено и с него не выходили. Старые токены без sid принимаются до истечения."""
    from django.contrib.auth import get_user_model

    uid = token.get(settings.SIMPLE_JWT.get("USER_ID_CLAIM", "user_id"))
    sid = token.get("sid")
    if sid is None:  # старый токен без устройства: принимаем, пока пользователь существует и активен
        return get_user_model().objects.filter(pk=uid, is_active=True).exists()
    return Device.objects.filter(pk=sid, user_id=token.get(settings.SIMPLE_JWT.get("USER_ID_CLAIM", "user_id")),
                                 revoked_at__isnull=True, epoch=token.get("se", 0)).exists()


# ---------------- коды ----------------

def mask(email: str) -> str:
    name, _, domain = email.partition("@")
    return (name[:2] + "•" * max(1, len(name) - 2) + "@" + domain) if domain else email


def _new_secrets():
    code = f"{secrets.randbelow(10 ** 6):06d}"
    link = secrets.token_urlsafe(24)
    return code, link


def start(user, purpose: str, request) -> AuthCode:
    """Создать код и отправить письмо. Ограничение: не больше CODES_PER_USER_HOUR писем с кодами в час."""
    from apps.recruiting.services import notify

    hour_ago = timezone.now() - timedelta(hours=1)
    sent = sum(AuthCode.objects.filter(user=user, sent_at__gte=hour_ago).values_list("sends", flat=True))
    if sent >= CODES_PER_USER_HOUR:
        raise Throttled(detail="Слишком много писем с кодом за час. Подождите немного и попробуйте снова.")
    code, link = _new_secrets()
    ac = AuthCode.objects.create(user=user, purpose=purpose, code_hash=h(code), link_hash=h(link), device_hash=h(device_key(request)),
                                 device_name=device_name(request), ip=client_ip(request), expires_at=timezone.now() + CODE_TTL)
    transaction.on_commit(lambda: notify.auth_code(user, purpose, code, f"{settings.APP_URL.rstrip('/')}/confirm/{link}",
                                                   ac.device_name, ac.ip))
    return ac


def resend(ac: AuthCode) -> AuthCode:
    from apps.recruiting.services import notify

    code, link = _new_secrets()
    ac.code_hash, ac.link_hash, ac.attempts = h(code), h(link), 0
    ac.sends += 1
    ac.sent_at = timezone.now()
    ac.expires_at = timezone.now() + CODE_TTL
    ac.save(update_fields=["code_hash", "link_hash", "attempts", "sends", "sent_at", "expires_at"])
    transaction.on_commit(lambda: notify.auth_code(ac.user, ac.purpose, code, f"{settings.APP_URL.rstrip('/')}/confirm/{link}",
                                                   ac.device_name, ac.ip))
    return ac


def payload(ac: AuthCode | None, email: str, purpose: str, fake_id: str | None = None) -> dict:
    """Ответ кабинету: какой шаг показать. Для несуществующей почты при восстановлении — такой же ответ (не раскрываем аккаунты)."""
    wait = RESEND_AFTER
    if ac:
        wait = max(0, RESEND_AFTER - int((timezone.now() - ac.sent_at).total_seconds()))
    return {"challenge": {"id": str(ac.id) if ac else fake_id, "purpose": purpose, "email": email, "resend_in": wait,
                          "expires_in": int(CODE_TTL.total_seconds())}}


def clean_code(raw) -> str:
    return re.sub(r"\D", "", str(raw or ""))[:6]
