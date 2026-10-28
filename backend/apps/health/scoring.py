"""Расчёт индексов 0–100 и агрегатов команды с порогом анонимности."""

from __future__ import annotations

from statistics import mean

from .questions import INDICES, ITEMS


def norm(code: str, value) -> float | None:
    """Ответ 1–5 → 0–100; обратные пункты разворачиваются; пропуск → None."""
    if value is None:
        return None
    try:
        v = int(value)
    except (TypeError, ValueError):
        return None
    if not 1 <= v <= 5:
        return None
    item = ITEMS.get(code)  # свои вопросы компании (X…) — прямые, без разворота
    if item and item[4]:
        v = 6 - v
    return (v - 1) * 25.0


def indices(answers: dict, scope: str | None = None) -> dict:
    """Индексы одного ответа. scope="personal" — только те, что можно показывать сотруднику лично."""
    out = {}
    for key, ix in INDICES.items():
        if scope and ix["scope"] != scope:
            continue
        vals = [norm(c, answers.get(c)) for c in ix["items"] if c in answers]
        vals = [v for v in vals if v is not None]
        if vals:
            out[key] = round(mean(vals), 1)
    return out


# Общий индекс считаем по шкалам, которые измеряются каждые 14 дней, — иначе он «прыгал» бы от смены блока
TOTAL_KEYS = [k for k in INDICES if k not in ("growth", "leadership")]


def total(ix: dict) -> float | None:
    vals = [ix[k] for k in TOTAL_KEYS if ix.get(k) is not None]
    return round(mean(vals), 1) if vals else None


def rate_status(rate: float | None) -> str:
    """ТЗ: ниже 50% — недостаточно, 50–59% — ориентировочно, от 60% — пригодно для динамики."""
    if rate is None:
        return "none"
    if rate < 50:
        return "low"
    if rate < 60:
        return "indicative"
    return "ok"


def aggregate(responses: list[dict], assigned: int, completed: int, min_group: int) -> dict:
    """Агрегат группы. Если ответивших меньше порога — индексы не раскрываются."""
    rate = round(100 * completed / assigned) if assigned else None
    base = {"n": len(responses), "assigned": assigned, "completed": completed, "rate": rate, "rate_status": rate_status(rate)}
    if len(responses) < min_group:
        return {**base, "suppressed": True, "indices": {}, "total": None}
    per = [indices(a) for a in responses]
    ix = {}
    for key in INDICES:
        vals = [p[key] for p in per if key in p]
        # индекс по командной шкале тоже требует достаточного числа ответивших на эти пункты
        if len(vals) >= min_group:
            ix[key] = round(mean(vals), 1)
    custom = {}
    for code in {c for a in responses for c in a if c.startswith("X")}:
        vals = [norm(code, a.get(code)) for a in responses]
        vals = [v for v in vals if v is not None]
        if len(vals) >= min_group:
            custom[code] = round(mean(vals), 1)
    return {**base, "suppressed": False, "indices": ix, "total": total(ix), "custom": custom}
