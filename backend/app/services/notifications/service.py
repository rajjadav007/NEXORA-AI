"""
Smart Notification & Reminder Delivery Service
Phase 7 | Feature 47: In-App, SMTP Email, Web Push, Preferences, Delivery Logs & Scheduler.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.job_application import ApplicationReminder, JobApplication
from app.models.notification import (
    Notification,
    NotificationDeliveryLog,
    NotificationPreference,
    PushSubscription,
    ScheduledReminder,
)
from app.models.user import User
from app.schemas.notification import (
    DeliveryLogOut,
    NotificationOut,
    NotificationPreferenceOut,
    NotificationPreferenceUpdate,
    PushSubscriptionCreateRequest,
    PushSubscriptionOut,
    ScheduledReminderCreateRequest,
    ScheduledReminderOut,
)
from app.services.notifications.email_service import SMTPEmailService, smtp_email_service
from app.services.notifications.push_service import WebPushService, web_push_service

logger = logging.getLogger(__name__)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_in_timezone(dt: Optional[datetime], tz_name: str) -> Optional[str]:
    if dt is None:
        return None
    try:
        tz = ZoneInfo(tz_name or "UTC")
    except ZoneInfoNotFoundError:
        tz = timezone.utc
    local_dt = _ensure_utc(dt).astimezone(tz)
    return local_dt.strftime("%Y-%m-%d %H:%M %Z")


def _next_recurrence(dt: datetime, rule: Optional[str]) -> Optional[datetime]:
    if not rule or rule == "none":
        return None
    base = _ensure_utc(dt)
    if rule == "daily":
        return base + timedelta(days=1)
    if rule == "weekly":
        return base + timedelta(weeks=1)
    if rule == "monthly":
        return base + timedelta(days=30)
    return None


class NotificationService:
    """Centralized notification & reminder delivery across in-app, email, and Web Push."""

    def __init__(
        self,
        email_service: Optional[SMTPEmailService] = None,
        push_service: Optional[WebPushService] = None,
    ):
        self.email_service = email_service or smtp_email_service
        self.push_service = push_service or web_push_service

    # -----------------------------------------------------------------------
    # PREFERENCES
    # -----------------------------------------------------------------------

    def get_or_create_preferences(
        self, db: Session, user_uuid: uuid.UUID
    ) -> NotificationPreference:
        pref = db.execute(
            select(NotificationPreference).where(NotificationPreference.user_id == user_uuid)
        ).scalar_one_or_none()
        if not pref:
            pref = NotificationPreference(user_id=user_uuid)
            db.add(pref)
            db.commit()
            db.refresh(pref)
        return pref

    def get_preferences_out(
        self, db: Session, user_uuid: uuid.UUID
    ) -> NotificationPreferenceOut:
        pref = self.get_or_create_preferences(db, user_uuid)
        return NotificationPreferenceOut(
            in_app_enabled=pref.in_app_enabled,
            email_enabled=pref.email_enabled,
            push_enabled=pref.push_enabled,
            interview_reminders_enabled=pref.interview_reminders_enabled,
            application_reminders_enabled=pref.application_reminders_enabled,
            learning_reminders_enabled=pref.learning_reminders_enabled,
            assessment_reminders_enabled=pref.assessment_reminders_enabled,
            career_updates_enabled=pref.career_updates_enabled,
            reminder_frequency=pref.reminder_frequency,  # type: ignore[arg-type]
            preferred_notification_time=pref.preferred_notification_time,
            timezone=pref.timezone,
            override_email=pref.override_email,
        )

    def update_preferences(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: NotificationPreferenceUpdate,
    ) -> NotificationPreferenceOut:
        pref = self.get_or_create_preferences(db, user_uuid)
        for field in (
            "in_app_enabled",
            "email_enabled",
            "push_enabled",
            "interview_reminders_enabled",
            "application_reminders_enabled",
            "learning_reminders_enabled",
            "assessment_reminders_enabled",
            "career_updates_enabled",
            "reminder_frequency",
            "preferred_notification_time",
            "timezone",
        ):
            val = getattr(payload, field)
            if val is not None:
                setattr(pref, field, val)
        if "override_email" in payload.model_fields_set:
            pref.override_email = payload.override_email

        db.commit()
        db.refresh(pref)
        return self.get_preferences_out(db, user_uuid)

    def _is_category_enabled(self, pref: NotificationPreference, category: str) -> bool:
        mapping = {
            "interview": pref.interview_reminders_enabled,
            "application": pref.application_reminders_enabled,
            "learning": pref.learning_reminders_enabled,
            "assessment": pref.assessment_reminders_enabled,
            "career_update": pref.career_updates_enabled,
            "system": True,
        }
        return mapping.get(category, True)

    # -----------------------------------------------------------------------
    # IN-APP NOTIFICATIONS
    # -----------------------------------------------------------------------

    def _to_notification_out(self, n: Notification) -> NotificationOut:
        return NotificationOut(
            id=str(n.id),
            category=n.category,
            notification_type=n.notification_type,
            title=n.title,
            message=n.message,
            action_url=n.action_url,
            is_read=bool(n.is_read),
            read_at=n.read_at,
            source_type=n.source_type,
            source_id=n.source_id,
            created_at=n.created_at,
        )

    def list_notifications(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        category: Optional[str] = None,
        unread_only: bool = False,
        limit: int = 50,
    ) -> Tuple[List[NotificationOut], int]:
        all_rows = list(
            db.execute(
                select(Notification)
                .where(Notification.user_id == user_uuid)
                .order_by(Notification.created_at.desc())
            ).scalars().all()
        )
        unread_count = sum(1 for n in all_rows if not n.is_read)

        filtered = all_rows
        if category and category.strip():
            cat = category.strip().lower()
            filtered = [n for n in filtered if n.category == cat]
        if unread_only:
            filtered = [n for n in filtered if not n.is_read]

        return [self._to_notification_out(n) for n in filtered[:limit]], unread_count

    def mark_read(
        self, db: Session, notification_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> NotificationOut:
        n = db.execute(
            select(Notification).where(Notification.id == notification_id)
        ).scalar_one_or_none()
        if not n:
            raise LookupError(f"Notification not found: {notification_id}")
        if n.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this notification.")
        if not n.is_read:
            n.is_read = True
            n.read_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(n)
        return self._to_notification_out(n)

    def mark_all_read(self, db: Session, user_uuid: uuid.UUID) -> int:
        rows = list(
            db.execute(
                select(Notification).where(
                    Notification.user_id == user_uuid,
                    Notification.is_read.is_(False),
                )
            ).scalars().all()
        )
        now = datetime.now(timezone.utc)
        for n in rows:
            n.is_read = True
            n.read_at = now
        db.commit()
        return len(rows)

    def delete_notification(
        self, db: Session, notification_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> bool:
        n = db.execute(
            select(Notification).where(Notification.id == notification_id)
        ).scalar_one_or_none()
        if not n:
            return False
        if n.user_id != user_uuid:
            raise PermissionError("You do not have permission to delete this notification.")
        db.delete(n)
        db.commit()
        return True

    # -----------------------------------------------------------------------
    # PUSH SUBSCRIPTIONS
    # -----------------------------------------------------------------------

    def register_push_subscription(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: PushSubscriptionCreateRequest,
    ) -> PushSubscriptionOut:
        existing = db.execute(
            select(PushSubscription).where(
                PushSubscription.user_id == user_uuid,
                PushSubscription.endpoint == payload.endpoint,
            )
        ).scalar_one_or_none()

        if existing:
            existing.p256dh = payload.keys.p256dh
            existing.auth = payload.keys.auth
            existing.user_agent = payload.user_agent
            existing.is_active = True
            db.commit()
            db.refresh(existing)
            sub = existing
        else:
            sub = PushSubscription(
                user_id=user_uuid,
                endpoint=payload.endpoint,
                p256dh=payload.keys.p256dh,
                auth=payload.keys.auth,
                user_agent=payload.user_agent,
                is_active=True,
            )
            db.add(sub)
            db.commit()
            db.refresh(sub)

        return PushSubscriptionOut(
            id=str(sub.id),
            endpoint=sub.endpoint,
            is_active=sub.is_active,
            user_agent=sub.user_agent,
            created_at=sub.created_at,
        )

    def list_push_subscriptions(
        self, db: Session, user_uuid: uuid.UUID
    ) -> List[PushSubscriptionOut]:
        rows = list(
            db.execute(
                select(PushSubscription)
                .where(PushSubscription.user_id == user_uuid)
                .order_by(PushSubscription.created_at.desc())
            ).scalars().all()
        )
        return [
            PushSubscriptionOut(
                id=str(s.id),
                endpoint=s.endpoint,
                is_active=s.is_active,
                user_agent=s.user_agent,
                created_at=s.created_at,
            )
            for s in rows
        ]

    def delete_push_subscription(
        self, db: Session, sub_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> bool:
        sub = db.execute(
            select(PushSubscription).where(PushSubscription.id == sub_id)
        ).scalar_one_or_none()
        if not sub:
            return False
        if sub.user_id != user_uuid:
            raise PermissionError("You do not have permission to delete this subscription.")
        db.delete(sub)
        db.commit()
        return True

    # -----------------------------------------------------------------------
    # MULTI-CHANNEL DELIVERY WITH IDEMPOTENCY
    # -----------------------------------------------------------------------

    def _already_delivered(self, db: Session, idempotency_key: str) -> Optional[NotificationDeliveryLog]:
        return db.execute(
            select(NotificationDeliveryLog).where(
                NotificationDeliveryLog.idempotency_key == idempotency_key
            )
        ).scalar_one_or_none()

    def dispatch_notification(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        category: str,
        notification_type: str,
        title: str,
        message: str,
        action_url: Optional[str] = None,
        channels: Optional[List[str]] = None,
        scheduled_at: Optional[datetime] = None,
        source_type: Optional[str] = None,
        source_id: Optional[str] = None,
        idempotency_prefix: Optional[str] = None,
    ) -> Dict[str, Any]:
        pref = self.get_or_create_preferences(db, user_uuid)
        requested_channels = channels or ["in_app", "email", "push"]
        prefix = idempotency_prefix or f"manual:{user_uuid}:{uuid.uuid4().hex}"
        scheduled_str = _format_in_timezone(scheduled_at, pref.timezone)

        if not self._is_category_enabled(pref, category):
            return {"status": "skipped", "reason": f"Category '{category}' disabled by user.", "channels": {}}

        results: Dict[str, Any] = {}
        created_notif: Optional[Notification] = None
        any_transient_failure = False

        # 1. In-App Channel
        if "in_app" in requested_channels:
            idem = f"{prefix}:in_app"
            existing_log = self._already_delivered(db, idem)
            if existing_log and existing_log.status == "sent":
                results["in_app"] = {"status": "duplicate_prevented"}
            elif not pref.in_app_enabled:
                db.add(
                    NotificationDeliveryLog(
                        user_id=user_uuid,
                        channel="in_app",
                        notification_type=notification_type,
                        idempotency_key=idem,
                        scheduled_at=scheduled_at,
                        status="skipped",
                        failure_reason="In-app notifications disabled by user.",
                    )
                )
                results["in_app"] = {"status": "skipped"}
            else:
                created_notif = Notification(
                    user_id=user_uuid,
                    category=category,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                    action_url=action_url,
                    source_type=source_type,
                    source_id=source_id,
                )
                db.add(created_notif)
                db.flush()
                if existing_log:
                    existing_log.notification_id = created_notif.id
                    existing_log.status = "sent"
                    existing_log.attempted_at = datetime.now(timezone.utc)
                else:
                    db.add(
                        NotificationDeliveryLog(
                            notification_id=created_notif.id,
                            user_id=user_uuid,
                            channel="in_app",
                            notification_type=notification_type,
                            idempotency_key=idem,
                            scheduled_at=scheduled_at,
                            status="sent",
                        )
                    )
                results["in_app"] = {"status": "sent", "notification_id": str(created_notif.id)}

        # 2. Email Channel
        if "email" in requested_channels:
            idem = f"{prefix}:email"
            existing_log = self._already_delivered(db, idem)
            if existing_log and existing_log.status == "sent":
                results["email"] = {"status": "duplicate_prevented"}
            elif not pref.email_enabled:
                if not existing_log:
                    db.add(
                        NotificationDeliveryLog(
                            notification_id=created_notif.id if created_notif else None,
                            user_id=user_uuid,
                            channel="email",
                            notification_type=notification_type,
                            idempotency_key=idem,
                            scheduled_at=scheduled_at,
                            status="skipped",
                            failure_reason="Email notifications disabled by user.",
                        )
                    )
                results["email"] = {"status": "skipped"}
            else:
                user = db.execute(select(User).where(User.id == user_uuid)).scalar_one_or_none()
                recipient = (pref.override_email or (user.email if user else "") or "").strip()
                res = self.email_service.send_email(
                    to_email=recipient,
                    template_type=notification_type,
                    title=title,
                    message=message,
                    scheduled_time=scheduled_str,
                    action_url=action_url,
                )
                if res.transient:
                    any_transient_failure = True

                if existing_log:
                    existing_log.status = res.status
                    existing_log.retry_count += 1
                    existing_log.attempted_at = datetime.now(timezone.utc)
                    existing_log.failure_reason = res.error
                    existing_log.provider_response = res.provider_response
                else:
                    db.add(
                        NotificationDeliveryLog(
                            notification_id=created_notif.id if created_notif else None,
                            user_id=user_uuid,
                            channel="email",
                            notification_type=notification_type,
                            idempotency_key=idem,
                            scheduled_at=scheduled_at,
                            status=res.status,
                            failure_reason=res.error,
                            provider_response=res.provider_response,
                        )
                    )
                results["email"] = {"status": res.status, "error": res.error}

        # 3. Web Push Channel
        if "push" in requested_channels:
            idem = f"{prefix}:push"
            existing_log = self._already_delivered(db, idem)
            if existing_log and existing_log.status == "sent":
                results["push"] = {"status": "duplicate_prevented"}
            elif not pref.push_enabled:
                if not existing_log:
                    db.add(
                        NotificationDeliveryLog(
                            notification_id=created_notif.id if created_notif else None,
                            user_id=user_uuid,
                            channel="push",
                            notification_type=notification_type,
                            idempotency_key=idem,
                            scheduled_at=scheduled_at,
                            status="skipped",
                            failure_reason="Push notifications disabled by user.",
                        )
                    )
                results["push"] = {"status": "skipped"}
            else:
                subs = list(
                    db.execute(
                        select(PushSubscription).where(
                            PushSubscription.user_id == user_uuid,
                            PushSubscription.is_active.is_(True),
                        )
                    ).scalars().all()
                )
                if not subs:
                    status_val = "skipped"
                    err_val = "No active browser push subscriptions."
                    prov_resp: Dict[str, Any] = {}
                else:
                    sent_any = False
                    last_err = None
                    for sub in subs:
                        p_res = self.push_service.send_push(
                            endpoint=sub.endpoint,
                            p256dh=sub.p256dh,
                            auth=sub.auth,
                            payload={
                                "title": title,
                                "body": message[:240],
                                "url": action_url or "/notifications",
                                "category": category,
                            },
                        )
                        if p_res.expired:
                            sub.is_active = False
                        if p_res.success:
                            sent_any = True
                        else:
                            last_err = p_res.error
                            if p_res.transient:
                                any_transient_failure = True
                    status_val = "sent" if sent_any else "failed"
                    err_val = None if sent_any else last_err
                    prov_resp = {"subscriptions_attempted": len(subs)}

                if existing_log:
                    existing_log.status = status_val
                    existing_log.retry_count += 1
                    existing_log.attempted_at = datetime.now(timezone.utc)
                    existing_log.failure_reason = err_val
                    existing_log.provider_response = prov_resp
                else:
                    db.add(
                        NotificationDeliveryLog(
                            notification_id=created_notif.id if created_notif else None,
                            user_id=user_uuid,
                            channel="push",
                            notification_type=notification_type,
                            idempotency_key=idem,
                            scheduled_at=scheduled_at,
                            status=status_val,
                            failure_reason=err_val,
                            provider_response=prov_resp,
                        )
                    )
                results["push"] = {"status": status_val, "error": err_val}

        db.commit()
        return {
            "status": "retry_needed" if any_transient_failure else "processed",
            "notification_id": str(created_notif.id) if created_notif else None,
            "channels": results,
        }

    # -----------------------------------------------------------------------
    # SCHEDULED REMINDERS & FEATURE #46 INTEGRATION
    # -----------------------------------------------------------------------

    def _to_reminder_out(self, r: ScheduledReminder) -> ScheduledReminderOut:
        return ScheduledReminderOut(
            id=str(r.id),
            category=r.category,
            reminder_type=r.reminder_type,
            title=r.title,
            message=r.message,
            action_url=r.action_url,
            scheduled_for=r.scheduled_for,
            timezone=r.timezone,
            recurrence_rule=r.recurrence_rule,
            channels=r.channels or [],
            status=r.status,
            retry_count=r.retry_count,
            sent_at=r.sent_at,
            created_at=r.created_at,
        )

    def create_scheduled_reminder(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: ScheduledReminderCreateRequest,
    ) -> ScheduledReminderOut:
        sched_utc = _ensure_utc(payload.scheduled_for)
        rem = ScheduledReminder(
            user_id=user_uuid,
            category=payload.category,
            reminder_type=payload.reminder_type,
            title=payload.title.strip(),
            message=payload.message.strip(),
            action_url=payload.action_url,
            scheduled_for=sched_utc,
            timezone=payload.timezone,
            recurrence_rule=payload.recurrence_rule,
            channels=list(payload.channels),
            status="scheduled",
            source_type=payload.source_type,
            source_id=payload.source_id,
        )
        db.add(rem)
        db.commit()
        db.refresh(rem)
        return self._to_reminder_out(rem)

    def list_scheduled_reminders(
        self, db: Session, user_uuid: uuid.UUID
    ) -> List[ScheduledReminderOut]:
        rows = list(
            db.execute(
                select(ScheduledReminder)
                .where(ScheduledReminder.user_id == user_uuid)
                .order_by(ScheduledReminder.scheduled_for.asc())
            ).scalars().all()
        )
        return [self._to_reminder_out(r) for r in rows]

    def cancel_scheduled_reminder(
        self, db: Session, reminder_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> bool:
        rem = db.execute(
            select(ScheduledReminder).where(ScheduledReminder.id == reminder_id)
        ).scalar_one_or_none()
        if not rem:
            return False
        if rem.user_id != user_uuid:
            raise PermissionError("You do not have permission to cancel this reminder.")
        rem.status = "cancelled"
        db.commit()
        return True

    def process_due_reminders(
        self, db: Session, max_retries: Optional[int] = None
    ) -> Dict[str, int]:
        """
        Execute all due Feature #46 ApplicationReminders and Feature #47 ScheduledReminders.
        Handles missed reminders, retries transient failures, prevents duplicates, and advances recurrences.
        """
        now = datetime.now(timezone.utc)
        retries_cap = max_retries if max_retries is not None else settings.NOTIFICATION_MAX_RETRIES
        processed_app = 0
        processed_sched = 0

        # 1. Feature #46 ApplicationReminders
        due_app_rems = list(
            db.execute(
                select(ApplicationReminder).where(
                    ApplicationReminder.is_completed.is_(False),
                    ApplicationReminder.due_at <= now,
                    ApplicationReminder.delivery_status.in_(["scheduled", "failed"]),
                    ApplicationReminder.retry_count < retries_cap,
                )
            ).scalars().all()
        )
        for rem in due_app_rems:
            app = db.execute(
                select(JobApplication).where(JobApplication.id == rem.application_id)
            ).scalar_one_or_none()
            company = app.company_name if app else "Target Company"
            role = app.job_title if app else "Job Application"
            category = "interview" if rem.reminder_type == "upcoming_interview" else "application"
            outcome = self.dispatch_notification(
                db=db,
                user_uuid=rem.user_id,
                category=category,
                notification_type=rem.reminder_type,
                title=f"{rem.title} ({role} @ {company})",
                message=rem.notes or f"Reminder for {role} at {company}.",
                action_url="/applications",
                channels=rem.channels or ["in_app", "email", "push"],
                scheduled_at=rem.due_at,
                source_type="application_reminder",
                source_id=str(rem.id),
                idempotency_prefix=f"app_rem:{rem.id}:{_ensure_utc(rem.due_at).isoformat()}",
            )
            rem.last_sent_at = now
            if outcome["status"] == "retry_needed":
                rem.retry_count += 1
                rem.delivery_status = "failed"
            else:
                next_due = _next_recurrence(rem.due_at, rem.recurrence_rule)
                if next_due:
                    rem.due_at = next_due
                    rem.delivery_status = "scheduled"
                    rem.retry_count = 0
                else:
                    rem.delivery_status = "sent"
            db.commit()
            processed_app += 1

        # 2. Feature #47 ScheduledReminders
        due_sched_rems = list(
            db.execute(
                select(ScheduledReminder).where(
                    ScheduledReminder.scheduled_for <= now,
                    ScheduledReminder.status.in_(["scheduled", "failed"]),
                    ScheduledReminder.retry_count < retries_cap,
                )
            ).scalars().all()
        )
        for srem in due_sched_rems:
            outcome = self.dispatch_notification(
                db=db,
                user_uuid=srem.user_id,
                category=srem.category,
                notification_type=srem.reminder_type,
                title=srem.title,
                message=srem.message,
                action_url=srem.action_url,
                channels=srem.channels or ["in_app", "email", "push"],
                scheduled_at=srem.scheduled_for,
                source_type="scheduled_reminder",
                source_id=str(srem.id),
                idempotency_prefix=f"sched_rem:{srem.id}:{_ensure_utc(srem.scheduled_for).isoformat()}",
            )
            srem.last_attempt_at = now
            if outcome["status"] == "retry_needed":
                srem.retry_count += 1
                srem.status = "failed"
            else:
                next_due = _next_recurrence(srem.scheduled_for, srem.recurrence_rule)
                if next_due:
                    srem.scheduled_for = next_due
                    srem.status = "scheduled"
                    srem.retry_count = 0
                else:
                    srem.status = "sent"
                    srem.sent_at = now
            db.commit()
            processed_sched += 1

        return {"application_reminders": processed_app, "scheduled_reminders": processed_sched}

    def list_delivery_logs(
        self, db: Session, user_uuid: uuid.UUID, limit: int = 50
    ) -> List[DeliveryLogOut]:
        rows = list(
            db.execute(
                select(NotificationDeliveryLog)
                .where(NotificationDeliveryLog.user_id == user_uuid)
                .order_by(NotificationDeliveryLog.attempted_at.desc())
                .limit(limit)
            ).scalars().all()
        )
        return [
            DeliveryLogOut(
                id=str(l.id),
                notification_id=str(l.notification_id) if l.notification_id else None,
                channel=l.channel,
                notification_type=l.notification_type,
                scheduled_at=l.scheduled_at,
                attempted_at=l.attempted_at,
                status=l.status,
                retry_count=l.retry_count,
                failure_reason=l.failure_reason,
                provider_response=l.provider_response or {},
            )
            for l in rows
        ]


notification_service = NotificationService()
