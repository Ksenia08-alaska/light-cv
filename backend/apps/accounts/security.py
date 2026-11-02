"""
Защита входа в админку платформы от подбора пароля.
Неудачные попытки считаются по IP (Redis-кэш на сервере); после ADMIN_MAX_FAILS за ADMIN_LOCK_MINUTES вход с этого IP закрывается на это время.
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.dispatch import receiver
from django.http import HttpResponse

ADMIN_MAX_FAILS = 8
ADMIN_LOCK_MINUTES = 15


def _ip(request) -> str:
    if request is None:
        return ""
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR", "")) or "?"


def _key(request) -> str:
    return f"admin-fails:{_ip(request)}"


def _is_admin_login(request) -> bool:
    return request is not None and request.path.startswith("/admin/login")


@receiver(user_login_failed)
def _failed(sender, credentials=None, request=None, **kwargs):
    if _is_admin_login(request):
        k = _key(request)
        cache.set(k, cache.get(k, 0) + 1, ADMIN_LOCK_MINUTES * 60)


@receiver(user_logged_in)
def _ok(sender, request=None, user=None, **kwargs):
    if _is_admin_login(request):
        cache.delete(_key(request))


class AdminLoginGuard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "POST" and _is_admin_login(request) and cache.get(_key(request), 0) >= ADMIN_MAX_FAILS:
            return HttpResponse(
                f"Слишком много неудачных попыток входа. Повторите через {ADMIN_LOCK_MINUTES} минут.",
                status=429, content_type="text/plain; charset=utf-8",
            )
        return self.get_response(request)
