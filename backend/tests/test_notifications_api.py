"""
Integration & Unit Tests for Smart Notification & Reminder Delivery System
Phase 7 | Feature 47: Real SMTP Email, Real Web Push (RFC 8291/8292), Scheduler & Feature #46 Integration.
"""

import base64
import os
import socketserver
import threading
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.main import app
from app.models.job_application import ApplicationReminder, JobApplication
from app.models.notification import (
    Notification,
    NotificationDeliveryLog,
    NotificationPreference,
    PushSubscription,
    ScheduledReminder,
)
from app.services.notifications import notification_service
from app.services.notifications.email_service import SMTPEmailService, render_email_template
from app.services.notifications.push_service import WebPushService, generate_vapid_keypair
from tests.test_learning_assistant_api import (
    _cleanup_user as _cleanup_la_user,
    _seed_full_candidate_context,
)

client = TestClient(app)
NOTIF_ENDPOINT = f"{settings.API_V1_PREFIX}/notifications"
APPS_ENDPOINT = f"{settings.API_V1_PREFIX}/applications"


def _cleanup_user(user_id: str) -> None:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        for model in (
            NotificationDeliveryLog,
            Notification,
            PushSubscription,
            ScheduledReminder,
            NotificationPreference,
            ApplicationReminder,
            JobApplication,
        ):
            rows = db.execute(select(model).where(model.user_id == uid)).scalars().all()
            for row in rows:
                db.delete(row)
        db.commit()
    finally:
        db.close()
    _cleanup_la_user(user_id)


# ---------------------------------------------------------------------------
# REAL LOCAL SMTP SERVER FOR END-TO-END EMAIL DELIVERY TEST
# ---------------------------------------------------------------------------

def _start_local_smtp_server(auth_fail: bool = False):
    received_messages: List[str] = []

    class _SMTPHandler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            self.wfile.write(b"220 localhost ESMTP\r\n")
            in_data = False
            data_lines: List[bytes] = []
            while True:
                line = self.rfile.readline()
                if not line:
                    break
                if in_data:
                    if line == b".\r\n":
                        in_data = False
                        received_messages.append(b"".join(data_lines).decode("utf-8", errors="replace"))
                        data_lines.clear()
                        self.wfile.write(b"250 2.0.0 OK\r\n")
                    else:
                        data_lines.append(line)
                    continue
                upper = line.decode("ascii", errors="ignore").strip().upper()
                if upper.startswith("EHLO") or upper.startswith("HELO"):
                    self.wfile.write(b"250-localhost\r\n250 AUTH PLAIN LOGIN\r\n")
                elif upper.startswith("AUTH"):
                    if auth_fail:
                        self.wfile.write(b"535 5.7.8 Authentication credentials invalid\r\n")
                    else:
                        self.wfile.write(b"235 2.7.0 Authentication successful\r\n")
                elif upper.startswith("MAIL FROM"):
                    self.wfile.write(b"250 2.1.0 OK\r\n")
                elif upper.startswith("RCPT TO"):
                    self.wfile.write(b"250 2.1.5 OK\r\n")
                elif upper == "DATA":
                    in_data = True
                    self.wfile.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                elif upper == "QUIT":
                    self.wfile.write(b"221 2.0.0 Bye\r\n")
                    break
                else:
                    self.wfile.write(b"250 OK\r\n")

    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _SMTPHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port, received_messages


# ---------------------------------------------------------------------------
# REAL LOCAL HTTP PUSH ENDPOINT FOR END-TO-END WEB PUSH TEST
# ---------------------------------------------------------------------------

def _start_local_push_server(status_code: int = 201):
    captured: List[Dict[str, Any]] = []

    class _PushHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            captured.append({
                "path": self.path,
                "authorization": self.headers.get("Authorization"),
                "content_encoding": self.headers.get("Content-Encoding"),
                "body": body,
            })
            self.send_response(status_code)
            self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), _PushHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port, captured


def _make_browser_keys():
    priv = ec.generate_private_key(ec.SECP256R1())
    pub_bytes = priv.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    p256dh = base64.urlsafe_b64encode(pub_bytes).rstrip(b"=").decode("ascii")
    auth = base64.urlsafe_b64encode(os.urandom(16)).rstrip(b"=").decode("ascii")
    return p256dh, auth


