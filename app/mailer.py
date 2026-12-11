"""Minimal password-reset delivery.

When SMTP is not configured (the default for local development), the reset link
is written to the application log instead of being emailed. This keeps the
feature testable without external services or secrets.
"""

import smtplib
from email.message import EmailMessage

from flask import current_app


def send_password_reset(user, reset_link: str) -> None:
    app = current_app
    if app.config.get("MAIL_SUPPRESS_SEND", True) or not app.config.get("MAIL_SERVER"):
        app.logger.info("Password reset link for %s: %s", user.email, reset_link)
        return

    message = EmailMessage()
    message["Subject"] = "Reset your SkillShare password"
    message["From"] = app.config["MAIL_DEFAULT_SENDER"]
    message["To"] = user.email
    message.set_content(
        "Hello {name},\n\n"
        "Use this link to reset your password (valid for {minutes} minutes):\n\n"
        "{link}\n\n"
        "If you did not request this, you can ignore the message.\n".format(
            name=user.name,
            minutes=app.config["RESET_TOKEN_MAX_AGE"] // 60,
            link=reset_link,
        )
    )

    with smtplib.SMTP(app.config["MAIL_SERVER"], app.config["MAIL_PORT"], timeout=15) as smtp:
        if app.config.get("MAIL_USE_TLS", True):
            smtp.starttls()
        if app.config.get("MAIL_USERNAME"):
            smtp.login(app.config["MAIL_USERNAME"], app.config["MAIL_PASSWORD"])
        smtp.send_message(message)
