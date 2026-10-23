"""XLSX-выгрузка кампании и защищённая ссылка на скачивание."""

import io
from datetime import timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.audit.models import AuditLog
from apps.recruiting.models import Application, ExportJob, HumanDecision, IntegrityEvent
from apps.recruiting.services import team as team_service
from apps.recruiting.services.insights import COMP_LABELS, trait_labels

HEADER_FILL = PatternFill("solid", fgColor="0B1F4D")
HEADER_FONT = Font(color="FFFFFF", bold=True)
LEVELS = {"low": "Низкий риск", "review": "Требуется проверка", "high": "Высокий уровень сигналов"}


def _sheet(wb, title, headers, rows):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in ws[1]:
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for r in rows:
        ws.append([("" if v is None else v) for v in r])
    for i, h in enumerate(headers, 1):
        width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows if i - 1 < len(r) and r[i - 1] is not None][:200])
        ws.column_dimensions[get_column_letter(i)].width = min(max(12, width + 2), 60)
    ws.freeze_panes = "A2"
    return ws


def build_workbook(campaign) -> bytes:
    roles = list(campaign.roles.all())
    apps = list(campaign.applications.select_related("candidate", "recommended_role").order_by("-submitted_at"))
    submitted = [a for a in apps if a.status == Application.Status.SUBMITTED]
    wb = Workbook()
    wb.remove(wb.active)

    _sheet(wb, "Summary", ["Параметр", "Значение"], [
        ["Кампания", campaign.title],
        ["Тип", campaign.get_kind_display()],
        ["Статус", campaign.get_status_display()],
        ["Роли", ", ".join(f"{r.title} ({r.seats})" for r in roles)],
        ["Начали", len(apps)],
        ["Завершили", len(submitted)],
        ["Веса компонентов", ", ".join(f"{COMP_LABELS[k][0]} {v}%" for k, v in campaign.get_weights().items())],
        ["Версия кампании", campaign.version],
        ["Сформировано", timezone.localtime().strftime("%Y-%m-%d %H:%M")],
        ["Важно", "Рейтинг — поддержка решения. Окончательное решение принимает уполномоченный сотрудник."],
    ])

    _sheet(wb, "Candidates", ["ID", "ФИО", "Телефон", "Email", "Telegram", "Статус анкеты", "Этап", "Рекомендуемая роль", "Integrity", "Завершил"], [
        [a.pk, a.candidate.full_name, a.candidate.phone, a.candidate.email, a.candidate.telegram,
         a.get_status_display(), a.get_pipeline_display(), a.recommended_role.title if a.recommended_role else "",
         LEVELS.get((a.integrity or {}).get("level"), ""), timezone.localtime(a.submitted_at).strftime("%Y-%m-%d %H:%M") if a.submitted_at else ""]
        for a in apps
    ])

    comp_keys = list(campaign.get_weights().keys())
    rf_rows = []
    for a in submitted:
        for r in roles:
            rs = (a.role_scores or {}).get(str(r.pk)) or {}
            comps = rs.get("components") or {}
            rf_rows.append([a.pk, a.candidate.full_name, r.title,
                            "Недостаточно данных" if rs.get("insufficient") else rs.get("fit"),
                            f"{rs.get('low')}–{rs.get('high')}" if rs.get("fit") is not None else "",
                            rs.get("confidence")] + [(comps.get(k) or {}).get("score") for k in comp_keys])
    _sheet(wb, "Role Fit", ["ID", "ФИО", "Роль", "Role Fit", "Интервал", "Уверенность"] + [COMP_LABELS[k][0] for k in comp_keys], rf_rows)

    sk_rows = []
    for a in submitted:
        for r in roles:
            sk = ((a.role_scores or {}).get(str(r.pk)) or {}).get("skills") or {}
            sk_rows.append([a.pk, a.candidate.full_name, r.title, ", ".join(sk.get("matched_required", [])),
                            ", ".join(sk.get("missing_required", [])), ", ".join(sk.get("matched_nice", []))])
    _sheet(wb, "Skills", ["ID", "ФИО", "Роль", "Обязательные: найдены", "Обязательные: не найдены", "Желательные: найдены"], sk_rows)

    tl = trait_labels("ru")
    _sheet(wb, "Psychometrics", ["ID", "ФИО"] + list(tl.values()) + ["Методика"], [
        [a.pk, a.candidate.full_name] + [((a.profile or {}).get("traits", {}).get(k) or {}).get("score") for k in tl] + [(a.profile or {}).get("method", "")]
        for a in submitted
    ])

    _sheet(wb, "Cognitive Results", ["ID", "ФИО", "Верных, %", "Верных", "Заданий", "Числовые", "Вербальные", "Абстрактные", "Примечание"], [
        [a.pk, a.candidate.full_name] + ([(c := (a.results or {}).get("cognitive") or {}).get("score"), c.get("correct"), c.get("n"),
                                          (c.get("by_type") or {}).get("numeric"), (c.get("by_type") or {}).get("verbal"), (c.get("by_type") or {}).get("abstract")]
                                         ) + ["Нормы не установлены: доля верных ответов, не IQ"]
        for a in submitted
    ])

    _sheet(wb, "CV Verification", ["ID", "ФИО", "Файл", "Тип", "Описание"], [
        [a.pk, a.candidate.full_name, a.cv_filename, c.get("type"), c.get("ru")] for a in submitted for c in (a.cv_checks or [])
    ])

    ev_rows = []
    for a in submitted:
        integ = a.integrity or {}
        for it in integ.get("items", []):
            ev_rows.append([a.pk, a.candidate.full_name, LEVELS.get(integ.get("level"), ""), it.get("ru"), it.get("count"), ", ".join(it.get("at", [])[:5])])
    raw = IntegrityEvent.objects.filter(session__application__campaign=campaign).select_related("session__application__candidate")[:2000]
    _sheet(wb, "Integrity Signals", ["ID", "ФИО", "Уровень", "Сигнал", "Количество", "Время (первые)"], ev_rows)
    _sheet(wb, "Integrity Events", ["ID отклика", "ФИО", "Событие", "Вопрос", "Детали", "Время"], [
        [e.session.application_id, e.session.application.candidate.full_name, e.kind, e.qid, str(e.detail), timezone.localtime(e.created_at).strftime("%Y-%m-%d %H:%M:%S")] for e in raw
    ])

    team = team_service.build(campaign) if roles else {"variants": []}
    t_rows = []
    names = {"max_fit": "Максимальное соответствие", "balanced": "Сбалансированное покрытие", "growth": "Потенциал роста"}
    for v in team.get("variants", []):
        for m in v["members"]:
            t_rows.append([names.get(v["key"], v["key"]), m["role"], m["candidate"], m["fit"], v["avg_fit"], v["coverage"]])
        for o in v["open_seats"]:
            t_rows.append([names.get(v["key"], v["key"]), o["role"], f"Не закрыто мест: {o['open']}", "", v["avg_fit"], v["coverage"]])
    _sheet(wb, "Team Recommendations", ["Вариант", "Роль", "Кандидат", "Role Fit", "Средний Fit", "Покрытие навыков, %"], t_rows)

    decisions = HumanDecision.objects.filter(application__campaign=campaign).select_related("application__candidate", "user", "role")
    _sheet(wb, "Human Decisions", ["Время", "Кандидат", "Решение", "Роль", "Причина", "Кто"], [
        [timezone.localtime(d.created_at).strftime("%Y-%m-%d %H:%M"), d.application.candidate.full_name, d.get_decision_display(),
         d.role.title if d.role else "", d.reason, str(d.user) if d.user else ""] for d in decisions
    ])

    app_ids = [str(a.pk) for a in apps]
    logs = AuditLog.objects.filter(organization=campaign.organization).filter(
        object_type__in=["Campaign", "Application"]
    ).filter(object_id__in=app_ids + [str(campaign.pk)])[:3000]
    _sheet(wb, "Audit Log", ["Время", "Кто", "Действие", "Объект", "ID", "Данные"], [
        [timezone.localtime(l.created_at).strftime("%Y-%m-%d %H:%M:%S"), l.actor_label, l.action, l.object_type, l.object_id, str(l.data)[:500]] for l in logs
    ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def create_export(campaign, user=None, emails: list[str] | None = None) -> ExportJob:
    data = build_workbook(campaign)
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M")
    job = ExportJob(campaign=campaign, created_by=user, expires_at=timezone.now() + timedelta(hours=settings.EXPORT_LINK_HOURS))
    job.file.save(f"lightcv-{campaign.pk}-{stamp}.xlsx", ContentFile(data), save=False)
    job.sent_to = ", ".join(emails or [])
    job.save()
    if emails:
        link = download_url(job)
        from apps.recruiting.services import notify

        notify.campaign_closed(campaign, link, job.expires_at, emails)
    return job


def download_url(job: ExportJob) -> str:
    return f"{settings.API_URL}/api/exports/{job.token}/download"