def test_real_email_templates_smtp_auth_failure_and_retry():
    # 1. Verify all 7 templates render HTML + plain-text
    for tpl in (
        "upcoming_interview",
        "interview_reminder",
        "recruiter_follow_up",
        "application_deadline",
        "learning_reminder",
        "assessment_reminder",
        "career_update",
    ):
        rendered = render_email_template(
            template_type=tpl,
            title="Test Title",
            message="Test Message",
            scheduled_time="2026-12-10 09:00 UTC",
            action_url="/applications",
        )
        assert "[Nexora AI]" in rendered["subject"]
        assert "<!DOCTYPE html>" in rendered["html"]
        assert "Test Message" in rendered["text"]

    # 2. Invalid email validation
    svc_bad = SMTPEmailService(host="127.0.0.1", port=25, use_tls=False)
    bad_res = svc_bad.send_email("not-an-email", "career_update", "Hi", "Msg")
    assert bad_res.success is False
    assert "Invalid email" in (bad_res.error or "")

    # 3. Real SMTP server delivery
    smtp_srv, smtp_port, msgs = _start_local_smtp_server(auth_fail=False)
    try:
        email_svc = SMTPEmailService(
            host="127.0.0.1",
            port=smtp_port,
            user="testuser",
            password="testpassword",
            from_email="noreply@nexora.ai",
            use_tls=False,
            use_ssl=False,
        )
        res = email_svc.send_email(
            to_email="candidate@example.com",
            template_type="upcoming_interview",
            title="Round 1 Technical Interview",
            message="Prepare Python & LangGraph architecture.",
            scheduled_time="2026-12-10 14:00 UTC",
        )
        assert res.success is True
        assert res.status == "sent"
        assert len(msgs) == 1
        assert "Round 1 Technical Interview" in msgs[0]
        assert "text/html" in msgs[0]
        assert "text/plain" in msgs[0]
    finally:
        smtp_srv.shutdown()
        smtp_srv.server_close()

    # 4. SMTP Auth failure
    auth_srv, auth_port, _ = _start_local_smtp_server(auth_fail=True)
    try:
        fail_svc = SMTPEmailService(
            host="127.0.0.1",
            port=auth_port,
            user="bad",
            password="bad",
            use_tls=False,
        )
        fail_res = fail_svc.send_email("candidate@example.com", "career_update", "Hi", "Body")
        assert fail_res.success is False
        assert "authentication failed" in (fail_res.error or "").lower()
    finally:
        auth_srv.shutdown()
        auth_srv.server_close()


