"""
Все уведомления платформы в одном месте.

Компании:   приветствие после регистрации, новый кандидат прошёл анкету, итоги кампании,
            запрос кандидата по данным, пробный период скоро закончится / закончился.
Кандидату:  анкета получена, ответ работодателя (если работодатель решил сообщить), запрос по данным принят.
Команде Light CV (PLATFORM_NOTIFY_EMAILS): новая компания, заявка с сайта, пробный период закончился.
"""

from __future__ import annotations

from django.conf import settings
from django.utils import timezone

from .mail import send_later

ROLES_FOR_NEWS = ("owner", "admin", "recruiter")


def _app_link(path: str) -> str:
    return f"{settings.APP_URL.rstrip('/')}{path}"


def _admin_link(path: str) -> str:
    return f"{settings.API_URL.rstrip('/')}/admin/{path}"


def team_emails(org, roles=ROLES_FOR_NEWS) -> list[str]:
    return [m.user.email for m in org.memberships.filter(role__in=roles, is_active=True).select_related("user")]


def campaign_emails(campaign) -> list[str]:
    """Адреса из поля кампании «Кому отправлять уведомления», иначе — владелец, администраторы и рекрутеры."""
    own = [e.strip() for e in (campaign.notify_emails or "").split(",") if e.strip()]
    return own or team_emails(campaign.organization)


def _platform(subject: str, **kw):
    if settings.PLATFORM_NOTIFY_EMAILS:
        send_later(subject, settings.PLATFORM_NOTIFY_EMAILS, **kw)


# ---------------- компания ----------------

def welcome(user, org):
    ru = user.language != "en"
    send_later(
        "Добро пожаловать в Light CV" if ru else "Welcome to Light CV",
        [user.email],
        lang="ru" if ru else "en",
        title=f"Здравствуйте, {user.full_name or user.email}!" if ru else f"Hello, {user.full_name or user.email}!",
        lines=[
            f"Компания «{org.name}» зарегистрирована. Пробный период — {settings.TRIAL_DAYS} дней." if ru
            else f"“{org.name}” is registered. Your trial lasts {settings.TRIAL_DAYS} days.",
            "С чего начать:\n1. Создайте кампанию и опишите вакансию.\n2. Проверьте вопросы анкеты и подтвердите критерии роли.\n"
            "3. Опубликуйте анкету и отправьте ссылку кандидатам." if ru else
            "How to start:\n1. Create a campaign and describe the vacancy.\n2. Review the questions and confirm the role criteria.\n"
            "3. Publish and send the link to candidates.",
        ],
        button=("Открыть кабинет" if ru else "Open dashboard", _app_link("/app")),
    )


def new_application(app):
    c = app.campaign
    if not c.organization.notify_new_applications:
        return
    role_id = str(app.recommended_role_id) if app.recommended_role_id else None
    score = (app.role_scores or {}).get(role_id or "", {})
    fit = score.get("fit")
    lines = [f"Кампания: «{c.title}»"]
    if app.recommended_role:
        lines.append(f"Подходит лучше всего на роль: {app.recommended_role.title}")
    if fit is not None and not score.get("insufficient"):
        lines.append(f"Предварительная оценка соответствия: {round(fit)} из 100")
    elif score:
        lines.append("Данных пока недостаточно для итоговой оценки — посмотрите ответы в карточке.")
    lines.append("Решение принимаете вы: оценка — это подсказка, а не вердикт.")
    send_later(
        f"Новый кандидат: {app.candidate.full_name} — {c.title}",
        campaign_emails(c),
        title=f"{app.candidate.full_name} прошёл(ла) анкету",
        lines=lines,
        button=("Открыть карточку кандидата", _app_link(f"/app/applications/{app.pk}")),
        note="Отключить такие письма можно в «Настройки → Компания».",
    )


def campaign_closed(campaign, link: str, expires_at, emails: list[str]):
    send_later(
        f"Итоги кампании «{campaign.title}»",
        emails,
        title=f"Кампания «{campaign.title}» завершена" if campaign.status == "closed" else f"Результаты кампании «{campaign.title}»",
        lines=[
            f"Кандидатов, прошедших анкету: {campaign.applications.filter(status='submitted').count()}.",
            "Выгрузка результатов в Excel готова.",
        ],
        button=("Скачать результаты (XLSX)", link),
        note=f"Ссылка действует до {timezone.localtime(expires_at):%d.%m.%Y %H:%M}. Файл содержит персональные данные — не пересылайте его третьим лицам.",
    )


def data_request(req, app):
    org = app.campaign.organization
    send_later(
        f"Запрос кандидата: {req.get_kind_display()}",
        team_emails(org, ("owner", "admin")),
        title=f"{app.candidate.full_name}: {req.get_kind_display().lower()}",
        lines=[x for x in [f"Кампания: «{app.campaign.title}»", f"Комментарий кандидата: {req.message}" if req.message else ""] if x],
        button=("Открыть запросы", _app_link("/app/requests")),
        note="Ответьте на запрос в разумный срок — это требование законодательства о персональных данных.",
    )
    cand = app.candidate
    if cand.email:
        ru = cand.language != "en"
        send_later(
            "Ваш запрос получен" if ru else "We received your request",
            [cand.email],
            lang="ru" if ru else "en",
            title="Ваш запрос получен" if ru else "We received your request",
            lines=[f"Компания «{org.name}» получила ваш запрос: {req.get_kind_display().lower()}. Ответ придёт на этот адрес или по телефону." if ru
                   else f"“{org.name}” has received your request. You will get an answer by email or phone."],
        )


