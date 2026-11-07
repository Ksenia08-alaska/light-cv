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


def lang_of(obj_or_code) -> str:
    """Язык письма: ru | en | id (у пользователя, кандидата или строкой)."""
    code = obj_or_code if isinstance(obj_or_code, str) else getattr(obj_or_code, "language", "ru")
    return code if code in ("ru", "en", "id") else "ru"


def tr(lang: str, ru: str, en: str, id_: str) -> str:
    return {"en": en, "id": id_}.get(lang, ru)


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
    L = lang_of(user)
    send_later(
        tr(L, "Подтвердите почту — Light CV", "Confirm your email — Light CV", "Konfirmasi email Anda — Light CV"),
        [user.email],
        lang=L,
        title=tr(L, "Подтвердите почту", "Confirm your email", "Konfirmasi email Anda"),
        lines=[tr(L, "Нажмите кнопку, чтобы подтвердить, что это ваш адрес. Без подтверждения нельзя опубликовать анкету и пригласить коллег.",
                  "Click the button to confirm this is your address. You need it to publish questionnaires and invite colleagues.",
                  "Klik tombol untuk mengonfirmasi bahwa ini alamat Anda. Konfirmasi diperlukan untuk menerbitkan kuesioner dan mengundang rekan kerja.")],
        button=(tr(L, "Подтвердить почту", "Confirm email", "Konfirmasi email"), link),
        note=tr(L, f"Ссылка действует {settings.EMAIL_VERIFY_DAYS} дней. Если вы не регистрировались в Light CV, просто удалите письмо.",
                f"The link is valid for {settings.EMAIL_VERIFY_DAYS} days. If you didn't sign up, ignore this email.",
                f"Tautan berlaku {settings.EMAIL_VERIFY_DAYS} hari. Jika Anda tidak mendaftar di Light CV, abaikan email ini."),
    )


def auth_code(user, purpose: str, code: str, link: str, device: str = "", ip: str | None = None):
    """Код подтверждения: регистрация, вход с нового устройства, восстановление пароля."""
    L = lang_of(user)
    when = timezone.localtime().strftime("%d.%m.%Y %H:%M")
    where = " · ".join(x for x in (device, ip or "") if x)
    T = {
        "signup": (("Код подтверждения регистрации", "Подтвердите регистрацию", "Подтвердить регистрацию"),
                   ("Confirm your sign-up", "Confirm your sign-up", "Confirm sign-up"),
                   ("Kode konfirmasi pendaftaran", "Konfirmasi pendaftaran Anda", "Konfirmasi pendaftaran")),
        "login": (("Код для входа в Light CV", "Вход с нового устройства", "Да, это я — подтвердить вход"),
                  ("Your Light CV sign-in code", "Sign-in from a new device", "Yes, it’s me — confirm sign-in"),
                  ("Kode masuk Light CV Anda", "Masuk dari perangkat baru", "Ya, ini saya — konfirmasi masuk")),
        "reset": (("Код для восстановления пароля", "Восстановление пароля", "Подтвердить и задать новый пароль"),
                  ("Password reset code", "Password reset", "Confirm and set a new password"),
                  ("Kode pemulihan kata sandi", "Pemulihan kata sandi", "Konfirmasi dan buat kata sandi baru")),
    }[purpose]
    subject, title, btn = T[{"en": 1, "id": 2}.get(L, 0)]
    if L == "ru":
        lines = [f"Ваш код: {code}",
                 "Введите его на странице, где вы начали. Код действует 15 минут.",
                 "Или нажмите кнопку ниже — можно на любом устройстве, например на телефоне: страница на компьютере обновится сама.",
                 f"Запрос: {where}, {when}." if where else ""]
        note = ("Если это были не вы — ничего не нажимайте и смените пароль: «Забыли пароль?» на странице входа. "
                "Никому не сообщайте этот код, даже сотрудникам Light CV.")
    elif L == "id":
        lines = [f"Kode Anda: {code}",
                 "Masukkan kode ini di halaman tempat Anda memulai. Kode berlaku 15 menit.",
                 "Atau tekan tombol di bawah — bisa di perangkat apa pun, misalnya ponsel: halaman di komputer akan diperbarui sendiri.",
                 f"Permintaan: {where}, {when}." if where else ""]
        note = ("Jika ini bukan Anda, jangan tekan apa pun dan ganti kata sandi Anda. "
                "Jangan berikan kode ini kepada siapa pun, termasuk staf Light CV.")
    else:
        lines = [f"Your code: {code}",
                 "Enter it on the page where you started. The code is valid for 15 minutes.",
                 "Or press the button below — on any device, e.g. your phone: the page on your computer updates by itself.",
                 f"Request: {where}, {when}." if where else ""]
        note = "If this wasn’t you, don’t press anything and change your password. Never share this code with anyone."
    send_later(f"{subject}: {code}", [user.email], lang=L, title=title, lines=lines, button=(btn, link), note=note, code=code)


