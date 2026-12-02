"""
AI Career Insights & Personalized Career Recommendations API Endpoints
Phase 7 | Feature 48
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
from app.schemas.career_insight import (
    CareerComparisonRequest,
    CareerComparisonResponse,
    CareerContextResponse,
    CareerInsightAnalysisResponse,
    CareerInsightAnalyzeRequest,
    CareerInsightDeleteResponse,
    CareerInsightHistoryResponse,
)
from app.services.career_insights import career_insights_service

router = APIRouter()


@router.get(
    "/context",
    response_model=CareerContextResponse,
    status_code=status.HTTP_200_OK,
    summary="Get aggregated candidate context across Nexora AI features for Career Insights",
)
def get_career_context(
    resume_id: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> CareerContextResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    try:
        data = career_insights_service.get_context_summary(
            db=db, user_uuid=user_uuid, resume_id=resume_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return CareerContextResponse(
        success=True,
        message="Career context retrieved successfully.",
        data=data,
    )


@router.get(
    "",
    response_model=CareerInsightHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="List saved career insight analyses for the authenticated user",
)
def list_career_insight_history(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> CareerInsightHistoryResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items = career_insights_service.list_history(db=db, user_uuid=user_uuid)
    return CareerInsightHistoryResponse(
        success=True,
        message="Career insight history retrieved successfully.",
        total=len(items),
        data=items,
    )


@router.get(
    "/latest",
    response_model=CareerInsightAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the latest career insight analysis for the authenticated user",
)
def get_latest_career_insight(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> CareerInsightAnalysisResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    data = career_insights_service.get_latest(db=db, user_uuid=user_uuid)
    if not data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No career insight analysis found for this user.",
        )
    return CareerInsightAnalysisResponse(
        success=True,
        message="Latest career insight analysis retrieved successfully.",
        cached=True,
        data=data,
    )


@router.post(
    "/analyze",
    response_model=CareerInsightAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate or retrieve cached AI career insights, readiness, and path recommendations",
)
def analyze_career_insights(
    payload: CareerInsightAnalyzeRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> CareerInsightAnalysisResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db=db, user_uuid=user_uuid)
    try:
        data, cached = career_insights_service.analyze(
            db=db, user_uuid=user_uuid, request=payload
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return CareerInsightAnalysisResponse(
        success=True,
        message="Career insight analysis retrieved from cache."
        if cached
        else "Career insight analysis generated successfully.",
        cached=cached,
        data=data,
    )


@router.post(
    "/compare",
    response_model=CareerComparisonResponse,
    status_code=status.HTTP_200_OK,
    summary="Compare multiple career paths side-by-side against the candidate's profile",
)
def compare_career_paths(
    payload: CareerComparisonRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> CareerComparisonResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    try:
        data = career_insights_service.compare_roles(
            db=db,
            user_uuid=user_uuid,
            roles=payload.roles,
            resume_id=payload.resume_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return CareerComparisonResponse(
        success=True,
        message="Career paths compared successfully.",
        data=data,
    )


@router.get(
    "/{analysis_id}",
    response_model=CareerInsightAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a specific career insight analysis by ID",
)
def get_career_insight_by_id(
    analysis_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> CareerInsightAnalysisResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(analysis_id, "analysis_id")
    try:
        data = career_insights_service.get_by_id(
            db=db, user_uuid=user_uuid, analysis_id=parsed_id
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return CareerInsightAnalysisResponse(
        success=True,
        message="Career insight analysis retrieved successfully.",
        cached=True,
        data=data,
    )


@router.post(
    "/{analysis_id}/regenerate",
    response_model=CareerInsightAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Force regenerate a career insight analysis",
)
def regenerate_career_insight(
    analysis_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> CareerInsightAnalysisResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(analysis_id, "analysis_id")
    try:
        data = career_insights_service.regenerate(
            db=db, user_uuid=user_uuid, analysis_id=parsed_id
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return CareerInsightAnalysisResponse(
        success=True,
        message="Career insight analysis regenerated successfully.",
        cached=False,
        data=data,
    )


@router.delete(
    "/{analysis_id}",
    response_model=CareerInsightDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a career insight analysis",
)
def delete_career_insight(
    analysis_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> CareerInsightDeleteResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(analysis_id, "analysis_id")
    try:
        deleted_id = career_insights_service.delete_analysis(
            db=db, user_uuid=user_uuid, analysis_id=parsed_id
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return CareerInsightDeleteResponse(
        success=True,
        message="Career insight analysis deleted successfully.",
        deleted_id=deleted_id,
    )
