"""
Тексты для отчётов на основе правил (работают без ИИ).
Формулировки вероятностные: «Результаты указывают…», «Может предпочитать…», «Стоит проверить на интервью».
"""

from apps.recruiting.bank import v1 as bank

COMP_LABELS = {
    "work_sample": ("Рабочие задания", "Work tasks", "Tugas kerja"),
    "interview": ("Ситуации и открытые ответы", "Situations and open answers", "Situasi dan jawaban terbuka"),
    "cognitive": ("Когнитивное рассуждение", "Cognitive reasoning", "Penalaran kognitif"),
    "experience": ("Релевантный опыт", "Relevant experience", "Pengalaman relevan"),
    "profile": ("Рабочий профиль", "Work profile", "Profil kerja"),
    "motivation": ("Мотивация и доступность", "Motivation and availability", "Motivasi dan ketersediaan"),
}

# индонезийский: (описание, совет руководителю) для каждого уровня
TRAIT_TEXT_ID = {
    "social": {
        "high": ("Kemungkinan merasa percaya diri dalam tugas yang banyak melibatkan komunikasi dan tampil di depan umum.",
                 "Membawa energi dalam interaksi — berikan tugas yang melibatkan menjangkau orang lain."),
        "low": ("Kemungkinan lebih menyukai pekerjaan mandiri yang fokus.",
                "Berkembang dengan komunikasi tertulis dan area tanggung jawab yang jelas."),
    },
    "cooperation": {
        "high": ("Hasil menunjukkan orientasi pada tim dan kepedulian terhadap kepentingan orang lain.",
                 "Bekerja baik secara berpasangan dan dalam tugas lintas fungsi."),
        "low": ("Kemungkinan menyampaikan pendapatnya secara langsung.",
                "Menghargai umpan balik yang langsung dan beralasan."),
    },
    "organization": {
        "high": ("Hasil menunjukkan pendekatan yang sistematis dan andal dalam menyelesaikan tugas.",
                 "Memberikan hasil terbaik dengan tenggat yang jelas dan kriteria selesai yang dipahami."),
        "low": ("Kemungkinan lebih menyukai pendekatan perencanaan yang fleksibel.",
                "Terbantu dengan titik pemeriksaan sementara dan pelacak tugas bersama."),
    },
    "stability": {
        "high": ("Kemungkinan tetap tenang dalam situasi kerja yang menegangkan.",
                 "Cocok untuk tugas dengan ketidakpastian dan tenggat yang ketat."),
        "low": ("Saat beban kerja tinggi, mungkin membutuhkan kejelasan dan dukungan lebih.",
                "Tetapkan prioritas sejak awal dan jelaskan setiap perubahan."),
    },
    "openness": {
        "high": ("Hasil menunjukkan minat pada ide baru dan masalah abstrak.",
                 "Berikan tugas untuk memperbaiki proses dan mencari solusi."),
        "low": ("Kemungkinan lebih menyukai pendekatan yang praktis dan sudah terbukti.",
                "Bekerja paling baik dengan prosedur dan contoh yang jelas."),
    },
}

QUESTION_ID = {
    "work_sample": "Bahas bersama salah satu tugas kerja: bagaimana Anda akan menyelesaikannya sekarang?",
    "interview": "Ceritakan saat prioritas saling bertentangan. Bagaimana Anda menyelesaikannya?",
    "cognitive": "Berikan soal analisis data singkat dan minta kandidat berpikir dengan suara keras.",
    "experience": "Keterampilan utama mana dari peran ini yang pernah Anda terapkan? Berikan contoh.",
    "profile": "Jelaskan kondisi kerja dan format umpan balik yang ideal bagi Anda.",
    "motivation": "Apa yang penting bagi Anda dalam jadwal dan format kerja?",
}

GROWTH_ID = {
    "priorities": "Latih kemampuan menyepakati prioritas dan tenggat waktu.",
    "responsibility": "Sampaikan risiko dan kesalahan sedini mungkin.",
    "clarity": "Pastikan hasil yang diharapkan sebelum mulai bekerja.",
    "client": "Latih percakapan sulit dengan klien: dengarkan, akui, tawarkan langkah selanjutnya.",
    "teamwork": "Dukung pendapat Anda dengan data dan dukung keputusan tim.",
    "learning": "Pelajari alat baru melalui dokumentasi dan praktik.",
    "feedback": "Mintalah contoh konkret saat menerima umpan balik.",
}


def lang_index(lang) -> int:
    """Индекс языка в кортежах (ru, en, id)."""
    return {"en": 1, "id": 2}.get(lang, 0)


