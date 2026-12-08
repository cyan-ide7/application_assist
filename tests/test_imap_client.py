from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from mailer.imap_client import (
    MailerConfigError,
    _imap_config,
    extract_verification_details,
    fetch_verification_email,
)


def _verification_message(body: str, subject: str = "Verify your account", date=None) -> bytes:
    message = EmailMessage()
    message["From"] = "Hiring Portal <noreply@jobs.example.com>"
    message["To"] = "candidate@example.com"
    message["Subject"] = subject
    message["Date"] = (date or datetime.now(timezone.utc)).strftime("%a, %d %b %Y %H:%M:%S %z")
    message.set_content(body)
    return message.as_bytes()


def test_extract_verification_otp():
    details = extract_verification_details(_verification_message("Your verification code is 123456"))

    assert details["otp"] == "123456"
    assert details["sender"] == "Hiring Portal <noreply@jobs.example.com>"


def test_extract_verification_link():
    details = extract_verification_details(
        _verification_message("Confirm your account: https://jobs.example.com/verify?token=abc123")
    )

    assert details["link"] == "https://jobs.example.com/verify?token=abc123"


def test_ignores_old_and_unrelated_messages():
    old_date = datetime.now(timezone.utc) - timedelta(hours=1)
    since = datetime.now(timezone.utc) - timedelta(minutes=5)

    assert extract_verification_details(_verification_message("Code 123456", date=old_date), since) is None
    assert extract_verification_details(
        _verification_message("Your receipt number is 123456", subject="Thanks for applying")
    ) is None


def test_imap_config_requires_environment(monkeypatch):
    monkeypatch.delenv("IMAP_HOST", raising=False)
    monkeypatch.delenv("IMAP_USER", raising=False)
    monkeypatch.delenv("IMAP_APP_PASSWORD", raising=False)

    try:
        _imap_config()
    except MailerConfigError as error:
        assert "IMAP_HOST" in str(error)
    else:
        raise AssertionError("Expected missing IMAP configuration to fail")


def test_fetch_filters_messages_to_portal_sender(monkeypatch):
    class FakeMailbox:
        def __init__(self, host):
            self.messages = {
                b"1": _verification_message("Code 111111"),
                b"2": _verification_message("Code 222222").replace(
                    b"noreply@jobs.example.com", b"noreply@other.example.org"
                ),
            }

        def login(self, username, password):
            return "OK", []

        def select(self, mailbox, readonly):
            return "OK", []

        def search(self, charset, criteria):
            return "OK", [b"1 2"]

        def fetch(self, message_id, query):
            return "OK", [(b"message", self.messages[message_id])]

        def logout(self):
            return "BYE", []

    monkeypatch.setenv("IMAP_HOST", "imap.example.com")
    monkeypatch.setenv("IMAP_USER", "candidate@example.com")
    monkeypatch.setenv("IMAP_APP_PASSWORD", "test-only")
    monkeypatch.setattr("mailer.imap_client.imaplib.IMAP4_SSL", FakeMailbox)

    details = fetch_verification_email(sender_domain="jobs.example.com")

    assert details["otp"] == "111111"
