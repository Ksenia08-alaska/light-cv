"""Отчёт «Пульса команды»: данные для PDF-страницы и файл Excel. Только видимые пользователю команды, с порогом анонимности."""

from __future__ import annotations

import io
from collections import Counter

from django.utils import timezone
from openpyxl import Workbook

from apps.recruiting.services.export import _sheet

from .models import HelpRequest, PulseCycle, Signal
from .questions import HELP_TOPICS, INDEX_ORDER, INDICES
from .service import after_value, cycles_data, history, settings_for

KIND = {"drop_red": "Резкое снижение", "drop_yellow": "Снижение", "workload": "Нагрузка", "safety": "Безопасность", "participation": "Мало ответов", "plan": "План улучшений"}
SSTATUS = {"new": "Новый", "reviewed": "Рассмотрен", "action": "Есть план", "closed": "Закрыт"}
HSTATUS = {"new": "Новый", "in_progress": "В работе", "closed": "Решено"}
RATE = {"ok": "достаточно для динамики", "indicative": "ориентировочно", "low": "мало для выводов", "none": "нет данных"}


def _review(org, team, lang):
    """Итог по команде для отчёта: что просело, сильные стороны и рекомендуемые меры (по правилам, без ИИ)."""
    from .playbook import analyze

    r = analyze(org, team, lang, use_ai=False)
    return {"state": r["state"], "problems": r["problems"], "strengths": r["strengths"],
            "measures": [{"title": m["title"], "check": m["check"], "source": m["source"]["name"]} for m in r["measures"]]}


def build(org, teams, *, cycles: int = 6, help_qs=None, adaptation=None, lang: str = "ru") -> dict:
    s = settings_for(org)
    data = cycles_data(org, cycles)
    labels = {k: INDICES[k][lang if lang in ("en", "id") else "ru"] for k in INDEX_ORDER}
    team_rows = []
    for t in teams:
        hist = history(org, t.pk, data=data)
        sigs = list(Signal.objects.filter(team=t, cycle__number__in=[h["cycle"] for h in hist]).select_related("cycle").order_by("cycle__number"))
        team_rows.append({
            "id": t.pk, "name": t.name, "manager": str(t.manager) if t.manager_id else "", "employees": t.employees.filter(is_active=True).count(),
            "history": hist,
            "review": _review(org, t, lang),
            "signals": [{"cycle": x.cycle.number, "kind": KIND.get(x.kind, x.kind), "kind_code": x.kind, "status_code": x.status, "index_code": x.index, "index": labels.get(x.index, ""), "value": x.value, "delta": x.delta,
                         "status": SSTATUS.get(x.status, x.status), "plan": x.action_text, "owner": x.action_owner, "due": x.action_due,
                         "after": (after_value(hist, x.index, x.cycle.number) or {}).get("indices", {}).get(x.index) if x.index else None}
                        for x in sigs],
        })
    custom = {}
    for c in PulseCycle.objects.filter(organization=org).exclude(custom=[]):
        custom.update({q["code"]: q["text"] for q in c.custom})
    helps = list(help_qs) if help_qs is not None else []
    return {
        "org": org.name, "generated_at": timezone.now(), "min_group": s.min_group, "labels": labels, "custom": custom,
        "org_trend": history(org, None, data=data) if teams and len(teams) == org.health_teams.count() else None,
        "teams": team_rows,
        "help": {"total": len(helps), "open": len([h for h in helps if h.status != "closed"]),
                 "by_topic": [{"topic": HELP_TOPICS.get(k, {}).get("ru", k), "n": n} for k, n in Counter(h.topic for h in helps).most_common()],
                 "anonymous": len([h for h in helps if h.mode == "anonymous"])},
        "adaptation": adaptation or [],
    }


