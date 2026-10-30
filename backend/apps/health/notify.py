"""Письма «Пульса команды». В письмах нет ответов, оценок и других чувствительных сведений — только ссылки."""

from __future__ import annotations

from django.conf import settings

from apps.recruiting.services.mail import send_later

from .questions import HELP_RECIPIENTS, HELP_TOPICS

HR_ROLES = ("owner", "admin")


def link(path: str) -> str:
    return f"{settings.APP_URL.rstrip('/')}{path}"


def survey_link(a) -> str:
    return link(f"/p/{a.token}")


def me_link(e) -> str:
    return link(f"/me/{e.token}")


def _from(org) -> str:
    return f"{org.name} (через Light CV)"


def _foot(org, ru=True) -> str:
    return (f"Письмо отправлено по просьбе {org.name} через платформу Light CV. Ваши ответы видны компании только обобщённо по команде."
            if ru else f"Sent on behalf of {org.name} via Light CV. Your answers are visible to the company only as a team summary.")


def hr_emails(org) -> list[str]:
    from .service import settings_for

    own = [e.strip() for e in (settings_for(org).hr_emails or "").split(",") if e.strip()]
    return own or [m.user.email for m in org.memberships.filter(role__in=HR_ROLES, is_active=True).select_related("user")]


def trusted_emails(org) -> list[str]:
    ps = [m.user.email for m in org.memberships.filter(role="psychologist", is_active=True).select_related("user")]
    return ps or hr_emails(org)


def employee_welcome(e):
    ru = e.language != "en"
    org = e.organization
    send_later(
        f"{org.name}: ваша страница «Пульс команды»" if ru else f"{org.name}: your Team Pulse page", [e.email],
        lang="ru" if ru else "en", from_name=_from(org), footer=_foot(org, ru),
        title=f"Здравствуйте, {e.full_name.split()[0]}!" if ru else f"Hello, {e.full_name.split()[0]}!",
        lines=[f"{org.name} использует Light CV, чтобы раз в две недели узнавать, как работается командам: хватает ли сил, понятны ли задачи, есть ли поддержка."
               if ru else f"{org.name} uses Light CV to check every two weeks how teams are doing: energy, clarity of tasks, support.",
               "Опрос занимает около 3 минут. Компания видит только обобщённые результаты команды — не ваши ответы. "
               "На вашей странице — личная динамика и кнопка «Нужна помощь»." if ru else
               "The survey takes about 3 minutes. The company sees only team summaries, not your answers. "
               "Your page shows your own trend and a «Need help» button."],
        button=("Открыть мою страницу" if ru else "Open my page", me_link(e)),
        note="Сохраните это письмо: ссылка личная, не пересылайте её." if ru else "Keep this email: the link is personal, don't forward it.",
    )


def pulse_invite(a):
    e, org = a.employee, a.cycle.organization
    ru = e.language != "en"
    days = (a.cycle.closes_at - a.cycle.starts_at).days
    send_later(
        f"{org.name}: как прошли последние две недели? (3 минуты)" if ru else f"{org.name}: how were the last two weeks? (3 minutes)", [e.email],
        lang="ru" if ru else "en", from_name=_from(org), footer=_foot(org, ru),
        title="Короткий опрос команды" if ru else "Short team survey",
        lines=["14 коротких вопросов о последних двух неделях: силы, нагрузка, ясность, поддержка. Чувствительные вопросы можно пропустить."
               if ru else "14 short questions about the last two weeks: energy, workload, clarity, support. Sensitive questions can be skipped.",
               f"Опрос открыт {days} дней." if ru else f"The survey is open for {days} days."],
        button=("Пройти опрос" if ru else "Take the survey", survey_link(a)),
        note="Компания видит только обобщённые результаты команды, и только если ответило достаточно людей." if ru
        else "The company sees only team summaries, and only when enough people have answered.",
    )


