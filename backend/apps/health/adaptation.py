"""
Опросы адаптации новичка: 7, 30, 90 и 180 дней после выхода (ТЗ LIGHT CV Team Health).

В отличие от двухнедельного пульса это НЕ анонимный опрос: он про конкретного человека, и HR с руководителем
должны видеть ответы, чтобы помочь. Сотрудник видит это предупреждение до начала.
"""

from __future__ import annotations

from datetime import timedelta
from statistics import mean

from django.utils import timezone

# этап: (заголовок ru, en, [(код, ru, en, пропуск)], открытый вопрос ru, en)
STAGES = {
    7: ("Первая неделя", "First week", [
        ("O07_01", "Я понимаю основные обязанности своей роли", "I understand the main duties of my role", None),
        ("O07_02", "Я знаю приоритеты на ближайшие две недели", "I know my priorities for the next two weeks", None),
        ("O07_03", "У меня есть необходимые доступы и инструменты", "I have the access and tools I need", None),
        ("O07_04", "Я знаю, к кому обратиться с рабочим вопросом", "I know whom to ask a work question", None),
        ("O07_05", "Руководитель обсудил со мной ожидания", "My manager discussed expectations with me", "na"),
        ("O07_06", "Коллеги помогают мне включиться в работу", "Colleagues help me get into the work", "na"),
    ], "Есть ли что-то, что мешает начать работу? (необязательно)", "Is anything getting in the way of starting? (optional)"),
    30: ("Первый месяц", "First month", [
        ("O30_01", "Реальная работа соответствует тому, как роль была описана при найме", "The actual work matches how the role was described when hiring", None),
        ("O30_02", "Моя текущая нагрузка выполнима", "My current workload is manageable", None),
        ("O30_03", "Я получаю достаточно обратной связи", "I get enough feedback", None),
        ("O30_04", "Я чувствую себя частью команды", "I feel part of the team", "skip"),
        ("O30_05", "Я понимаю, по каким критериям оценивается моя работа", "I understand how my work is evaluated", None),
        ("O30_06", "Мне хватает знаний и обучения для текущих задач", "I have enough knowledge and training for my tasks", None),
        ("O30_07", "Я могу открыто сообщить о затруднении", "I can openly report a difficulty", "skip"),
    ], "Какое одно изменение больше всего помогло бы вам сейчас?", "What one change would help you most right now?"),
    90: ("Три месяца", "Three months", [
        ("O90_01", "Эта роль подходит моим сильным сторонам", "This role fits my strengths", None),
        ("O90_02", "Я могу самостоятельно принимать решения в пределах роли", "I can make decisions within my role on my own", None),
        ("O90_03", "Я получаю признание и полезную обратную связь", "I get recognition and useful feedback", None),
        ("O90_04", "Я доверяю коллегам, с которыми работаю", "I trust the colleagues I work with", "skip"),
        ("O90_05", "Моя нагрузка остаётся устойчивой", "My workload remains sustainable", None),
        ("O90_06", "Я вижу возможность профессионального развития", "I see an opportunity for professional growth", None),
        ("O90_07", "Я удовлетворён(а) решением присоединиться к компании", "I am satisfied with my decision to join the company", "skip"),
        ("O90_08", "Я планирую продолжать работу здесь следующие шесть месяцев", "I plan to keep working here for the next six months", "skip"),
    ], "Что компании стоит сохранить или изменить?", "What should the company keep or change?"),
    180: ("Полгода", "Six months", [
        ("O180_01", "Мои задачи соответствуют моим сильным сторонам и ожиданиям", "My tasks match my strengths and expectations", None),
        ("O180_02", "Я чувствую себя частью команды и могу высказаться", "I feel part of the team and can speak up", "skip"),
        ("O180_03", "Я получаю полезную обратную связь, решения мне объясняют", "I get useful feedback and decisions are explained to me", None),
        ("O180_04", "За это время я освоил(а) новые навыки и вижу следующий шаг", "I have learned new skills and see my next step", None),
        ("O180_05", "Нагрузка, ресурсы и график мне подходят", "My workload, resources and schedule suit me", None),
        ("O180_06", "Я удовлетворён(а) работой и планирую продолжать её здесь", "I am satisfied with my work and plan to stay", "skip"),
    ], "Какую помощь или изменение вы хотели бы получить?", "What help or change would you like?"),
}
DAYS = sorted(STAGES)
WINDOW_DAYS = 14  # сколько дней после даты этапа опрос ещё можно пройти
REMIND_AFTER = 3
CONTACT = {
    "none": {"ru": "Нет, всё в порядке", "en": "No, I'm fine"},
    "manager": {"ru": "Да, с руководителем", "en": "Yes, with my manager"},
    "hr": {"ru": "Да, с HR", "en": "Yes, with HR"},
    "trusted": {"ru": "Да, с доверенным лицом", "en": "Yes, with a trusted person"},
}
SKIP = {"skip": {"ru": "Предпочитаю не отвечать", "en": "Prefer not to answer"}, "na": {"ru": "Не применимо", "en": "Not applicable"}}


