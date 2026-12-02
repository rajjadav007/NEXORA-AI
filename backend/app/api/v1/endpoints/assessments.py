"""
AI-Generated Quizzes & Skill Assessment API Endpoints
Phase 7 | Feature 44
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
from app.schemas.learning_assessment import (
    AssessmentContextResponse,
    AssessmentDetailResponse,
    AssessmentGenerateRequest,
    AssessmentListResponse,
    AttemptDetailResponse,
    AttemptHistoryResponse,
    AttemptProgressSaveRequest,
    AttemptSubmitRequest,
)
from app.services.learning_assessment import learning_assessment_service
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

router = APIRouter()


@router.get(
    "/context",
    response_model=AssessmentContextResponse,
    status_code=status.HTTP_200_OK,
    summary="Get integrated candidate, skill gap, roadmap, progress, and recent doubt topics",
)
def get_assessment_context(
    roadmap_id: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> AssessmentContextResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_rm = _parse_uuid(roadmap_id, "roadmap_id") if roadmap_id and roadmap_id.strip() else None
    try:
        data = learning_assessment_service.get_context(
            db=db, user_uuid=user_uuid, roadmap_id=parsed_rm
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return AssessmentContextResponse(
        success=True,
        message="Assessment context retrieved successfully.",
        data=data,
    )


@router.get(
    "/history",
    response_model=AttemptHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="List submitted assessment attempts and historical score analytics",
)
def get_assessment_history(
    assessment_id: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> AttemptHistoryResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_assm = (
        _parse_uuid(assessment_id, "assessment_id")
        if assessment_id and assessment_id.strip()
        else None
    )
    items, analytics = learning_assessment_service.get_history(
        db=db, user_uuid=user_uuid, assessment_id=parsed_assm
    )
    return AttemptHistoryResponse(
        success=True,
        message="Assessment history retrieved successfully.",
        data=items,
        total=len(items),
        analytics=analytics,
    )


@router.post(
    "/generate",
    response_model=AssessmentDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a personalized AI skill assessment via Ollama and LangChain",
)
def generate_assessment(
    payload: AssessmentGenerateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> AssessmentDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    if payload.roadmap_id:
        _parse_uuid(payload.roadmap_id, "roadmap_id")

    try:
        detail = learning_assessment_service.generate_assessment(
            db=db, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except OllamaUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Local Ollama AI service is unavailable. Please start Ollama and retry. ({exc})",
        )
    except AIOutputValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI model returned malformed assessment output. Please retry. ({exc})",
        )

    return AssessmentDetailResponse(
        success=True,
        message="Skill assessment generated successfully.",
        data=detail,
    )


@router.get(
    "",
    response_model=AssessmentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List available generated assessments for the authenticated user",
)
def list_assessments(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> AssessmentListResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items = learning_assessment_service.list_assessments(db=db, user_uuid=user_uuid)
    return AssessmentListResponse(
        success=True,
        message="Assessments retrieved successfully.",
        data=items,
        total=len(items),
    )


@router.get(
    "/attempts/{attempt_id}",
    response_model=AttemptDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve an assessment attempt (in-progress or submitted results)",
)
def get_attempt(
    attempt_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> AttemptDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    att_uuid = _parse_uuid(attempt_id, "attempt_id")
    try:
        res = learning_assessment_service.get_attempt(
            db=db, attempt_id=att_uuid, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not res:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Assessment attempt not found: {attempt_id}",
        )
    attempt_detail, assessment_detail = res
    return AttemptDetailResponse(
        success=True,
        message="Assessment attempt retrieved successfully.",
        data=attempt_detail,
        assessment=assessment_detail,
    )


@router.patch(
    "/attempts/{attempt_id}/progress",
    response_model=AttemptDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Save in-progress answers and elapsed time for refresh recovery",
)
def save_attempt_progress(
    attempt_id: str,
    payload: AttemptProgressSaveRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> AttemptDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    att_uuid = _parse_uuid(attempt_id, "attempt_id")
    try:
        detail = learning_assessment_service.save_attempt_progress(
            db=db, attempt_id=att_uuid, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    return AttemptDetailResponse(
        success=True,
        message="Assessment progress saved.",
        data=detail,
    )


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=AttemptDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit an assessment attempt for deterministic + AI evaluation",
)
def submit_attempt(
    attempt_id: str,
    payload: AttemptSubmitRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> AttemptDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    att_uuid = _parse_uuid(attempt_id, "attempt_id")
    try:
        detail = learning_assessment_service.submit_attempt(
            db=db, attempt_id=att_uuid, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    return AttemptDetailResponse(
        success=True,
        message="Assessment submitted and evaluated successfully.",
        data=detail,
    )


@router.get(
    "/{assessment_id}",
    response_model=AssessmentDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve assessment details by ID",
)
def get_assessment(
    assessment_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> AssessmentDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    assm_uuid = _parse_uuid(assessment_id, "assessment_id")
    try:
        detail = learning_assessment_service.get_assessment(
            db=db, assessment_id=assm_uuid, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Assessment not found: {assessment_id}",
        )
    return AssessmentDetailResponse(
        success=True,
        message="Assessment retrieved successfully.",
        data=detail,
    )


@router.post(
    "/{assessment_id}/start",
    response_model=AttemptDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Start a new attempt or resume an in-progress attempt",
)
def start_assessment_attempt(
    assessment_id: str,
    resume: bool = Query(True, description="Resume existing in-progress attempt if available"),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> AttemptDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    assm_uuid = _parse_uuid(assessment_id, "assessment_id")
    try:
        attempt_detail, assessment_detail = learning_assessment_service.start_attempt(
            db=db, assessment_id=assm_uuid, user_uuid=user_uuid, resume_existing=resume
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return AttemptDetailResponse(
        success=True,
        message="Assessment attempt ready.",
        data=attempt_detail,
        assessment=assessment_detail,
    )
