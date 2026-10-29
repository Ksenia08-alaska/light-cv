"""
Вопросы двухнедельного опроса (ТЗ LIGHT CV Team Health, версия 1.0).

Период во всех вопросах — последние 14 дней. Шкала 1–5. Для чувствительных пунктов есть «Предпочитаю не отвечать»,
для некоторых — «Не применимо» / «Не знаю». Пропуск хранится как null и не участвует в расчёте.
Это внутренний операционный опросник LIGHT CV, а не валидированная психологическая диагностика.
"""

SCALE = {
    "ru": ["Полностью не согласен", "Скорее не согласен", "Затрудняюсь", "Скорее согласен", "Полностью согласен"],
    "en": ["Strongly disagree", "Disagree", "Not sure", "Agree", "Strongly agree"],
}
SKIP = {
    "skip": {"ru": "Предпочитаю не отвечать", "en": "Prefer not to answer"},
    "na": {"ru": "Не применимо", "en": "Not applicable"},
    "dk": {"ru": "Не знаю", "en": "Don't know"},
}

# (код, ru, en, вариант пропуска или None, обратный пункт)
CORE = [
    ("P01", "В течение последних 14 дней у меня было достаточно энергии для выполнения работы",
     "Over the last 14 days I had enough energy to do my work", "skip", False),
    ("P02", "После работы у меня обычно было достаточно времени и возможностей восстановиться",
     "After work I usually had enough time and opportunity to recover", "skip", False),
    ("P03", "Мой объём работы был выполним в доступное рабочее время",
     "My workload was manageable within my working hours", None, False),
    ("P04", "Я понимал(а), какие задачи имеют наивысший приоритет",
     "I understood which tasks had the highest priority", None, False),
    ("P05", "Я мог(ла) попросить о помощи без опасения негативных последствий",
     "I could ask for help without fear of negative consequences", "skip", False),
    ("P06", "Когда мне требовалась помощь, я получал(а) её вовремя",
     "When I needed help, I got it in time", "na", False),
    ("P07", "Я чувствовал(а) себя частью своей команды",
     "I felt part of my team", "skip", False),
    ("P08", "Общение внутри команды было уважительным",
     "Communication within the team was respectful", "skip", False),
    ("P09", "В целом я был(а) удовлетворён(а) своей работой",
     "Overall I was satisfied with my work", "skip", False),
    ("P10", "Я понимал(а) ценность результата своей работы",
     "I understood the value of my work's results", None, False),
]

BLOCKS = {
    "A": {
        "ru": "Задачи и нагрузка", "en": "Tasks and workload",
        "items": [
            ("A01", "У меня было достаточно времени, чтобы выполнять задачи качественно", "I had enough time to do my tasks well", None, False),
            ("A02", "Частая смена приоритетов мешала завершать работу", "Frequent changes of priorities got in the way of finishing work", None, True),
            ("A03", "У меня были необходимые инструменты, информация и доступы", "I had the tools, information and access I needed", None, False),
            ("A04", "Препятствия по заблокированным задачам устранялись достаточно быстро", "Blockers on stuck tasks were removed quickly enough", "na", False),
        ],
    },
    "B": {
        "ru": "Команда", "en": "Team",
        "items": [
            ("B01", "В команде можно признать ошибку и обсудить её без унижения", "In the team you can admit a mistake and discuss it without humiliation", "skip", False),
            ("B02", "Моё мнение принималось всерьёз, даже когда оно отличалось от мнения большинства",
             "My opinion was taken seriously even when it differed from the majority", "skip", False),
            ("B03", "Коллеги помогали друг другу, когда возникала сложная ситуация", "Colleagues helped each other when things got difficult", None, False),
            ("B04", "Разногласия обсуждались конструктивно", "Disagreements were discussed constructively", "na", False),
        ],
    },
    "C": {
        "ru": "Развитие", "en": "Growth",
        "items": [
            ("C01", "За последние 14 дней у меня была возможность научиться полезному для работы",
             "Over the last 14 days I had a chance to learn something useful for my work", None, False),
            ("C02", "Я понимаю, какой следующий профессиональный шаг доступен мне в компании",
             "I understand what next professional step is available to me in the company", "na", False),
            ("C03", "Мои сильные стороны используются в текущей работе", "My strengths are used in my current work", None, False),
            ("C04", "Я получил(а) полезную обратную связь о своей работе", "I received useful feedback on my work", "na", False),
        ],
    },
    "D": {
        "ru": "Руководство и изменения", "en": "Leadership and change",
        "items": [
            ("D01", "Руководитель объяснял решения, которые влияли на мою работу", "My manager explained decisions that affected my work", "na", False),
            ("D02", "Изменения в процессах и приоритетах объяснялись достаточно ясно", "Changes in processes and priorities were explained clearly enough", "na", False),
            ("D03", "Обязанности и нагрузка распределялись справедливо", "Duties and workload were distributed fairly", "skip", False),
            ("D04", "Я вижу, что руководство реагирует на повторяющиеся проблемы", "I can see management responds to recurring problems", "dk", False),
        ],
    },
}
BLOCK_ORDER = ["A", "B", "C", "D"]