def L(lang):
    return "en" if lang == "en" else "ru"


def form(day: int, lang: str) -> dict:
    title_ru, title_en, items, open_ru, open_en = STAGES[day]
    lg = L(lang)
    return {
        "day": day, "title": title_en if lg == "en" else title_ru,
        "items": [{"code": c, "text": en if lg == "en" else ru, "skip": sk, "skip_label": SKIP[sk][lg] if sk else None} for c, ru, en, sk in items],
        "open": open_en if lg == "en" else open_ru,
        "contact": [{"value": k, "label": v[lg]} for k, v in CONTACT.items()],
    }


def item_texts(day: int, lang: str = "ru") -> dict:
    return {c: (en if L(lang) == "en" else ru) for c, ru, en, _ in STAGES[day][2]}


def score(day: int, answers: dict) -> tuple[float | None, list[str]]:
    vals, low = [], []
    for code, *_ in STAGES[day][2]:
        v = answers.get(code)
        if isinstance(v, int) and 1 <= v <= 5:
            vals.append((v - 1) * 25.0)
            if v <= 2:
                low.append(code)
    return (round(mean(vals), 1) if vals else None), low


def due_date(employee, day: int):
    return employee.hired_at + timedelta(days=day) if employee.hired_at else None


def status(check, now=None) -> str:
    now = now or timezone.now()
    if check.completed_at:
        return "done"
    if check.sent_at and now > check.sent_at + timedelta(days=WINDOW_DAYS):
        return "expired"
    return "sent"


def tick(org, now=None):
    """Раз в час: отправить новичкам опрос этапа в день этапа и одно напоминание через 3 дня."""
    from . import notify
    from .models import AdaptationCheck, Employee

    now = now or timezone.now()
    today = now.date()
    for e in Employee.objects.filter(organization=org, is_active=True, hired_at__isnull=False, hired_at__gte=today - timedelta(days=max(DAYS) + WINDOW_DAYS)):
        for day in DAYS:
            due = due_date(e, day)
            if not (due <= today <= due + timedelta(days=WINDOW_DAYS)):
                continue
            check, created = AdaptationCheck.objects.get_or_create(organization=org, employee=e, day=day, defaults={"sent_at": now})
            if created:
                notify.adaptation_invite(check)
    for c in AdaptationCheck.objects.filter(organization=org, completed_at__isnull=True, reminded=False, sent_at__lte=now - timedelta(days=REMIND_AFTER),
                                            sent_at__gte=now - timedelta(days=WINDOW_DAYS)).select_related("employee"):
        c.reminded = True
        c.save(update_fields=["reminded"])
        notify.adaptation_invite(c, reminder=True)


# ---------------- итог: как новичок влился в команду ----------------
# Считается по правилам (без ИИ): ответы адаптации личные. Темы — по факторам адаптации из мета-анализа
# Bauer et al. (2007): ясность роли, уверенность в своих силах, принятие командой.

