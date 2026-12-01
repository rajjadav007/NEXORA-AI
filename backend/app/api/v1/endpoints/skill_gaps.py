"""
Skill Gaps API Endpoints
Phase 7 | Feature 40: Detailed Skill Gap Identification
"""

import logging
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.endpoints.job_descriptions import (
    _ensure_user_exists,
    _get_owned_job_description,
    _require_user_uuid,
)
from app.core.security import verify_resume_access
from app.database.session import get_db
from app.models.job_description import JobDescription
from app.models.resume import Resume
from app.models.skill_gap import SkillGapAnalysis
from app.schemas.skill_gap import (
    SkillGapAnalysisResponse,
    SkillGapAnalyzeRequest,
    SkillGapListItem,
    SkillGapListResponse,
    SkillGapSummarySchema,
)
from app.services.skill_gap import SkillGapPrerequisiteError, skill_gap_service

logger = logging.getLogger(__name__)

router = APIRouter()


def _parse_uuid(raw_id: str, label: str = "identifier") -> uuid.UUID:
    if not raw_id or ".." in raw_id or "/" in raw_id or "\\" in raw_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label}.",
        )
    try:
        return uuid.UUID(str(raw_id).strip())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} format.",
        )


@router.post(
    "/analyze",
    response_model=SkillGapAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze detailed skill gaps between a resume and job description",
    description="Reuses Feature #38 report, Feature #39 match results, resume skills/experience, and LangChain/Ollama recommendations.",
)
def analyze_skill_gaps(
    payload: SkillGapAnalyzeRequest,
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> SkillGapAnalysisResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)

    resume = verify_resume_access(
        resume_id=payload.resume_id,
        db=db,
        user_id=str(user_uuid),
        x_user_id=str(user_uuid),
        allow_staging=False,
    )
    jd = _get_owned_job_description(
        db=db,
        job_description_id=payload.job_description_id,
        user_uuid=user_uuid,
    )

    try:
        result = skill_gap_service.analyze_and_save(
            db=db,
            user_uuid=user_uuid,
            resume=resume,
            jd=jd,
            match_result_id=payload.match_result_id,
            regenerate=payload.regenerate,
            use_ai=payload.use_ai,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except SkillGapPrerequisiteError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": str(exc),
                "missing_prerequisites": exc.missing_items,
            },
        )

    return SkillGapAnalysisResponse(
        success=True,
        message=(
            "Skill gap analysis retrieved from cache."
            if result.cached
            else "Skill gap analysis completed and saved successfully."
        ),
        data=result,
    )


@router.get(
    "",
    response_model=SkillGapListResponse,
    status_code=status.HTTP_200_OK,
    summary="List saved skill gap analyses for the authenticated user",
)
def list_skill_gap_analyses(
    resume_id: Optional[str] = Query(None),
    job_description_id: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> SkillGapListResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)

    query = (
        select(SkillGapAnalysis)
        .where(SkillGapAnalysis.user_id == user_uuid)
        .order_by(SkillGapAnalysis.updated_at.desc())
    )
    if resume_id:
        query = query.where(SkillGapAnalysis.resume_id == _parse_uuid(resume_id, "resume_id"))
    if job_description_id:
        query = query.where(
            SkillGapAnalysis.job_description_id == _parse_uuid(job_description_id, "job_description_id")
        )

    records = db.execute(query).scalars().all()
    items: List[SkillGapListItem] = []
    for rec in records:
        resume = db.execute(select(Resume).where(Resume.id == rec.resume_id)).scalar_one_or_none()
        jd = db.execute(select(JobDescription).where(JobDescription.id == rec.job_description_id)).scalar_one_or_none()
        items.append(
            SkillGapListItem(
                id=str(rec.id),
                resume_id=str(rec.resume_id),
                job_description_id=str(rec.job_description_id),
                match_result_id=str(rec.match_result_id),
                resume_filename=resume.original_filename if resume else None,
                job_title=jd.job_title if jd else None,
                company_name=jd.company_name if jd else None,
                skill_coverage_percentage=round(float(rec.skill_coverage_percentage or 0.0), 1),
                summary=SkillGapSummarySchema(**(rec.summary or {})),
                analysis_version=rec.analysis_version,
                version_number=rec.version_number,
                created_at=rec.created_at,
                updated_at=rec.updated_at,
            )
        )

    return SkillGapListResponse(
        success=True,
        message="Skill gap analyses retrieved successfully.",
        data=items,
        total=len(items),
    )


@router.get(
    "/job/{job_id}",
    response_model=SkillGapAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve the latest skill gap analysis for a job description",
)
def get_skill_gap_by_job(
    job_id: str,
    resume_id: Optional[str] = Query(None, description="Optional resume UUID filter"),
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> SkillGapAnalysisResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    job_uuid = _parse_uuid(job_id, "job_id")
    _get_owned_job_description(db=db, job_description_id=str(job_uuid), user_uuid=user_uuid)

    resume_uuid = _parse_uuid(resume_id, "resume_id") if resume_id else None
    result = skill_gap_service.get_by_job_id(
        db=db,
        job_id=job_uuid,
        user_uuid=user_uuid,
        resume_id=resume_uuid,
    )
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill gap analysis not found for job: {job_id}",
        )

    return SkillGapAnalysisResponse(
        success=True,
        message="Skill gap analysis retrieved successfully.",
        data=result,
    )


@router.get(
    "/{analysis_id}",
    response_model=SkillGapAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a persisted skill gap analysis by ID",
)
def get_skill_gap_analysis(
    analysis_id: str,
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> SkillGapAnalysisResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(analysis_id, "analysis_id")

    try:
        result = skill_gap_service.get_by_id(db=db, analysis_id=parsed_id, user_uuid=user_uuid)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill gap analysis not found: {analysis_id}",
        )

    return SkillGapAnalysisResponse(
        success=True,
        message="Skill gap analysis retrieved successfully.",
        data=result,
    )


@router.post(
    "/{analysis_id}/regenerate",
    response_model=SkillGapAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Regenerate an existing skill gap analysis",
)
def regenerate_skill_gap_analysis(
    analysis_id: str,
    use_ai: bool = Query(True, description="Allow Ollama semantic interpretation for unmatched skills"),
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> SkillGapAnalysisResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(analysis_id, "analysis_id")

    try:
        result = skill_gap_service.regenerate_by_id(
            db=db,
            analysis_id=parsed_id,
            user_uuid=user_uuid,
            use_ai=use_ai,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except SkillGapPrerequisiteError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": str(exc),
                "missing_prerequisites": exc.missing_items,
            },
        )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill gap analysis not found: {analysis_id}",
        )

    return SkillGapAnalysisResponse(
        success=True,
        message="Skill gap analysis regenerated successfully.",
        data=result,
    )
