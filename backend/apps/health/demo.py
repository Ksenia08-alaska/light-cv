"""Демо «Пульса команды»: 4 команды, 5 завершённых опросов и текущий. Писем не отправляет."""

from __future__ import annotations

import random
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Membership, Organization, User

from .models import Assignment, Employee, HealthSettings, HelpRequest, PulseCycle, PulseResponse, Signal, Team
from .notify import link
from .questions import ITEMS, block_for, codes_for
from .scoring import indices
from .service import detect_signals, owner_key

NAMES = ["Анна Ковалёва", "Илья Орлов", "Мария Белова", "Денис Громов", "Ольга Карпова", "Сергей Лебедев", "Елена Титова", "Павел Жуков",
         "Наталья Фомина", "Артём Сорокин", "Ксения Миронова", "Максим Ершов", "Татьяна Носова", "Никита Гусев", "Дарья Котова",
         "Егор Панов", "Алина Рябова", "Кирилл Фролов", "Вера Голованова", "Глеб Медведев", "Софья Блинова", "Роман Комаров",
         "Юлия Зуева", "Антон Широков", "Полина Дьякова", "Владимир Ильин", "Ирина Суханова", "Михаил Крылов", "Лидия Рогова",
         "Степан Веселов", "Варвара Лукина", "Олег Терентьев"]

# команда: (размер, должность, базовый уровень по циклам 1..6 — от 1 до 5)
TEAMS = {
    "Продажи": (10, "Менеджер по продажам", [4.1, 4.0, 3.9, 3.5, 3.1, 3.0], {"P03": -1.0, "A01": -0.8, "A02": 1.0, "P02": -0.6}),
    "Разработка": (9, "Разработчик", [3.9, 4.0, 4.1, 4.1, 4.2, 4.2], {}),
    "Поддержка клиентов": (8, "Специалист поддержки", [3.0, 3.2, 3.4, 3.6, 3.8, 3.9], {"P08": -0.3}),
    "Маркетинг": (4, "Маркетолог", [3.8, 3.7, 3.9, 3.8, 3.9, 4.0], {}),
}


def _answer(rnd, base: float, adj: dict, code: str, cycle_no: int):
    if ITEMS[code][3] and rnd.random() < 0.04:
        return None
    v = base + adj.get(code, 0) * (1 if cycle_no >= 4 else 0.3) + rnd.gauss(0, 0.45)
    if ITEMS[code][4]:  # обратный пункт: высокий базовый уровень → низкий ответ
        v = 6 - v
    return max(1, min(5, round(v)))


