"""
SMTP Email Delivery & Reusable Responsive HTML Templates
Phase 7 | Feature 47: Smart Notification & Reminder Delivery System
"""

import html
import logging
import smtplib
from dataclasses import dataclass, field
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, Optional

from app.core.config import settings
from app.schemas.notification import validate_email_format

logger = logging.getLogger(__name__)


@dataclass
class EmailSendResult:
    success: bool
    status: str  # sent | failed | skipped
    error: Optional[str] = None
    transient: bool = False
    provider_response: Dict[str, Any] = field(default_factory=dict)


_TEMPLATE_META: Dict[str, Dict[str, str]] = {
    "upcoming_interview": {
        "subject_prefix": "Upcoming Interview",
        "accent": "#0d9488",
        "cta_label": "View Interview Details",
    },
    "interview_reminder": {
        "subject_prefix": "Interview Reminder",
        "accent": "#0d9488",
        "cta_label": "Prepare with Mock Interview",
    },
    "recruiter_follow_up": {
        "subject_prefix": "Application Follow-Up",
        "accent": "#0284c7",
        "cta_label": "Open Application Tracker",
    },
    "application_deadline": {
        "subject_prefix": "Application Deadline",
        "accent": "#d97706",
        "cta_label": "Review Application",
    },
    "learning_reminder": {
        "subject_prefix": "Learning Roadmap Reminder",
        "accent": "#0d9488",
        "cta_label": "Continue Learning",
    },
    "assessment_reminder": {
        "subject_prefix": "Skill Assessment Reminder",
        "accent": "#7c3aed",
        "cta_label": "Open Skill Assessment",
    },
    "career_update": {
        "subject_prefix": "Nexora AI Career Update",
        "accent": "#0d9488",
        "cta_label": "Open Nexora AI",
    },
}


def render_email_template(
    template_type: str,
    title: str,
    message: str,
    scheduled_time: Optional[str] = None,
    action_url: Optional[str] = None,
) -> Dict[str, str]:
    """Render subject, HTML body, and plain-text fallback for any of the 7 templates."""
    meta = _TEMPLATE_META.get(template_type, _TEMPLATE_META["career_update"])
    subject = f"[Nexora AI] {meta['subject_prefix']}: {title}"

    safe_title = html.escape(title)
    safe_message = html.escape(message).replace("\n", "<br/>")
    safe_time = html.escape(scheduled_time) if scheduled_time else ""

    base_origin = settings.cors_origins[0] if settings.cors_origins else "http://localhost:5173"
    full_link = action_url or "/notifications"
    if full_link.startswith("/"):
        full_link = f"{base_origin.rstrip('/')}{full_link}"
    safe_link = html.escape(full_link)

    time_block_html = (
        f"<p style='margin:12px 0;padding:10px 14px;background:#f8fafc;border-left:3px solid {meta['accent']};"
        f"color:#334155;font-size:13px;'><strong>Scheduled:</strong> {safe_time}</p>"
        if safe_time
        else ""
    )

    html_body = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:24px;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#0f172a;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:12px;border:1px solid #e2e8f0;overflow:hidden;">
    <tr>
      <td style="background:{meta['accent']};padding:18px 24px;color:#ffffff;">
        <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.08em;opacity:0.9;">Nexora AI</div>
        <div style="font-size:18px;font-weight:700;margin-top:4px;">{html.escape(meta['subject_prefix'])}</div>
      </td>
    </tr>
    <tr>
      <td style="padding:24px;">
        <h2 style="margin:0 0 12px 0;font-size:18px;color:#0f172a;">{safe_title}</h2>
        <p style="margin:0 0 16px 0;font-size:14px;line-height:1.6;color:#334155;">{safe_message}</p>
        {time_block_html}
        <div style="margin-top:20px;">
          <a href="{safe_link}" style="display:inline-block;padding:10px 18px;background:{meta['accent']};color:#ffffff;text-decoration:none;border-radius:8px;font-size:14px;font-weight:600;">{html.escape(meta['cta_label'])}</a>
        </div>
      </td>
    </tr>
    <tr>
      <td style="padding:14px 24px;background:#f8fafc;border-top:1px solid #e2e8f0;font-size:12px;color:#64748b;">
        You received this reminder based on your Nexora AI notification preferences.
      </td>
    </tr>
  </table>
