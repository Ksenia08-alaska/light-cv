"""
Мониторинг ошибок (Sentry). Включается, только если задан SENTRY_DSN.

Персональные данные в Sentry не уходят:
* send_default_pii=False — без IP, cookies и пользователя;
* тела запросов (ответы кандидатов, резюме, опросы) вырезаются;
* токены из ссылок анкет, опросов и личных страниц (/c/…, /p/…, /me/…, /a/…, /invite/…) заменяются на «:token»;
* заголовок Authorization и параметры с ключами/паролями удаляются.
"""

from __future__ import annotations

import re

TOKEN_PATH = re.compile(r"/(c|p|me|a|s|invite|verify|reset|exports)/(?!:token)[^/?#]+")
SECRET_KEYS = re.compile(r"pass|token|secret|key|auth|signature|email|phone", re.I)


def _clean_url(url: str) -> str:
    url = TOKEN_PATH.sub(lambda m: f"/{m.group(1)}/:token", url or "")
    return url.split("?")[0]


def _scrub(event, hint):
    req = event.get("request") or {}
    if req:
        req.pop("data", None)
        req.pop("cookies", None)
        req.pop("query_string", None)
        req["url"] = _clean_url(req.get("url", ""))
        req["headers"] = {k: v for k, v in (req.get("headers") or {}).items() if not SECRET_KEYS.search(k)}
        event["request"] = req
    if event.get("transaction"):
        event["transaction"] = _clean_url(event["transaction"])
    event.pop("user", None)
    for crumb in (event.get("breadcrumbs") or {}).get("values", []):
        if isinstance(crumb.get("data"), dict) and "url" in crumb["data"]:
            crumb["data"]["url"] = _clean_url(str(crumb["data"]["url"]))
    # локальные переменные в трейсбеке могут содержать ответы и письма — не отправляем их
    for exc in (event.get("exception") or {}).get("values", []):
        for frame in (exc.get("stacktrace") or {}).get("frames", []):
            frame.pop("vars", None)
    return event


def init(dsn: str, environment: str, release: str = "", traces: float = 0.0):
    if not dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=release or None,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        traces_sample_rate=traces,
        before_send=_scrub,
        before_send_transaction=_scrub,
    )
    return True
