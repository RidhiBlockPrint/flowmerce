"""Email the CRO morning brief once a day (optional, off until configured in .env).

    CRO_BRIEF_EMAIL_TO   who gets it, comma separated (empty = no email is ever sent)
    CRO_BRIEF_HOUR       store-local hour from which the day's brief is sent (default 8)
    SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASSWORD, SMTP_FROM (default SMTP_USER)

The background job (scheduler.py, every 15 minutes) calls `send_due`. Each store's brief goes out
once per store-local day: the day it was sent is kept in the app's settings table, so a restart
never sends it twice. WhatsApp has no free sending API; the page's "Copy for WhatsApp" and
"Share on WhatsApp" buttons hand the same text to WhatsApp instead.
"""

from __future__ import annotations

import logging
import os
import smtplib
from dataclasses import dataclass
from datetime import date, datetime
from email.message import EmailMessage

from ..seo.db import get, now, run

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class MailConfig:
    to: tuple[str, ...]
    hour: int
    host: str
    port: int
    user: str
    password: str
    sender: str

    @property
    def ready(self) -> bool:
        return bool(self.to and self.host and self.sender)


def mail_config() -> MailConfig:
    """The brief's email settings from the environment."""

    def env(k: str, d: str = "") -> str:
        return (os.environ.get(k) or d).strip()

    try:
        hour = max(0, min(23, int(env("CRO_BRIEF_HOUR", "8"))))
    except ValueError:
        hour = 8
    try:
        port = int(env("SMTP_PORT", "587"))
    except ValueError:
        port = 587
    user = env("SMTP_USER")
    return MailConfig(
        to=tuple(x.strip() for x in env("CRO_BRIEF_EMAIL_TO").split(",") if "@" in x),
        hour=hour,
        host=env("SMTP_HOST"),
        port=port,
        user=user,
        password=env("SMTP_PASSWORD"),
        sender=env("SMTP_FROM", user),
    )


def _key(brand: str) -> str:
    return f"cro_brief_sent:{brand}"


def last_sent(brand: str) -> str | None:
    row = get("SELECT value_json FROM app_settings WHERE key = ?", _key(brand))
    return str(row["value_json"]).strip('"') if row else None


def mark_sent(brand: str, day: date) -> None:
    run(
        """INSERT INTO app_settings (key, value_json, updated_at, updated_by) VALUES (?, ?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,
           updated_at=excluded.updated_at, updated_by=excluded.updated_by""",
        _key(brand),
        f'"{day.isoformat()}"',
        now(),
        "cro-brief",
    )


def is_due(local_now: datetime, hour: int, sent_on: str | None) -> bool:
    """Whether today's brief should go out now (pure): past the hour, not yet sent today."""
    return local_now.hour >= hour and sent_on != local_now.date().isoformat()


def send(cfg: MailConfig, subject: str, text: str) -> None:
    """Send one plain-text email (raises smtplib / OSError on failure)."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.sender
    msg["To"] = ", ".join(cfg.to)
    msg.set_content(text.replace("*", ""))  # WhatsApp's *bold* marks read as noise in email
    with smtplib.SMTP(cfg.host, cfg.port, timeout=30) as s:
        s.starttls()
        if cfg.user:
            s.login(cfg.user, cfg.password)
        s.send_message(msg)


def send_due(brand: str, local_now: datetime) -> str:
    """Send this store's brief if it is due. Returns 'off', 'not_due', 'sent' or 'failed'. Never
    raises."""
    cfg = mail_config()
    if not cfg.ready:
        return "off"
    try:
        if not is_due(local_now, cfg.hour, last_sent(brand)):
            return "not_due"
        from . import service

        b = service.morning_brief(brand)
        send(cfg, b["subject"], b["text"])
        mark_sent(brand, local_now.date())
        return "sent"
    except Exception:  # noqa: BLE001 - a mail problem never stops the sync
        log.exception("CRO: the morning brief for %s could not be emailed", brand)
        return "failed"