@transaction.atomic
def create(owner_email: str) -> list[str]:
    org = Organization.objects.get(name="Демо-компания")
    if Team.objects.filter(organization=org).exists():
        return ["«Пульс команды» в демо уже создан"] + adaptation_demo(org)
    rnd = random.Random(2026)
    owner = User.objects.get(email=owner_email)
    lead, _ = User.objects.get_or_create(email="lead@lightcv.local", defaults={"full_name": "Руководитель продаж", "email_verified": True})
    lead.set_unusable_password()
    lead.save()
    Membership.objects.update_or_create(user=lead, defaults={"organization": org, "role": "hiring_manager", "is_active": True})
    HealthSettings.objects.update_or_create(organization=org, defaults={"enabled": True, "min_group": 7,
                                                                         "emergency_note": "Горячая линия компании: +375 17 000-00-00 (круглосуточно)"})
    now = timezone.now()
    first_start = now - timedelta(days=14 * 5 + 2)
    names = iter(NAMES)
    team_objs, staff = {}, {}
    for i, (name, (size, pos, _, _)) in enumerate(TEAMS.items()):
        t = Team.objects.create(organization=org, name=name, manager=lead if name == "Продажи" else owner)
        team_objs[name] = t
        staff[name] = [Employee.objects.create(organization=org, team=t, full_name=next(names), email=f"demo.emp{i}{k}@lightcv.local",
                                               position=pos, hired_at=date.today() - timedelta(days=rnd.randint(60, 900)))
                       for k in range(size)]

    for n in range(1, 7):
        start = first_start + timedelta(days=14 * (n - 1))
        is_open = n == 6
        c = PulseCycle.objects.create(organization=org, number=n, block=block_for(n), starts_at=start, closes_at=start + timedelta(days=7),
                                      status="open" if is_open else "closed", summary_sent=not is_open)
        for name, (size, _, levels, adj) in TEAMS.items():
            t = team_objs[name]
            for e in staff[name]:
                a = Assignment.objects.create(cycle=c, employee=e, team=t, invited_at=start, reminders=2 if not is_open else 0)
                p_answer = 0.62 if is_open else (0.9 if name != "Поддержка клиентов" or n > 2 else 0.55)
                if rnd.random() > p_answer:
                    continue
                answers = {code: _answer(rnd, levels[n - 1], adj, code, n) for code in codes_for(c.block)}
                PulseResponse.objects.create(cycle=c, team=t, answers=answers)
                a.completed_at = start + timedelta(hours=rnd.randint(2, 140))
                a.personal = indices(answers, scope="personal")
                a.save()
        if not is_open:
            detect_signals(c)

    first_sales = staff["Продажи"][0]
    HelpRequest.objects.create(organization=org, team=team_objs["Продажи"], employee=None, owner_key=owner_key(first_sales), mode="anonymous",
                               topic="workload", recipient="manager", urgency="none",
                               comment="Последний месяц задачи прибавляются быстрее, чем успеваем закрывать. Хочется понять приоритеты.")
    sup = staff["Поддержка клиентов"][1]
    HelpRequest.objects.create(organization=org, team=team_objs["Поддержка клиентов"], employee=sup, owner_key=owner_key(sup), mode="contact",
                               topic="tools", recipient="hr", urgency="3days", due_at=now + timedelta(days=2),
                               comment="Нет доступа к базе знаний после переезда системы, приходится спрашивать коллег.")
    sig = Signal.objects.filter(organization=org, team=team_objs["Продажи"]).order_by("-cycle__number").first()
    open_a = Assignment.objects.filter(cycle__organization=org, cycle__number=6, employee=first_sales).first()
    if open_a and open_a.completed_at:
        open_a.completed_at, open_a.personal = None, {}
        open_a.save()
    extra = adaptation_demo(org)
    return extra + [
        f"«Пульс команды»: 4 команды, {sum(len(v) for v in staff.values())} сотрудников, 6 опросов, сигналов: {Signal.objects.filter(organization=org).count()}"
        + (f" (например, «{sig.team.name}»)" if sig else ""),
        f"Страница сотрудника ({first_sales.full_name}): {link('/me/' + first_sales.token)}",
        f"Его текущий опрос: {link('/p/' + open_a.token)}" if open_a else "",
    ]


def adaptation_demo(org) -> list[str]:
    """Три новичка на разных этапах адаптации (идемпотентно)."""
    from .adaptation import STAGES, score
    from .models import AdaptationCheck

    if AdaptationCheck.objects.filter(organization=org).exists():
        return []
    now = timezone.now()
    today = now.date()
    teams = {t.name: t for t in Team.objects.filter(organization=org)}
    plan = [("Тимур Гаврилов", "Продажи", "Менеджер по продажам", 12, {7: (4, [], "none", "")}),
            ("Злата Миронова", "Поддержка клиентов", "Специалист поддержки", 40,
             {7: (4, [], "none", ""), 30: (3, ["O30_02", "O30_06"], "hr", "Пока тяжело успевать: много новых систем, обучение было коротким.")}),
            ("Арсений Белый", "Разработка", "Разработчик", 100, {7: (5, [], "none", ""), 30: (4, [], "none", "Больше парного программирования"),
                                                               90: (4, [], "none", "Сохранить код-ревью, чаще обсуждать roadmap")})]
    for i, (name, team, pos, ago, stages) in enumerate(plan):
        e = Employee.objects.create(organization=org, team=teams.get(team), full_name=name, email=f"demo.new{i}@lightcv.local", position=pos,
                                    hired_at=today - timedelta(days=ago))
        for day, (base, low, contact, comment) in stages.items():
            answers = {c: (2 if c in low else base) for c, *_ in STAGES[day][2]}
            sc, lw = score(day, answers)
            done = now - timedelta(days=ago - day - 1)
            AdaptationCheck.objects.create(organization=org, employee=e, day=day, sent_at=done - timedelta(days=1), completed_at=done,
                                           answers=answers, comment=comment, contact=contact, score=sc, low=lw)
            if contact != "none":
                HelpRequest.objects.create(organization=org, team=e.team, employee=e, owner_key=owner_key(e), mode="contact", topic="adaptation",
                                           recipient=contact, urgency="3days", comment=comment, due_at=done + timedelta(days=3))
    return ["Адаптация: 3 новичка (12, 40 и 100 дней в компании)"]
