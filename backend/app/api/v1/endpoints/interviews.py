"""
AI Interview Preparation & Mock Interview API Endpoints
Phase 7 | Feature 45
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
from app.schemas.mock_interview import (
    InterviewAnswerRequest,
    InterviewAnswerResponse,
    InterviewCompleteRequest,
    InterviewContextResponse,
    InterviewDeleteResponse,
    InterviewHistoryResponse,
    InterviewSessionDetailResponse,
    InterviewStartRequest,
)
from app.services.mock_interview import mock_interview_service
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

router = APIRouter()


@router.get(
    "/context",
    response_model=InterviewContextResponse,
    status_code=status.HTTP_200_OK,
    summary="Get integrated candidate, resume, job, gap, roadmap, progress, and assessment context",
)
def get_interview_context(
    roadmap_id: Optional[str] = Query(None),
    job_description_id: Optional[str] = Query(None),
    resume_id: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> InterviewContextResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_rm = _parse_uuid(roadmap_id, "roadmap_id") if roadmap_id and roadmap_id.strip() else None
    parsed_job = (
        _parse_uuid(job_description_id, "job_description_id")
        if job_description_id and job_description_id.strip()
        else None
    )
    parsed_res = _parse_uuid(resume_id, "resume_id") if resume_id and resume_id.strip() else None

    try:
        data = mock_interview_service.get_context(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=parsed_rm,
            job_description_id=parsed_job,
            resume_id=parsed_res,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return InterviewContextResponse(
        success=True,
        message="Interview context retrieved successfully.",
        data=data,
    )


@router.get(
    "/history",
    response_model=InterviewHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="List mock interview history and performance comparison analytics",
)
def get_interview_history(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> InterviewHistoryResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items, analytics = mock_interview_service.get_history(db=db, user_uuid=user_uuid)
    return InterviewHistoryResponse(
        success=True,
        message="Interview history retrieved successfully.",
        data=items,
        total=len(items),
        analytics=analytics,
    )


@router.post(
    "/start",
    response_model=InterviewSessionDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new dynamic AI mock interview session",
)
def start_interview(
    payload: InterviewStartRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> InterviewSessionDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)

    try:
        detail = mock_interview_service.start_interview(
            db=db, user_uuid=user_uuid, payload=payload
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except OllamaUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except AIOutputValidationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    return InterviewSessionDetailResponse(
        success=True,
        message="Mock interview session started successfully.",
        data=detail,
    )


@router.get(
    "/{session_id}",
    response_model=InterviewSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve mock interview session state, turns, and report",
)
def get_interview_session(
    session_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> InterviewSessionDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(session_id, "session_id")
    try:
        detail = mock_interview_service.get_session(
            db=db, session_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Interview session not found: {session_id}",
        )

    return InterviewSessionDetailResponse(
        success=True,
        message="Interview session retrieved successfully.",
        data=detail,
    )


@router.post(
    "/{session_id}/answer",
    response_model=InterviewAnswerResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit or skip an interview answer, evaluate via AI, and generate next dynamic question",
)
def submit_interview_answer(
    session_id: str,
    payload: InterviewAnswerRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> InterviewAnswerResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(session_id, "session_id")

    try:
        result = mock_interview_service.submit_answer(
            db=db, session_id=parsed_id, user_uuid=user_uuid, payload=payload
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except OllamaUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except AIOutputValidationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    return InterviewAnswerResponse(
        success=True,
        message="Interview answer processed successfully.",
        data=result,
    )


@router.post(
    "/{session_id}/complete",
    response_model=InterviewSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="End mock interview session and generate final performance report",
)
def complete_interview_session(
    session_id: str,
    payload: Optional[InterviewCompleteRequest] = None,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> InterviewSessionDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(session_id, "session_id")

    try:
        detail = mock_interview_service.complete_interview(
            db=db, session_id=parsed_id, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return InterviewSessionDetailResponse(
        success=True,
        message="Interview session completed and report generated.",
        data=detail,
    )


@router.post(
    "/{session_id}/restart",
    response_model=InterviewSessionDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Restart a new mock interview session with the same configuration",
)
def restart_interview_session(
    session_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> InterviewSessionDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(session_id, "session_id")

    try:
        detail = mock_interview_service.restart_interview(
            db=db, session_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except OllamaUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except AIOutputValidationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    return InterviewSessionDetailResponse(
        success=True,
        message="Interview session restarted successfully.",
        data=detail,
    )


@router.delete(
    "/{session_id}",
    response_model=InterviewDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a mock interview session from history",
)
def delete_interview_session(
    session_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> InterviewDeleteResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(session_id, "session_id")

    try:
        deleted = mock_interview_service.delete_interview(
            db=db, session_id=parsed_id, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Interview session not found: {session_id}",
        )

    return InterviewDeleteResponse(
        success=True,
        message="Interview session deleted successfully.",
        deleted_id=session_id,
    )
