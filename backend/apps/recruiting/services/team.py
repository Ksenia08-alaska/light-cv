"""
Team Builder: распределение кандидатов по ролям с учётом числа мест.

Три варианта:
* max_fit   — максимальная сумма соответствия (венгерский алгоритм);
* balanced  — максимизируем самое слабое назначение, затем сумму (бутылочное горлышко + венгерский);
* growth    — 60% соответствие роли + 40% потенциал роста.
Один кандидат занимает не больше одного места. Демографические признаки не используются.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment

from apps.recruiting.models import Application, Campaign
from apps.recruiting.services.scoring import skill_in_text, _norm

BIG = 1e6


def _eligible_apps(campaign: Campaign):
    return list(
        campaign.applications.filter(status=Application.Status.SUBMITTED)
        .exclude(pipeline__in=[Application.Pipeline.REJECTED, Application.Pipeline.WITHDRAWN])
        .select_related("candidate")
    )


def _assign(score: np.ndarray, allowed: np.ndarray):
    cost = np.where(allowed, -score, BIG)
    rows, cols = linear_sum_assignment(cost)
    return [(r, c) for r, c in zip(rows, cols) if allowed[r, c]]


def _balanced(fit: np.ndarray, allowed: np.ndarray, need: int):
    values = sorted({float(v) for v in fit[allowed]}, reverse=True)
    best = None
    lo, hi = 0, len(values) - 1
    # ищем максимальный порог T, при котором можно закрыть need мест назначениями с fit >= T
    while lo <= hi:
        mid = (lo + hi) // 2
        t = values[mid]
        mask = allowed & (fit >= t)
        pairs = _assign(fit, mask)
        if len(pairs) >= need:
            best = pairs
            hi = mid - 1
        else:
            lo = mid + 1
    return best or _assign(fit, allowed)


def build(campaign: Campaign) -> dict:
    roles = list(campaign.roles.all())
    apps = _eligible_apps(campaign)
    slots = [(r, i) for r in roles for i in range(max(1, r.seats))]
    if not roles or not apps:
        return {"variants": [], "slots": len(slots), "candidates": len(apps)}

    n, m = len(apps), len(slots)
    fit = np.zeros((n, m))
    allowed = np.zeros((n, m), dtype=bool)
    growth = np.zeros(n)
    for i, a in enumerate(apps):
        g = (a.results or {}).get("growth")
        growth[i] = g if g is not None else 0
        for j, (role, _) in enumerate(slots):
            rs = (a.role_scores or {}).get(str(role.pk)) or {}
            if rs.get("fit") is not None and not rs.get("insufficient"):
                fit[i, j] = rs["fit"]
                allowed[i, j] = True

    need = min(n, m, int(allowed.any(axis=0).sum()))
    variants_raw = {
        "max_fit": _assign(fit, allowed),
        "balanced": _balanced(fit, allowed, need),
        "growth": _assign(0.6 * fit + 0.4 * growth[:, None], allowed),
    }

    variants = []
    for key, pairs in variants_raw.items():
        taken = {r for r, _ in pairs}
        members = []
        for r, c in sorted(pairs, key=lambda x: (roles.index(slots[x[1]][0]), -fit[x[0], x[1]])):
            a, role = apps[r], slots[c][0]
            members.append({
                "role_id": role.pk, "role": role.title, "application_id": a.pk,
                "candidate": a.candidate.full_name, "fit": round(float(fit[r, c]), 1),
                "growth": round(float(growth[r]), 1),
            })
        filled = {}
        for mbr in members:
            filled[mbr["role_id"]] = filled.get(mbr["role_id"], 0) + 1
        open_seats = [{"role_id": r.pk, "role": r.title, "open": max(1, r.seats) - filled.get(r.pk, 0)} for r in roles if max(1, r.seats) - filled.get(r.pk, 0) > 0]

        # покрытие обязательных навыков ролей навыками назначенных людей
        req_total, req_covered, uncovered = 0, 0, []
        for role in roles:
            people = [apps[r] for r, c in pairs if slots[c][0].pk == role.pk]
            corpus = " | ".join(_norm(p.cv_text or "") + " | " + " | ".join(_norm(s) for s in (p.cv_data or {}).get("skills", []) if isinstance(s, str)) for p in people)
            for s in role.required_skills or []:
                req_total += 1
                if corpus and skill_in_text(s, corpus):
                    req_covered += 1
                else:
                    uncovered.append({"role": role.title, "skill": s})

        reserves = []
        for role in roles:
            cols = [j for j, (r, _) in enumerate(slots) if r.pk == role.pk]
            cand = [(i, fit[i, cols[0]]) for i in range(n) if i not in taken and allowed[i, cols[0]]]
            cand.sort(key=lambda x: -x[1])
            reserves.append({"role_id": role.pk, "role": role.title,
                             "candidates": [{"application_id": apps[i].pk, "candidate": apps[i].candidate.full_name, "fit": round(float(f), 1)} for i, f in cand[:3]]})

        fits = [mb["fit"] for mb in members]
        variants.append({
            "key": key,
            "members": members,
            "avg_fit": round(sum(fits) / len(fits), 1) if fits else None,
            "min_fit": min(fits) if fits else None,
            "coverage": round(req_covered / req_total * 100) if req_total else None,
            "uncovered_skills": uncovered,
            "open_seats": open_seats,
            "reserves": reserves,
        })
    return {"variants": variants, "slots": m, "candidates": n}