def pulse_remind(a, last: bool):
    e, org = a.employee, a.cycle.organization
    ru = e.language != "en"
    send_later(
        (f"{org.name}: опрос закрывается завтра" if last else f"{org.name}: напоминание об опросе команды") if ru else
        (f"{org.name}: the survey closes tomorrow" if last else f"{org.name}: team survey reminder"), [e.email],
        lang="ru" if ru else "en", from_name=_from(org), footer=_foot(org, ru),
        title="Напоминание" if ru else "Reminder",
        lines=["Если ещё не успели — опрос займёт около 3 минут." if ru else "If you haven't yet — it takes about 3 minutes."],
        button=("Пройти опрос" if ru else "Take the survey", survey_link(a)),
    )


def cycle_summary(cycle, signals):
    """Итоги опроса руководителям и HR. Без цифр по людям — только факт и число сигналов."""
    org = cycle.organization
    by_team = {}
    for s in signals:
        by_team.setdefault(s.team_id, []).append(s)
    lines = [f"Опрос №{cycle.number} завершён. Результаты команд обновлены в кабинете (команды с малым числом ответов не раскрываются)."]
    lines.append(f"Новых сигналов: {len(signals)}." if signals else "Новых сигналов нет.")
    send_later(f"{org.name}: итоги «Пульса команды» №{cycle.number}", hr_emails(org), title="Итоги опроса команды", lines=lines,
               button=("Открыть «Пульс команды»", link("/app/health")))
    from .models import Team

    for team in Team.objects.filter(organization=org, manager__isnull=False).select_related("manager"):
        mine = by_team.get(team.pk, [])
        if team.manager.email in hr_emails(org):
            continue
        send_later(f"{org.name}: итоги опроса команды «{team.name}»", [team.manager.email], title=f"Команда «{team.name}»",
                   lines=[f"Опрос №{cycle.number} завершён." + (f" Есть сигналов: {len(mine)} — посмотрите и отметьте, что планируете сделать."
                                                                if mine else " Новых сигналов нет.")],
                   button=("Открыть «Пульс команды»", link("/app/health")))


def help_created(h):
    org = h.organization
    if h.recipient == "manager" and h.team and h.team.manager:
        to = [h.team.manager.email]
    elif h.recipient == "trusted":
        to = trusted_emails(org)
    else:
        to = hr_emails(org)
    who = "Сотрудник просит связаться с ним." if h.mode == "contact" else "Обращение анонимное."
    lines = [f"Тема: {HELP_TOPICS.get(h.topic, {}).get('ru', h.topic)}. {who}",
             "Подробности — в кабинете, раздел «Пульс команды» → «Запросы помощи». Пожалуйста, ответьте в срок."]
    if h.critical:
        lines.insert(0, "ВАЖНО: сотрудник выбрал тему «Угроза, насилие или опасность». Действуйте по утверждённому протоколу компании.")
    send_later(("СРОЧНО — " if h.critical else "") + f"{org.name}: новый запрос помощи от сотрудника", to,
               title="Запрос помощи", lines=lines, button=("Открыть запрос", link("/app/health?tab=help")),
               note=f"Адресат: {HELP_RECIPIENTS[h.recipient]['ru']}. Это письмо не содержит текста обращения — он доступен только в кабинете.")
    if h.employee and h.employee.email:
        ru = h.employee.language != "en"
        send_later("Ваш запрос помощи получен" if ru else "Your help request was received", [h.employee.email],
                   lang="ru" if ru else "en", from_name=_from(org), footer=_foot(org, ru),
                   title="Запрос получен" if ru else "Request received",
                   lines=["Мы передали ваш запрос выбранному адресату. Статус виден на вашей странице." if ru
                          else "Your request was passed to the person you chose. You can track its status on your page."],
                   button=("Моя страница" if ru else "My page", me_link(h.employee)))