def _trait(key, lvl, li, tip=False):
    if li == 2:
        return TRAIT_TEXT_ID[key][lvl][1 if tip else 0]
    return TRAIT_TEXT[key][lvl][(2 if tip else 0) + li]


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
    li = lang_index(lang)
    rs = application.role_scores or {}
    role_id = str(application.recommended_role_id) if application.recommended_role_id else (next(iter(rs), None))
    comps = (rs.get(role_id) or {}).get("components", {}) if role_id else {}
    scored = [(k, c["score"]) for k, c in comps.items() if c.get("used") and c.get("score") is not None]
    scored.sort(key=lambda x: -x[1])

    strengths, limitations, tips, questions = [], [], [], []
    for k, s in scored[:2]:
        if s >= 60:
            strengths.append({"text": (f"Высокий результат: {COMP_LABELS[k][0].lower()} ({s:.0f}%).", f"Strong result: {COMP_LABELS[k][1].lower()} ({s:.0f}%).",
                                       f"Hasil kuat: {COMP_LABELS[k][2].lower()} ({s:.0f}%).")[li], "sources": [k]})
    for i, (k, s) in enumerate(scored[::-1][:2]):
        if s < 50 or (i == 0 and len(scored) > 2):
            if s < 50:
                limitations.append({"text": (f"Стоит проверить на интервью: {COMP_LABELS[k][0].lower()} ({s:.0f}%).",
                                             f"Worth checking in the interview: {COMP_LABELS[k][1].lower()} ({s:.0f}%).",
                                             f"Perlu dicek saat wawancara: {COMP_LABELS[k][2].lower()} ({s:.0f}%).")[li], "sources": [k]})
            questions.append({"text": ({
                "work_sample": ("Разберите вместе одно из рабочих заданий: как бы вы решали его сейчас?", "Walk through one of the work tasks together: how would you approach it now?"),
                "interview": ("Расскажите о ситуации, когда приоритеты конфликтовали. Как вы решили?", "Tell me about a time priorities conflicted. How did you resolve it?"),
                "cognitive": ("Дайте небольшую задачу на анализ данных и попросите рассуждать вслух.", "Give a short data-analysis problem and ask them to think aloud."),
                "experience": ("Какие из ключевых навыков роли вы применяли на практике? Приведите пример.", "Which of the role's key skills have you used in practice? Give an example."),
                "profile": ("Опишите идеальные для вас условия работы и формат обратной связи.", "Describe your ideal working conditions and feedback format."),
                "motivation": ("Что для вас важно в графике и формате работы?", "What matters to you in schedule and work format?"),
            }[k] + (QUESTION_ID[k],))[li], "sources": [k]})

    traits = (application.profile or {}).get("traits") or {}
    for key, t in traits.items():
        if not t:
            continue
        lvl = _level(t["score"])
        if not lvl:
            continue
        item = {"text": _trait(key, lvl, li), "sources": ["profile"]}
        if lvl == "high":
            strengths.append(item)
        elif key in {"organization", "stability"}:
            limitations.append(item)
        tips.append({"text": _trait(key, lvl, li, tip=True), "sources": ["profile"]})

    for c in application.cv_checks or []:
        if c.get("severity") == "check":
            questions.append({"text": c.get(("ru", "en", "id")[li]) or c.get("en") or c.get("ru"), "sources": ["cv"]})

    rf = rs.get(role_id) or {}
    if rf.get("insufficient"):
        summary = ("Недостаточно данных для уверенного вывода.", "Not enough data for a confident conclusion.", "Data belum cukup untuk kesimpulan yang meyakinkan.")[li]
    elif rf.get("fit") is not None:
        role_title = application.recommended_role.title if application.recommended_role else ""
        summary = (f"Результаты указывают на соответствие роли «{role_title}» на уровне {rf['fit']:.0f}% "
                   f"(интервал {rf['low']:.0f}–{rf['high']:.0f}%).",
                   f"Results suggest a {rf['fit']:.0f}% fit for “{role_title}” (range {rf['low']:.0f}–{rf['high']:.0f}%).",
                   f"Hasil menunjukkan kesesuaian {rf['fit']:.0f}% untuk peran “{role_title}” (rentang {rf['low']:.0f}–{rf['high']:.0f}%).")[li]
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
    li = lang_index(lang)
    traits = (application.profile or {}).get("traits") or {}
    ranked = sorted([(k, t["score"]) for k, t in traits.items() if t], key=lambda x: -x[1])
    strengths, style, growth = [], [], []
    for key, s in ranked[:2]:
        lvl = "high" if s >= 50 else "low"
        strengths.append(_trait(key, lvl, li).replace("Результаты указывают на ", "").replace("Results suggest ", "")
                         .replace("Hasil menunjukkan ", "").capitalize())
    for key, s in ranked:
        style.append(_trait(key, "high" if s >= 50 else "low", li, tip=True))
    res = application.results or {}
    if (res.get("sjt") or {}).get("competencies"):
        comps = res["sjt"]["competencies"]
        weakest = min(comps, key=comps.get)
        growth.append(({
            "priorities": ("Тренируйте договорённость о приоритетах и сроках.", "Practise agreeing on priorities and timelines."),
            "responsibility": ("Сообщайте о рисках и ошибках как можно раньше.", "Flag risks and mistakes as early as possible."),
            "clarity": ("Уточняйте ожидаемый результат перед началом работы.", "Clarify the expected outcome before starting."),
            "client": ("Отрабатывайте сложные разговоры с клиентами по схеме «услышать — признать — предложить шаги».", "Practise difficult client conversations: listen, acknowledge, propose next steps."),
            "teamwork": ("Аргументируйте позицию данными и поддерживайте командное решение.", "Back your position with data and support the team decision."),
            "learning": ("Осваивайте новые инструменты через документацию и практику.", "Learn new tools through docs and practice."),
            "feedback": ("Просите конкретные примеры в обратной связи.", "Ask for specific examples when receiving feedback."),
        }.get(weakest, ("", "")) + (GROWTH_ID.get(weakest, ""),))[li])
    return {
        "strengths": strengths,
        "style": style[:3],
        "growth": [g for g in growth if g],
        "usage": ("Ваши результаты увидит только работодатель этой вакансии. Окончательное решение принимает человек, а не система.",
                  "Only the employer for this vacancy will see your results. A person, not the system, makes the final decision.",
                  "Hasil Anda hanya akan dilihat oleh pemberi kerja untuk lowongan ini. Keputusan akhir dibuat oleh manusia, bukan sistem.")[li],
    }


def trait_labels(lang="ru"):
    li = lang if lang in ("en", "id") else "ru"
    return {v["key"]: v[li] for v in bank.TRAITS.values()}