ITEMS = {c[0]: c for c in CORE}
for b in BLOCKS.values():
    ITEMS.update({c[0]: c for c in b["items"]})

# индекс → пункты. scope: personal — видит и сотрудник, team — только агрегат команды
INDICES = {
    "energy": {"ru": "Энергия и восстановление", "en": "Energy and recovery", "items": ["P01", "P02"], "scope": "personal"},
    "workload": {"ru": "Посильная нагрузка", "en": "Sustainable workload", "items": ["P03", "A01", "A02"], "scope": "personal"},
    "clarity": {"ru": "Ясность задач", "en": "Role clarity", "items": ["P04"], "scope": "personal"},
    "support": {"ru": "Поддержка", "en": "Support", "items": ["P06", "B03"], "scope": "personal"},
    "safety": {"ru": "Психологическая безопасность", "en": "Psychological safety", "items": ["P05", "B01", "B02"], "scope": "team"},
    "belonging": {"ru": "Включённость в команду", "en": "Belonging", "items": ["P07", "B03"], "scope": "personal"},
    "respect": {"ru": "Уважение и разногласия", "en": "Respect and conflict", "items": ["P08", "B04"], "scope": "team"},
    "satisfaction": {"ru": "Удовлетворённость работой", "en": "Job satisfaction", "items": ["P09"], "scope": "personal"},
    "meaning": {"ru": "Смысл работы", "en": "Meaning", "items": ["P10"], "scope": "personal"},
    "growth": {"ru": "Развитие", "en": "Growth", "items": ["C01", "C02", "C03", "C04"], "scope": "personal"},
    "leadership": {"ru": "Руководство и изменения", "en": "Leadership and change", "items": ["D01", "D02", "D03", "D04"], "scope": "team"},
}
INDEX_ORDER = list(INDICES)

HELP_TOPICS = {
    "priorities": {"ru": "Приоритеты", "en": "Priorities"},
    "workload": {"ru": "Нагрузка", "en": "Workload"},
    "conflict": {"ru": "Конфликт", "en": "Conflict"},
    "manager": {"ru": "Руководитель", "en": "Manager"},
    "tools": {"ru": "Инструменты и доступы", "en": "Tools and access"},
    "learning": {"ru": "Обучение", "en": "Learning"},
    "personal": {"ru": "Личная ситуация", "en": "Personal situation"},
    "safety": {"ru": "Угроза, насилие или опасность", "en": "Threat, violence or danger"},
    "adaptation": {"ru": "Адаптация новичка", "en": "Onboarding"},
    "other": {"ru": "Другое", "en": "Other"},
}
HELP_RECIPIENTS = {
    "manager": {"ru": "Руководитель", "en": "My manager"},
    "hr": {"ru": "HR", "en": "HR"},
    "trusted": {"ru": "Доверенное лицо (психолог)", "en": "Trusted person (psychologist)"},
}
HELP_URGENCY = {
    "today": {"ru": "Сегодня", "en": "Today", "hours": 24},
    "3days": {"ru": "В течение трёх дней", "en": "Within three days", "hours": 72},
    "week": {"ru": "В течение недели", "en": "Within a week", "hours": 168},
    "none": {"ru": "Контакт не нужен", "en": "No contact needed", "hours": None},
}


def lang_of(lang: str) -> str:
    return "en" if lang == "en" else "ru"


def block_for(number: int) -> str:
    """Сменные блоки идут по кругу: каждый повторяется раз в 8 недель."""
    return BLOCK_ORDER[(number - 1) % len(BLOCK_ORDER)]


def survey(block: str, lang: str, custom: list | None = None) -> dict:
    li = 1 if lang_of(lang) == "ru" else 2
    L = lang_of(lang)

    def item(c):
        return {"code": c[0], "text": c[li], "skip": c[3], "skip_label": SKIP[c[3]][L] if c[3] else None}

    return {
        "scale": SCALE[L],
        "core": [item(c) for c in CORE],
        "block": {"code": block, "title": BLOCKS[block][L], "items": [item(c) for c in BLOCKS[block]["items"]]},
        "custom": [{"code": c["code"], "text": c["text"], "skip": "skip", "skip_label": SKIP["skip"][L]} for c in (custom or [])],
        "help": {
            "topics": [{"value": k, "label": v[L]} for k, v in HELP_TOPICS.items() if k != "adaptation"],
            "recipients": [{"value": k, "label": v[L]} for k, v in HELP_RECIPIENTS.items()],
            "urgency": [{"value": k, "label": v[L]} for k, v in HELP_URGENCY.items()],
        },
    }


def codes_for(block: str) -> list[str]:
    return [c[0] for c in CORE] + [c[0] for c in BLOCKS[block]["items"]]


def index_labels(lang: str) -> dict:
    L = lang_of(lang)
    return {k: v[L] for k, v in INDICES.items()}
