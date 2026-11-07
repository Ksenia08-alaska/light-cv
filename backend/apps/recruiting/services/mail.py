"""
Отправка писем.

* send() — письмо в фирменном шаблоне (HTML + текстовая версия);
* send_later() — то же самое, но в фоне после фиксации транзакции (не тормозит ответ API);
* send_mail_safe() — простое текстовое письмо (оставлено для совместимости).

Ошибки почты никогда не ломают основной сценарий: они пишутся в лог.
"""

import html
import re
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives

log = logging.getLogger(__name__)

FOOTER = {
    "ru": "Это автоматическое письмо платформы Light CV. Отвечать на него не нужно.",
    "en": "This is an automatic email from Light CV. No need to reply.",
    "id": "Ini adalah email otomatis dari Light CV. Tidak perlu dibalas.",
}


def _recipients(to) -> list[str]:
    items = [to] if isinstance(to, str) else list(to or [])
    out, seen = [], set()
    for x in items:
        x = (x or "").strip()
        # демо- и тестовые адреса (demo@lightcv.local и т. п.) не отправляем — иначе почтовый сервис копит отказы
        if x.lower().rsplit(".", 1)[-1] in ("local", "invalid", "example", "localhost"):
            continue
        if x and "@" in x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


def render(title: str, lines: list[str], button: tuple[str, str] | None = None, lang: str = "ru", note: str = "",
           footer: str | None = None, code: str | None = None) -> tuple[str, str]:
    """Возвращает (текст, html)."""
    lang = lang if lang in FOOTER else "ru"
    foot = footer or FOOTER[lang]
    text = [title, ""] + lines
    if button:
        text += ["", f"{button[0]}: {button[1]}"]
    if note:
        text += ["", note]
    text += ["", "—", foot]

    code_html = (f'<div style="margin:4px 0 18px;padding:16px;border-radius:14px;background:#ecf8fe;text-align:center;'
                 f'font:700 34px/1.1 Consolas,Menlo,monospace;letter-spacing:10px;color:#0a1633">{html.escape(code)}</div>') if code else ""
    html_lines = lines[1:] if code and lines and code in (lines[0] or "") else lines  # код уже показан крупно
    paras = "".join(f'<p style="margin:0 0 12px;line-height:1.55">{html.escape(x).replace(chr(10), "<br>")}</p>' for x in html_lines if x)
    btn = ""
    if button:
        btn = (f'<p style="margin:22px 0 6px"><a href="{html.escape(button[1])}" style="display:inline-block;background:#0EA5F0;color:#fff;'
               f'text-decoration:none;font-weight:700;padding:12px 22px;border-radius:12px">{html.escape(button[0])}</a></p>')
    note_html = f'<p style="margin:16px 0 0;color:#6b7792;font-size:13px;line-height:1.5">{html.escape(note)}</p>' if note else ""
    body = f"""<!doctype html><html><body style="margin:0;background:#f4f6fb;font-family:Arial,Helvetica,sans-serif;color:#0a1633">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6fb;padding:28px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px">
<tr><td style="padding:0 6px 14px;font-weight:800;font-size:18px;letter-spacing:.02em">LIGHT <span style="color:#0EA5F0">CV</span></td></tr>
<tr><td style="background:#fff;border-radius:18px;padding:28px 26px;border:1px solid #dfe5f0">
<h1 style="margin:0 0 16px;font-size:20px;line-height:1.3">{html.escape(title)}</h1>{code_html}{paras}{btn}{note_html}</td></tr>
<tr><td style="padding:14px 6px;color:#6b7792;font-size:12px">{html.escape(foot)}</td></tr>
</table></td></tr></table></body></html>"""
    return "\n".join(text), body


def from_header(name: str | None) -> str:
    """Отправитель с другим отображаемым именем, но тем же адресом (почтовый сервис разрешает только свой адрес)."""
    from email.utils import parseaddr

    _, addr = parseaddr(settings.DEFAULT_FROM_EMAIL)
    if not name or not addr:
        return settings.DEFAULT_FROM_EMAIL
    clean = re.sub(r'[<>"\\\r\n]', " ", name)[:120].strip()
    return f'"{clean}" <{addr}>' 


def _headers() -> dict:
    """Message-ID с доменом отправителя (а не случайным именем контейнера) и пометка автоматического письма —
    почтовые сервисы реже считают такие письма спамом."""
    from email.utils import make_msgid, parseaddr

    _, addr = parseaddr(settings.DEFAULT_FROM_EMAIL)
    domain = addr.rsplit("@", 1)[-1] if "@" in addr else "lightcv"
    return {"Message-ID": make_msgid(domain=domain), "Auto-Submitted": "auto-generated", "X-Auto-Response-Suppress": "All"}


def send(subject: str, to, *, title: str, lines: list[str], button: tuple[str, str] | None = None,
         lang: str = "ru", note: str = "", reply_to: str | None = None, from_name: str | None = None, footer: str | None = None,
         code: str | None = None) -> bool:
    recipients = _recipients(to)
    if not recipients:
        return False
    text, body = render(title, lines, button, lang, note, footer, code)
    try:
        for rcpt in recipients:  # по одному письму на адрес — получатели не видят друг друга
            msg = EmailMultiAlternatives(subject, text, from_header(from_name), [rcpt], reply_to=[reply_to] if reply_to else None,
                                         headers=_headers())
            msg.attach_alternative(body, "text/html")
            msg.send(fail_silently=False)
        return True
    except Exception:
        log.exception("Не удалось отправить письмо: %s", subject)
        return False


def send_later(subject: str, to, **kwargs):
    """Отправить в фоне после фиксации транзакции."""
    if not _recipients(to):
        return
    from apps.recruiting.tasks import enqueue, send_email_task

    enqueue(send_email_task, subject, _recipients(to), kwargs)


def send_mail_safe(subject: str, body: str, to) -> bool:
    lines = body.split("\n\n")
    return send(subject, to, title=subject.replace("Light CV: ", ""), lines=lines)
