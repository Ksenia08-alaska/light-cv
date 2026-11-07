"""
Integrity-сигналы. Показываются отдельно от Role Fit и никогда не являются доказательством.
Уровни: low — низкий риск, review — требуется проверка, high — высокий уровень сигналов.
"""

from difflib import SequenceMatcher

from apps.recruiting.models import AssessmentSession, IntegrityEvent, Response

LABELS = {
    "tab_hidden": ("Переключение вкладки / сворачивание", "Tab switch / window hidden", "Berpindah tab / jendela diminimalkan"),
    "long_hidden": ("Долгое отсутствие на странице", "Long time away from the page", "Lama meninggalkan halaman"),
    "paste": ("Вставка крупного фрагмента текста", "Large text paste", "Menempelkan teks dalam jumlah besar"),
    "fast_answers": ("Аномально быстрые ответы в когнитивном блоке", "Unusually fast answers in the reasoning block", "Jawaban sangat cepat di bagian penalaran"),
    "shared_device": ("То же устройство/сеть, что у другого кандидата", "Same device/network as another candidate", "Perangkat/jaringan sama dengan kandidat lain"),
    "duplicate_answer": ("Совпадение открытого ответа с другим кандидатом", "Open answer matches another candidate", "Jawaban terbuka sama dengan kandidat lain"),
    "annulled": ("Прерванная попытка (Strict Mode)", "Interrupted attempt (Strict Mode)", "Percobaan terputus (Strict Mode)"),
}


def analyze(application) -> dict:
    sessions = list(application.sessions.all())
    submitted = next((s for s in sessions if s.status == AssessmentSession.Status.SUBMITTED), None)
    events = list(IntegrityEvent.objects.filter(session__application=application))
    items, points = [], 0

    hidden = [e for e in events if e.kind == "tab_hidden"]
    if hidden:
        points += min(len(hidden), 4)
        items.append({"kind": "tab_hidden", "count": len(hidden), "at": [e.created_at.isoformat() for e in hidden[:20]]})
    long_hidden = [e for e in hidden if (e.detail or {}).get("ms", 0) > 30000]
    if long_hidden:
        points += 1
        items.append({"kind": "long_hidden", "count": len(long_hidden), "at": [e.created_at.isoformat() for e in long_hidden[:20]]})
    pastes = [e for e in events if e.kind == "paste" and (e.detail or {}).get("length", 0) >= 200]
    if pastes:
        points += 2 * min(len(pastes), 2)
        items.append({"kind": "paste", "count": len(pastes), "at": [e.created_at.isoformat() for e in pastes], "qids": [e.qid for e in pastes]})

    responses = list(Response.objects.filter(session=submitted)) if submitted else []
    fast = [r for r in responses if r.qid.startswith("cg:") and 0 < r.time_ms < 2500]
    if len(fast) >= 3:
        points += 2
        items.append({"kind": "fast_answers", "count": len(fast)})

    annulled = [s for s in sessions if s.status == AssessmentSession.Status.ANNULLED]
    if annulled:
        items.append({"kind": "annulled", "count": len(annulled), "note": "не считается нарушением"})

    if submitted and (submitted.ip or submitted.user_agent):
        others = AssessmentSession.objects.filter(
            application__campaign=application.campaign, status=AssessmentSession.Status.SUBMITTED,
            ip=submitted.ip, user_agent=submitted.user_agent,
        ).exclude(application=application)
        if submitted.ip and others.exists():
            points += 2
            items.append({"kind": "shared_device", "count": others.count()})

    opens = [r for r in responses if r.qid.startswith(("op:", "cq:")) and isinstance(r.value, str) and len(r.value) > 80]
    if opens:
        other_answers = Response.objects.filter(
            session__application__campaign=application.campaign, session__status="submitted", qid__in=[r.qid for r in opens]
        ).exclude(session__application=application).values_list("qid", "value")[:500]
        dup = 0
        for r in opens:
            for qid, val in other_answers:
                if qid == r.qid and isinstance(val, str) and SequenceMatcher(None, r.value[:1500], val[:1500]).ratio() > 0.9:
                    dup += 1
                    break
        if dup:
            points += 3
            items.append({"kind": "duplicate_answer", "count": dup})

    level = "low" if points < 3 else ("review" if points < 6 else "high")
    for it in items:
        ru, en, id_ = LABELS.get(it["kind"], (it["kind"], it["kind"], it["kind"]))
        it["ru"], it["en"], it["id"] = ru, en, id_
    return {"level": level, "points": points, "items": items}