def test_real_web_push_in_app_scheduler_and_feature46_integration():
    user_id = str(uuid.uuid4())
    other_user_id = str(uuid.uuid4())
    _seed_full_candidate_context(user_id)

    vapid_pub, vapid_priv = generate_vapid_keypair()
    smtp_srv, smtp_port, smtp_msgs = _start_local_smtp_server(auth_fail=False)
    push_srv, push_port, push_reqs = _start_local_push_server(status_code=201)
    expired_srv, expired_port, _ = _start_local_push_server(status_code=410)

    # Swap notification_service email & push services to real local test servers
    orig_email = notification_service.email_service
    orig_push = notification_service.push_service
    notification_service.email_service = SMTPEmailService(
        host="127.0.0.1",
        port=smtp_port,
        from_email="noreply@nexora.ai",
        use_tls=False,
        use_ssl=False,
    )
    notification_service.push_service = WebPushService(
        vapid_public_key=vapid_pub,
        vapid_private_key=vapid_priv,
        vapid_subject="mailto:admin@nexora.ai",
    )

    try:
        # 1. Preferences & Timezone
        pref_res = client.put(
            f"{NOTIF_ENDPOINT}/preferences",
            json={"timezone": "Asia/Kolkata", "override_email": "real.candidate@example.com"},
            headers={"X-User-Id": user_id},
        )
        assert pref_res.status_code == 200
        assert pref_res.json()["timezone"] == "Asia/Kolkata"

        # 2. Register real Web Push subscription
        p256dh, auth = _make_browser_keys()
        sub_res = client.post(
            f"{NOTIF_ENDPOINT}/push/subscribe",
            json={
                "endpoint": f"http://127.0.0.1:{push_port}/push/sub-1",
                "keys": {"p256dh": p256dh, "auth": auth},
            },
            headers={"X-User-Id": user_id},
        )
        assert sub_res.status_code == 201
        sub_id = sub_res.json()["id"]

        # 3. Feature #46 ApplicationReminder integration (past-due -> missed reminder recovery)
        app_res = client.post(
            APPS_ENDPOINT,
            json={"job_title": "AI Engineer", "company_name": "Nexora", "status": "applied"},
            headers={"X-User-Id": user_id},
        )
        assert app_res.status_code == 201
        app_id = app_res.json()["data"]["id"]

        past_due = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        rem46 = client.post(
            f"{APPS_ENDPOINT}/{app_id}/reminders",
            json={
                "reminder_type": "recruiter_follow_up",
                "title": "Follow up with Nexora recruiter",
                "due_at": past_due,
            },
            headers={"X-User-Id": user_id},
        )
        assert rem46.status_code == 201

        # 4. Schedule Feature #47 Learning Reminder (past-due)
        sched_res = client.post(
            f"{NOTIF_ENDPOINT}/reminders",
            json={
                "category": "learning",
                "reminder_type": "learning_reminder",
                "title": "Complete Python Asyncio Module",
                "message": "Finish section 3 before Friday.",
                "scheduled_for": past_due,
                "timezone": "Asia/Kolkata",
                "recurrence_rule": "none",
            },
            headers={"X-User-Id": user_id},
        )
        assert sched_res.status_code == 201

        # 5. Process due reminders -> triggers real In-App + real SMTP Email + real Web Push!
        proc_res = client.post(
            f"{NOTIF_ENDPOINT}/reminders/process-due",
            headers={"X-User-Id": user_id},
        )
        assert proc_res.status_code == 200
        assert proc_res.json()["data"]["application_reminders"] >= 1
        assert proc_res.json()["data"]["scheduled_reminders"] >= 1

        # Verify real SMTP & Push deliveries occurred
        assert len(smtp_msgs) == 2
        assert len(push_reqs) == 2
        assert push_reqs[0]["content_encoding"] == "aes128gcm"
        assert push_reqs[0]["authorization"].startswith("vapid t=")

        # 6. Run process-due again -> duplicate prevention (no extra emails/pushes!)
        proc2 = client.post(
            f"{NOTIF_ENDPOINT}/reminders/process-due",
            headers={"X-User-Id": user_id},
        )
        assert proc2.status_code == 200
        assert len(smtp_msgs) == 2
        assert len(push_reqs) == 2

        # 7. In-App Inbox: unread count, mark read, mark all read, delete, isolation
        inbox = client.get(NOTIF_ENDPOINT, headers={"X-User-Id": user_id})
        assert inbox.status_code == 200
        assert inbox.json()["unread_count"] == 2
        n1_id = inbox.json()["data"][0]["id"]

        iso = client.patch(
            f"{NOTIF_ENDPOINT}/{n1_id}/read",
            headers={"X-User-Id": other_user_id},
        )
        assert iso.status_code == 403

        mr = client.patch(f"{NOTIF_ENDPOINT}/{n1_id}/read", headers={"X-User-Id": user_id})
        assert mr.status_code == 200 and mr.json()["is_read"] is True

        ma = client.post(f"{NOTIF_ENDPOINT}/read-all", headers={"X-User-Id": user_id})
        assert ma.status_code == 200

        del_n = client.delete(f"{NOTIF_ENDPOINT}/{n1_id}", headers={"X-User-Id": user_id})
        assert del_n.status_code == 200

        # 8. Delivery logs recorded
        logs_res = client.get(f"{NOTIF_ENDPOINT}/delivery-logs", headers={"X-User-Id": user_id})
        assert logs_res.status_code == 200
        assert logs_res.json()["total"] >= 6

        # 9. Expired 410 subscription auto-deactivated + deletion
        exp_sub = client.post(
            f"{NOTIF_ENDPOINT}/push/subscribe",
            json={
                "endpoint": f"http://127.0.0.1:{expired_port}/push/expired",
                "keys": {"p256dh": p256dh, "auth": auth},
            },
            headers={"X-User-Id": user_id},
        )
        assert exp_sub.status_code == 201
        client.post(
            f"{NOTIF_ENDPOINT}/dispatch",
            json={
                "category": "career_update",
                "notification_type": "career_update",
                "title": "Test Expired Cleanup",
                "message": "Check 410 handling.",
                "channels": ["push"],
            },
            headers={"X-User-Id": user_id},
        )
        subs_list = client.get(
            f"{NOTIF_ENDPOINT}/push/subscriptions", headers={"X-User-Id": user_id}
        ).json()["data"]
        expired_rows = [s for s in subs_list if "expired" in s["endpoint"]]
        assert expired_rows[0]["is_active"] is False

        del_sub = client.delete(
            f"{NOTIF_ENDPOINT}/push/subscriptions/{sub_id}",
            headers={"X-User-Id": user_id},
        )
        assert del_sub.status_code == 200
    finally:
        notification_service.email_service = orig_email
        notification_service.push_service = orig_push
        smtp_srv.shutdown()
        smtp_srv.server_close()
        push_srv.shutdown()
        push_srv.server_close()
        expired_srv.shutdown()
        expired_srv.server_close()
        _cleanup_user(user_id)
