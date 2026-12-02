"""
Smart Notification & Reminder Delivery API Endpoints
Phase 7 | Feature 47
"""

from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints.job_descriptions import (
    _ensure_user_exists,
    _require_user_uuid,
)
from app.api.v1.endpoints.roadmaps import _parse_uuid
from app.core.config import settings
from app.database.session import get_db
from app.schemas.notification import (
    NotificationDispatchRequest,
    NotificationListResponse,
    NotificationOut,
    NotificationPreferenceOut,
    NotificationPreferenceUpdate,
    PushSubscriptionCreateRequest,
    PushSubscriptionOut,
    ScheduledReminderCreateRequest,
    ScheduledReminderOut,
)
from app.services.notifications import notification_service

router = APIRouter()


@router.get(
    "",
    response_model=NotificationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List in-app notifications and unread count",
)
def list_notifications(
    category: Optional[str] = Query(None),
    unread_only: bool = Query(False),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items, unread = notification_service.list_notifications(
        db=db, user_uuid=user_uuid, category=category, unread_only=unread_only
    )
    return NotificationListResponse(
        success=True,
        message="Notifications retrieved successfully.",
        data=items,
        total=len(items),
        unread_count=unread,
    )


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationOut,
    status_code=status.HTTP_200_OK,
    summary="Mark a notification as read",
)
def mark_notification_read(
    notification_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> NotificationOut:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(notification_id, "notification_id")
    try:
        return notification_service.mark_read(
            db=db, notification_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post(
    "/read-all",
    status_code=status.HTTP_200_OK,
    summary="Mark all notifications as read",
)
def mark_all_notifications_read(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    count = notification_service.mark_all_read(db=db, user_uuid=user_uuid)
    return {"success": True, "message": "All notifications marked as read.", "updated_count": count}


@router.post(
    "/dispatch",
    status_code=status.HTTP_200_OK,
    summary="Dispatch a notification across configured channels (in-app, email, push)",
)
def dispatch_notification(
    payload: NotificationDispatchRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    res = notification_service.dispatch_notification(
        db=db,
        user_uuid=user_uuid,
        category=payload.category,
        notification_type=payload.notification_type,
        title=payload.title,
        message=payload.message,
        action_url=payload.action_url,
        channels=list(payload.channels),
    )
    return {"success": True, "message": "Notification dispatched.", "data": res}


@router.get(
    "/preferences",
    response_model=NotificationPreferenceOut,
    status_code=status.HTTP_200_OK,
    summary="Get user notification preferences",
)
def get_preferences(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> NotificationPreferenceOut:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    return notification_service.get_preferences_out(db=db, user_uuid=user_uuid)


@router.put(
    "/preferences",
    response_model=NotificationPreferenceOut,
    status_code=status.HTTP_200_OK,
    summary="Update user notification preferences",
)
def update_preferences(
    payload: NotificationPreferenceUpdate,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> NotificationPreferenceOut:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    return notification_service.update_preferences(
        db=db, user_uuid=user_uuid, payload=payload
    )


@router.get(
    "/push/vapid-public-key",
    status_code=status.HTTP_200_OK,
    summary="Get public VAPID key for browser PushManager subscription",
)
def get_vapid_public_key():
    return {
        "success": True,
        "vapid_public_key": settings.VAPID_PUBLIC_KEY,
        "configured": bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY),
    }


@router.get(
    "/push/subscriptions",
    status_code=status.HTTP_200_OK,
    summary="List registered browser push subscriptions for the user",
)
def list_push_subscriptions(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items = notification_service.list_push_subscriptions(db=db, user_uuid=user_uuid)
    return {"success": True, "data": items, "total": len(items)}


@router.post(
    "/push/subscribe",
    response_model=PushSubscriptionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register a browser push subscription",
)
def register_push_subscription(
    payload: PushSubscriptionCreateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> PushSubscriptionOut:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    return notification_service.register_push_subscription(
        db=db, user_uuid=user_uuid, payload=payload
    )


@router.delete(
    "/push/subscriptions/{sub_id}",
    status_code=status.HTTP_200_OK,
    summary="Remove a browser push subscription",
)
def delete_push_subscription(
    sub_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(sub_id, "sub_id")
    try:
        deleted = notification_service.delete_push_subscription(
            db=db, sub_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found.")
    return {"success": True, "message": "Push subscription removed.", "deleted_id": sub_id}


@router.get(
    "/reminders",
    status_code=status.HTTP_200_OK,
    summary="List scheduled reminders",
)
def list_scheduled_reminders(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items = notification_service.list_scheduled_reminders(db=db, user_uuid=user_uuid)
    return {"success": True, "data": items, "total": len(items)}


@router.post(
    "/reminders",
    response_model=ScheduledReminderOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a timezone-aware scheduled reminder",
)
def create_scheduled_reminder(
    payload: ScheduledReminderCreateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ScheduledReminderOut:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    return notification_service.create_scheduled_reminder(
        db=db, user_uuid=user_uuid, payload=payload
    )


@router.delete(
    "/reminders/{reminder_id}",
    status_code=status.HTTP_200_OK,
    summary="Cancel a scheduled reminder",
)
def cancel_scheduled_reminder(
    reminder_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(reminder_id, "reminder_id")
    try:
        cancelled = notification_service.cancel_scheduled_reminder(
            db=db, reminder_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if not cancelled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")
    return {"success": True, "message": "Reminder cancelled.", "id": reminder_id}


@router.post(
    "/reminders/process-due",
    status_code=status.HTTP_200_OK,
    summary="Trigger immediate processing of due reminders",
)
def process_due_reminders(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    counts = notification_service.process_due_reminders(db=db)
    return {"success": True, "message": "Due reminders processed.", "data": counts}


@router.get(
    "/delivery-logs",
    status_code=status.HTTP_200_OK,
    summary="List notification delivery audit logs for the user",
)
def list_delivery_logs(
    limit: int = Query(50, ge=1, le=200),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items = notification_service.list_delivery_logs(
        db=db, user_uuid=user_uuid, limit=limit
    )
    return {"success": True, "data": items, "total": len(items)}


@router.delete(
    "/{notification_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a notification",
)
def delete_notification(
    notification_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(notification_id, "notification_id")
    try:
        deleted = notification_service.delete_notification(
            db=db, notification_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    return {"success": True, "message": "Notification deleted.", "deleted_id": notification_id}
