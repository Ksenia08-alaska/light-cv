"""
Все уведомления платформы в одном месте.

Компании:   приветствие и подтверждение почты, новый кандидат прошёл анкету, итоги кампании,
            запрос кандидата по данным, доступ заканчивается (за 3 дня, за 1 день, в день окончания),
            тариф активирован/продлён.
Кандидату:  анкета получена, ответ работодателя (если работодатель решил сообщить), запрос по данным принят.
            Письма кандидату приходят от имени компании («Компания (через Light CV)»), а ответ кандидата
            уходит на почту компании (Reply-To), а не на адрес платформы.
Команде Light CV (PLATFORM_NOTIFY_EMAILS): новая компания (с признаками повторной регистрации),
            заявка с сайта, платный доступ заканчивается через 3 дня, доступ компании закончился.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.utils import timezone

from .mail import send_later

ROLES_FOR_NEWS = ("owner", "admin", "recruiter")

log = logging.getLogger(__name__)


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


def platform_emails() -> list[str]:
    """Кому пишем о заявках: PLATFORM_NOTIFY_EMAILS, а если не задано — всем активным администраторам платформы."""
    if settings.PLATFORM_NOTIFY_EMAILS:
        return list(settings.PLATFORM_NOTIFY_EMAILS)
    from apps.accounts.models import User

    emails = list(User.objects.filter(is_superuser=True, is_active=True).exclude(email="").values_list("email", flat=True))
    if not emails:
        log.error("PLATFORM_NOTIFY_EMAILS не задан и нет администраторов — письмо о заявке некому отправить")
    return emails


def _platform(subject: str, **kw):
    to = platform_emails()
    if to:
        send_later(subject, to, **kw)


# ---------------- компания ----------------

def verify_email(user, link: str):
    ru = user.language != "en"
    send_later(
        "Подтвердите почту — Light CV" if ru else "Confirm your email — Light CV",
        [user.email],
        lang="ru" if ru else "en",
        title="Подтвердите почту" if ru else "Confirm your email",
        lines=["Нажмите кнопку, чтобы подтвердить, что это ваш адрес. Без подтверждения нельзя опубликовать анкету и пригласить коллег." if ru
               else "Click the button to confirm this is your address. You need it to publish questionnaires and invite colleagues."],
        button=("Подтвердить почту" if ru else "Confirm email", link),
        note=f"Ссылка действует {settings.EMAIL_VERIFY_DAYS} дней. Если вы не регистрировались в Light CV, просто удалите письмо." if ru
        else f"The link is valid for {settings.EMAIL_VERIFY_DAYS} days. If you didn't sign up, ignore this email.",
    )


def auth_code(user, purpose: str, code: str, link: str, device: str = "", ip: str | None = None):
    """Код подтверждения: регистрация, вход с нового устройства, восстановление пароля."""
    ru = user.language != "en"
    when = timezone.localtime().strftime("%d.%m.%Y %H:%M")
    where = " · ".join(x for x in (device, ip or "") if x)
    T = {
        "signup": ("Код подтверждения регистрации", "Подтвердите регистрацию", "Подтвердить регистрацию",
                   "Confirm your sign-up", "Confirm your sign-up", "Confirm sign-up"),
        "login": ("Код для входа в Light CV", "Вход с нового устройства", "Да, это я — подтвердить вход",
                  "Your Light CV sign-in code", "Sign-in from a new device", "Yes, it’s me — confirm sign-in"),
        "reset": ("Код для восстановления пароля", "Восстановление пароля", "Подтвердить и задать новый пароль",
                  "Password reset code", "Password reset", "Confirm and set a new password"),
    }[purpose]
    subject, title, btn = (T[0], T[1], T[2]) if ru else (T[3], T[4], T[5])
    if ru:
        lines = [f"Ваш код: {code}",
                 "Введите его на странице, где вы начали. Код действует 15 минут.",
                 "Или нажмите кнопку ниже — можно на любом устройстве, например на телефоне: страница на компьютере обновится сама.",
                 f"Запрос: {where}, {when}." if where else ""]
        note = ("Если это были не вы — ничего не нажимайте и смените пароль: «Забыли пароль?» на странице входа. "
                "Никому не сообщайте этот код, даже сотрудникам Light CV.")
    else:
        lines = [f"Your code: {code}",
                 "Enter it on the page where you started. The code is valid for 15 minutes.",
                 "Or press the button below — on any device, e.g. your phone: the page on your computer updates by itself.",
                 f"Request: {where}, {when}." if where else ""]
        note = "If this wasn’t you, don’t press anything and change your password. Never share this code with anyone."
    send_later(f"{subject}: {code}", [user.email], lang="ru" if ru else "en", title=title, lines=lines, button=(btn, link), note=note, code=code)


def password_changed(user, device: str = "", ip: str | None = None):
    ru = user.language != "en"
    where = " · ".join(x for x in (device, ip or "") if x)
    send_later(
        "Пароль изменён — Light CV" if ru else "Password changed — Light CV",
        [user.email], lang="ru" if ru else "en",
        title="Пароль изменён" if ru else "Your password was changed",
        lines=([f"Пароль от вашей учётной записи изменён{f' ({where})' if where else ''}. На остальных устройствах выполнен выход.",
                "Если это были не вы — сразу восстановите пароль по ссылке «Забыли пароль?» и напишите нам."] if ru else
               [f"Your account password was changed{f' ({where})' if where else ''}. You’ve been signed out on other devices.",
                "If this wasn’t you, reset your password right away and contact us."]),
        button=("Войти" if ru else "Sign in", _app_link("/login")),
    )


def welcome(user, org, verify_link: str | None = None):
    ru = user.language != "en"
    send_later(
        "Добро пожаловать в Light CV" if ru else "Welcome to Light CV",
        [user.email],
        lang="ru" if ru else "en",
        title=f"Здравствуйте, {user.full_name or user.email}!" if ru else f"Hello, {user.full_name or user.email}!",
        lines=[
            f"Компания «{org.name}» зарегистрирована. У вас {settings.FREE_APPLICATIONS} бесплатные анкеты кандидатов — без ограничения по времени." if ru
            else f"“{org.name}” is registered. You have {settings.FREE_APPLICATIONS} free candidate questionnaires, with no time limit.",
            "С чего начать:\n1. Создайте кампанию и опишите вакансию.\n2. Проверьте вопросы анкеты и подтвердите критерии роли.\n"
            "3. Опубликуйте анкету и отправьте ссылку кандидатам." if ru else
            "How to start:\n1. Create a campaign and describe the vacancy.\n2. Review the questions and confirm the role criteria.\n"
            "3. Publish and send the link to candidates.",
        ],
        button=("Подтвердить почту и начать" if ru else "Confirm email and start", verify_link) if verify_link
        else ("Открыть кабинет" if ru else "Open dashboard", _app_link("/app")),
        note=("Кнопка подтверждает вашу почту. Ссылка действует 7 дней." if ru else "The button confirms your email. Valid for 7 days.") if verify_link else "",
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


def company_sender(org, user=None) -> dict:
    """Письма кандидату — от имени компании; ответ кандидата уходит на почту компании."""
    reply = org.reply_to_email or (user.email if user else "") or next(iter(team_emails(org, ("owner",))), "")
    return {
        "from_name": f"{org.name} (через Light CV)",
        "reply_to": reply or None,
    }


def _candidate_footer(org, ru=True) -> str:
    return (f"Письмо отправлено компанией «{org.name}» через платформу Light CV. Чтобы написать компании, просто ответьте на это письмо."
            if ru else f"Sent by “{org.name}” via Light CV. To write to the company, simply reply to this email.")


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
            footer=_candidate_footer(org, ru),
            **company_sender(org),
        )


def _owners(org) -> list[str]:
    return team_emails(org, ("owner", "admin"))


def access_ending(org, kind: str, when: str, end):
    """kind: trial | paid; when: 3d | 1d | ended."""
    plan = org.effective_plan().name
    date = f"{timezone.localtime(end):%d.%m.%Y}"
    trial = kind == "trial"
    what = "Пробный период" if trial else f"Подписка «{plan}»"
    if when == "ended":
        subject = f"{what} закончился" if trial else f"{what} закончилась"
        lines = [f"{what} компании «{org.name}» {'закончился' if trial else 'закончилась'} {date}.",
                 "Все кампании, кандидаты и результаты сохранены. Но новые анкеты кандидаты заполнить не смогут, а новые кампании не запустятся.",
                 "Чтобы продолжить, выберите тариф — ответьте на это письмо, и мы всё подключим."]
    else:
        left = "через 3 дня" if when == "3d" else "завтра"
        subject = f"{what} заканчивается {left}"
        lines = [f"{what} компании «{org.name}» действует до {date} — это {left}.",
                 "После окончания данные сохранятся, но кандидаты не смогут проходить анкеты, а активные кампании перестанут принимать отклики.",
                 "Чтобы не было перерыва, продлите доступ — ответьте на это письмо или откройте раздел «Тариф»."]
    send_later(
        subject,
        _owners(org),
        title=subject,
        lines=lines,
        button=("Открыть тарифы", _app_link("/app/settings?tab=plan")),
        reply_to=(settings.PLATFORM_NOTIFY_EMAILS or [None])[0],
    )
    if when == "ended" or (when == "3d" and not trial):
        status = "закончился" if when == "ended" else "заканчивается через 3 дня"
        _platform(
            f"Light CV: {what.lower()} {status} — {org.name}",
            title=f"{org.name}: {what.lower()} {status}",
            lines=[f"Владелец: {', '.join(team_emails(org, ('owner',)))}", f"Дата окончания: {date}",
                   f"Кампаний: {org.campaigns.count()}, анкет в этом месяце: {org.completed_this_month()}"],
            button=("Открыть компанию в админке", _admin_link(f"accounts/organization/{org.pk}/change/")),
        )


def plan_activated(org, until, what: str):
    send_later(
        f"{what} — Light CV",
        team_emails(org, ("owner",)),
        title=what,
        lines=[f"Компания «{org.name}»: доступ к Light CV открыт до {timezone.localtime(until):%d.%m.%Y}.", f"Тариф: {org.effective_plan().name}."],
        button=("Открыть кабинет", _app_link("/app")),
    )


def credits_check(org):
    """Общий баланс кредитов закончился — новые анализы остановлены до пополнения или нового периода."""
    from apps.accounts.models import Organization
    from apps.billing.service import balance

    bal = balance(org)
    if bal.available > 0:
        return
    key = f"credits-out:{bal.period_start:%Y%m%d}:{bal.granted}"
    if key in (org.expiry_notices or {}):
        return
    free = org.is_free
    title = "Бесплатные анализы закончились" if free else "Кредиты на анализ закончились"
    lines = [f"В компании «{org.name}» использованы все доступные анализы. Кандидаты продолжают проходить анкеты — их ответы сохраняются в очереди.",
             "Анализ продолжится после пополнения" + ("." if free else f" или с началом нового периода {bal.period_end:%d.%m.%Y}." if bal.period_end else ".")]
    send_later(title, _owners(org), title=title, lines=lines, button=("Подписка и кредиты", _app_link("/app/billing")),
               reply_to=(settings.PLATFORM_NOTIFY_EMAILS or [None])[0])
    _platform(f"Light CV: у «{org.name}» закончились {'бесплатные ' if free else ''}кредиты",
              title=f"{org.name}: кредиты закончились",
              lines=[f"Владелец: {', '.join(team_emails(org, ('owner',)))}", f"В очереди анкет: {bal.queued}", "Хороший момент предложить тариф или пакет."],
              button=("Открыть компанию в админке", _admin_link(f"accounts/organization/{org.pk}/change/")))
    Organization.objects.filter(pk=org.pk).update(expiry_notices={**(org.expiry_notices or {}), key: ["out"]})


def budget_alert(campaign, level: int, b: dict):
    org = campaign.organization
    if level >= 100:
        title = f"Лимит анализов вакансии исчерпан: {campaign.title}"
        lines = [f"Проанализировано {b['used']} из {b['limit']}. Новые анкеты сохраняются в очереди и ждут, пока вы увеличите лимит.",
                 "Увеличить лимит можно на странице вакансии — свободные кредиты компании будут использованы без доплаты."]
    else:
        title = f"Использовано {level}% лимита вакансии: {campaign.title}"
        lines = [f"Проанализировано {b['used']} из {b['limit']} анкет. Когда лимит закончится, новые анкеты будут ждать в очереди."]
    send_later(title, _owners(org), title=title, lines=lines, button=("Открыть вакансию", _app_link(f"/app/campaigns/{campaign.pk}")))


CONTACT_LABEL = {"telegram": "Telegram", "phone": "Телефон", "email": "Почта"}


def _contact_link(method: str, contact: str) -> str:
    import re

    digits = re.sub(r"\D", "", contact)
    if method == "telegram":
        return f"https://t.me/{contact[1:]}" if contact.startswith("@") else f"https://t.me/+{digits}"
    if method == "phone":
        return f"tel:+{digits}"
    return f"mailto:{contact}"


def credit_request(org, user, text: str, *, method: str = "", contact: str = "", comment: str = ""):
    how = f"{CONTACT_LABEL.get(method, method)}: {contact}" if contact else ""
    _platform(
        f"Заявка на оплату: {org.name} — {text}",
        title=f"{org.name}: {text}",
        lines=[f"Связаться для оплаты — {how}" if how else "",
               f"Ссылка: {_contact_link(method, contact)}" if contact else "",
               f"Отправил(а): {user.full_name} <{user.email}>",
               f"Реквизиты / комментарий: {comment}" if comment else "",
               "После оплаты подключите тариф в админке: Компания → блок «Подписка» (или действие «Начислить пакет»)."],
        button=("Открыть компанию в админке", _admin_link(f"accounts/organization/{org.pk}/change/")),
        reply_to=user.email,
        footer="Заявка из кабинета Light CV. «Ответить» — письмо уйдёт клиенту.",
    )
    # клиенту — подтверждение, что заявка дошла и как с ним свяжутся
    ru = getattr(user, "language", "ru") != "en"
    send_later(
        "Заявка получена — Light CV" if ru else "Request received — Light CV",
        [user.email],
        lang="ru" if ru else "en",
        title="Заявка получена" if ru else "Request received",
        lines=([f"Вы запросили: {text}.", f"Мы свяжемся с вами для оплаты в течение рабочего дня — {how}." if how else
                "Мы свяжемся с вами для оплаты в течение рабочего дня.",
                "После оплаты тариф или кредиты подключатся сразу, мы пришлём письмо."] if ru else
               [f"You requested: {text}.", f"We’ll contact you about payment within one business day — {how}." if how else
                "We’ll contact you about payment within one business day.",
                "Once paid, the plan or credits are activated right away and we’ll email you."]),
        button=("Подписка и кредиты" if ru else "Plan & credits", _app_link("/app/billing")),
    )


def package_request(org, user, size: str):
    credit_request(org, user, f"пакет {size}")


def credits_added(org, n: int):
    from apps.billing.service import balance

    send_later(
        f"Кредиты пополнены: +{n}",
        team_emails(org, ("owner",)),
        title=f"Добавлено кредитов: {n}",
        lines=[f"Компания «{org.name}»: доступно анализов — {balance(org).available}.",
               "Чтобы анализ анкет из очереди продолжился, увеличьте лимит нужной вакансии."],
        button=("Подписка и кредиты", _app_link("/app/billing")),
    )


def new_period(org, grant):
    send_later(
        f"Новый месяц: начислено {grant.amount} анализов — Light CV",
        team_emails(org, ("owner",)),
        title=f"Начислено {grant.amount} анализов",
        lines=[f"Компания «{org.name}»: начался новый расчётный период, кредиты действуют до {timezone.localtime(grant.expires_at):%d.%m.%Y}.",
               "Остатки прошлого месяца не переносятся. Задайте лимиты анализов для вакансий — без лимита новые анкеты будут ждать в очереди."],
        button=("Подписка и кредиты", _app_link("/app/billing")),
    )


def subscription_activated(org, sub):
    from apps.billing.service import period

    start, end, _ = period(org)
    send_later(
        f"Тариф {sub.plan.name} подключён — Light CV",
        team_emails(org, ("owner",)),
        title=f"Тариф {sub.plan.name} подключён",
        lines=[f"Компания «{org.name}»: {sub.plan.credits_per_month} анализов в месяц, текущий период до {timezone.localtime(end):%d.%m.%Y}." if end else "",
               "Распределите кредиты по вакансиям: на странице вакансии задайте «Лимит анализов на этот месяц».",
               "Неиспользованные кредиты не переносятся на следующий месяц." + (" Оплата за год: кредиты начисляются ежемесячно." if sub.cycle == "year" else "")],
        button=("Подписка и кредиты", _app_link("/app/billing")),
    )


# ---------------- кандидат ----------------

def candidate_submitted(app):
    cand = app.candidate
    if not cand.email:
        return
    ru = cand.language != "en"
    org_obj = app.campaign.organization
    org = org_obj.name
    wait = (app.campaign.response_time or "").strip()
    send_later(
        f"Анкета отправлена — {org}" if ru else f"Your answers were sent — {org}",
        [cand.email],
        lang="ru" if ru else "en",
        title=f"Спасибо, {cand.full_name.split(' ')[0]}! Ваша анкета отправлена" if ru else f"Thank you, {cand.full_name.split(' ')[0]}! Your answers were sent",
        lines=[
            f"Компания «{org}» получила ваши ответы на вакансию «{app.campaign.title}». Ожидайте обратной связи"
            + (f" — {wait}." if wait else ".") if ru
            else f"“{org}” has received your answers for “{app.campaign.title}”. Please wait for feedback" + (f" — {wait}." if wait else "."),
            "Решение принимает человек. Вы можете запросить пересмотр, исправление или удаление данных — эти кнопки были на экране после отправки анкеты." if ru
            else "A person makes the decision. You can request a review, correction or deletion of your data from the screen shown after submitting.",
        ],
        footer=_candidate_footer(org_obj, ru),
        **company_sender(org_obj),
    )


DECISION_DEFAULTS = {
    "interview": ("Приглашение на интервью", "Нам понравились ваши ответы, и мы хотим пригласить вас на интервью. Мы свяжемся с вами, чтобы договориться о времени."),
    "offer": ("Предложение о работе", "Рады сообщить, что готовы сделать вам предложение о работе. Мы свяжемся с вами, чтобы обсудить детали."),
    "hire": ("Добро пожаловать в команду", "Рады сообщить, что вы приняты в команду. Мы свяжемся с вами по поводу следующих шагов."),
    "shortlist": ("Вы прошли в следующий этап", "Вы прошли в следующий этап отбора. Мы свяжемся с вами в ближайшее время."),
    "advance": ("Вы прошли в следующий этап", "Вы прошли в следующий этап отбора. Мы свяжемся с вами в ближайшее время."),
    "reject": ("Ответ по вашей анкете", "Спасибо за время и интерес к нашей компании. К сожалению, сейчас мы не готовы продолжить с вами. Мы сохраним ваши контакты, если вы дали на это согласие."),
}


def candidate_decision(app, decision: str, message: str = "", user=None) -> bool:
    cand = app.candidate
    if not cand.email or decision not in DECISION_DEFAULTS:
        return False
    org_obj = app.campaign.organization
    org = org_obj.name
    subject, default = DECISION_DEFAULTS[decision]
    sign = f"С уважением,\n{user.full_name + ', ' if user and user.full_name else ''}{org}"
    send_later(
        f"{subject} — {org}",
        [cand.email],
        title=subject,
        lines=[f"Здравствуйте, {cand.full_name.split(' ')[0]}!", (message or default).strip(), sign],
        footer=_candidate_footer(org_obj),
        **company_sender(org_obj, user),
    )
    return True


# ---------------- команда Light CV ----------------

def platform_new_org(user, org):
    flags = org.risk_flags or []
    warn = ["⚠ Возможная повторная регистрация:"] + [f"• {f['text']}" for f in flags] + [
        "Если это тот же человек ради нового пробного периода — в админке выберите компанию → действие «Завершить пробный период сейчас»."
    ] if flags else []
    _platform(
        f"Light CV: {'⚠ возможный повтор — ' if flags else ''}новая компания — {org.name}",
        title=f"Новая компания: {org.name}",
        lines=[f"Владелец: {user.full_name} <{user.email}>", f"Страна: {org.country or '—'}", f"IP: {org.signup_ip or '—'}",
               f"Откуда пришли: {', '.join(f'{k}={v}' for k, v in org.signup_source.items() if k.startswith('utm') or k == 'ref') or 'напрямую'}",
               f"Пробный период до {timezone.localtime(org.trial_ends_at):%d.%m.%Y}" if org.trial_ends_at else ""] + warn,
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


def check_expiry():
    """Напоминания об окончании доступа: за 3 дня, за 1 день и в день окончания. Вызывается раз в час."""
    from apps.accounts.models import Organization

    now = timezone.now()
    for org in Organization.objects.exclude(status=Organization.Status.SUSPENDED):
        if org.status == Organization.Status.TRIAL and org.trial_ends_at:
            kind, end = "trial", org.trial_ends_at
        elif org.status == Organization.Status.ACTIVE and org.paid_until:
            kind, end = "paid", org.paid_until
        else:
            continue
        left = (end - now).total_seconds() / 86400
        if left > 3:
            continue
        when = "ended" if left <= 0 else "1d" if left <= 1 else "3d"
        key = f"{kind}:{end.date().isoformat()}"  # продление меняет дату — напоминания начинаются заново
        sent = list((org.expiry_notices or {}).get(key, []))
        if when in sent or (when == "3d" and "1d" in sent):
            continue
        if left <= 0 and (now - end).days > 2:
            # давно закончилось (например, до запуска напоминаний) — не засыпаем старыми письмами
            sent.append("ended")
        else:
            access_ending(org, kind, when, end)
            sent.append(when)
        Organization.objects.filter(pk=org.pk).update(expiry_notices={key: sent})


# совместимость со старым именем задачи
check_trials = check_expiry
