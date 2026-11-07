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


def _L(lang) -> str:
    return lang if lang in ("en", "id") else "ru"


def tr(lang: str, ru: str, en: str, id_: str) -> str:
    return {"en": en, "id": id_}.get(lang, ru)


def _from(org, lang: str = "ru") -> str:
    return tr(_L(lang), f"{org.name} (через Light CV)", f"{org.name} (via Light CV)", f"{org.name} (melalui Light CV)")


def _foot(org, lang="ru") -> str:
    if isinstance(lang, bool):  # совместимость: раньше передавали ru=True/False
        lang = "ru" if lang else "en"
    return tr(_L(lang), f"Письмо отправлено по просьбе {org.name} через платформу Light CV. Ваши ответы видны компании только обобщённо по команде.",
              f"Sent on behalf of {org.name} via Light CV. Your answers are visible to the company only as a team summary.",
              f"Dikirim atas nama {org.name} melalui Light CV. Jawaban Anda hanya terlihat oleh perusahaan sebagai ringkasan tim.")


def hr_emails(org) -> list[str]:
    from .service import settings_for

    own = [e.strip() for e in (settings_for(org).hr_emails or "").split(",") if e.strip()]
    return own or [m.user.email for m in org.memberships.filter(role__in=HR_ROLES, is_active=True).select_related("user")]


def trusted_emails(org) -> list[str]:
    ps = [m.user.email for m in org.memberships.filter(role="psychologist", is_active=True).select_related("user")]
    return ps or hr_emails(org)


def employee_welcome(e):
    L = _L(e.language)
    org = e.organization
    first = e.full_name.split()[0]
    send_later(
        tr(L, f"{org.name}: ваша страница «Пульс команды»", f"{org.name}: your Team Pulse page", f"{org.name}: halaman Denyut tim Anda"), [e.email],
        lang=L, from_name=_from(org, L), footer=_foot(org, L),
        title=tr(L, f"Здравствуйте, {first}!", f"Hello, {first}!", f"Halo, {first}!"),
        lines=[tr(L, f"{org.name} использует Light CV, чтобы раз в две недели узнавать, как работается командам: хватает ли сил, понятны ли задачи, есть ли поддержка.",
                  f"{org.name} uses Light CV to check every two weeks how teams are doing: energy, clarity of tasks, support.",
                  f"{org.name} menggunakan Light CV untuk mengetahui setiap dua minggu bagaimana kondisi tim: energi, kejelasan tugas, dan dukungan."),
               tr(L, "Опрос занимает около 3 минут. Компания видит только обобщённые результаты команды — не ваши ответы. "
                     "На вашей странице — личная динамика и кнопка «Нужна помощь».",
                  "The survey takes about 3 minutes. The company sees only team summaries, not your answers. "
                  "Your page shows your own trend and a «Need help» button.",
                  "Survei membutuhkan sekitar 3 menit. Perusahaan hanya melihat ringkasan tim, bukan jawaban Anda. "
                  "Halaman Anda menampilkan perkembangan pribadi dan tombol “Butuh bantuan”.")],
        button=(tr(L, "Открыть мою страницу", "Open my page", "Buka halaman saya"), me_link(e)),
        note=tr(L, "Сохраните это письмо: ссылка личная, не пересылайте её.", "Keep this email: the link is personal, don't forward it.",
                "Simpan email ini: tautannya bersifat pribadi, jangan diteruskan."),
    )


def pulse_invite(a):
    e, org = a.employee, a.cycle.organization
    L = _L(e.language)
    days = (a.cycle.closes_at - a.cycle.starts_at).days
    send_later(
        tr(L, f"{org.name}: как прошли последние две недели? (3 минуты)", f"{org.name}: how were the last two weeks? (3 minutes)",
           f"{org.name}: bagaimana dua minggu terakhir Anda? (3 menit)"), [e.email],
        lang=L, from_name=_from(org, L), footer=_foot(org, L),
        title=tr(L, "Короткий опрос команды", "Short team survey", "Survei singkat tim"),
        lines=[tr(L, "14 коротких вопросов о последних двух неделях: силы, нагрузка, ясность, поддержка. Чувствительные вопросы можно пропустить.",
                  "14 short questions about the last two weeks: energy, workload, clarity, support. Sensitive questions can be skipped.",
                  "14 pertanyaan singkat tentang dua minggu terakhir: energi, beban kerja, kejelasan, dukungan. Pertanyaan sensitif boleh dilewati."),
               tr(L, f"Опрос открыт {days} дней.", f"The survey is open for {days} days.", f"Survei dibuka selama {days} hari.")],
        button=(tr(L, "Пройти опрос", "Take the survey", "Isi survei"), survey_link(a)),
        note=tr(L, "Компания видит только обобщённые результаты команды, и только если ответило достаточно людей.",
                "The company sees only team summaries, and only when enough people have answered.",
                "Perusahaan hanya melihat ringkasan tim, dan hanya jika cukup banyak orang yang menjawab."),
    )


