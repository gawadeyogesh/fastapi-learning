"""
Fake email sender used with BackgroundTasks.
In a real project this would call SMTP / SendGrid / AWS SES.
"""
import asyncio
import logging

logger = logging.getLogger("app.email")


class EmailSender:
    async def send(self, to: str, subject: str, body: str) -> None:
        await asyncio.sleep(1)    # pretend the email provider is slow
        logger.info("EMAIL SENT to=%s subject=%r", to, subject)


def get_email_sender() -> EmailSender:
    return EmailSender()