</body>
</html>"""

    text_lines = [
        f"Nexora AI - {meta['subject_prefix']}",
        "=" * 40,
        title,
        "",
        message,
    ]
    if scheduled_time:
        text_lines.append(f"\nScheduled: {scheduled_time}")
    text_lines.append(f"\nOpen: {full_link}")
    text_body = "\n".join(text_lines)

    return {"subject": subject, "html": html_body, "text": text_body}


class SMTPEmailService:
    """Configurable SMTP email sender with validation and safe error reporting."""

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None,
        use_tls: Optional[bool] = None,
        use_ssl: Optional[bool] = None,
    ):
        self.host = (host if host is not None else settings.SMTP_HOST).strip()
        self.port = port if port is not None else settings.SMTP_PORT
        self.user = (user if user is not None else settings.SMTP_USER).strip()
        self.password = password if password is not None else settings.SMTP_PASSWORD
        self.from_email = (from_email if from_email is not None else settings.SMTP_FROM_EMAIL).strip()
        self.from_name = (from_name if from_name is not None else settings.SMTP_FROM_NAME).strip()
        self.use_tls = settings.SMTP_USE_TLS if use_tls is None else use_tls
        self.use_ssl = settings.SMTP_USE_SSL if use_ssl is None else use_ssl

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.port)

    def send_email(
        self,
        to_email: str,
        template_type: str,
        title: str,
        message: str,
        scheduled_time: Optional[str] = None,
        action_url: Optional[str] = None,
    ) -> EmailSendResult:
        try:
            recipient = validate_email_format(to_email)
        except ValueError as exc:
            return EmailSendResult(
                success=False,
                status="failed",
                error=str(exc),
                transient=False,
            )

        if not self.is_configured:
            return EmailSendResult(
                success=False,
                status="failed",
                error="SMTP_HOST is not configured.",
                transient=False,
            )

        rendered = render_email_template(
            template_type=template_type,
            title=title,
            message=message,
            scheduled_time=scheduled_time,
            action_url=action_url,
        )

        msg = MIMEMultipart("alternative")
        msg["Subject"] = rendered["subject"]
        msg["From"] = f"{self.from_name} <{self.from_email}>" if self.from_name else self.from_email
        msg["To"] = recipient
        msg.attach(MIMEText(rendered["text"], "plain", "utf-8"))
        msg.attach(MIMEText(rendered["html"], "html", "utf-8"))

        try:
            if self.use_ssl:
                with smtplib.SMTP_SSL(self.host, self.port, timeout=15) as server:
                    if self.user and self.password:
                        server.login(self.user, self.password)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(self.host, self.port, timeout=15) as server:
                    if self.use_tls:
                        server.starttls()
                    if self.user and self.password:
                        server.login(self.user, self.password)
                    server.send_message(msg)

            logger.info("Email delivered to %s (template=%s)", recipient, template_type)
            return EmailSendResult(
                success=True,
                status="sent",
                provider_response={"host": self.host, "port": self.port, "recipient": recipient},
            )
        except smtplib.SMTPAuthenticationError as exc:
            logger.warning("SMTP authentication failed for host=%s", self.host)
            return EmailSendResult(
                success=False,
                status="failed",
                error=f"SMTP authentication failed: {exc.smtp_code}",
                transient=False,
            )
        except (smtplib.SMTPException, ConnectionError, TimeoutError, OSError) as exc:
            logger.warning("Transient SMTP delivery failure host=%s: %s", self.host, exc)
            return EmailSendResult(
                success=False,
                status="failed",
                error=str(exc),
                transient=True,
            )


smtp_email_service = SMTPEmailService()