def help_replied(h):
    if not (h.employee and h.employee.email and h.reply):
        return
    ru = h.employee.language != "en"
    send_later("Ответ на ваш запрос помощи" if ru else "Reply to your help request", [h.employee.email],
               lang="ru" if ru else "en", from_name=_from(h.organization), footer=_foot(h.organization, ru),
               title="Есть ответ" if ru else "You have a reply",
               lines=["На вашей странице появился ответ на запрос помощи." if ru else "There is a reply to your help request on your page."],
               button=("Открыть" if ru else "Open", me_link(h.employee)))


def plan_due(sig):
    org, team = sig.organization, sig.team
    to = hr_emails(org) + ([team.manager.email] if team.manager else [])
    send_later(f"{org.name}: срок плана действий — команда «{team.name}»", to, title="Пора проверить план",
               lines=[f"Сегодня срок плана по команде «{team.name}»: {sig.action_text[:300]}",
                      "Отметьте, что сделано. Изменение показателя будет видно в сигнале после следующего опроса."],
               button=("Открыть «Пульс команды»", link("/app/health")))


def adaptation_link(check) -> str:
    return link(f"/a/{check.token}")


def adaptation_invite(check, reminder: bool = False):
    from .adaptation import STAGES

    e, org = check.employee, check.organization
    ru = e.language != "en"
    stage = STAGES[check.day][0 if ru else 1]
    subj = (f"{org.name}: {'напоминание — ' if reminder else ''}как проходит ваша адаптация? ({stage.lower()})" if ru
            else f"{org.name}: {'reminder — ' if reminder else ''}how is your onboarding going? ({stage.lower()})")
    send_later(subj, [e.email], lang="ru" if ru else "en", from_name=_from(org),
               footer=("Письмо отправлено по просьбе " + org.name + " через Light CV.") if ru else f"Sent on behalf of {org.name} via Light CV.",
               title=("Короткий опрос об адаптации" if ru else "Short onboarding check-in"),
               lines=[("6–8 вопросов, 2 минуты. Ответы увидят HR и ваш руководитель — чтобы вовремя помочь, если что-то мешает." if ru
                       else "6–8 questions, 2 minutes. HR and your manager will see the answers — to help in time if something is in the way.")],
               button=("Пройти опрос" if ru else "Take the check-in", adaptation_link(check)))


def adaptation_done(check):
    """HR и руководителю — только если есть повод: низкие ответы или просьба о разговоре."""
    e, org = check.employee, check.organization
    if not (check.low or check.contact not in ("", "none")):
        return
    to = hr_emails(org) + ([e.team.manager.email] if e.team_id and e.team.manager_id else [])
    lines = [f"{e.full_name} прошёл(а) опрос адаптации ({check.day}-й день)."]
    if check.low:
        lines.append(f"Низкие ответы: {len(check.low)} — стоит поговорить.")
    if check.contact not in ("", "none"):
        lines.append("Сотрудник просит о разговоре — запрос помощи создан.")
    send_later(f"{org.name}: адаптация {e.full_name} — нужен разговор", to, title="Адаптация новичка", lines=lines,
               button=("Открыть «Адаптацию»", link("/app/health?tab=adaptation")))


def pulse_preview(org, email: str, token: str, lang: str = "ru", sender=None):
    ru = lang != "en"
    send_later(f"{org.name}: пробный опрос «Пульс команды»" if ru else f"{org.name}: Team pulse — sample survey", [email],
               lang="ru" if ru else "en", from_name=_from(org), footer=_foot(org, ru),
               title="Так выглядит опрос для сотрудников" if ru else "This is what employees receive",
               lines=[("Это пробный опрос: 14 вопросов, около 3 минут. Ответы никуда не сохраняются и не попадают в результаты команды."
                       if ru else "This is a sample survey: 14 questions, about 3 minutes. Answers are not saved or counted."),
                      (f"Отправил(а): {sender}" if ru else f"Sent by: {sender}") if sender else ""],
               button=("Открыть опрос" if ru else "Open the survey", link(f"/p/{token}")),
               note="Ссылка действует 30 дней." if ru else "The link is valid for 30 days.")