def trial_ending(org, days_left: int):
    owner = team_emails(org, ("owner",))
    send_later(
        f"Пробный период закончится через {days_left} дн.",
        owner,
        title=f"Пробный период «{org.name}» скоро закончится",
        lines=[f"Осталось дней: {days_left}. После окончания кампании и кандидаты сохранятся, но новые анкеты будут недоступны.",
               "Чтобы продолжить работу, выберите тариф — напишите нам, ответив на это письмо, или через кабинет."],
        button=("Открыть тарифы", _app_link("/app/settings?tab=plan")),
        reply_to=(settings.PLATFORM_NOTIFY_EMAILS or [None])[0],
    )


def trial_ended(org):
    send_later(
        "Пробный период закончился",
        team_emails(org, ("owner",)),
        title=f"Пробный период «{org.name}» закончился",
        lines=["Все данные сохранены. Чтобы снова принимать кандидатов, выберите тариф."],
        button=("Открыть тарифы", _app_link("/app/settings?tab=plan")),
        reply_to=(settings.PLATFORM_NOTIFY_EMAILS or [None])[0],
    )
    _platform(
        f"Light CV: закончился пробный период — {org.name}",
        title=f"Пробный период закончился: {org.name}",
        lines=[f"Владелец: {', '.join(team_emails(org, ('owner',)))}", f"Завершено кампаний: {org.campaigns.count()}"],
        button=("Открыть компанию в админке", _admin_link(f"accounts/organization/{org.pk}/change/")),
    )


# ---------------- кандидат ----------------

def candidate_submitted(app):
    cand = app.candidate
    if not cand.email:
        return
    ru = cand.language != "en"
    org = app.campaign.organization.name
    send_later(
        f"Анкета отправлена — {org}" if ru else f"Your answers were sent — {org}",
        [cand.email],
        lang="ru" if ru else "en",
        title=f"Спасибо, {cand.full_name.split(' ')[0]}! Ваша анкета отправлена" if ru else f"Thank you, {cand.full_name.split(' ')[0]}! Your answers were sent",
        lines=[
            f"Компания «{org}» получила ваши ответы на вакансию «{app.campaign.title}». Ожидайте обратной связи." if ru
            else f"“{org}” has received your answers for “{app.campaign.title}”. Please wait for feedback.",
            "Решение принимает человек. Вы можете запросить пересмотр, исправление или удаление данных — эти кнопки были на экране после отправки анкеты." if ru
            else "A person makes the decision. You can request a review, correction or deletion of your data from the screen shown after submitting.",
        ],
    )


DECISION_DEFAULTS = {
    "interview": ("Приглашение на интервью", "Нам понравились ваши ответы, и мы хотим пригласить вас на интервью. Мы свяжемся с вами, чтобы договориться о времени."),
    "offer": ("Предложение о работе", "Рады сообщить, что готовы сделать вам предложение о работе. Мы свяжемся с вами, чтобы обсудить детали."),
    "hire": ("Добро пожаловать в команду", "Рады сообщить, что вы приняты в команду. Мы свяжемся с вами по поводу следующих шагов."),
    "shortlist": ("Вы прошли в следующий этап", "Вы прошли в следующий этап отбора. Мы свяжемся с вами в ближайшее время."),
    "advance": ("Вы прошли в следующий этап", "Вы прошли в следующий этап отбора. Мы свяжемся с вами в ближайшее время."),
    "reject": ("Ответ по вашей анкете", "Спасибо за время и интерес к нашей компании. К сожалению, сейчас мы не готовы продолжить с вами. Мы сохраним ваши контакты, если вы дали на это согласие."),
}


def candidate_decision(app, decision: str, message: str = "") -> bool:
    cand = app.candidate
    if not cand.email or decision not in DECISION_DEFAULTS:
        return False
    org = app.campaign.organization.name
    subject, default = DECISION_DEFAULTS[decision]
    send_later(
        f"{subject} — {org}",
        [cand.email],
        title=subject,
        lines=[f"Здравствуйте, {cand.full_name.split(' ')[0]}!", (message or default).strip(), f"С уважением, {org}"],
    )
    return True


# ---------------- команда Light CV ----------------

def platform_new_org(user, org):
    _platform(
        f"Light CV: новая компания — {org.name}",
        title=f"Новая компания: {org.name}",
        lines=[f"Владелец: {user.full_name} <{user.email}>", f"Страна: {org.country or '—'}", f"Пробный период до {timezone.localtime(org.trial_ends_at):%d.%m.%Y}" if org.trial_ends_at else ""],
        button=("Открыть в админке", _admin_link(f"accounts/organization/{org.pk}/change/")),
    )


def platform_new_lead(lead):
    _platform(
        f"Light CV: заявка с сайта — {lead.company}",
        title=f"Заявка с сайта: {lead.company}",
        lines=[f"Имя: {lead.name}", f"Email: {lead.email}", f"Объём найма: {lead.team_size or '—'}", f"Язык: {lead.language}"],
        button=("Открыть заявку в админке", _admin_link(f"leads/lead/{lead.pk}/change/")),
        reply_to=lead.email,
    )


def check_trials():
    """Напоминания о пробном периоде. Вызывается фоновой задачей раз в несколько часов."""
    from apps.accounts.models import Organization

    now = timezone.now()
    for org in Organization.objects.filter(status=Organization.Status.TRIAL, trial_ends_at__isnull=False):
        left = (org.trial_ends_at - now).total_seconds() / 86400
        if 0 < left <= 3 and org.trial_notice == "":
            trial_ending(org, max(1, round(left)))
            Organization.objects.filter(pk=org.pk).update(trial_notice="soon")
        elif left <= 0 and org.trial_notice != "ended":
            trial_ended(org)
            Organization.objects.filter(pk=org.pk).update(trial_notice="ended")
