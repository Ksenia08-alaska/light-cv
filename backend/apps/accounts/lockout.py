"""Блокировка входа после N неверных паролей.

Счётчик хранится в PostgreSQL (таблица login_attempt, функции fn_register_login_failure,
fn_login_lock_left, fn_login_reset), поэтому «КД» не сбрасывается ни обновлением страницы,
ни перезапуском сервера (на Vercel каждый запрос может идти на новом экземпляре).
Если функции в БД ещё не созданы (миграция не применена) или используется SQLite —
работает прежняя схема на кэше.
"""
from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError, connection, transaction


def _max() -> int:
    return int(getattr(settings, "LOGIN_MAX_FAILS", 3))


def _minutes() -> int:
    return int(getattr(settings, "LOGIN_LOCK_MINUTES", 15))


def _call(sql: str, params: list):
    """Вызов SQL-функции. (True, значение) или (False, None), если БД не PostgreSQL / функции нет."""
    if connection.vendor != "postgresql":
        return False, None
    try:
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
        return True, (row[0] if row else None)
    except DatabaseError:
        return False, None


def _key(email: str) -> str:
    return f"login-fails:{email}"


def seconds_left(email: str) -> int:
    """Сколько секунд осталось до конца блокировки (0 — вход разрешён)."""
    ok, val = _call("SELECT fn_login_lock_left(%s)", [email])
    if ok:
        return int(val or 0)
    return _minutes() * 60 if cache.get(_key(email), 0) >= _max() else 0


def register_failure(email: str) -> None:
    ok, _ = _call("SELECT fn_register_login_failure(%s, %s, %s)", [email, _max(), _minutes()])
    if not ok:
        cache.set(_key(email), cache.get(_key(email), 0) + 1, _minutes() * 60)


def reset(email: str) -> None:
    ok, _ = _call("SELECT fn_login_reset(%s)", [email])
    if not ok:
        cache.delete(_key(email))
