"""
Тексты для отчётов на основе правил (работают без ИИ).
Формулировки вероятностные: «Результаты указывают…», «Может предпочитать…», «Стоит проверить на интервью».
"""

from apps.recruiting.bank import v1 as bank

COMP_LABELS = {
    "work_sample": ("Рабочие задания", "Work tasks"),
    "interview": ("Ситуации и открытые ответы", "Situations and open answers"),
    "cognitive": ("Когнитивное рассуждение", "Cognitive reasoning"),
    "experience": ("Релевантный опыт", "Relevant experience"),
    "profile": ("Рабочий профиль", "Work profile"),
    "motivation": ("Мотивация и доступность", "Motivation and availability"),
}

TRAIT_TEXT = {
    "social": {
        "high": ("Может уверенно чувствовать себя в общении и публичных задачах.", "May feel confident in communication-heavy and public tasks.",
                 "Даёт энергию в общении — стоит давать роль, где нужно выходить на людей.", "Brings energy to interactions — give tasks that involve reaching out to people."),
        "low": ("Может предпочитать сосредоточенную самостоятельную работу.", "May prefer focused, independent work.",
                "Лучше раскрывается при письменной коммуникации и понятных зонах ответственности.", "Thrives with written communication and clear areas of ownership."),
    },
    "cooperation": {
        "high": ("Результаты указывают на ориентацию на команду и учёт интересов других.", "Results suggest a team orientation and consideration for others.",
                 "Хорошо работает в паре и в кросс-функциональных задачах.", "Works well in pairs and cross-functional tasks."),
        "low": ("Может прямо отстаивать свою позицию.", "May advocate their position directly.",
                "Ценит прямую и аргументированную обратную связь.", "Values direct, well-argued feedback."),
    },
    "organization": {
        "high": ("Результаты указывают на системность и надёжность в выполнении задач.", "Results suggest a systematic and reliable approach to tasks.",
                 "Даёт результат при чётких сроках и понятных критериях готовности.", "Delivers best with clear deadlines and definitions of done."),
        "low": ("Может предпочитать гибкий подход к планированию.", "May prefer a flexible approach to planning.",
                "Полезны промежуточные контрольные точки и общий трекер задач.", "Benefits from interim checkpoints and a shared task tracker."),
    },
    "stability": {
        "high": ("Может сохранять спокойствие в напряжённых рабочих ситуациях.", "May stay calm in stressful work situations.",
                 "Подходит для задач с неопределённостью и сжатыми сроками.", "Suited to tasks with uncertainty and tight deadlines."),
        "low": ("В период высокой нагрузки может требоваться больше ясности и поддержки.", "During heavy workload may need more clarity and support.",
                "Важно заранее обозначать приоритеты и не менять их без объяснения.", "Set priorities early and explain any changes."),
    },
    "openness": {
        "high": ("Результаты указывают на интерес к новым идеям и абстрактным задачам.", "Results suggest interest in new ideas and abstract problems.",
                 "Стоит давать задачи на улучшение процессов и поиск решений.", "Give tasks around improving processes and finding solutions."),
        "low": ("Может предпочитать проверенные, практичные подходы.", "May prefer proven, practical approaches.",
                "Лучше работает по понятным регламентам и примерам.", "Works best with clear procedures and examples."),
    },
}


def _level(score):
    if score is None:
        return None
    if score >= 62:
        return "high"
    if score <= 38:
        return "low"
    return None


