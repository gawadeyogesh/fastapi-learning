"""The real EmailSender - without actually waiting 1 second."""
import logging

from app.services import email_service
from app.services.email_service import EmailSender, get_email_sender


async def test_send_logs_the_email_without_real_delay(monkeypatch, caplog):
    waited = []

    async def fake_sleep(seconds):
        waited.append(seconds)                 # record instead of really sleeping

    monkeypatch.setattr(email_service.asyncio, "sleep", fake_sleep)
    with caplog.at_level(logging.INFO, logger="app.email"):
        await EmailSender().send("a@example.com", "Hi", "body")

    assert waited == [1]
    assert "EMAIL SENT to=a@example.com" in caplog.text


def test_dependency_returns_a_sender():
    assert isinstance(get_email_sender(), EmailSender)
