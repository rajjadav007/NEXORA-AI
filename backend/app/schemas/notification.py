"""
Pydantic Schemas for Smart Notification & Reminder Delivery System
Phase 7 | Feature 47
"""

import re
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, Field, field_validator

NotificationCategory = Literal[
    "interview",
    "application",
    "learning",
    "assessment",
    "career_update",
    "system",
]

NotificationChannel = Literal["in_app", "email", "push"]

ReminderRecurrence = Literal["none", "daily", "weekly", "monthly"]

ReminderFrequency = Literal["immediate", "daily_digest", "weekly_digest"]

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def validate_email_format(email: str) -> str:
    cleaned = email.strip()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format.")
    return cleaned


class NotificationPreferenceOut(BaseModel):
    in_app_enabled: bool = True
    email_enabled: bool = True
    push_enabled: bool = True
    interview_reminders_enabled: bool = True
    application_reminders_enabled: bool = True
    learning_reminders_enabled: bool = True
    assessment_reminders_enabled: bool = True
    career_updates_enabled: bool = True
    reminder_frequency: ReminderFrequency = "immediate"
    preferred_notification_time: str = "09:00"
    timezone: str = "UTC"
    override_email: Optional[str] = None


class NotificationPreferenceUpdate(BaseModel):
    in_app_enabled: Optional[bool] = None
    email_enabled: Optional[bool] = None
    push_enabled: Optional[bool] = None
    interview_reminders_enabled: Optional[bool] = None
    application_reminders_enabled: Optional[bool] = None
    learning_reminders_enabled: Optional[bool] = None
    assessment_reminders_enabled: Optional[bool] = None
    career_updates_enabled: Optional[bool] = None
    reminder_frequency: Optional[ReminderFrequency] = None
    preferred_notification_time: Optional[str] = None
    timezone: Optional[str] = None
    override_email: Optional[str] = None

    @field_validator("preferred_notification_time")
    @classmethod
    def check_time(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not _TIME_RE.match(v.strip()):
            raise ValueError("preferred_notification_time must be HH:MM (24-hour).")
        return v.strip()

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        tz = v.strip()
        try:
            ZoneInfo(tz)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown IANA timezone: {tz}") from exc
        return tz

    @field_validator("override_email")
    @classmethod
    def check_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v.strip() == "":
            return None
        return validate_email_format(v)


class NotificationOut(BaseModel):
    id: str
    category: str
    notification_type: str
    title: str
    message: str
    action_url: Optional[str] = None
    is_read: bool
    read_at: Optional[datetime] = None
    source_type: Optional[str] = None
    source_id: Optional[str] = None
    created_at: datetime


class NotificationListResponse(BaseModel):
    success: bool = True
    message: str
    data: List[NotificationOut]
    total: int
    unread_count: int


class NotificationDispatchRequest(BaseModel):
    category: NotificationCategory = "career_update"
    notification_type: str = Field(default="career_update", min_length=2, max_length=60)
    title: str = Field(..., min_length=2, max_length=255)
    message: str = Field(..., min_length=2, max_length=5000)
    action_url: Optional[str] = Field(default=None, max_length=500)
    channels: List[NotificationChannel] = Field(default_factory=lambda: ["in_app", "email", "push"])
    scheduled_time: Optional[str] = None


class PushSubscriptionKeys(BaseModel):
    p256dh: str = Field(..., min_length=10, max_length=255)
    auth: str = Field(..., min_length=8, max_length=255)


class PushSubscriptionCreateRequest(BaseModel):
    endpoint: str = Field(..., min_length=10, max_length=2000)
    keys: PushSubscriptionKeys
    user_agent: Optional[str] = Field(default=None, max_length=500)

    @field_validator("endpoint")
    @classmethod
    def check_endpoint(cls, v: str) -> str:
        val = v.strip()
        if not (val.startswith("https://") or val.startswith("http://localhost") or val.startswith("http://127.0.0.1")):
            raise ValueError("Push subscription endpoint must use HTTPS.")
        return val


class PushSubscriptionOut(BaseModel):
    id: str
    endpoint: str
    is_active: bool
    user_agent: Optional[str] = None
    created_at: datetime


class ScheduledReminderCreateRequest(BaseModel):
    category: NotificationCategory = "learning"
    reminder_type: str = Field(default="learning_reminder", min_length=2, max_length=60)
    title: str = Field(..., min_length=2, max_length=255)
    message: str = Field(..., min_length=2, max_length=3000)
    action_url: Optional[str] = Field(default=None, max_length=500)
    scheduled_for: datetime
    timezone: str = Field(default="UTC")
    recurrence_rule: ReminderRecurrence = "none"
    channels: List[NotificationChannel] = Field(default_factory=lambda: ["in_app", "email", "push"])
    source_type: Optional[str] = None
    source_id: Optional[str] = None

    @field_validator("timezone")
    @classmethod
    def check_tz(cls, v: str) -> str:
        tz = v.strip()
        try:
            ZoneInfo(tz)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown IANA timezone: {tz}") from exc
        return tz


class ScheduledReminderOut(BaseModel):
    id: str
    category: str
    reminder_type: str
    title: str
    message: str
    action_url: Optional[str] = None
    scheduled_for: datetime
    timezone: str
    recurrence_rule: str
    channels: List[str]
    status: str
    retry_count: int
    sent_at: Optional[datetime] = None
    created_at: datetime


class DeliveryLogOut(BaseModel):
    id: str
    notification_id: Optional[str] = None
    channel: str
    notification_type: str
    scheduled_at: Optional[datetime] = None
    attempted_at: datetime
    status: str
    retry_count: int
    failure_reason: Optional[str] = None
    provider_response: Dict[str, Any] = Field(default_factory=dict)
