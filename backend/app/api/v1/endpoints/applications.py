"""
AI-Powered Job Application Tracking & Management API Endpoints
Phase 7 | Feature 46
"""

from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints.job_descriptions import (
    _ensure_user_exists,
    _require_user_uuid,
)
from app.api.v1.endpoints.roadmaps import _parse_uuid
from app.database.session import get_db
from app.schemas.job_application import (
    ApplicationAnalyticsResponse,
    ApplicationDeleteResponse,
    ApplicationInsightsResponse,
    ApplicationInterviewCreateRequest,
    ApplicationInterviewItem,
    ApplicationInterviewUpdateRequest,
    ApplicationReminderCreateRequest,
    ApplicationReminderItem,
    ApplicationReminderUpdateRequest,
    ApplicationStatusUpdateRequest,
    JobApplicationContextResponse,
    JobApplicationCreateRequest,
    JobApplicationDetailResponse,
    JobApplicationListResponse,
    JobApplicationUpdateRequest,
)
from app.services.job_application import (
    DuplicateApplicationError,
    job_application_service,
)
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

router = APIRouter()


@router.get(
    "/context",
    response_model=JobApplicationContextResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Nexora jobs, resumes, mock interviews, and pending reminders for application tracking",
)
def get_application_context(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> JobApplicationContextResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    data = job_application_service.get_context(db=db, user_uuid=user_uuid)
    return JobApplicationContextResponse(
        success=True,
        message="Application context retrieved successfully.",
        data=data,
    )


@router.get(
    "/analytics",
    response_model=ApplicationAnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get database-backed job application analytics and conversion metrics",
)
def get_application_analytics(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ApplicationAnalyticsResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    data = job_application_service.get_analytics(db=db, user_uuid=user_uuid)
    return ApplicationAnalyticsResponse(
        success=True,
        message="Application analytics retrieved successfully.",
        data=data,
    )


@router.post(
    "/insights",
    response_model=ApplicationInsightsResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate AI-powered insights on the user's real job application pipeline",
)
def generate_application_insights(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ApplicationInsightsResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    try:
        insights = job_application_service.generate_ai_insights(db=db, user_uuid=user_uuid)
    except OllamaUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except AIOutputValidationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    return ApplicationInsightsResponse(
        success=True,
        message="AI application insights generated successfully.",
        data=insights,
    )


@router.get(
    "/reminders",
    status_code=status.HTTP_200_OK,
    summary="List all application reminders for the authenticated user",
)
def list_all_reminders(
    pending_only: bool = Query(False),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items = job_application_service.list_reminders(
        db=db, user_uuid=user_uuid, pending_only=pending_only
    )
    return {"success": True, "message": "Reminders retrieved.", "data": items, "total": len(items)}


@router.patch(
    "/reminders/{reminder_id}",
    response_model=ApplicationReminderItem,
    status_code=status.HTTP_200_OK,
    summary="Update or complete a reminder",
)
def update_reminder(
    reminder_id: str,
    payload: ApplicationReminderUpdateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ApplicationReminderItem:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(reminder_id, "reminder_id")
    try:
        return job_application_service.update_reminder(
            db=db, reminder_id=parsed_id, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.delete(
    "/reminders/{reminder_id}",
    response_model=ApplicationDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a reminder",
)
def delete_reminder(
    reminder_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ApplicationDeleteResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(reminder_id, "reminder_id")
    try:
        deleted = job_application_service.delete_reminder(
            db=db, reminder_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")
    return ApplicationDeleteResponse(
        success=True, message="Reminder deleted successfully.", deleted_id=reminder_id
    )


@router.get(
    "",
    response_model=JobApplicationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List, search, filter, and sort job applications with dashboard stats",
)
def list_applications(
    search: Optional[str] = Query(None),
    company: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> JobApplicationListResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items, dashboard = job_application_service.list_applications(
        db=db,
        user_uuid=user_uuid,
        search=search,
        company=company,
        role=role,
        status_filter=status_filter,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return JobApplicationListResponse(
        success=True,
        message="Job applications retrieved successfully.",
        data=items,
        total=len(items),
        dashboard=dashboard,
    )


@router.post(
    "",
    response_model=JobApplicationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new job application from a Nexora job listing or manual entry",
)
def create_application(
    payload: JobApplicationCreateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> JobApplicationDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)

    try:
        detail = job_application_service.create_application(
            db=db, user_uuid=user_uuid, payload=payload
        )
    except DuplicateApplicationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return JobApplicationDetailResponse(
        success=True,
        message="Job application created successfully.",
        data=detail,
    )


@router.get(
    "/{application_id}",
    response_model=JobApplicationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get full application details, status history, interviews, reminders, and integrated intelligence",
)
def get_application(
    application_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> JobApplicationDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(application_id, "application_id")
    try:
        detail = job_application_service.get_application(
            db=db, app_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job application not found: {application_id}",
        )
    return JobApplicationDetailResponse(
        success=True,
        message="Job application retrieved successfully.",
        data=detail,
    )


@router.patch(
    "/{application_id}",
    response_model=JobApplicationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Update job application details, notes, recruiter info, or documents",
)
def update_application(
    application_id: str,
    payload: JobApplicationUpdateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> JobApplicationDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(application_id, "application_id")
    try:
        detail = job_application_service.update_application(
            db=db, app_id=parsed_id, user_uuid=user_uuid, payload=payload
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return JobApplicationDetailResponse(
        success=True,
        message="Job application updated successfully.",
        data=detail,
    )


@router.patch(
    "/{application_id}/status",
    response_model=JobApplicationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Update application status and append to timestamped status history",
)
def update_application_status(
    application_id: str,
    payload: ApplicationStatusUpdateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> JobApplicationDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(application_id, "application_id")
    try:
        detail = job_application_service.update_status(
            db=db, app_id=parsed_id, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return JobApplicationDetailResponse(
        success=True,
        message="Application status updated successfully.",
        data=detail,
    )


@router.delete(
    "/{application_id}",
    response_model=ApplicationDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a job application",
)
def delete_application(
    application_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ApplicationDeleteResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(application_id, "application_id")
    try:
        deleted = job_application_service.delete_application(
            db=db, app_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job application not found: {application_id}",
        )
    return ApplicationDeleteResponse(
        success=True,
        message="Job application deleted successfully.",
        deleted_id=application_id,
    )


@router.post(
    "/{application_id}/interviews",
    response_model=ApplicationInterviewItem,
    status_code=status.HTTP_201_CREATED,
    summary="Schedule or record an interview round for an application",
)
def add_application_interview(
    application_id: str,
    payload: ApplicationInterviewCreateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ApplicationInterviewItem:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(application_id, "application_id")
    try:
        return job_application_service.add_interview(
            db=db, app_id=parsed_id, user_uuid=user_uuid, payload=payload
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.patch(
    "/{application_id}/interviews/{interview_id}",
    response_model=ApplicationInterviewItem,
    status_code=status.HTTP_200_OK,
    summary="Update a scheduled interview round",
)
def update_application_interview(
    application_id: str,
    interview_id: str,
    payload: ApplicationInterviewUpdateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ApplicationInterviewItem:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_app = _parse_uuid(application_id, "application_id")
    parsed_iv = _parse_uuid(interview_id, "interview_id")
    try:
        return job_application_service.update_interview(
            db=db, app_id=parsed_app, interview_id=parsed_iv, user_uuid=user_uuid, payload=payload
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.delete(
    "/{application_id}/interviews/{interview_id}",
    response_model=ApplicationDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a scheduled interview round",
)
def delete_application_interview(
    application_id: str,
    interview_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ApplicationDeleteResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_app = _parse_uuid(application_id, "application_id")
    parsed_iv = _parse_uuid(interview_id, "interview_id")
    try:
        deleted = job_application_service.delete_interview(
            db=db, app_id=parsed_app, interview_id=parsed_iv, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview record not found.")
    return ApplicationDeleteResponse(
        success=True, message="Interview record deleted.", deleted_id=interview_id
    )


@router.post(
    "/{application_id}/reminders",
    response_model=ApplicationReminderItem,
    status_code=status.HTTP_201_CREATED,
    summary="Create a follow-up or deadline reminder for an application",
)
def add_application_reminder(
    application_id: str,
    payload: ApplicationReminderCreateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ApplicationReminderItem:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(application_id, "application_id")
    try:
        return job_application_service.add_reminder(
            db=db, app_id=parsed_id, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
