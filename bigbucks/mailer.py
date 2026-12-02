"""Outbound email. SMTP when configured; a console backend for local development only."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from flask import current_app

log = logging.getLogger(__name__)


class MailUnavailable(RuntimeError):
    pass


def enabled() -> bool:
    return current_app.config.get("MAIL_BACKEND") in {"smtp", "console"}


def send(to: str, subject: str, body: str) -> None:
    backend = current_app.config.get("MAIL_BACKEND")
    if backend == "console":
        if current_app.config["APP_ENV"] == "production":
            raise MailUnavailable("Console mail is disabled in production.")
        log.warning("DEVELOPMENT MAIL (not sent) to=%s subject=%s\n%s", to, subject, body)
        return
    if backend != "smtp":
        raise MailUnavailable("Email is not configured.")
    cfg = current_app.config
    message = EmailMessage()
    message["From"] = cfg["MAIL_FROM"]
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP(cfg["SMTP_HOST"], int(cfg["SMTP_PORT"]), timeout=10) as smtp:
        if cfg.get("SMTP_STARTTLS"):
            smtp.starttls()
        if cfg.get("SMTP_USERNAME"):
            smtp.login(cfg["SMTP_USERNAME"], cfg["SMTP_PASSWORD"])
        smtp.send_message(message)