def xlsx(rep: dict) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    labels = rep["labels"]
    keys = list(labels)
    _sheet(wb, "Сводка", ["Параметр", "Значение"], [
        ["Компания", rep["org"]], ["Сформирован", rep["generated_at"].strftime("%d.%m.%Y %H:%M")],
        ["Порог анонимности", f"{rep['min_group']} ответов"], ["Команд в отчёте", len(rep["teams"])],
        ["Обращений за помощью", rep["help"]["total"]], ["Из них открыто", rep["help"]["open"]],
        ["Примечание", "Шкалы 0–100, самооценка рабочей среды — не диагноз и не оценка эффективности. "
                       "Команды с числом ответов ниже порога не раскрываются."],
    ])
    rows = []
    for t in rep["teams"]:
        last = next((h for h in reversed(t["history"]) if h["status"] == "closed"), t["history"][-1] if t["history"] else None)
        if not last:
            rows.append([t["name"], t["manager"], t["employees"], "", "", "", "нет данных"] + [""] * len(keys))
            continue
        hidden = last["suppressed"]
        rows.append([t["name"], t["manager"], t["employees"], last["cycle"], f"{last['completed']}/{last['assigned']}",
                     None if hidden else last["total"], "скрыто: мало ответов" if hidden else RATE.get(last["rate_status"], "")]
                    + [None if hidden else last["indices"].get(k) for k in keys])
    _sheet(wb, "Команды", ["Команда", "Руководитель", "Сотрудников", "Опрос №", "Ответили", "Общий индекс", "Статус"] + [labels[k] for k in keys], rows)

    rows = []
    for t in rep["teams"]:
        for h in t["history"]:
            hidden = h["suppressed"]
            rows.append([t["name"], h["cycle"], h["date"], f"{h['completed']}/{h['assigned']}", None if hidden else h["total"]]
                        + [None if hidden else h["indices"].get(k) for k in keys]
                        + [None if hidden else (h.get("custom") or {}).get(code) for code in rep["custom"]])
    _sheet(wb, "Динамика", ["Команда", "Опрос №", "Дата", "Ответили", "Общий индекс"] + [labels[k] for k in keys] + list(rep["custom"].values()), rows)

    rows = []
    for t in rep["teams"]:
        rv = t.get("review") or {}
        if rv.get("state") in (None, "no_data"):
            continue
        rows.append([t["name"],
                     "; ".join(f"{p['label']} {p['value']}" + (f" ({p['delta']:+.0f})" if p["delta"] is not None else "") for p in rv["problems"]) or "в норме",
                     "; ".join(f"{s['label']} {s['value']}" for s in rv["strengths"]),
                     "\n".join(f"{m['title']} — {m['check']} [{m['source']}]" for m in rv["measures"])])
    if rows:
        _sheet(wb, "Разбор и решения", ["Команда", "Что просело", "Сильные стороны", "Рекомендуемые меры (проверка, источник)"], rows)

    rows = [[t["name"], x["cycle"], x["kind"], x["index"], x["value"], x["delta"], x["status"], x["plan"], x["owner"], x["due"], x["after"]]
            for t in rep["teams"] for x in t["signals"]]
    _sheet(wb, "Сигналы и планы", ["Команда", "Опрос №", "Сигнал", "Шкала", "Значение", "Изменение", "Статус", "План действий", "Ответственный", "Срок",
                                   "Стало после"], rows)
    _sheet(wb, "Обращения", ["Тема", "Количество"], [[x["topic"], x["n"]] for x in rep["help"]["by_topic"]]
           + [["Всего", rep["help"]["total"]], ["Анонимных", rep["help"]["anonymous"]], ["Открыто", rep["help"]["open"]]])
    if rep["adaptation"]:
        st = {"done": "пройден", "sent": "отправлен", "expired": "не пройден", "planned": "запланирован", "missed": "не отправлялся"}
        rows = []
        for e in rep["adaptation"]:
            for sg in e["stages"]:
                sm = e.get("summary") or {}
                rows.append([e["full_name"], e["team"], e["hired_at"], f"{sg['day']} дней", st.get(sg["status"], sg["status"]), sg["score"],
                             sg["low"] or None, "да" if sg["contact"] not in ("", "none") else "", sm.get("label", ""), ", ".join(sm.get("issues", []))])
        _sheet(wb, "Адаптация", ["Сотрудник", "Команда", "Дата выхода", "Этап", "Статус", "Балл 0–100", "Низких ответов", "Просил разговор",
                                 "Итог", "Что мешает"], rows)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
