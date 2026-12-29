"""Opt-in SMTP digest for newly detected direct-source opportunities.

The first completed collection establishes a baseline. Subsequent collections
send one digest for unseen offers; failed deliveries remain eligible for retry.
Only public offer metadata is included, never candidate or account data.
"""

from __future__ import annotations

import logging
import os
import re
import smtplib
import ssl
import threading
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from urllib.parse import urlparse

from .email_digest import build_message

_send_lock = threading.Lock()
_EMAIL_RE = re.compile(r"[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+\Z")


@dataclass(frozen=True)
class MailConfig:
    recipient: str
    sender: str
    host: str
    port: int
    username: str
    password: str
    security: str


def _configuration(*, require_enabled: bool = True) -> MailConfig | None:
    if require_enabled and os.getenv("INTERNSHIPS_EMAIL_ALERTS_ENABLED", "").strip().casefold() not in {
        "1", "true", "yes", "on",
    }:
        return None
    names = {
        "recipient": "INTERNSHIPS_ALERT_EMAIL_TO",
        "sender": "INTERNSHIPS_ALERT_EMAIL_FROM",
        "host": "INTERNSHIPS_SMTP_HOST",
        "username": "INTERNSHIPS_SMTP_USERNAME",
        "password": "INTERNSHIPS_SMTP_PASSWORD",
    }
    values = {key: os.getenv(variable, "").strip() for key, variable in names.items()}
    missing = [names[key] for key, value in values.items() if not value]
    if missing:
        raise ValueError("Configuration e-mail incomplète : " + ", ".join(missing))
    if not _EMAIL_RE.fullmatch(values["recipient"]) or not _EMAIL_RE.fullmatch(values["sender"]):
        raise ValueError("Les adresses d'alerte doivent être des adresses e-mail uniques et valides.")
    security = os.getenv("INTERNSHIPS_SMTP_SECURITY", "starttls").strip().casefold()
    if security not in {"starttls", "ssl"}:
        raise ValueError("INTERNSHIPS_SMTP_SECURITY doit être starttls ou ssl.")
    try:
        port = int(os.getenv("INTERNSHIPS_SMTP_PORT", "465" if security == "ssl" else "587"))
    except ValueError as exc:
        raise ValueError("INTERNSHIPS_SMTP_PORT doit être un nombre.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("INTERNSHIPS_SMTP_PORT est hors limites.")
    return MailConfig(port=port, security=security, **values)


def _offer_key(job: object) -> str:
    # Mirror the dashboard's cross-source deduplication, so the same posting
    # does not trigger another email when a second connector discovers it.
    from .internships import _canonical_company, _canonical_title, _is_paris

    location = str(getattr(job, "location", "") or "")
    location_key = "paris-area" if _is_paris(location) else location.casefold().strip()
    return "\x1f".join((
        _canonical_company(str(getattr(job, "company", "") or "")),
        _canonical_title(str(getattr(job, "title", "") or "")),
        location_key,
    ))


def _eligible_offers(jobs: list[object]) -> dict[str, object]:
    result: dict[str, object] = {}
    for job in jobs:
        # Sitemap-only JobTeaser links are not confirmed open vacancies.
        if str(getattr(job, "source", "")).startswith("JobTeaser"):
            continue
        url = urlparse(str(getattr(job, "url", "") or ""))
        if url.scheme != "https" or not url.hostname:
            continue
        result.setdefault(_offer_key(job), job)
    return result


def _connect():
    from . import state_store

    connection = state_store._connect()
    connection.execute(
        "CREATE TABLE IF NOT EXISTS email_alert_seen ("
        "identity TEXT PRIMARY KEY, seen_at TEXT NOT NULL)"
    )
    connection.execute(
        "CREATE TABLE IF NOT EXISTS email_alert_baseline ("
        "id INTEGER PRIMARY KEY CHECK(id=1), initialized_at TEXT NOT NULL)"
    )
    return connection


def _send_message(config: MailConfig, message: EmailMessage) -> None:
    context = ssl.create_default_context()
    if config.security == "ssl":
        with smtplib.SMTP_SSL(config.host, config.port, timeout=12, context=context,
                              local_hostname="localhost") as smtp:
            smtp.login(config.username, config.password)
            smtp.send_message(message, from_addr=config.sender, to_addrs=[config.recipient])
    else:
        with smtplib.SMTP(config.host, config.port, timeout=12,
                          local_hostname="localhost") as smtp:
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.ehlo()
            smtp.login(config.username, config.password)
            smtp.send_message(message, from_addr=config.sender, to_addrs=[config.recipient])


def notify_new_offers(jobs: list[object], *, now: datetime | None = None) -> int:
    """Send one digest after a completed refresh; return the delivered offer count."""
    try:
        config = _configuration()
        if config is None:
            return 0
        eligible = _eligible_offers(jobs)
        if not eligible:
            return 0
        timestamp = (now or datetime.now(timezone.utc)).isoformat()
        with _send_lock, closing(_connect()) as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                baseline = connection.execute("SELECT 1 FROM email_alert_baseline WHERE id=1").fetchone()
                if not baseline:
                    connection.executemany(
                        "INSERT OR IGNORE INTO email_alert_seen(identity,seen_at) VALUES (?,?)",
                        ((key, timestamp) for key in eligible),
                    )
                    connection.execute(
                        "INSERT INTO email_alert_baseline(id,initialized_at) VALUES (1,?)", (timestamp,)
                    )
                    return 0
                seen = {row[0] for row in connection.execute("SELECT identity FROM email_alert_seen")}
            new = [(key, job) for key, job in eligible.items() if key not in seen]
            if not new:
                return 0
            _send_message(config, build_message([job for _, job in new], config.recipient, config.sender))
            with connection:
                connection.executemany(
                    "INSERT OR IGNORE INTO email_alert_seen(identity,seen_at) VALUES (?,?)",
                    ((key, timestamp) for key, _ in new),
                )
            return len(new)
    except Exception as exc:
        # A mail outage must not break or discard the completed offer refresh.
        logging.warning("Internship email alert was not sent (%s).", type(exc).__name__)
        return 0


def send_test_email() -> None:
    """Explicit smoke test; never called by the refresh scheduler."""
    config = _configuration(require_enabled=False)
    assert config is not None
    message = EmailMessage()
    message["From"] = config.sender
    message["To"] = config.recipient
    message["Subject"] = "Test des alertes offres"
    message.set_content("L'envoi SMTP fonctionne. Les alertes d'offres commenceront après la première collecte de référence.")
    _send_message(config, message)


def send_preview_email() -> int:
    """Email up to three cached offers without collecting or changing alert history."""
    from .internships import _read_cache

    config = _configuration(require_enabled=False)
    assert config is not None
    snapshot = _read_cache()
    jobs = list(_eligible_offers(snapshot[1]).values())[:3] if snapshot else []
    if not jobs:
        raise ValueError("Aucune offre en cache pour l'aperçu. Actualise d'abord les offres dans l'application.")
    _send_message(config, build_message(jobs, config.recipient, config.sender, preview=True))
    return len(jobs)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

    parser = argparse.ArgumentParser(description="Tester les alertes offres")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--test", action="store_true",
                        help="envoyer un courriel de test SMTP")
    action.add_argument("--preview", action="store_true",
                        help="envoyer un aperçu HTML avec trois offres en cache au maximum")
    args = parser.parse_args()
    if args.preview:
        count = send_preview_email()
        print(f"Aperçu envoyé avec {count} offre{'s' if count > 1 else ''} en cache.")
    else:
        send_test_email()
        print("Courriel de test envoyé.")
