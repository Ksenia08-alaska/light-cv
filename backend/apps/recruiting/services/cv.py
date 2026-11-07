"""Извлечение текста из резюме и детерминированные проверки согласованности."""

import io
import logging
import re
from datetime import date

log = logging.getLogger(__name__)
ALLOWED_EXT = {".pdf", ".docx", ".txt"}


def extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    try:
        if name.endswith(".pdf"):
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            return "\n".join((p.extract_text() or "") for p in reader.pages[:15]).strip()
        if name.endswith(".docx"):
            import docx

            d = docx.Document(io.BytesIO(data))
            parts = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            return "\n".join(parts).strip()
        if name.endswith(".txt"):
            return data.decode("utf-8", errors="ignore").strip()
    except Exception:
        log.exception("Не удалось извлечь текст из %s", filename)
    return ""


def _ym(s):
    if not s or not isinstance(s, str):
        return None
    s = s.strip().lower()
    if s in {"present", "now", "current", "настоящее время", "по настоящее время", "сейчас"}:
        t = date.today()
        return t.year * 12 + t.month
    m = re.match(r"(\d{4})(?:[-./](\d{1,2}))?", s)
    if not m:
        return None
    return int(m.group(1)) * 12 + (int(m.group(2) or 1))


def _tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[\s\-]+", (name or "").lower().replace("ё", "е")) if len(t) > 1}


def consistency_checks(application) -> list[dict]:
    """Противоречия и непроверенные утверждения. Это повод уточнить на интервью, а не доказательство обмана."""
    checks: list[dict] = []
    data = application.cv_data or {}
    if not application.cv_text:
        checks.append({"type": "no_cv", "severity": "info", "ru": "Резюме не загружено или текст не удалось извлечь.", "en": "No CV uploaded or text could not be extracted.",
                       "id": "CV tidak diunggah atau teksnya tidak dapat dibaca."})
        return checks

    cv_name = data.get("full_name")
    if cv_name and not (_tokens(cv_name) & _tokens(application.candidate.full_name)):
        checks.append({"type": "name_mismatch", "severity": "check",
                       "ru": f"Имя в резюме («{cv_name}») не совпадает с именем в анкете.",
                       "en": f"The name in the CV (“{cv_name}”) differs from the form.",
                       "id": f"Nama di CV (“{cv_name}”) berbeda dengan nama di formulir."})

    positions = [p for p in data.get("positions", []) if isinstance(p, dict)]
    spans = []
    for p in positions:
        a, b = _ym(p.get("start")), _ym(p.get("end") or "present")
        if a and b and b >= a:
            spans.append((a, b, p))
    spans.sort(key=lambda x: x[0])
    for (a1, b1, p1), (a2, b2, p2) in zip(spans, spans[1:]):
        if a2 < b1 - 2:  # пересечение больше двух месяцев
            checks.append({"type": "overlap", "severity": "info",
                           "ru": f"Периоды работы пересекаются: «{p1.get('company', '?')}» и «{p2.get('company', '?')}». Возможна совместительская занятость — уточните.",
                           "en": f"Employment periods overlap: “{p1.get('company', '?')}” and “{p2.get('company', '?')}”. Could be part-time work — clarify.",
                           "id": f"Periode kerja tumpang tindih: “{p1.get('company', '?')}” dan “{p2.get('company', '?')}”. Mungkin pekerjaan paruh waktu — mohon diklarifikasi."})

    roles_with_tasks = {str(r) for r in application.campaign.questions.filter(component="work_sample", role__isnull=False).values_list("role_id", flat=True)}
    for role_id, rs in (application.role_scores or {}).items():
        if role_id not in roles_with_tasks:
            continue  # сравниваем навыки только с заданиями, написанными под эту роль
        ws = (rs.get("components") or {}).get("work_sample") or {}
        matched = (rs.get("skills") or {}).get("matched_required") or []
        if matched and ws.get("score") is not None and ws["score"] < 40:
            checks.append({"type": "skill_vs_task", "severity": "check", "role_id": role_id,
                           "ru": f"В резюме заявлены навыки ({', '.join(matched[:4])}), но рабочее задание выполнено слабо ({ws['score']:.0f}%). Стоит проверить на интервью.",
                           "en": f"The CV claims skills ({', '.join(matched[:4])}), but the work task score is low ({ws['score']:.0f}%). Worth checking in the interview.",
                           "id": f"CV mencantumkan keterampilan ({', '.join(matched[:4])}), tetapi nilai tugas kerja rendah ({ws['score']:.0f}%). Perlu dicek saat wawancara."})
    for c in data.get("certifications", []) or []:
        title = c if isinstance(c, str) else (c or {}).get("name")
        if title:
            checks.append({"type": "certificate", "severity": "info",
                           "ru": f"Сертификат «{title}» не подтверждён.", "en": f"Certificate “{title}” is not verified.",
                           "id": f"Sertifikat “{title}” belum terverifikasi."})
    return checks
