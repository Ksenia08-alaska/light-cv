"""
Детерминированный расчёт баллов.

Принципы:
* баллы считает формула, а не языковая модель; ИИ даёт только оценку открытых ответов по рубрике
  (её можно заменить ручной оценкой) и извлекает структуру резюме;
* отсутствующий компонент не заменяется догадкой: он исключается, веса перенормируются,
  а уверенность снижается; при недостатке данных ставится флаг «Недостаточно данных»;
* у каждого компонента есть источник, число пунктов и версия методики;
* integrity-сигналы в Role Fit не входят.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict

from apps.recruiting.bank import v1 as bank
from apps.recruiting.services import catalog

SCORING_VERSION = "score-v1"
TARGET_LEVELS = {"low": 25.0, "mid": 50.0, "high": 75.0}
TRAIT_KEYS = {v["key"]: k for k, v in bank.TRAITS.items()}  # social -> E


def _pct(x: float) -> float:
    return round(max(0.0, min(100.0, x)), 1)


def _se(p: float, n: int) -> float:
    """Стандартная ошибка доли в процентных пунктах (грубая оценка надёжности компонента)."""
    if n <= 0:
        return 50.0
    p = min(max(p, 0.05), 0.95)
    return 100 * math.sqrt(p * (1 - p) / n)


# ---------------- общие компоненты (не зависят от роли) ----------------

def _of(items: dict, category: str, answers: dict):
    for qid, val in answers.items():
        it = items.get(qid)
        if it and it["category"] == category:
            yield qid, it, val


def score_profile(answers: dict, items: dict) -> dict | None:
    sums: dict[str, list[float]] = defaultdict(list)
    for _qid, it, val in _of(items, "profile", answers):
        code = TRAIT_KEYS.get(it.get("trait"))
        if not code:
            continue
        v = int(val)
        sums[code].append(6 - v if it.get("reverse") else v)
    if not sums:
        return None
    traits = {}
    for code, meta in bank.TRAITS.items():
        vals = sums.get(code, [])
        if len(vals) < 3:
            traits[meta["key"]] = None
            continue
        score = (sum(vals) / len(vals) - 1) / 4 * 100
        if code == "N":  # нейротизм разворачиваем в стабильность
            score = 100 - score
        traits[meta["key"]] = {"score": _pct(score), "n": len(vals)}
    return {"traits": traits, "method": "Mini-IPIP (IPIP), " + bank.VERSION, "n": sum(len(v) for v in sums.values())}


def score_cognitive(answers: dict, items: dict) -> dict | None:
    by_type: dict[str, list[int]] = defaultdict(list)
    correct = n = 0
    for _qid, it, val in _of(items, "cognitive", answers):
        sc = catalog.option_score(it, val)
        if sc is None:
            continue
        ok = int(sc[1] > 0 and sc[0] == sc[1])
        correct += ok
        n += 1
        by_type[it.get("tag") or "custom"].append(ok)
    if not n:
        return None
    p = correct / n
    return {
        "score": _pct(p * 100),
        "correct": correct,
        "n": n,
        "by_type": {t: round(sum(v) / len(v) * 100) for t, v in by_type.items()},
        "se": round(_se(p, n), 1),
        "norms": False,
        "method": "Когнитивное рассуждение (авторские задания), " + bank.VERSION,
    }


def score_sjt(answers: dict, items: dict) -> dict | None:
    total = 0.0
    n = 0
    comp: dict[str, list[float]] = defaultdict(list)
    for _qid, it, val in _of(items, "sjt", answers):
        sc = catalog.option_score(it, val)
        if sc is None or sc[1] <= 0:
            continue
        rel = sc[0] / sc[1]
        total += rel
        n += 1
        comp[it.get("tag") or "custom"].append(rel)
    if not n:
        return None
    p = total / n
    return {
        "score": _pct(p * 100),
        "n": n,
        "competencies": {c: round(sum(v) / len(v) * 100) for c, v in comp.items()},
        "se": round(_se(p, n), 1),
        "method": "Ситуационные задания (SJT), " + bank.VERSION,
    }


def open_answer_score(resp) -> float | None:
    """Ручная оценка рекрутера приоритетнее оценки ИИ. Шкала 1..5 → 0..100."""
    s = resp.manual_score if resp.manual_score is not None else (resp.ai_score or {}).get("score")
    if s is None:
        return None
    return _pct((float(s) - 1) / 4 * 100)


def score_open(responses: dict, items: dict) -> dict | None:
    scores = []
    for qid, resp in responses.items():
        it = items.get(qid)
        if it and it["category"] == "open":
            s = open_answer_score(resp)
            if s is not None:
                scores.append(s)
    if not scores:
        return None
    return {"score": _pct(sum(scores) / len(scores)), "n": len(scores), "method": "Открытые ответы по рубрике (ИИ или эксперт)"}


def score_motivation(answers: dict, items: dict) -> dict | None:
    vals = []
    for _qid, it, val in _of(items, "motivation", answers):
        sc = catalog.option_score(it, val)
        if sc and sc[1] > 0:
            vals.append(sc[0] / sc[1])
    if not vals:
        return None
    return {"score": _pct(sum(vals) / len(vals) * 100), "n": len(vals), "method": "Мотивация и доступность"}


# ---------------- компоненты, зависящие от роли ----------------

def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().replace("ё", "е")).strip()


def skill_in_text(skill: str, text: str) -> bool:
    s = _norm(skill)
    if not s:
        return False
    pattern = r"(?<![\w])" + re.escape(s) + r"(?![\w])"
    return re.search(pattern, text) is not None


def score_experience(role, cv_text: str, cv_data: dict) -> dict | None:
    req = [s for s in (role.required_skills or []) if s.strip()]
    nice = [s for s in (role.nice_skills or []) if s.strip()]
    if not (req or nice):
        return None
    corpus = _norm(cv_text or "")
    extracted = " | ".join(_norm(x) for x in (cv_data or {}).get("skills", []) if isinstance(x, str))
    if not corpus and not extracted:
        return None
    full = corpus + " | " + extracted
    req_found = [s for s in req if skill_in_text(s, full)]
    nice_found = [s for s in nice if skill_in_text(s, full)]
    parts = []
    if req:
        parts.append((0.75 if nice else 1.0, len(req_found) / len(req)))
    if nice:
        parts.append((0.25 if req else 1.0, len(nice_found) / len(nice)))
    p = sum(w * v for w, v in parts)
    n = len(req) + len(nice)
    return {
        "score": _pct(p * 100),
        "n": n,
        "se": round(_se(p, n), 1),
        "matched_required": req_found,
        "missing_required": [s for s in req if s not in req_found],
        "matched_nice": nice_found,
        "method": "Совпадение навыков роли с текстом резюме",
    }


def score_work_sample(role, answers: dict, responses: dict, items: dict) -> dict | None:
    vals, details = [], []
    for it in items.values():
        if it["category"] != "work" or (it["role"] and it["role"] != role.pk):
            continue
        qid = it["qid"]
        if qid not in answers:
            continue
        if it["type"] == "choice":
            sc = catalog.option_score(it, answers[qid])
            if sc is None or sc[1] <= 0:
                continue
            s = sc[0] / sc[1] * 100
        else:
            s = open_answer_score(responses[qid])
            if s is None:
                details.append({"qid": qid, "score": None})
                continue
        vals.append(s)
        details.append({"qid": qid, "score": round(s, 1)})
    if not vals:
        return None
    p = sum(vals) / len(vals) / 100
    return {"score": _pct(p * 100), "n": len(vals), "se": round(_se(p, len(vals)), 1), "items": details, "method": "Задания работодателя"}


def score_profile_fit(role, profile: dict | None) -> dict | None:
    targets = {k: v for k, v in (role.profile_targets or {}).items() if v in TARGET_LEVELS}
    if not targets or not profile:
        return None
    diffs, used = [], []
    for key, level in targets.items():
        t = (profile.get("traits") or {}).get(key)
        if not t:
            continue
        diffs.append(abs(t["score"] - TARGET_LEVELS[level]))
        used.append(key)
    if not diffs:
        return None
    fit = 100 - (sum(diffs) / len(diffs)) * (100 / 75)
    return {"score": _pct(fit), "n": len(used) * 4, "se": 12.0, "traits": used, "method": "Близость рабочего профиля к целевому"}


# ---------------- итог по роли ----------------

def role_fit(weights: dict, components: dict) -> dict:
    total_w = sum(weights.values()) or 1
    used = {k: c for k, c in components.items() if c is not None and weights.get(k, 0) > 0}
    used_w = sum(weights[k] for k in used)
    out_components = {}
    for k, w in weights.items():
        c = components.get(k)
        out_components[k] = {
            "weight": w,
            "score": c["score"] if c else None,
            "used": k in used,
            "n": c.get("n") if c else 0,
            "method": c.get("method") if c else None,
        }
    if not used_w:
        return {"fit": None, "low": None, "high": None, "confidence": 0, "insufficient": True, "components": out_components}
    fit = sum(weights[k] * used[k]["score"] for k in used) / used_w
    var = sum(((weights[k] / used_w) * used[k].get("se", 15.0)) ** 2 for k in used)
    half = 1.645 * math.sqrt(var)  # 90% интервал
    confidence = round(used_w / total_w, 2)
    core_present = any(k in used for k in ("work_sample", "interview"))
    return {
        "fit": round(fit, 1),
        "low": round(max(0, fit - half), 1),
        "high": round(min(100, fit + half), 1),
        "confidence": confidence,
        "insufficient": confidence < 0.5 or not core_present,
        "components": out_components,
    }


def compute(application, responses: dict) -> dict:
    """
    Полный расчёт для отклика.
    responses: {qid: Response}
    Возвращает словарь с полями для сохранения в Application.
    """
    campaign = application.campaign
    weights = campaign.get_weights()
    answers = {qid: r.value for qid, r in responses.items()}
    items = catalog.item_map(campaign)

    profile = score_profile(answers, items) if campaign.include_profile else None
    cognitive = score_cognitive(answers, items) if campaign.include_cognitive else None
    sjt = score_sjt(answers, items)
    open_ = score_open(responses, items) if campaign.include_open else None
    motivation = score_motivation(answers, items)

    interview = None
    if sjt and open_:
        s = 0.7 * sjt["score"] + 0.3 * open_["score"]
        interview = {"score": _pct(s), "n": sjt["n"] + open_["n"], "se": sjt["se"], "method": "SJT 70% + открытые ответы 30%"}
    elif sjt:
        interview = {**sjt, "method": sjt["method"] + " (открытые ответы ещё не оценены)"}

    role_scores = {}
    best_role, best_fit = None, -1.0
    for role in campaign.roles.all():
        comps = {
            "work_sample": score_work_sample(role, answers, responses, items),
            "interview": interview,
            "cognitive": {**cognitive, "se": cognitive["se"]} if cognitive else None,
            "experience": score_experience(role, application.cv_text, application.cv_data),
            "profile": score_profile_fit(role, profile) if campaign.include_profile else None,
            "motivation": motivation,
        }
        rf = role_fit(weights, comps)
        exp = comps["experience"]
        rf["skills"] = {
            "matched_required": exp["matched_required"] if exp else [],
            "missing_required": exp["missing_required"] if exp else list(role.required_skills or []),
            "matched_nice": exp["matched_nice"] if exp else [],
        }
        role_scores[str(role.pk)] = rf
        if rf["fit"] is not None and not rf["insufficient"] and rf["fit"] > best_fit:
            best_fit, best_role = rf["fit"], role

    return {
        "profile": profile or {},
        "results": {
            "cognitive": cognitive,
            "sjt": sjt,
            "open": open_,
            "interview": interview,
            "motivation": motivation,
            "growth": growth_index(profile, cognitive, sjt),
        },
        "role_scores": role_scores,
        "recommended_role": best_role,
        "scoring_version": SCORING_VERSION,
    }


def growth_index(profile, cognitive, sjt) -> float | None:
    """Потенциал роста для Team Builder: обучаемость = логика + открытость + SJT «обучение»."""
    parts = []
    if cognitive:
        parts.append(cognitive["score"])
    if profile and (profile.get("traits") or {}).get("openness"):
        parts.append(profile["traits"]["openness"]["score"])
    if sjt and "learning" in (sjt.get("competencies") or {}):
        parts.append(sjt["competencies"]["learning"])
    return round(sum(parts) / len(parts), 1) if parts else None


def fit_for_role(application, role) -> dict:
    """Пересчёт соответствия кандидата произвольной роли (кадровый резерв → новая вакансия)."""
    res = application.results or {}
    weights = role.campaign.get_weights()
    comps = {
        "work_sample": None,  # задания резерва не относятся к новой роли
        "interview": res.get("interview"),
        "cognitive": res.get("cognitive"),
        "experience": score_experience(role, application.cv_text, application.cv_data),
        "profile": score_profile_fit(role, application.profile or None),
        "motivation": res.get("motivation"),
    }
    rf = role_fit(weights, comps)
    rf["insufficient"] = rf["confidence"] < 0.5
    return rf