def pulse_remind(a, last: bool):
    e, org = a.employee, a.cycle.organization
    L = _L(e.language)
    subj = (tr(L, f"{org.name}: опрос закрывается завтра", f"{org.name}: the survey closes tomorrow", f"{org.name}: survei ditutup besok") if last
            else tr(L, f"{org.name}: напоминание об опросе команды", f"{org.name}: team survey reminder", f"{org.name}: pengingat survei tim"))
    send_later(
        subj, [e.email],
        lang=L, from_name=_from(org, L), footer=_foot(org, L),
        title=tr(L, "Напоминание", "Reminder", "Pengingat"),
        lines=[tr(L, "Если ещё не успели — опрос займёт около 3 минут.", "If you haven't yet — it takes about 3 minutes.",
                  "Jika belum sempat — survei hanya membutuhkan sekitar 3 menit.")],
        button=(tr(L, "Пройти опрос", "Take the survey", "Isi survei"), survey_link(a)),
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
        L = _L(h.employee.language)
        send_later(tr(L, "Ваш запрос помощи получен", "Your help request was received", "Permintaan bantuan Anda telah diterima"), [h.employee.email],
                   lang=L, from_name=_from(org, L), footer=_foot(org, L),
                   title=tr(L, "Запрос получен", "Request received", "Permintaan diterima"),
                   lines=[tr(L, "Мы передали ваш запрос выбранному адресату. Статус виден на вашей странице.",
                             "Your request was passed to the person you chose. You can track its status on your page.",
                             "Permintaan Anda telah diteruskan kepada penerima yang Anda pilih. Statusnya dapat dilihat di halaman Anda.")],
                   button=(tr(L, "Моя страница", "My page", "Halaman saya"), me_link(h.employee)))


def help_replied(h):
    if not (h.employee and h.employee.email and h.reply):
        return
    L = _L(h.employee.language)
    send_later(tr(L, "Ответ на ваш запрос помощи", "Reply to your help request", "Balasan atas permintaan bantuan Anda"), [h.employee.email],
               lang=L, from_name=_from(h.organization, L), footer=_foot(h.organization, L),
               title=tr(L, "Есть ответ", "You have a reply", "Ada balasan"),
               lines=[tr(L, "На вашей странице появился ответ на запрос помощи.", "There is a reply to your help request on your page.",
                         "Balasan atas permintaan bantuan Anda sudah tersedia di halaman Anda.")],
               button=(tr(L, "Открыть", "Open", "Buka"), me_link(h.employee)))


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
    from .adaptation import STAGES, STAGES_ID

    e, org = check.employee, check.organization
    L = _L(e.language)
    stage = {"en": STAGES[check.day][1], "id": STAGES_ID[check.day][0]}.get(L, STAGES[check.day][0]).lower()
    subj = tr(L, f"{org.name}: {'напоминание — ' if reminder else ''}как проходит ваша адаптация? ({stage})",
              f"{org.name}: {'reminder — ' if reminder else ''}how is your onboarding going? ({stage})",
              f"{org.name}: {'pengingat — ' if reminder else ''}bagaimana masa adaptasi Anda? ({stage})")
    send_later(subj, [e.email], lang=L, from_name=_from(org, L),
               footer=tr(L, "Письмо отправлено по просьбе " + org.name + " через Light CV.", f"Sent on behalf of {org.name} via Light CV.",
                         f"Dikirim atas nama {org.name} melalui Light CV."),
               title=tr(L, "Короткий опрос об адаптации", "Short onboarding check-in", "Survei singkat adaptasi"),
               lines=[tr(L, "6–8 вопросов, 2 минуты. Ответы увидят HR и ваш руководитель — чтобы вовремя помочь, если что-то мешает.",
                         "6–8 questions, 2 minutes. HR and your manager will see the answers — to help in time if something is in the way.",
                         "6–8 pertanyaan, 2 menit. HR dan atasan Anda akan melihat jawabannya — agar bisa membantu tepat waktu jika ada hambatan.")],
               button=(tr(L, "Пройти опрос", "Take the check-in", "Isi survei"), adaptation_link(check)))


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
    L = _L(lang)
    name = org.name if org else "Light CV"
    send_later(tr(L, f"{name}: пробный опрос «Пульс команды»", f"{name}: Team pulse — sample survey", f"{name}: contoh survei Denyut tim"), [email],
               lang=L, from_name=_from(org, L) if org else None, footer=_foot(org, L) if org else None,
               title=tr(L, "Так выглядит опрос для сотрудников", "This is what employees receive", "Seperti inilah survei yang diterima karyawan"),
               lines=[tr(L, "Это пробный опрос: 14 вопросов, около 3 минут. Ответы никуда не сохраняются и не попадают в результаты команды.",
                         "This is a sample survey: 14 questions, about 3 minutes. Answers are not saved or counted.",
                         "Ini adalah contoh survei: 14 pertanyaan, sekitar 3 menit. Jawaban tidak disimpan dan tidak dihitung dalam hasil tim."),
                      ""],
               button=(tr(L, "Открыть опрос", "Open the survey", "Buka survei"), link(f"/p/{token}")),
               note=tr(L, "Ссылка действует 30 дней.", "The link is valid for 30 days.", "Tautan berlaku 30 hari."))
