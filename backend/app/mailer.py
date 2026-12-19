"""Sending emails (invites and reminders).

Locally, Docker runs "Mailpit", a pretend mailbox: every email lands at
http://localhost:8025 instead of going to real people. In production, set
SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASS / SMTP_FROM to a real mail
service. With no SMTP_HOST at all, emails are just printed to the log.
"""
import html
import logging
import os
import smtplib
from email.message import EmailMessage
from typing import Optional

from .brand import APP_NAME

log = logging.getLogger("mailer")

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
SMTP_TLS = os.getenv("SMTP_TLS", "1") == "1"
SMTP_FROM = os.getenv("SMTP_FROM", f"{APP_NAME} <hello@fitnesssquad.local>")
APP_URL = os.getenv("APP_URL", "http://localhost:8080").rstrip("/")


def send(to: str, subject: str, text: str, html_body: str) -> bool:
    msg = EmailMessage()
    msg["From"] = SMTP_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    if not SMTP_HOST:
        log.warning("No SMTP_HOST set; email to %s not sent: %s", to, subject)
        return False
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as s:
            if SMTP_TLS:
                s.starttls()
            if SMTP_USER:
                s.login(SMTP_USER, SMTP_PASS)
            s.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException) as e:
        log.error("Email to %s failed: %s", to, e)
        return False


def _shell(inner: str) -> str:
    return f"""<!DOCTYPE html><html><body style="margin:0;background:#e6f6ff;font-family:Arial,Helvetica,sans-serif;color:#0b2533">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" style="max-width:480px;background:#ffffff;border-radius:20px;overflow:hidden" cellpadding="0" cellspacing="0">
<tr><td style="background:#1aa7ec;color:#fff;padding:18px 24px;font-size:20px;font-weight:bold">💪 {APP_NAME}</td></tr>
<tr><td style="padding:24px">{inner}</td></tr>
</table>
<p style="font-size:12px;color:#4d6b7c;margin-top:16px">1 glass = 250 ml · herbal teas count</p>
</td></tr></table></body></html>"""


def _button(href: str, label: str) -> str:
    return (f'<a href="{html.escape(href)}" style="display:inline-block;background:#ff6b4a;color:#fff;'
            f'text-decoration:none;font-weight:bold;padding:14px 26px;border-radius:999px">{html.escape(label)}</a>')


def send_invite(to: str, inviter: str, group: str, link: str) -> bool:
    e = html.escape
    subject = f"{inviter} invited you to {group} on {APP_NAME}"
    text = (f"{inviter} invited you to join \"{group}\" on {APP_NAME}: train, eat well, drink up, and keep each other going.\n\n"
            f"Open this link and sign in with Google using {to}:\n{link}\n")
    body = _shell(
        f'<h1 style="margin:0 0 12px;font-size:24px">You\'re invited! 🎉</h1>'
        f'<p style="font-size:16px;line-height:1.5"><b>{e(inviter)}</b> wants you in '
        f'<b>{e(group)}</b>. Log your training, food and water, keep the squad streak alive, and race to the weekly crown together.</p>'
        f'<p style="font-size:16px;line-height:1.5">Tap below and sign in with Google using <b>{e(to)}</b>.</p>'
        f'<p style="text-align:center;margin:24px 0">{_button(link, "Jump in")}</p>'
    )
    return send(to, subject, text, body)


def send_reminder(to: str, name: str, glasses: int, target: int, fact: dict, move: Optional[str] = None) -> bool:
    e = html.escape
    left = max(target - glasses, 0)
    subject = f"Sip time, {name}! {glasses}/{target} so far"
    text = (f"Hi {name}, you're at {glasses} of {target} glasses today. {left} to go!\n\n"
            + (f"Today's plan: {move}\n\n" if move else "")
            + f"Water fact: {fact['q']}\n{fact['a']}\n\nLog a glass: {APP_URL}\n")
    pct = min(int(glasses / max(target, 1) * 100), 100)
    body = _shell(
        f'<h1 style="margin:0 0 6px;font-size:24px">Sip time, {e(name)}!</h1>'
        f'<p style="font-size:16px;margin:0 0 12px">You\'re at <b>{glasses} of {target}</b> glasses today. '
        f'{left} to go!</p>'
        f'<div style="background:#e6f6ff;border-radius:99px;height:14px;overflow:hidden">'
        f'<div style="background:#1aa7ec;height:14px;width:{pct}%"></div></div>'
        + (f'<p style="font-size:16px;margin:14px 0 0">&#127939; <b>Today\'s plan:</b> {e(move)}</p>' if move else '')
        + f'<div style="margin:22px 0;border:3px dashed #ffb703;border-radius:18px;padding:18px">'
        f'<div style="font-size:13px;font-weight:bold;color:#ff6b4a">WATER FACT FLASHCARD</div>'
        f'<p style="font-size:18px;font-weight:bold;margin:8px 0">{e(fact["q"])}</p>'
        f'<p style="font-size:16px;line-height:1.5;margin:0">{e(fact["a"])}</p></div>'
        f'<p style="text-align:center;margin:8px 0">{_button(APP_URL, "Log a glass")}</p>'
        f'<p style="font-size:12px;color:#4d6b7c;margin-top:18px">You can change how often you get these in '
        f'Settings inside the app.</p>'
    )
    return send(to, subject, text, body)
