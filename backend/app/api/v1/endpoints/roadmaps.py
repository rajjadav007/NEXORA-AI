"""
Personalized Roadmaps API Endpoints
Phase 7 | Feature 41: Personalized Skill Development Roadmap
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
from app.models.roadmap import Roadmap, RoadmapItem
from app.schemas.roadmap import (
    RoadmapGenerateRequest,
    RoadmapItemResponse,
    RoadmapItemStatusUpdateRequest,
    RoadmapListItem,
    RoadmapListResponse,
    RoadmapPreferencesUpdateRequest,
    RoadmapProgressResponse,
    RoadmapResponse,
)
from app.services.roadmap import RoadmapPrerequisiteError, roadmap_service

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
    "/generate",
    response_model=RoadmapResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate or retrieve a personalized skill development roadmap",
    description="Reuses resume data, job requirements, and Feature #40 skill gap analysis with LangChain/Ollama.",
)
def generate_roadmap(
    payload: RoadmapGenerateRequest,
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> RoadmapResponse:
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
        result = roadmap_service.generate_and_save(
            db=db,
            user_uuid=user_uuid,
            resume=resume,
            jd=jd,
            skill_gap_analysis_id=payload.skill_gap_analysis_id,
            daily_hours=payload.daily_hours,
            total_duration_weeks=payload.total_duration_weeks,
            current_skill_level=payload.current_skill_level,
            preferred_learning_method=payload.preferred_learning_method,
            career_goal=payload.career_goal,
            regenerate=payload.regenerate,
            use_ai=payload.use_ai,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except RoadmapPrerequisiteError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": str(exc),
                "missing_prerequisites": exc.missing_items,
            },
        )

    return RoadmapResponse(
        success=True,
        message=(
            "Personalized roadmap retrieved from cache."
            if result.cached
            else "Personalized roadmap generated and saved successfully."
        ),
        data=result,
    )


@router.get(
    "",
    response_model=RoadmapListResponse,
    status_code=status.HTTP_200_OK,
    summary="List saved learning roadmaps for the authenticated user",
)
def list_roadmaps(
    resume_id: Optional[str] = Query(None),
    job_description_id: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> RoadmapListResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)

    query = (
        select(Roadmap)
        .where(Roadmap.user_id == user_uuid)
        .order_by(Roadmap.updated_at.desc())
    )
    if resume_id:
        query = query.where(Roadmap.resume_id == _parse_uuid(resume_id, "resume_id"))
    if job_description_id:
        query = query.where(
            Roadmap.job_description_id == _parse_uuid(job_description_id, "job_description_id")
        )

    records = db.execute(query).scalars().all()
    items: List[RoadmapListItem] = []
    for rec in records:
        resume = db.execute(select(Resume).where(Resume.id == rec.resume_id)).scalar_one_or_none()
        jd = db.execute(select(JobDescription).where(JobDescription.id == rec.job_description_id)).scalar_one_or_none()
        rm_items = db.execute(
            select(RoadmapItem).where(RoadmapItem.roadmap_id == rec.id)
        ).scalars().all()
        total = len(rm_items)
        comp = sum(1 for it in rm_items if it.status == "completed")
        pct = round((comp / total) * 100.0, 1) if total > 0 else 0.0
        items.append(
            RoadmapListItem(
                id=str(rec.id),
                resume_id=str(rec.resume_id),
                job_description_id=str(rec.job_description_id),
                skill_gap_analysis_id=str(rec.skill_gap_analysis_id),
                resume_filename=resume.original_filename if resume else None,
                job_title=jd.job_title if jd else None,
                company_name=jd.company_name if jd else None,
                title=rec.title,
                career_goal=rec.career_goal,
                current_skill_level=rec.current_skill_level,  # type: ignore[arg-type]
                preferred_learning_method=rec.preferred_learning_method,  # type: ignore[arg-type]
                daily_hours=round(float(rec.daily_hours), 1),
                total_duration_weeks=rec.total_duration_weeks,
                estimated_total_hours=round(float(rec.estimated_total_hours), 1),
                status=rec.status,  # type: ignore[arg-type]
                completion_percentage=pct,
                version_number=rec.version_number,
                created_at=rec.created_at,
                updated_at=rec.updated_at,
            )
        )

    return RoadmapListResponse(
        success=True,
        message="Roadmaps retrieved successfully.",
        data=items,
        total=len(items),
    )


@router.get(
    "/{roadmap_id}",
    response_model=RoadmapResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve full roadmap details by ID",
)
def get_roadmap(
    roadmap_id: str,
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> RoadmapResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(roadmap_id, "roadmap_id")

    try:
        result = roadmap_service.get_by_id(db=db, roadmap_id=parsed_id, user_uuid=user_uuid)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Roadmap not found: {roadmap_id}",
        )

    return RoadmapResponse(
        success=True,
        message="Roadmap retrieved successfully.",
        data=result,
    )


@router.get(
    "/{roadmap_id}/progress",
    response_model=RoadmapProgressResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve roadmap progress and upcoming tasks",
)
def get_roadmap_progress(
    roadmap_id: str,
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> RoadmapProgressResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(roadmap_id, "roadmap_id")

    try:
        progress = roadmap_service.get_progress(db=db, roadmap_id=parsed_id, user_uuid=user_uuid)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not progress:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Roadmap not found: {roadmap_id}",
        )

    return RoadmapProgressResponse(
        success=True,
        message="Roadmap progress retrieved successfully.",
        data=progress,
    )


@router.patch(
    "/{roadmap_id}/items/{item_id}",
    response_model=RoadmapItemResponse,
    status_code=status.HTTP_200_OK,
    summary="Update completion status of a roadmap task, exercise, or project",
)
def update_roadmap_item_status(
    roadmap_id: str,
    item_id: str,
    payload: RoadmapItemStatusUpdateRequest,
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> RoadmapItemResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    rm_uuid = _parse_uuid(roadmap_id, "roadmap_id")
    it_uuid = _parse_uuid(item_id, "item_id")

    try:
        updated = roadmap_service.update_item_status(
            db=db,
            roadmap_id=rm_uuid,
            item_id=it_uuid,
            user_uuid=user_uuid,
            new_status=payload.status,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Roadmap or roadmap item not found.",
        )

    item_schema, progress = updated
    return RoadmapItemResponse(
        success=True,
        message="Roadmap item status updated successfully.",
        data=item_schema,
        progress=progress,
    )


@router.patch(
    "/{roadmap_id}/preferences",
    response_model=RoadmapResponse,
    status_code=status.HTTP_200_OK,
    summary="Update learning preferences and optionally regenerate roadmap",
)
def update_roadmap_preferences(
    roadmap_id: str,
    payload: RoadmapPreferencesUpdateRequest,
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> RoadmapResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(roadmap_id, "roadmap_id")

    try:
        result = roadmap_service.update_preferences_or_regenerate(
            db=db,
            roadmap_id=parsed_id,
            user_uuid=user_uuid,
            daily_hours=payload.daily_hours,
            total_duration_weeks=payload.total_duration_weeks,
            current_skill_level=payload.current_skill_level,
            preferred_learning_method=payload.preferred_learning_method,
            career_goal=payload.career_goal,
            regenerate=payload.regenerate,
            use_ai=payload.use_ai,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except RoadmapPrerequisiteError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": str(exc), "missing_prerequisites": exc.missing_items},
        )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Roadmap not found: {roadmap_id}",
        )

    return RoadmapResponse(
        success=True,
        message="Roadmap preferences updated successfully.",
        data=result,
    )


@router.post(
    "/{roadmap_id}/regenerate",
    response_model=RoadmapResponse,
    status_code=status.HTTP_200_OK,
    summary="Regenerate an existing roadmap",
)
def regenerate_roadmap(
    roadmap_id: str,
    use_ai: bool = Query(True),
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> RoadmapResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(roadmap_id, "roadmap_id")

    try:
        result = roadmap_service.update_preferences_or_regenerate(
            db=db,
            roadmap_id=parsed_id,
            user_uuid=user_uuid,
            regenerate=True,
            use_ai=use_ai,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except RoadmapPrerequisiteError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": str(exc), "missing_prerequisites": exc.missing_items},
        )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Roadmap not found: {roadmap_id}",
        )

    return RoadmapResponse(
        success=True,
        message="Roadmap regenerated successfully.",
        data=result,
    )


@router.delete(
    "/{roadmap_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a saved roadmap",
)
def delete_roadmap(
    roadmap_id: str,
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_id = _parse_uuid(roadmap_id, "roadmap_id")

    try:
        deleted = roadmap_service.delete_roadmap(db=db, roadmap_id=parsed_id, user_uuid=user_uuid)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Roadmap not found: {roadmap_id}",
        )

    return {"success": True, "message": "Roadmap deleted successfully."}
