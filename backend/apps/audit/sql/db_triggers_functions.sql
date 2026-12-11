-- ============================================================================
-- light-cv: триггеры и хранимые функции (PostgreSQL)
-- Имена таблиц — стандартные для Django: <приложение>_<модель>
-- ============================================================================


-- ============================================================================
-- ТРИГГЕР 1. Журнал действий неизменяем (запрет UPDATE и DELETE)
-- Исключение: техническая очистка. Приложение перед ней выполняет
--   SET LOCAL app.allow_audit_purge = 'on';
-- (нужно, потому что удаление организации каскадом удаляет её журнал)
-- ============================================================================
CREATE OR REPLACE FUNCTION trg_audit_immutable() RETURNS trigger AS $$
BEGIN
    IF current_setting('app.allow_audit_purge', true) = 'on' THEN
        IF TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'Журнал действий неизменяем: операция % запрещена', TG_OP;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS audit_immutable ON audit_auditlog;
CREATE TRIGGER audit_immutable
    BEFORE UPDATE OR DELETE ON audit_auditlog
    FOR EACH ROW EXECUTE FUNCTION trg_audit_immutable();


-- ============================================================================
-- ТРИГГЕР 2. Смена статуса кампании: даты + запись в журнал
-- Кто изменил, берётся из app.user_id (приложение ставит его через
--   SELECT set_config('app.user_id', '<id>', true); )
-- ============================================================================
CREATE OR REPLACE FUNCTION trg_campaign_status() RETURNS trigger AS $$
BEGIN
    IF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NEW.status = 'active' AND NEW.published_at IS NULL THEN
            NEW.published_at := now();
        END IF;
        IF NEW.status = 'closed' AND NEW.closed_at IS NULL THEN
            NEW.closed_at := now();
        END IF;

        INSERT INTO audit_auditlog
            (organization_id, user_id, actor_label, action,
             object_type, object_id, data, created_at)
        VALUES
            (NEW.organization_id,
             NULLIF(current_setting('app.user_id', true), '')::int,
             'trigger',
             'campaign.status_changed',
             'campaign',
             NEW.id::text,
             jsonb_build_object('from', OLD.status, 'to', NEW.status),
             now());
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS campaign_status ON recruiting_campaign;
CREATE TRIGGER campaign_status
    BEFORE UPDATE OF status ON recruiting_campaign
    FOR EACH ROW EXECUTE FUNCTION trg_campaign_status();


-- ============================================================================
-- ТРИГГЕР 3. Анонимизация кандидата стирает персональные данные
-- Срабатывает, когда anonymized меняется с false на true.
-- ============================================================================
CREATE OR REPLACE FUNCTION trg_candidate_anonymize() RETURNS trigger AS $$
BEGIN
    IF NEW.anonymized AND NOT OLD.anonymized THEN
        NEW.full_name := 'Анонимизирован';
        NEW.phone     := '';
        NEW.email     := '';
        NEW.telegram  := '';
        NEW.instagram := '';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS candidate_anonymize ON recruiting_candidate;
CREATE TRIGGER candidate_anonymize
    BEFORE UPDATE ON recruiting_candidate
    FOR EACH ROW EXECUTE FUNCTION trg_candidate_anonymize();


-- ============================================================================
-- ФУНКЦИЯ 1. Закрыть кампанию, вернуть число завершённых откликов
-- Вызов: SELECT fn_close_campaign(5, 1);
-- Статус меняется UPDATE-ом, поэтому сработает триггер 2.
-- ============================================================================
CREATE OR REPLACE FUNCTION fn_close_campaign(p_campaign_id int, p_user_id int DEFAULT NULL)
RETURNS int AS $$
DECLARE
    v_submitted int;
BEGIN
    PERFORM set_config('app.user_id', COALESCE(p_user_id::text, ''), true);

    UPDATE recruiting_campaign
       SET status = 'closed'
     WHERE id = p_campaign_id AND status <> 'closed';

    SELECT count(*) INTO v_submitted
      FROM recruiting_application
     WHERE campaign_id = p_campaign_id AND status = 'submitted';

    RETURN v_submitted;
END;
$$ LANGUAGE plpgsql;


-- ============================================================================
-- ФУНКЦИЯ 2. Отчёт по кампании: отклики по этапам воронки
-- Вызов: SELECT * FROM fn_campaign_report(5);
-- ============================================================================
CREATE OR REPLACE FUNCTION fn_campaign_report(p_campaign_id int)
RETURNS TABLE (pipeline text, total bigint, submitted bigint) AS $$
    SELECT a.pipeline::text,
           count(*),
           count(*) FILTER (WHERE a.status = 'submitted')
      FROM recruiting_application a
     WHERE a.campaign_id = p_campaign_id
     GROUP BY a.pipeline
     ORDER BY 2 DESC;
$$ LANGUAGE sql STABLE;


-- ============================================================================
-- ФУНКЦИЯ 3. Блокировка входа после N неверных паролей (КД хранится в БД,
-- поэтому не сбрасывается ни обновлением страницы, ни перезапуском сервера)
--   SELECT fn_register_login_failure('a@b.c', 3, 15);  -- вернёт время снятия
--   SELECT fn_login_lock_left('a@b.c');                 -- секунд до конца КД
--   SELECT fn_login_reset('a@b.c');                     -- после успешного входа
-- ============================================================================
CREATE TABLE IF NOT EXISTS login_attempt (
    email        text PRIMARY KEY,
    fails        int  NOT NULL DEFAULT 0,
    locked_until timestamptz,
    updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION fn_register_login_failure(p_email text, p_max int, p_minutes int)
RETURNS timestamptz AS $$
DECLARE
    v_until timestamptz;
BEGIN
    INSERT INTO login_attempt AS la (email, fails, updated_at)
    VALUES (p_email, 1, now())
    ON CONFLICT (email) DO UPDATE
       SET fails = CASE WHEN la.locked_until IS NOT NULL AND la.locked_until <= now()
                        THEN 1 ELSE la.fails + 1 END,
           locked_until = CASE WHEN la.locked_until IS NOT NULL AND la.locked_until <= now()
                               THEN NULL ELSE la.locked_until END,
           updated_at = now();

    UPDATE login_attempt
       SET locked_until = now() + make_interval(mins => p_minutes)
     WHERE email = p_email AND fails >= p_max AND locked_until IS NULL;

    SELECT locked_until INTO v_until FROM login_attempt WHERE email = p_email;
    RETURN v_until;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION fn_login_lock_left(p_email text)
RETURNS int AS $$
    SELECT COALESCE(
        (SELECT CEIL(EXTRACT(EPOCH FROM (locked_until - now())))::int
           FROM login_attempt
          WHERE email = p_email AND locked_until > now()),
        0);
$$ LANGUAGE sql STABLE;

CREATE OR REPLACE FUNCTION fn_login_reset(p_email text)
RETURNS void AS $$
    DELETE FROM login_attempt WHERE email = p_email;
$$ LANGUAGE sql;