THEMES = {
    "role": (["O07_01", "O07_02", "O30_01", "O30_05"], "Ясность роли и ожиданий", "Role and expectations",
             "Встреча с руководителем: 3–5 главных задач и критерии «хорошо сделано» на ближайший месяц",
             "Meeting with the manager: 3–5 key tasks and “done well” criteria for the next month"),
    "tools": (["O07_03"], "Доступы и инструменты", "Access and tools",
              "Проверить и выдать недостающие доступы в течение 1–2 дней", "Check and grant missing access within 1–2 days"),
    "contact": (["O07_04"], "К кому обращаться", "Whom to ask",
                "Назначить наставника и дать список контактов по типичным вопросам", "Assign a buddy and share contacts for typical questions"),
    "manager": (["O07_05", "O30_03", "O90_03", "O180_03"], "Обратная связь от руководителя", "Manager feedback",
                "Встречи один на один раз в неделю в первый месяц, затем раз в 2 недели", "Weekly one-to-ones in the first month, then every 2 weeks"),
    "team": (["O07_06", "O30_04", "O90_04", "O180_02", "O30_07"], "Принятие командой", "Team acceptance",
             "Подключить к общим задачам с коллегами, познакомить с командой лично", "Involve in shared tasks with colleagues, introduce to the team in person"),
    "workload": (["O30_02", "O90_05", "O180_05"], "Нагрузка", "Workload",
                 "Пересмотреть объём задач и сроки, убрать лишнее на период адаптации", "Review task volume and deadlines, remove extras during onboarding"),
    "training": (["O30_06"], "Знания и обучение", "Knowledge and training",
                 "Дать обучение или наставника по задачам, где не хватает знаний", "Provide training or a mentor where knowledge is lacking"),
    "fit": (["O90_01", "O90_02", "O90_06", "O180_01", "O180_04"], "Роль и развитие", "Role fit and growth",
            "Обсудить, какие задачи ближе по сильным сторонам, и план развития на полгода", "Discuss tasks that fit strengths and a six-month growth plan"),
    "stay": (["O90_07", "O90_08", "O180_06"], "Желание остаться", "Intention to stay",
             "Разговор HR с сотрудником в ближайшую неделю: что удержит, что мешает", "HR conversation within a week: what would keep them, what gets in the way"),
}
CODE_THEME = {c: k for k, (codes, *_ ) in THEMES.items() for c in codes}

LEVELS = {
    "settled": ("Влился", "Settled in"),
    "progress": ("В процессе", "Settling in"),
    "risk": ("Есть риск ухода", "Risk of leaving"),
    "none": ("Пока нет ответов", "No answers yet"),
}


def integration(checks: list, lang: str = "ru") -> dict:
    """checks — пройденные AdaptationCheck сотрудника. Итог по последнему этапу + динамика."""
    en = L(lang) == "en"
    done = sorted([c for c in checks if c.completed_at and c.score is not None], key=lambda c: c.day)
    if not done:
        return {"level": "none", "label": LEVELS["none"][en], "issues": [], "actions": []}
    last = done[-1]
    prev = done[-2] if len(done) > 1 else None
    trend = round(last.score - prev.score, 1) if prev else None
    themes = []
    for code in last.low or []:
        th = CODE_THEME.get(code)
        if th and th not in themes:
            themes.append(th)
    if last.score < 55 or "stay" in themes or (trend is not None and trend <= -15):
        level = "risk"
    elif last.score >= 75 and not themes and last.day >= 30:  # «влился» — не раньше первого месяца
        level = "settled"
    else:
        level = "progress"
    return {
        "level": level, "label": LEVELS[level][en], "day": last.day, "score": last.score, "trend": trend,
        "issues": [THEMES[t][2 if en else 1] for t in themes],
        "actions": [THEMES[t][4 if en else 3] for t in themes][:3],
    }
