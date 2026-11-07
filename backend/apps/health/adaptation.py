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
    "none": {"ru": "Нет, всё в порядке", "en": "No, I'm fine", "id": "Tidak, semuanya baik"},
    "manager": {"ru": "Да, с руководителем", "en": "Yes, with my manager", "id": "Ya, dengan atasan saya"},
    "hr": {"ru": "Да, с HR", "en": "Yes, with HR", "id": "Ya, dengan HR"},
    "trusted": {"ru": "Да, с доверенным лицом", "en": "Yes, with a trusted person", "id": "Ya, dengan orang tepercaya"},
}
SKIP = {"skip": {"ru": "Предпочитаю не отвечать", "en": "Prefer not to answer", "id": "Memilih tidak menjawab"},
        "na": {"ru": "Не применимо", "en": "Not applicable", "id": "Tidak berlaku"}}

# индонезийский: этап → (заголовок, открытый вопрос); пункты — по коду
STAGES_ID = {
    7: ("Minggu pertama", "Apakah ada yang menghambat Anda untuk mulai bekerja? (opsional)"),
    30: ("Bulan pertama", "Satu perubahan apa yang paling membantu Anda saat ini?"),
    90: ("Tiga bulan", "Apa yang sebaiknya dipertahankan atau diubah oleh perusahaan?"),
    180: ("Enam bulan", "Bantuan atau perubahan apa yang Anda harapkan?"),
}
ITEM_ID = {
    "O07_01": "Saya memahami tanggung jawab utama dalam peran saya",
    "O07_02": "Saya tahu prioritas saya untuk dua minggu ke depan",
    "O07_03": "Saya memiliki akses dan alat yang saya butuhkan",
    "O07_04": "Saya tahu kepada siapa harus bertanya tentang pekerjaan",
    "O07_05": "Atasan telah membahas ekspektasi dengan saya",
    "O07_06": "Rekan kerja membantu saya mulai terlibat dalam pekerjaan",
    "O30_01": "Pekerjaan sebenarnya sesuai dengan deskripsi peran saat rekrutmen",
    "O30_02": "Beban kerja saya saat ini dapat diselesaikan",
    "O30_03": "Saya mendapatkan umpan balik yang cukup",
    "O30_04": "Saya merasa menjadi bagian dari tim",
    "O30_05": "Saya memahami kriteria penilaian pekerjaan saya",
    "O30_06": "Pengetahuan dan pelatihan saya cukup untuk tugas saat ini",
    "O30_07": "Saya dapat menyampaikan kesulitan secara terbuka",
    "O90_01": "Peran ini sesuai dengan kekuatan saya",
    "O90_02": "Saya dapat mengambil keputusan sendiri dalam lingkup peran saya",
    "O90_03": "Saya mendapatkan pengakuan dan umpan balik yang berguna",
    "O90_04": "Saya percaya pada rekan kerja yang bekerja dengan saya",
    "O90_05": "Beban kerja saya tetap seimbang",
    "O90_06": "Saya melihat peluang untuk berkembang secara profesional",
    "O90_07": "Saya puas dengan keputusan saya bergabung dengan perusahaan",
    "O90_08": "Saya berencana tetap bekerja di sini selama enam bulan ke depan",
    "O180_01": "Tugas saya sesuai dengan kekuatan dan harapan saya",
    "O180_02": "Saya merasa menjadi bagian dari tim dan dapat menyampaikan pendapat",
    "O180_03": "Saya mendapatkan umpan balik yang berguna, dan keputusan dijelaskan kepada saya",
    "O180_04": "Selama ini saya telah menguasai keterampilan baru dan melihat langkah berikutnya",
    "O180_05": "Beban kerja, sumber daya, dan jadwal sesuai bagi saya",
    "O180_06": "Saya puas dengan pekerjaan saya dan berencana tetap bekerja di sini",
}


def L(lang):
    return lang if lang in ("en", "id") else "ru"


def _txt(code, ru, en, lg):
    return ITEM_ID.get(code, en) if lg == "id" else en if lg == "en" else ru


def form(day: int, lang: str) -> dict:
    title_ru, title_en, items, open_ru, open_en = STAGES[day]
    lg = L(lang)
    title_id, open_id = STAGES_ID[day]
    return {
        "day": day, "title": {"en": title_en, "id": title_id}.get(lg, title_ru),
        "items": [{"code": c, "text": _txt(c, ru, en, lg), "skip": sk, "skip_label": SKIP[sk][lg] if sk else None} for c, ru, en, sk in items],
        "open": {"en": open_en, "id": open_id}.get(lg, open_ru),
        "contact": [{"value": k, "label": v[lg]} for k, v in CONTACT.items()],
    }


def item_texts(day: int, lang: str = "ru") -> dict:
    return {c: _txt(c, ru, en, L(lang)) for c, ru, en, _ in STAGES[day][2]}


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
    "settled": ("Влился", "Settled in", "Sudah beradaptasi"),
    "progress": ("В процессе", "Settling in", "Sedang beradaptasi"),
    "risk": ("Есть риск ухода", "Risk of leaving", "Berisiko keluar"),
    "none": ("Пока нет ответов", "No answers yet", "Belum ada jawaban"),
}
# индонезийский: тема → (проблема, действие)
THEMES_ID = {
    "role": ("Kejelasan peran dan ekspektasi", "Pertemuan dengan atasan: 3–5 tugas utama dan kriteria “dikerjakan dengan baik” untuk bulan depan"),
    "tools": ("Akses dan alat", "Periksa dan berikan akses yang kurang dalam 1–2 hari"),
    "contact": ("Kepada siapa bertanya", "Tunjuk pendamping dan bagikan daftar kontak untuk pertanyaan umum"),
    "manager": ("Umpan balik dari atasan", "Pertemuan empat mata setiap minggu di bulan pertama, lalu setiap 2 minggu"),
    "team": ("Penerimaan oleh tim", "Libatkan dalam tugas bersama rekan kerja, perkenalkan kepada tim secara langsung"),
    "workload": ("Beban kerja", "Tinjau volume tugas dan tenggat, kurangi yang tidak perlu selama masa adaptasi"),
    "training": ("Pengetahuan dan pelatihan", "Berikan pelatihan atau mentor untuk tugas yang pengetahuannya kurang"),
    "fit": ("Peran dan pengembangan", "Diskusikan tugas yang sesuai dengan kekuatan dan rencana pengembangan enam bulan"),
    "stay": ("Keinginan untuk bertahan", "Percakapan HR dengan karyawan dalam minggu ini: apa yang membuatnya bertahan, apa yang menghambat"),
}


def integration(checks: list, lang: str = "ru") -> dict:
    """checks — пройденные AdaptationCheck сотрудника. Итог по последнему этапу + динамика."""
    lg = L(lang)
    li = {"en": 1, "id": 2}.get(lg, 0)

    def issue(t):
        return THEMES_ID[t][0] if lg == "id" else THEMES[t][2 if lg == "en" else 1]

    def action(t):
        return THEMES_ID[t][1] if lg == "id" else THEMES[t][4 if lg == "en" else 3]

    done = sorted([c for c in checks if c.completed_at and c.score is not None], key=lambda c: c.day)
    if not done:
        return {"level": "none", "label": LEVELS["none"][li], "issues": [], "actions": []}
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
        "level": level, "label": LEVELS[level][li], "day": last.day, "score": last.score, "trend": trend,
        "issues": [issue(t) for t in themes],
        "actions": [action(t) for t in themes][:3],
    }
