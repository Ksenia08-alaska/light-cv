"""Вызовы хранимых функций PostgreSQL из приложения (см. apps/audit/sql/db_triggers_functions.sql).

На других СУБД (локально SQLite) и пока миграция с функциями не применена — запасной путь через ORM.
"""
from django.db import DatabaseError, connection, transaction
from django.db.models import Count, Q


def close_in_db(campaign, user=None):
    """fn_close_campaign(id, user_id): закрывает кампанию в БД (срабатывает триггер campaign_status)
    и возвращает число завершённых откликов. None — функции нет, закрывайте через ORM."""
    if connection.vendor != "postgresql":
        return None
    try:
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute("SELECT fn_close_campaign(%s, %s)", [campaign.pk, getattr(user, "pk", None)])
                return int(cur.fetchone()[0])
    except DatabaseError:
        return None


def campaign_report(campaign_id):
    """Воронка кампании по этапам. Возвращает (источник, строки)."""
    if connection.vendor == "postgresql":
        try:
            with transaction.atomic():
                with connection.cursor() as cur:
                    cur.execute("SELECT pipeline, total, submitted FROM fn_campaign_report(%s)", [campaign_id])
                    return "db_function", [{"pipeline": p, "total": t, "submitted": s} for p, t, s in cur.fetchall()]
        except DatabaseError:
            pass
    from apps.recruiting.models import Application

    rows = (
        Application.objects.filter(campaign_id=campaign_id)
        .values("pipeline")
        .annotate(total=Count("id"), submitted=Count("id", filter=Q(status="submitted")))
        .order_by("-total")
    )
    return "orm", list(rows)
