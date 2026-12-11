from pathlib import Path

from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "db_triggers_functions.sql").read_text(encoding="utf-8")

REVERSE = """
DROP TRIGGER IF EXISTS audit_immutable ON audit_auditlog;
DROP TRIGGER IF EXISTS campaign_status ON recruiting_campaign;
DROP TRIGGER IF EXISTS candidate_anonymize ON recruiting_candidate;
DROP FUNCTION IF EXISTS trg_audit_immutable();
DROP FUNCTION IF EXISTS trg_campaign_status();
DROP FUNCTION IF EXISTS trg_candidate_anonymize();
DROP FUNCTION IF EXISTS fn_close_campaign(int, int);
DROP FUNCTION IF EXISTS fn_campaign_report(int);
DROP FUNCTION IF EXISTS fn_register_login_failure(text, int, int);
DROP FUNCTION IF EXISTS fn_login_lock_left(text);
DROP FUNCTION IF EXISTS fn_login_reset(text);
DROP TABLE IF EXISTS login_attempt;
"""


def _run(sql):
    def inner(apps, schema_editor):
        if schema_editor.connection.vendor != "postgresql":
            return  # триггеры и функции рассчитаны на PostgreSQL (на SQLite пропускаем)
        with schema_editor.connection.cursor() as cur:
            cur.execute(sql)
    return inner


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0001_initial"),
        ("recruiting", "0006_application_charged_at_application_credit_grant_and_more"),
    ]
    operations = [migrations.RunPython(_run(SQL), _run(REVERSE))]
