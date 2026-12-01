"""
Learning Progress Tracking & Performance Analytics API Endpoints
Phase 7 | Feature 42
"""

import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints.job_descriptions import (
    _ensure_user_exists,
    _require_user_uuid,
)
from app.api.v1.endpoints.roadmaps import _parse_uuid
from app.database.session import get_db
from app.schemas.learning_progress import (
    LearningAnalyticsResponse,
    LearningCalendarResponse,
    LearningDashboardResponse,
    LearningGoalResponse,
    LearningGoalUpsertRequest,
    LearningInsightsResponse,
    StudyLogCreateRequest,
    StudyLogResponse,
    TaskProgressListResponse,
    TaskProgressUpdateRequest,
    TaskProgressUpdateResponse,
)
from app.schemas.roadmap import RoadmapItemStatus
from app.services.learning_progress import learning_progress_service

router = APIRouter()


def _optional_roadmap_uuid(roadmap_id: Optional[str]) -> Optional[uuid.UUID]:
    if roadmap_id is None or not str(roadmap_id).strip():
        return None
    return _parse_uuid(roadmap_id, "roadmap_id")


@router.get(
    "/dashboard",
    response_model=LearningDashboardResponse,
    status_code=status.HTTP_200_OK,
    summary="Get complete learning progress tracking and performance analytics dashboard",
)
def get_learning_dashboard(
    roadmap_id: Optional[str] = Query(None, description="Optional target roadmap UUID"),
    year: Optional[int] = Query(None, ge=2000, le=2100),
    month: Optional[int] = Query(None, ge=1, le=12),
    use_ai: bool = Query(False, description="Enable optional Ollama/LangChain coaching insights"),
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> LearningDashboardResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_rm = _optional_roadmap_uuid(roadmap_id)
    try:
        data = learning_progress_service.get_dashboard(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=parsed_rm,
            year=year,
            month=month,
            use_ai=use_ai,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return LearningDashboardResponse(
        success=True,
        message="Learning progress dashboard retrieved successfully.",
        data=data,
    )


@router.get(
    "/tasks",
    response_model=TaskProgressListResponse,
    status_code=status.HTTP_200_OK,
    summary="List roadmap learning tasks with persistent progress",
)
def list_tracked_tasks(
    roadmap_id: Optional[str] = Query(None),
    status_filter: Optional[RoadmapItemStatus] = Query(None, alias="status"),
    week_number: Optional[int] = Query(None, ge=1, le=24),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> TaskProgressListResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_rm = _optional_roadmap_uuid(roadmap_id)
    try:
        tasks = learning_progress_service.list_tasks(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=parsed_rm,
            status_filter=status_filter,
            week_number=week_number,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return TaskProgressListResponse(
        success=True,
        message="Tracked learning tasks retrieved successfully.",
        data=tasks,
        total=len(tasks),
    )


@router.patch(
    "/tasks/{item_id}",
    response_model=TaskProgressUpdateResponse,
    status_code=status.HTTP_200_OK,
    summary="Update task completion status, progress percentage, study hours, notes, or completion date",
)
def update_task_progress(
    item_id: str,
    payload: TaskProgressUpdateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> TaskProgressUpdateResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    parsed_item = _parse_uuid(item_id, "item_id")

    try:
        task, analytics = learning_progress_service.update_task_progress(
            db=db,
            item_id=parsed_item,
            user_uuid=user_uuid,
            payload=payload,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return TaskProgressUpdateResponse(
        success=True,
        message="Task progress updated successfully.",
        data=task,
        analytics=analytics,
    )


@router.post(
    "/study-logs",
    response_model=StudyLogResponse,
    status_code=status.HTTP_200_OK,
    summary="Log daily study duration for a roadmap task",
)
def log_study_session(
    payload: StudyLogCreateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> StudyLogResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    _parse_uuid(payload.roadmap_item_id, "roadmap_item_id")

    try:
        task, logged_hours = learning_progress_service.log_study_session(
            db=db,
            user_uuid=user_uuid,
            payload=payload,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return StudyLogResponse(
        success=True,
        message="Study session logged successfully.",
        data=task,
        study_date=payload.study_date,
        logged_hours_on_date=logged_hours,
    )


@router.get(
    "/analytics",
    response_model=LearningAnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve learning analytics computed from persisted progress records",
)
def get_learning_analytics(
    roadmap_id: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> LearningAnalyticsResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_rm = _optional_roadmap_uuid(roadmap_id)
    try:
        data = learning_progress_service.get_analytics(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=parsed_rm,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return LearningAnalyticsResponse(
        success=True,
        message="Learning analytics retrieved successfully.",
        data=data,
    )


@router.get(
    "/calendar",
    response_model=LearningCalendarResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve daily learning activity calendar and weekly trends",
)
def get_learning_calendar(
    roadmap_id: Optional[str] = Query(None),
    year: Optional[int] = Query(None, ge=2000, le=2100),
    month: Optional[int] = Query(None, ge=1, le=12),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> LearningCalendarResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_rm = _optional_roadmap_uuid(roadmap_id)
    try:
        data = learning_progress_service.get_calendar(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=parsed_rm,
            year=year,
            month=month,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return LearningCalendarResponse(
        success=True,
        message="Learning activity calendar retrieved successfully.",
        data=data,
    )


@router.get(
    "/insights",
    response_model=LearningInsightsResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve progress insights and optional Ollama coaching summary",
)
def get_learning_insights(
    roadmap_id: Optional[str] = Query(None),
    use_ai: bool = Query(False),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> LearningInsightsResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_rm = _optional_roadmap_uuid(roadmap_id)
    try:
        data = learning_progress_service.get_insights(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=parsed_rm,
            use_ai=use_ai,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return LearningInsightsResponse(
        success=True,
        message="Learning insights retrieved successfully.",
        data=data,
    )


@router.get(
    "/goals",
    response_model=LearningGoalResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve daily and weekly learning targets with completion tracking",
)
def get_learning_goals(
    roadmap_id: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> LearningGoalResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_rm = _optional_roadmap_uuid(roadmap_id)
    try:
        data = learning_progress_service.get_goals(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=parsed_rm,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return LearningGoalResponse(
        success=True,
        message="Learning goals retrieved successfully.",
        data=data,
    )


@router.put(
    "/goals",
    response_model=LearningGoalResponse,
    status_code=status.HTTP_200_OK,
    summary="Set or update daily and weekly learning goals",
)
def upsert_learning_goals(
    payload: LearningGoalUpsertRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> LearningGoalResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    if payload.roadmap_id:
        _parse_uuid(payload.roadmap_id, "roadmap_id")

    try:
        data = learning_progress_service.upsert_goal(
            db=db,
            user_uuid=user_uuid,
            payload=payload,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return LearningGoalResponse(
        success=True,
        message="Learning goals saved successfully.",
        data=data,
    )