def rules_insights(application, lang: str = "ru") -> dict:
    li = 1 if lang == "en" else 0
    rs = application.role_scores or {}
    role_id = str(application.recommended_role_id) if application.recommended_role_id else (next(iter(rs), None))
    comps = (rs.get(role_id) or {}).get("components", {}) if role_id else {}
    scored = [(k, c["score"]) for k, c in comps.items() if c.get("used") and c.get("score") is not None]
    scored.sort(key=lambda x: -x[1])

    strengths, limitations, tips, questions = [], [], [], []
    for k, s in scored[:2]:
        if s >= 60:
            strengths.append({"text": (f"Высокий результат: {COMP_LABELS[k][0].lower()} ({s:.0f}%)." if not li else f"Strong result: {COMP_LABELS[k][1].lower()} ({s:.0f}%)."), "sources": [k]})
    for i, (k, s) in enumerate(scored[::-1][:2]):
        if s < 50 or (i == 0 and len(scored) > 2):
            if s < 50:
                limitations.append({"text": (f"Стоит проверить на интервью: {COMP_LABELS[k][0].lower()} ({s:.0f}%)." if not li else f"Worth checking in the interview: {COMP_LABELS[k][1].lower()} ({s:.0f}%)."), "sources": [k]})
            questions.append({"text": ({
                "work_sample": ("Разберите вместе одно из рабочих заданий: как бы вы решали его сейчас?", "Walk through one of the work tasks together: how would you approach it now?"),
                "interview": ("Расскажите о ситуации, когда приоритеты конфликтовали. Как вы решили?", "Tell me about a time priorities conflicted. How did you resolve it?"),
                "cognitive": ("Дайте небольшую задачу на анализ данных и попросите рассуждать вслух.", "Give a short data-analysis problem and ask them to think aloud."),
                "experience": ("Какие из ключевых навыков роли вы применяли на практике? Приведите пример.", "Which of the role's key skills have you used in practice? Give an example."),
                "profile": ("Опишите идеальные для вас условия работы и формат обратной связи.", "Describe your ideal working conditions and feedback format."),
                "motivation": ("Что для вас важно в графике и формате работы?", "What matters to you in schedule and work format?"),
            }[k][li]), "sources": [k]})

    traits = (application.profile or {}).get("traits") or {}
    for key, t in traits.items():
        if not t:
            continue
        lvl = _level(t["score"])
        if not lvl:
            continue
        texts = TRAIT_TEXT[key][lvl]
        item = {"text": texts[li], "sources": ["profile"]}
        if lvl == "high":
            strengths.append(item)
        elif key in {"organization", "stability"}:
            limitations.append(item)
        tips.append({"text": texts[2 + li], "sources": ["profile"]})

    for c in application.cv_checks or []:
        if c.get("severity") == "check":
            questions.append({"text": c["en" if li else "ru"], "sources": ["cv"]})

    rf = rs.get(role_id) or {}
    if rf.get("insufficient"):
        summary = "Недостаточно данных для уверенного вывода." if not li else "Not enough data for a confident conclusion."
    elif rf.get("fit") is not None:
        role_title = application.recommended_role.title if application.recommended_role else ""
        summary = (f"Результаты указывают на соответствие роли «{role_title}» на уровне {rf['fit']:.0f}% "
                   f"(интервал {rf['low']:.0f}–{rf['high']:.0f}%)." if not li else
                   f"Results suggest a {rf['fit']:.0f}% fit for “{role_title}” (range {rf['low']:.0f}–{rf['high']:.0f}%).")
    else:
        summary = ""
    return {
        "source": "rules",
        "language": lang,
        "summary": summary,
        "strengths": strengths[:5],
        "limitations": limitations[:4],
        "manager_tips": tips[:4],
        "interview_questions": questions[:6],
    }


def candidate_report(application, lang: str = "ru") -> dict:
    """Нейтральный отчёт для кандидата: сильные стороны, стиль, рекомендации, права."""
    li = 1 if lang == "en" else 0
    traits = (application.profile or {}).get("traits") or {}
    ranked = sorted([(k, t["score"]) for k, t in traits.items() if t], key=lambda x: -x[1])
    strengths, style, growth = [], [], []
    for key, s in ranked[:2]:
        lvl = "high" if s >= 50 else "low"
        strengths.append(TRAIT_TEXT[key][lvl][li].replace("Результаты указывают на ", "").replace("Results suggest ", "").capitalize())
    for key, s in ranked:
        style.append(TRAIT_TEXT[key]["high" if s >= 50 else "low"][2 + li])
    res = application.results or {}
    if (res.get("sjt") or {}).get("competencies"):
        comps = res["sjt"]["competencies"]
        weakest = min(comps, key=comps.get)
        growth.append({
            "priorities": ("Тренируйте договорённость о приоритетах и сроках.", "Practise agreeing on priorities and timelines."),
            "responsibility": ("Сообщайте о рисках и ошибках как можно раньше.", "Flag risks and mistakes as early as possible."),
            "clarity": ("Уточняйте ожидаемый результат перед началом работы.", "Clarify the expected outcome before starting."),
            "client": ("Отрабатывайте сложные разговоры с клиентами по схеме «услышать — признать — предложить шаги».", "Practise difficult client conversations: listen, acknowledge, propose next steps."),
            "teamwork": ("Аргументируйте позицию данными и поддерживайте командное решение.", "Back your position with data and support the team decision."),
            "learning": ("Осваивайте новые инструменты через документацию и практику.", "Learn new tools through docs and practice."),
            "feedback": ("Просите конкретные примеры в обратной связи.", "Ask for specific examples when receiving feedback."),
        }.get(weakest, ("", ""))[li])
    return {
        "strengths": strengths,
        "style": style[:3],
        "growth": [g for g in growth if g],
        "usage": ("Ваши результаты увидит только работодатель этой вакансии. Окончательное решение принимает человек, а не система."
                  if not li else "Only the employer for this vacancy will see your results. A person, not the system, makes the final decision."),
    }


def trait_labels(lang="ru"):
    li = "en" if lang == "en" else "ru"
    return {v["key"]: v[li] for v in bank.TRAITS.values()}
