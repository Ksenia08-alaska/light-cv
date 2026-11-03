"""Проверка контактов, которые люди вводят в формы: телефон, Telegram, Instagram.
Одни и те же правила для заявок на оплату и анкеты кандидата."""

from __future__ import annotations

import re

from rest_framework.exceptions import ValidationError

PHONE_MSG = "Укажите номер телефона цифрами с кодом страны, например +375 29 123-45-67"
TG_MSG = "Укажите ник в Telegram через @: латинские буквы, цифры и _, от 5 до 32 символов, например @company_hr"
IG_MSG = "Укажите аккаунт Instagram: латинские буквы, цифры, точка и _, например @company.hr"


def phone(value: str, field: str = "contact") -> str:
    """Только цифры, пробелы, «+», «-», скобки; 8–15 цифр. Возвращает +цифры."""
    v = (value or "").strip()
    digits = re.sub(r"\D", "", v)
    if not re.fullmatch(r"\+?[\d\s()\-]+", v) or not 8 <= len(digits) <= 15:
        raise ValidationError({field: [PHONE_MSG]})
    return "+" + digits


def telegram(value: str, field: str = "contact") -> str:
    """Ник Telegram: @ + 5–32 символа (буква в начале, латиница, цифры, _). Ссылка t.me/ник тоже принимается."""
    v = re.sub(r"^(https?://)?(www\.)?(t\.me|telegram\.me)/", "", (value or "").strip(), flags=re.I)
    if not v.startswith("@") and not (value or "").strip().lower().startswith(("t.me", "http", "telegram.me", "www.")):
        raise ValidationError({field: [TG_MSG]})
    v = v.lstrip("@")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,30}[A-Za-z0-9]", v):
        raise ValidationError({field: [TG_MSG]})
    return "@" + v


def instagram(value: str, field: str = "instagram") -> str:
    v = re.sub(r"^(https?://)?(www\.)?instagram\.com/", "", (value or "").strip(), flags=re.I).strip("/").lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", v) or v.startswith(".") or v.endswith("."):
        raise ValidationError({field: [IG_MSG]})
    return "@" + v