def password_changed(user, device: str = "", ip: str | None = None):
    L = lang_of(user)
    where = " · ".join(x for x in (device, ip or "") if x)
    w = f" ({where})" if where else ""
    send_later(
        tr(L, "Пароль изменён — Light CV", "Password changed — Light CV", "Kata sandi diubah — Light CV"),
        [user.email], lang=L,
        title=tr(L, "Пароль изменён", "Your password was changed", "Kata sandi Anda telah diubah"),
        lines={"ru": [f"Пароль от вашей учётной записи изменён{w}. На остальных устройствах выполнен выход.",
                      "Если это были не вы — сразу восстановите пароль по ссылке «Забыли пароль?» и напишите нам."],
               "en": [f"Your account password was changed{w}. You’ve been signed out on other devices.",
                      "If this wasn’t you, reset your password right away and contact us."],
               "id": [f"Kata sandi akun Anda telah diubah{w}. Anda telah keluar dari perangkat lain.",
                      "Jika ini bukan Anda, segera pulihkan kata sandi melalui “Lupa kata sandi?” dan hubungi kami."]}[L],
        button=(tr(L, "Войти", "Sign in", "Masuk"), _app_link("/login")),
    )


def welcome(user, org, verify_link: str | None = None):
    L = lang_of(user)
    name = user.full_name or user.email
    n = settings.FREE_APPLICATIONS
    send_later(
        tr(L, "Добро пожаловать в Light CV", "Welcome to Light CV", "Selamat datang di Light CV"),
        [user.email],
        lang=L,
        title=tr(L, f"Здравствуйте, {name}!", f"Hello, {name}!", f"Halo, {name}!"),
        lines=[
            tr(L, f"Компания «{org.name}» зарегистрирована. У вас {n} бесплатные анкеты кандидатов — без ограничения по времени.",
               f"“{org.name}” is registered. You have {n} free candidate questionnaires, with no time limit.",
               f"Perusahaan “{org.name}” telah terdaftar. Anda memiliki {n} kuesioner kandidat gratis, tanpa batas waktu."),
            tr(L, "С чего начать:\n1. Создайте кампанию и опишите вакансию.\n2. Проверьте вопросы анкеты и подтвердите критерии роли.\n"
               "3. Опубликуйте анкету и отправьте ссылку кандидатам.",
               "How to start:\n1. Create a campaign and describe the vacancy.\n2. Review the questions and confirm the role criteria.\n"
               "3. Publish and send the link to candidates.",
               "Cara memulai:\n1. Buat kampanye dan jelaskan lowongannya.\n2. Periksa pertanyaan kuesioner dan konfirmasi kriteria peran.\n"
               "3. Terbitkan kuesioner dan kirim tautannya kepada kandidat."),
        ],
        button=(tr(L, "Подтвердить почту и начать", "Confirm email and start", "Konfirmasi email dan mulai"), verify_link) if verify_link
        else (tr(L, "Открыть кабинет", "Open dashboard", "Buka dasbor"), _app_link("/app")),
        note=tr(L, "Кнопка подтверждает вашу почту. Ссылка действует 7 дней.", "The button confirms your email. Valid for 7 days.",
                "Tombol ini mengonfirmasi email Anda. Berlaku 7 hari.") if verify_link else "",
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


def company_sender(org, user=None, lang: str = "ru") -> dict:
    """Письма кандидату — от имени компании; ответ кандидата уходит на почту компании."""
    reply = org.reply_to_email or (user.email if user else "") or next(iter(team_emails(org, ("owner",))), "")
    return {
        "from_name": tr(lang, f"{org.name} (через Light CV)", f"{org.name} (via Light CV)", f"{org.name} (melalui Light CV)"),
        "reply_to": reply or None,
    }


def _candidate_footer(org, lang="ru") -> str:
    lang = {True: "ru", False: "en"}.get(lang, lang) if isinstance(lang, bool) else lang
    return tr(lang, f"Письмо отправлено компанией «{org.name}» через платформу Light CV. Чтобы написать компании, просто ответьте на это письмо.",
              f"Sent by “{org.name}” via Light CV. To write to the company, simply reply to this email.",
              f"Dikirim oleh “{org.name}” melalui Light CV. Untuk menghubungi perusahaan, cukup balas email ini.")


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
        L = lang_of(cand)
        send_later(
            tr(L, "Ваш запрос получен", "We received your request", "Permintaan Anda telah diterima"),
            [cand.email],
            lang=L,
            title=tr(L, "Ваш запрос получен", "We received your request", "Permintaan Anda telah diterima"),
            lines=[tr(L, f"Компания «{org.name}» получила ваш запрос: {req.get_kind_display().lower()}. Ответ придёт на этот адрес или по телефону.",
                      f"“{org.name}” has received your request. You will get an answer by email or phone.",
                      f"“{org.name}” telah menerima permintaan Anda. Jawaban akan dikirim ke email ini atau melalui telepon.")],
            footer=_candidate_footer(org, L),
            **company_sender(org, lang=L),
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
    L = lang_of(user)
    send_later(
        tr(L, "Заявка получена — Light CV", "Request received — Light CV", "Permintaan diterima — Light CV"),
        [user.email],
        lang=L,
        title=tr(L, "Заявка получена", "Request received", "Permintaan diterima"),
        lines={"ru": [f"Вы запросили: {text}.", f"Мы свяжемся с вами для оплаты в течение рабочего дня — {how}." if how else
                      "Мы свяжемся с вами для оплаты в течение рабочего дня.",
                      "После оплаты тариф или кредиты подключатся сразу, мы пришлём письмо."],
               "en": [f"You requested: {text}.", f"We’ll contact you about payment within one business day — {how}." if how else
                      "We’ll contact you about payment within one business day.",
                      "Once paid, the plan or credits are activated right away and we’ll email you."],
               "id": [f"Anda meminta: {text}.", f"Kami akan menghubungi Anda terkait pembayaran dalam satu hari kerja — {how}." if how else
                      "Kami akan menghubungi Anda terkait pembayaran dalam satu hari kerja.",
                      "Setelah pembayaran, paket atau kredit langsung aktif dan kami akan mengirim email."]}[L],
        button=(tr(L, "Подписка и кредиты", "Plan & credits", "Paket & kredit"), _app_link("/app/billing")),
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
    L = lang_of(cand)
    org_obj = app.campaign.organization
    org = org_obj.name
    wait = (app.campaign.response_time or "").strip()
    first = cand.full_name.split(" ")[0]
    tail = f" — {wait}." if wait else "."
    send_later(
        tr(L, f"Анкета отправлена — {org}", f"Your answers were sent — {org}", f"Jawaban Anda telah terkirim — {org}"),
        [cand.email],
        lang=L,
        title=tr(L, f"Спасибо, {first}! Ваша анкета отправлена", f"Thank you, {first}! Your answers were sent",
                 f"Terima kasih, {first}! Jawaban Anda telah terkirim"),
        lines=[
            tr(L, f"Компания «{org}» получила ваши ответы на вакансию «{app.campaign.title}». Ожидайте обратной связи" + tail,
               f"“{org}” has received your answers for “{app.campaign.title}”. Please wait for feedback" + tail,
               f"“{org}” telah menerima jawaban Anda untuk lowongan “{app.campaign.title}”. Mohon tunggu tanggapan" + tail),
            tr(L, "Решение принимает человек. Вы можете запросить пересмотр, исправление или удаление данных — эти кнопки были на экране после отправки анкеты.",
               "A person makes the decision. You can request a review, correction or deletion of your data from the screen shown after submitting.",
               "Keputusan dibuat oleh manusia. Anda dapat meminta peninjauan, koreksi, atau penghapusan data melalui layar yang muncul setelah mengirim kuesioner."),
        ],
        footer=_candidate_footer(org_obj, L),
        **company_sender(org_obj, lang=L),
    )


DECISION_DEFAULTS = {
    "interview": ("Приглашение на интервью", "Нам понравились ваши ответы, и мы хотим пригласить вас на интервью. Мы свяжемся с вами, чтобы договориться о времени."),
    "offer": ("Предложение о работе", "Рады сообщить, что готовы сделать вам предложение о работе. Мы свяжемся с вами, чтобы обсудить детали."),
    "hire": ("Добро пожаловать в команду", "Рады сообщить, что вы приняты в команду. Мы свяжемся с вами по поводу следующих шагов."),
    "shortlist": ("Вы прошли в следующий этап", "Вы прошли в следующий этап отбора. Мы свяжемся с вами в ближайшее время."),
    "advance": ("Вы прошли в следующий этап", "Вы прошли в следующий этап отбора. Мы свяжемся с вами в ближайшее время."),
    "reject": ("Ответ по вашей анкете", "Спасибо за время и интерес к нашей компании. К сожалению, сейчас мы не готовы продолжить с вами. Мы сохраним ваши контакты, если вы дали на это согласие."),
}
DECISION_DEFAULTS_EN = {
    "interview": ("Interview invitation", "We liked your answers and would like to invite you to an interview. We will contact you to arrange a time."),
    "offer": ("Job offer", "We are pleased to let you know that we are ready to make you a job offer. We will contact you to discuss the details."),
    "hire": ("Welcome to the team", "We are pleased to let you know that you have been accepted to the team. We will contact you about the next steps."),
    "shortlist": ("You have moved to the next stage", "You have moved to the next stage of the selection. We will contact you shortly."),
    "advance": ("You have moved to the next stage", "You have moved to the next stage of the selection. We will contact you shortly."),
    "reject": ("About your application", "Thank you for your time and interest in our company. Unfortunately, we are not able to move forward with you at this time. We will keep your contact details if you have agreed to this."),
}
DECISION_DEFAULTS_ID = {
    "interview": ("Undangan wawancara", "Kami menyukai jawaban Anda dan ingin mengundang Anda untuk wawancara. Kami akan menghubungi Anda untuk mengatur waktunya."),
    "offer": ("Tawaran kerja", "Dengan senang hati kami sampaikan bahwa kami siap memberikan tawaran kerja kepada Anda. Kami akan menghubungi Anda untuk membahas detailnya."),
    "hire": ("Selamat bergabung dengan tim", "Dengan senang hati kami sampaikan bahwa Anda diterima di tim kami. Kami akan menghubungi Anda mengenai langkah selanjutnya."),
    "shortlist": ("Anda lolos ke tahap berikutnya", "Anda lolos ke tahap seleksi berikutnya. Kami akan segera menghubungi Anda."),
    "advance": ("Anda lolos ke tahap berikutnya", "Anda lolos ke tahap seleksi berikutnya. Kami akan segera menghubungi Anda."),
    "reject": ("Tanggapan atas lamaran Anda", "Terima kasih atas waktu dan minat Anda pada perusahaan kami. Sayangnya, saat ini kami belum dapat melanjutkan proses dengan Anda. Kami akan menyimpan kontak Anda jika Anda telah menyetujuinya."),
}


def candidate_decision(app, decision: str, message: str = "", user=None) -> bool:
    cand = app.candidate
    if not cand.email or decision not in DECISION_DEFAULTS:
        return False
    org_obj = app.campaign.organization
    org = org_obj.name
    L = lang_of(cand)
    subject, default = {"en": DECISION_DEFAULTS_EN, "id": DECISION_DEFAULTS_ID}.get(L, DECISION_DEFAULTS)[decision]
    who = f"{user.full_name + ', ' if user and user.full_name else ''}{org}"
    first = cand.full_name.split(" ")[0]
    sign = tr(L, f"С уважением,\n{who}", f"Kind regards,\n{who}", f"Hormat kami,\n{who}")
    send_later(
        f"{subject} — {org}",
        [cand.email],
        lang=L,
        title=subject,
        lines=[tr(L, f"Здравствуйте, {first}!", f"Hello, {first}!", f"Halo, {first}!"), (message or default).strip(), sign],
        footer=_candidate_footer(org_obj, L),
        **company_sender(org_obj, user, lang=L),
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
