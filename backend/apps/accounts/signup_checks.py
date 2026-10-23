"""
Проверки при регистрации компании.

* email_key — «отпечаток» почтового ящика: у Gmail точки и всё после «+» не важны
  (ivan.petrov+1@gmail.com и ivanpetrov@gmail.com — один ящик), поэтому второй раз
  с тем же ящиком зарегистрироваться нельзя;
* одноразовые почты (mailinator и т. п.) не принимаются;
* признаки повторной регистрации (та же компания, тот же корпоративный домен, тот же IP)
  не блокируют человека — это может быть другой отдел, — но помечают компанию для администратора
  и приходят письмом команде Light CV.
"""

from __future__ import annotations

import re
from datetime import timedelta

from django.utils import timezone

PUBLIC_DOMAINS = {
    "gmail.com", "googlemail.com", "yandex.ru", "yandex.by", "yandex.com", "ya.ru", "mail.ru", "inbox.ru", "list.ru", "bk.ru",
    "rambler.ru", "outlook.com", "hotmail.com", "live.com", "icloud.com", "me.com", "yahoo.com", "proton.me", "protonmail.com",
    "tut.by", "gmx.com", "gmx.de", "aol.com", "zoho.com",
}
DISPOSABLE_DOMAINS = {
    "mailinator.com", "yopmail.com", "10minutemail.com", "guerrillamail.com", "guerrillamail.net", "sharklasers.com",
    "temp-mail.org", "tempmail.com", "tempmail.net", "tempmailo.com", "trashmail.com", "getnada.com", "dispostable.com",
    "maildrop.cc", "throwawaymail.com", "fakeinbox.com", "mintemail.com", "mohmal.com", "emailondeck.com", "tempr.email",
    "moakt.com", "burnermail.io", "spamgourmet.com", "mailnesia.com", "mytemp.email", "tmpmail.org", "tmail.ws", "1secmail.com",
    "dropmail.me", "emltmp.com", "linshiyouxiang.net", "harakirimail.com", "inboxkitten.com", "luxusmail.org",
}
COMPANY_NOISE = re.compile(r"\b(ооо|оао|зао|пао|ао|ип|чуп|уп|одо|чтуп|llc|ltd|inc|gmbh|corp|co)\b", re.I)


def domain_of(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower().strip() if "@" in email else ""


def email_key(email: str) -> str:
    email = (email or "").strip().lower()
    if "@" not in email:
        return email
    local, domain = email.rsplit("@", 1)
    local = local.split("+", 1)[0]
    if domain in {"gmail.com", "googlemail.com"}:
        local = local.replace(".", "")
        domain = "gmail.com"
    return f"{local}@{domain}"


def is_disposable(email: str) -> bool:
    d = domain_of(email)
    return d in DISPOSABLE_DOMAINS or any(d.endswith("." + x) for x in DISPOSABLE_DOMAINS)


def company_key(name: str) -> str:
    s = (name or "").lower().replace("ё", "е")
    s = re.sub(r"[«»\"'`“”„.,()]", " ", s)
    s = COMPANY_NOISE.sub(" ", s)
    return re.sub(r"\s+", "", s)


def find_duplicates(org, user, ip: str | None) -> list[dict]:
    """Признаки того, что этот человек или компания уже регистрировались."""
    from .models import Organization

    others = Organization.objects.exclude(pk=org.pk)
    flags: list[dict] = []
    ck = company_key(org.name)
    if len(ck) >= 3:
        same = [o for o in others.only("pk", "name") if company_key(o.name) == ck]
        if same:
            flags.append({"code": "same_company", "text": f"Компания с таким же названием уже есть: {', '.join(o.name for o in same[:3])}",
                          "orgs": [o.pk for o in same[:5]]})
    d = domain_of(user.email)
    if d and d not in PUBLIC_DOMAINS:
        same = list(others.filter(memberships__user__email__iendswith="@" + d).distinct()[:5])
        if same:
            flags.append({"code": "same_domain", "text": f"С почтового домена {d} уже зарегистрирована: {', '.join(o.name for o in same[:3])}",
                          "orgs": [o.pk for o in same]})
    if ip:
        since = timezone.now() - timedelta(days=90)
        same = list(others.filter(signup_ip=ip, created_at__gte=since)[:5])
        if same:
            flags.append({"code": "same_ip", "text": f"С того же IP ({ip}) за 90 дней уже регистрировались: {', '.join(o.name for o in same[:3])}",
                          "orgs": [o.pk for o in same]})
    return flags


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return (local[:2] + "***" if len(local) > 2 else local[:1] + "***") + "@" + domain
