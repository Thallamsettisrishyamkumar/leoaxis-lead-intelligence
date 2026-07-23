"""
Email delivery — sends a report (PDF attachment) to a lead's email
address via plain SMTP. Works with Gmail (App Password), SendGrid's SMTP
relay, or any standard SMTP provider — no vendor-specific SDK required.

Configure via .env:
    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=587
    SMTP_USER=you@yourdomain.com
    SMTP_PASSWORD=your_app_password
    SMTP_FROM_NAME=LeoAxis Technologies
"""

import smtplib
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from tools.config import get_secret

SMTP_HOST = get_secret("SMTP_HOST")
SMTP_PORT = int(get_secret("SMTP_PORT", 587) or 587)
SMTP_USER = get_secret("SMTP_USER")
SMTP_PASSWORD = get_secret("SMTP_PASSWORD")
SMTP_FROM_NAME = get_secret("SMTP_FROM_NAME", "LeoAxis Technologies")


def is_configured() -> bool:
    return bool(SMTP_HOST and SMTP_USER and SMTP_PASSWORD)


def send_email_report(to_email: str, subject: str, body_text: str,
                       pdf_bytes: bytes = None, pdf_filename: str = "LeoAxis_Report.pdf") -> dict:
    """
    Returns {"success": True} or {"success": False, "error": "..."}.
    Never raises — callers should check the "success" key.
    """

    if not is_configured():
        return {
            "success": False,
            "error": "Email isn't set up yet — add SMTP_HOST, SMTP_USER, and SMTP_PASSWORD to your .env file.",
        }

    if not to_email or "@" not in to_email:
        return {"success": False, "error": "No valid recipient email address."}

    try:
        msg = MIMEMultipart()
        msg["From"] = f"{SMTP_FROM_NAME} <{SMTP_USER}>"
        msg["To"] = to_email
        msg["Subject"] = subject

        msg.attach(MIMEText(body_text, "plain"))

        if pdf_bytes:
            attachment = MIMEApplication(pdf_bytes, _subtype="pdf")
            attachment.add_header("Content-Disposition", "attachment", filename=pdf_filename)
            msg.attach(attachment)

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, [to_email], msg.as_string())

        return {"success": True}

    except Exception as e:
        return {"success": False, "error": str(e)}


def send_html_email(to_email: str, subject: str, html_body: str, plain_body: str = "",
                     from_email: str = None, pdf_bytes: bytes = None,
                     pdf_filename: str = "LeoAxis_Report.pdf") -> dict:
    """
    Sends a styled HTML email (e.g. the LeoAxis intro/services email from
    tools/intro_email.py) with an automatic plain-text fallback part, so
    inboxes/spam filters that don't render HTML still get readable text.

    `from_email` lets a specific team member's address show as the sender
    (e.g. shyam@leoaxis.com) while still authenticating over SMTP with the
    shared SMTP_USER/SMTP_PASSWORD credentials in .env — set SMTP_USER to
    that mailbox's own address/app-password if you want the send to
    actually originate from it rather than just display as it.

    Returns {"success": True} or {"success": False, "error": "..."}.
    Never raises — callers should check the "success" key.
    """

    if not is_configured():
        return {
            "success": False,
            "error": "Email isn't set up yet — add SMTP_HOST, SMTP_USER, and SMTP_PASSWORD to your .env file.",
        }

    if not to_email or "@" not in to_email:
        return {"success": False, "error": "No valid recipient email address."}

    try:
        sender_display = from_email or SMTP_USER

        msg = MIMEMultipart("mixed")
        msg["From"] = f"{SMTP_FROM_NAME} <{sender_display}>"
        msg["To"] = to_email
        msg["Subject"] = subject

        alt = MIMEMultipart("alternative")
        alt.attach(MIMEText(plain_body or "This email requires an HTML-capable mail client to view.", "plain"))
        alt.attach(MIMEText(html_body, "html"))
        msg.attach(alt)

        if pdf_bytes:
            attachment = MIMEApplication(pdf_bytes, _subtype="pdf")
            attachment.add_header("Content-Disposition", "attachment", filename=pdf_filename)
            msg.attach(attachment)

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, [to_email], msg.as_string())

        return {"success": True}

    except Exception as e:
        return {"success": False, "error": str(e)}
