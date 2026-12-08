import email
import imaplib
import os
import re
import time
from datetime import datetime, timezone
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime
from typing import Any, Dict, Optional


class MailerConfigError(RuntimeError):
    pass


def _decode_header_value(value: Optional[str]) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    return "".join(
        part.decode(encoding or "utf-8", errors="replace") if isinstance(part, bytes) else part
        for part, encoding in parts
    )


def _message_text(message: Message) -> str:
    chunks = []
    parts = message.walk() if message.is_multipart() else [message]
    for part in parts:
        if part.get_content_maintype() != "text":
            continue
        try:
            payload = part.get_payload(decode=True)
            if payload is not None:
                chunks.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
        except (LookupError, UnicodeDecodeError):
            continue
    return "\n".join(chunks)


def extract_verification_details(raw_message: bytes, since: Optional[datetime] = None) -> Optional[Dict[str, str]]:
    message = email.message_from_bytes(raw_message, policy=email.policy.default)
    try:
        received_at = parsedate_to_datetime(message.get("Date", ""))
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=timezone.utc)
        if since and received_at < since:
            return None
    except (TypeError, ValueError, OverflowError):
        return None

    subject = _decode_header_value(message.get("Subject"))
    body = _message_text(message)
    searchable = f"{subject}\n{body}"
    if not re.search(r"verif|confirm|activat|one.time|security code", searchable, re.IGNORECASE):
        return None

    otp_match = re.search(r"(?<!\d)(\d{6})(?!\d)", searchable)
    link_match = re.search(
        r"https://[^\s<>\"']*(?:verif|confirm|activat|token)[^\s<>\"']*",
        body,
        re.IGNORECASE,
    )
    if not otp_match and not link_match:
        return None

    return {
        "subject": subject,
        "sender": _decode_header_value(message.get("From")),
        "otp": otp_match.group(1) if otp_match else "",
        "link": link_match.group(0).rstrip(".,);]") if link_match else "",
    }


def _imap_config() -> tuple[str, str, str]:
    host = os.getenv("IMAP_HOST", "").strip()
    username = os.getenv("IMAP_USER", "").strip()
    password = os.getenv("IMAP_APP_PASSWORD", "")
    missing = [name for name, value in (
        ("IMAP_HOST", host),
        ("IMAP_USER", username),
        ("IMAP_APP_PASSWORD", password),
    ) if not value]
    if missing:
        raise MailerConfigError(f"Missing IMAP configuration: {', '.join(missing)}")
    return host, username, password


def fetch_verification_email(
    since: Optional[datetime] = None,
    sender_domain: Optional[str] = None,
) -> Optional[Dict[str, str]]:
    host, username, password = _imap_config()
    mailbox = imaplib.IMAP4_SSL(host)
    try:
        mailbox.login(username, password)
        status, _ = mailbox.select("INBOX", readonly=True)
        if status != "OK":
            return None
        status, data = mailbox.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return None

        for message_id in reversed(data[0].split()[-30:]):
            status, message_data = mailbox.fetch(message_id, "(BODY.PEEK[])")
            if status != "OK":
                continue
            raw_message = next(
                (item[1] for item in message_data if isinstance(item, tuple) and isinstance(item[1], bytes)),
                None,
            )
            if raw_message:
                details = extract_verification_details(raw_message, since)
                if details and sender_domain:
                    sender_address = email.utils.parseaddr(details["sender"])[1].lower()
                    expected_domain = sender_domain.lower().lstrip(".")
                    sender_host = sender_address.rsplit("@", 1)[-1]
                    if sender_host != expected_domain and not sender_host.endswith(f".{expected_domain}"):
                        continue
                if details:
                    return details
        return None
    finally:
        try:
            mailbox.logout()
        except Exception:
            pass


def wait_for_verification_email(
    since: Optional[datetime] = None,
    timeout_seconds: int = 120,
    poll_interval: int = 5,
    sender_domain: Optional[str] = None,
) -> Optional[Dict[str, str]]:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() <= deadline:
        details = fetch_verification_email(since, sender_domain)
        if details:
            return details
        time.sleep(min(poll_interval, max(0, deadline - time.monotonic())))
    return None
