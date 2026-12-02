"""
AI-Powered Job Application Tracking & Management Service
Phase 7 | Feature 46: CRUD, Status History, Pipeline, Interviews, Reminders, Analytics & AI Insights.
"""

import logging
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job_application import (
    ApplicationInterview,
    ApplicationReminder,
    ApplicationStatusHistory,
    JobApplication,
)
from app.models.job_description import JobDescription
from app.models.job_description_report import JobDescriptionReport
from app.models.job_match import JobMatch
from app.models.job_role_analysis import JobRoleAnalysis
from app.models.mock_interview import InterviewSession
from app.models.resume import Resume
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.schemas.job_application import (
    AIApplicationInsightsOutput,
    ApplicationAnalyticsData,
    ApplicationDashboardStats,
    ApplicationDocumentSchema,
    ApplicationInterviewCreateRequest,
    ApplicationInterviewItem,
    ApplicationInterviewUpdateRequest,
    ApplicationReminderCreateRequest,
    ApplicationReminderItem,
    ApplicationReminderUpdateRequest,
    ApplicationStatusHistoryItem,
    ApplicationStatusUpdateRequest,
    JobApplicationCreateRequest,
    JobApplicationDetail,
    JobApplicationSummary,
    JobApplicationUpdateRequest,
)
from app.services.job_application.ai_insights import ApplicationInsightsAIEngine
from app.services.roadmap.service import _run_async_safely

logger = logging.getLogger(__name__)

_SUBMITTED_STATUSES = {
    "applied",
    "under_review",
    "shortlisted",
    "assessment",
    "interview_scheduled",
    "interview_completed",
    "offer_received",
    "rejected",
    "withdrawn",
}
_PENDING_STATUSES = {
    "interested",
    "preparing",
    "applied",
    "under_review",
    "shortlisted",
    "assessment",
}
_INTERVIEW_REACHED_STATUSES = {
    "interview_scheduled",
    "interview_completed",
    "offer_received",
}
_RESPONSE_STATUSES = {
    "under_review",
    "shortlisted",
    "assessment",
    "interview_scheduled",
    "interview_completed",
    "offer_received",
    "rejected",
}


class DuplicateApplicationError(ValueError):
    """Raised when a duplicate job application is detected and allow_duplicate is False."""


def _parse_optional_uuid(raw: Optional[str], field_name: str) -> Optional[uuid.UUID]:
    if not raw or not str(raw).strip():
        return None
    try:
        return uuid.UUID(str(raw).strip())
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} format.") from exc


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class JobApplicationService:
    """Manages job applications, status history, interviews, reminders, analytics, and AI insights."""

    def __init__(self, ai_engine: Optional[ApplicationInsightsAIEngine] = None):
        self.ai_engine = ai_engine or ApplicationInsightsAIEngine()

    def _get_owned_application(
        self, db: Session, app_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[JobApplication]:
        rec = db.execute(
            select(JobApplication).where(JobApplication.id == app_id)
        ).scalar_one_or_none()
        if not rec:
            return None
        if rec.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this job application.")
        return rec

    def _get_latest_match_score(
        self, db: Session, user_uuid: uuid.UUID, job_description_id: Optional[uuid.UUID]
    ) -> Optional[float]:
        if not job_description_id:
            return None
        match = db.execute(
            select(JobMatch)
            .where(
                JobMatch.user_id == user_uuid,
                JobMatch.job_description_id == job_description_id,
            )
            .order_by(JobMatch.updated_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        return round(float(match.overall_match_score), 1) if match else None

    def _to_summary(self, db: Session, app: JobApplication) -> JobApplicationSummary:
        interviews = list(app.interviews or [])
        reminders = list(app.reminders or [])
        pending_rem = sum(1 for r in reminders if not r.is_completed)
        return JobApplicationSummary(
            id=str(app.id),
            job_description_id=str(app.job_description_id) if app.job_description_id else None,
            resume_id=str(app.resume_id) if app.resume_id else None,
            job_title=app.job_title,
            company_name=app.company_name,
            job_category=app.job_category,
            location=app.location,
            employment_type=app.employment_type,
            application_url=app.application_url,
            source_type=app.source_type,  # type: ignore[arg-type]
            status=app.status,  # type: ignore[arg-type]
            applied_at=app.applied_at,
            deadline_at=app.deadline_at,
            recruiter_name=app.recruiter_name,
            recruiter_email=app.recruiter_email,
            interview_count=len(interviews),
            pending_reminders_count=pending_rem,
            match_score=self._get_latest_match_score(db, app.user_id, app.job_description_id),
            created_at=app.created_at,
            updated_at=app.updated_at,
        )

    def _to_interview_item(self, iv: ApplicationInterview) -> ApplicationInterviewItem:
        return ApplicationInterviewItem(
            id=str(iv.id),
            application_id=str(iv.application_id),
            interview_date=iv.interview_date,
            interview_time=iv.interview_time,
            interview_type=iv.interview_type,
            interview_round=iv.interview_round,
            location_or_url=iv.location_or_url,
            notes=iv.notes,
            result=iv.result,  # type: ignore[arg-type]
            mock_interview_session_id=(
                str(iv.mock_interview_session_id) if iv.mock_interview_session_id else None
            ),
            created_at=iv.created_at,
            updated_at=iv.updated_at,
        )

    def _to_reminder_item(
        self, rem: ApplicationReminder, app: Optional[JobApplication] = None
    ) -> ApplicationReminderItem:
        now = datetime.now(timezone.utc)
        due = _ensure_utc(rem.due_at)
        is_overdue = bool((not rem.is_completed) and due is not None and due < now)
        return ApplicationReminderItem(
            id=str(rem.id),
            application_id=str(rem.application_id),
            company_name=app.company_name if app else None,
            job_title=app.job_title if app else None,
            reminder_type=rem.reminder_type,  # type: ignore[arg-type]
            title=rem.title,
            due_at=rem.due_at,
            is_completed=bool(rem.is_completed),
            completed_at=rem.completed_at,
            is_overdue=is_overdue,
            notes=rem.notes,
            created_at=rem.created_at,
        )

    def _build_integrated_intelligence(
        self, db: Session, app: JobApplication, user_uuid: uuid.UUID
    ) -> Dict[str, Any]:
        intel: Dict[str, Any] = {
            "job_report": None,
            "job_match": None,
            "skill_gap": None,
            "mock_interviews": [],
        }

        if app.job_description_id:
            # Feature #38 Job Description Report
            jd_rep = db.execute(
                select(JobDescriptionReport).where(
                    JobDescriptionReport.job_description_id == app.job_description_id
                )
            ).scalar_one_or_none()
            if jd_rep:
                payload = jd_rep.report_payload or {}
                intel["job_report"] = {
                    "id": str(jd_rep.id),
                    "version_number": jd_rep.version_number,
                    "executive_summary": payload.get("executive_summary") or payload.get("role_summary"),
                    "generated_at": jd_rep.generated_at.isoformat() if jd_rep.generated_at else None,
                }

            # Feature #39 Resume-to-Job Match
            match_q = select(JobMatch).where(
                JobMatch.user_id == user_uuid,
                JobMatch.job_description_id == app.job_description_id,
            )
            if app.resume_id:
                match_q = match_q.where(JobMatch.resume_id == app.resume_id)
            match = db.execute(
                match_q.order_by(JobMatch.updated_at.desc()).limit(1)
            ).scalar_one_or_none()
            if match:
                intel["job_match"] = {
                    "id": str(match.id),
                    "overall_match_score": round(float(match.overall_match_score), 1),
                    "matched_count": len(match.matched_requirements or []),
                    "missing_count": len(match.missing_requirements or []),
                    "missing_requirements": (match.missing_requirements or [])[:5],
                }

            # Feature #40 Skill Gap Analysis
            gap = db.execute(
                select(SkillGapAnalysis)
                .where(
                    SkillGapAnalysis.user_id == user_uuid,
                    SkillGapAnalysis.job_description_id == app.job_description_id,
                )
                .order_by(SkillGapAnalysis.updated_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if gap:
                gap_items = list(
                    db.execute(
                        select(SkillGapItem)
                        .where(SkillGapItem.analysis_id == gap.id)
                        .limit(8)
                    ).scalars().all()
                )
                intel["skill_gap"] = {
                    "id": str(gap.id),
                    "skill_coverage_percentage": round(float(gap.skill_coverage_percentage or 0.0), 1),
                    "missing_skills": [
                        g.skill_name
                        for g in gap_items
                        if (g.comparison_status or "").lower() in ("missing", "partial")
                    ][:6],
                }

        # Feature #45 Mock Interviews (matching job or recent)
        mock_q = select(InterviewSession).where(InterviewSession.user_id == user_uuid)
        if app.job_description_id:
            job_mocks = list(
                db.execute(
                    mock_q.where(InterviewSession.job_description_id == app.job_description_id)
                    .order_by(InterviewSession.created_at.desc())
                    .limit(5)
                ).scalars().all()
            )
        else:
            job_mocks = []
        if not job_mocks:
            job_mocks = list(
                db.execute(
                    select(InterviewSession)
                    .where(InterviewSession.user_id == user_uuid)
                    .order_by(InterviewSession.created_at.desc())
                    .limit(3)
                ).scalars().all()
            )
        intel["mock_interviews"] = [
            {
                "id": str(m.id),
                "interview_type": m.interview_type,
                "difficulty": m.difficulty,
                "status": m.status,
                "overall_score": round(float(m.overall_score or 0.0), 1),
                "target_role": m.target_role,
                "started_at": m.started_at.isoformat() if m.started_at else None,
            }
            for m in job_mocks
        ]

        return intel

    def _to_detail(self, db: Session, app: JobApplication) -> JobApplicationDetail:
        summary = self._to_summary(db, app)
        docs = []
        for d in app.documents or []:
            try:
                docs.append(ApplicationDocumentSchema.model_validate(d))
            except Exception:
                continue

        return JobApplicationDetail(
            **summary.model_dump(),
            recruiter_phone=app.recruiter_phone,
            notes=app.notes,
            documents=docs,
            status_history=[
                ApplicationStatusHistoryItem(
                    id=str(h.id),
                    from_status=h.from_status,
                    to_status=h.to_status,
                    note=h.note,
                    changed_at=h.changed_at,
                )
                for h in (app.status_history or [])
            ],
            interviews=[self._to_interview_item(iv) for iv in (app.interviews or [])],
            reminders=[self._to_reminder_item(r, app) for r in (app.reminders or [])],
            integrated_intelligence=self._build_integrated_intelligence(db, app, app.user_id),
        )

    def get_context(self, db: Session, user_uuid: uuid.UUID) -> Dict[str, Any]:
        jobs = list(
            db.execute(
                select(JobDescription)
                .where(JobDescription.user_id == user_uuid)
                .order_by(JobDescription.updated_at.desc())
                .limit(50)
            ).scalars().all()
        )
        resumes = list(
            db.execute(
                select(Resume)
                .where(Resume.user_id == user_uuid)
                .order_by(Resume.created_at.desc())
                .limit(20)
            ).scalars().all()
        )
        mock_sessions = list(
            db.execute(
                select(InterviewSession)
                .where(InterviewSession.user_id == user_uuid)
                .order_by(InterviewSession.created_at.desc())
                .limit(10)
            ).scalars().all()
        )
        reminders = self.list_reminders(db=db, user_uuid=user_uuid, pending_only=True)

        return {
            "nexora_jobs": [
                {
                    "id": str(j.id),
                    "job_title": j.job_title,
                    "company_name": j.company_name,
                    "location": j.location,
                    "employment_type": j.employment_type,
                    "source_url": j.source_url,
                }
                for j in jobs
            ],
            "resumes": [
                {
                    "id": str(r.id),
                    "original_filename": r.original_filename,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in resumes
            ],
            "mock_interviews": [
                {
                    "id": str(m.id),
                    "interview_type": m.interview_type,
                    "target_role": m.target_role,
                    "status": m.status,
                    "overall_score": round(float(m.overall_score or 0.0), 1),
                }
                for m in mock_sessions
            ],
            "pending_reminders": [r.model_dump() for r in reminders],
        }

    def _compute_dashboard_stats(self, apps: List[JobApplication]) -> ApplicationDashboardStats:
        total = len(apps)
        active = sum(1 for a in apps if a.status not in ("rejected", "withdrawn"))
        offers = sum(1 for a in apps if a.status == "offer_received")
        rejected = sum(1 for a in apps if a.status == "rejected")
        pending = sum(1 for a in apps if a.status in _PENDING_STATUSES)
        submitted = sum(1 for a in apps if a.status in _SUBMITTED_STATUSES)
        interviews_sched = sum(
            1
            for a in apps
            if a.status == "interview_scheduled"
            or any(iv.result == "pending" for iv in (a.interviews or []))
        )
        success_rate = round((offers / submitted) * 100.0, 1) if submitted > 0 else 0.0

        return ApplicationDashboardStats(
            total_applications=total,
            active_applications=active,
            interviews_scheduled=interviews_sched,
            offers_received=offers,
            rejected_applications=rejected,
            pending_applications=pending,
            submitted_applications=submitted,
            application_success_rate=success_rate,
        )

    def list_applications(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        search: Optional[str] = None,
        company: Optional[str] = None,
        role: Optional[str] = None,
        status_filter: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> Tuple[List[JobApplicationSummary], ApplicationDashboardStats]:
        all_apps = list(
            db.execute(
                select(JobApplication)
                .where(JobApplication.user_id == user_uuid)
                .order_by(JobApplication.created_at.desc())
            ).scalars().all()
        )
        dashboard = self._compute_dashboard_stats(all_apps)

        filtered = all_apps
        if search and search.strip():
            q = search.strip().lower()
            filtered = [
                a
                for a in filtered
                if q in (a.job_title or "").lower()
                or q in (a.company_name or "").lower()
                or q in (a.location or "").lower()
                or q in (a.notes or "").lower()
            ]
        if company and company.strip():
            c = company.strip().lower()
            filtered = [a for a in filtered if c in (a.company_name or "").lower()]
        if role and role.strip():
            r = role.strip().lower()
            filtered = [a for a in filtered if r in (a.job_title or "").lower()]
        if status_filter and status_filter.strip():
            sf = status_filter.strip().lower()
            filtered = [a for a in filtered if a.status == sf]

        if date_from and date_from.strip():
            try:
                df = datetime.fromisoformat(date_from.strip()).date()
                filtered = [
                    a
                    for a in filtered
                    if (a.applied_at or a.created_at).date() >= df
                ]
            except ValueError:
                pass
        if date_to and date_to.strip():
            try:
                dt = datetime.fromisoformat(date_to.strip()).date()
                filtered = [
                    a
                    for a in filtered
                    if (a.applied_at or a.created_at).date() <= dt
                ]
            except ValueError:
                pass

        reverse = sort_order.lower() != "asc"
        if sort_by == "applied_at":
            filtered.sort(
                key=lambda a: _ensure_utc(a.applied_at or a.created_at) or datetime.min.replace(tzinfo=timezone.utc),
                reverse=reverse,
            )
        elif sort_by == "updated_at":
            filtered.sort(
                key=lambda a: _ensure_utc(a.updated_at) or datetime.min.replace(tzinfo=timezone.utc),
                reverse=reverse,
            )
        else:
            filtered.sort(
                key=lambda a: _ensure_utc(a.created_at) or datetime.min.replace(tzinfo=timezone.utc),
                reverse=reverse,
            )

        return [self._to_summary(db, a) for a in filtered], dashboard

    def create_application(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: JobApplicationCreateRequest,
    ) -> JobApplicationDetail:
        job_uuid = _parse_optional_uuid(payload.job_description_id, "job_description_id")
        res_uuid = _parse_optional_uuid(payload.resume_id, "resume_id")

        if res_uuid is not None:
            res = db.execute(select(Resume).where(Resume.id == res_uuid)).scalar_one_or_none()
            if not res:
                raise LookupError(f"Resume not found: {payload.resume_id}")
            if res.user_id and res.user_id != user_uuid:
                raise PermissionError("You do not have permission to access this resume.")

        source_type = "manual"
        job_title = (payload.job_title or "").strip()
        company_name = (payload.company_name or "").strip()
        location = (payload.location or "").strip() or None
        employment_type = (payload.employment_type or "").strip() or None
        application_url = (payload.application_url or "").strip() or None
        job_category = (payload.job_category or "Engineering").strip()

        if job_uuid is not None:
            jd = db.execute(
                select(JobDescription).where(JobDescription.id == job_uuid)
            ).scalar_one_or_none()
            if not jd:
                raise LookupError(f"Job description not found: {payload.job_description_id}")
            if jd.user_id and jd.user_id != user_uuid:
                raise PermissionError("You do not have permission to access this job description.")

            if not payload.allow_duplicate:
                existing = db.execute(
                    select(JobApplication).where(
                        JobApplication.user_id == user_uuid,
                        JobApplication.job_description_id == job_uuid,
                    )
                ).scalar_one_or_none()
                if existing:
                    raise DuplicateApplicationError(
                        "An application for this Nexora job listing already exists."
                    )

            source_type = "nexora_job"
            job_title = job_title or jd.job_title
            company_name = company_name or jd.company_name
            location = location or jd.location
            employment_type = employment_type or jd.employment_type
            application_url = application_url or jd.source_url
            role_analysis = db.execute(
                select(JobRoleAnalysis).where(JobRoleAnalysis.job_description_id == job_uuid)
            ).scalar_one_or_none()
            if role_analysis and role_analysis.category and payload.job_category == "Engineering":
                job_category = role_analysis.category
        else:
            if not job_title or not company_name:
                raise ValueError("job_title and company_name are required for manual job applications.")
            if not payload.allow_duplicate:
                existing_manual = list(
                    db.execute(
                        select(JobApplication).where(JobApplication.user_id == user_uuid)
                    ).scalars().all()
                )
                for ex in existing_manual:
                    if (
                        ex.company_name.strip().lower() == company_name.lower()
                        and ex.job_title.strip().lower() == job_title.lower()
                    ):
                        raise DuplicateApplicationError(
                            f"An application for '{job_title}' at '{company_name}' already exists."
                        )

        applied_at = payload.applied_at
        if payload.status == "applied" and applied_at is None:
            applied_at = datetime.now(timezone.utc)

        app = JobApplication(
            user_id=user_uuid,
            job_description_id=job_uuid,
            resume_id=res_uuid,
            job_title=job_title,
            company_name=company_name,
            job_category=job_category,
            location=location,
            employment_type=employment_type,
            application_url=application_url,
            source_type=source_type,
            status=payload.status,
            applied_at=applied_at,
            deadline_at=payload.deadline_at,
            recruiter_name=(payload.recruiter_name or "").strip() or None,
            recruiter_email=(payload.recruiter_email or "").strip() or None,
            recruiter_phone=(payload.recruiter_phone or "").strip() or None,
            notes=payload.notes,
            documents=[d.model_dump() for d in (payload.documents or [])],
        )
        db.add(app)
        db.flush()

        hist = ApplicationStatusHistory(
            application_id=app.id,
            user_id=user_uuid,
            from_status=None,
            to_status=app.status,
            note="Application created.",
        )
        db.add(hist)
        db.commit()
        db.refresh(app)
        return self._to_detail(db, app)

    def get_application(
        self, db: Session, app_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[JobApplicationDetail]:
        app = self._get_owned_application(db, app_id, user_uuid)
        if not app:
            return None
        return self._to_detail(db, app)

    def update_application(
        self,
        db: Session,
        app_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: JobApplicationUpdateRequest,
    ) -> JobApplicationDetail:
        app = self._get_owned_application(db, app_id, user_uuid)
        if not app:
            raise LookupError(f"Job application not found: {app_id}")

        if payload.resume_id is not None:
            if payload.resume_id.strip() == "":
                app.resume_id = None
            else:
                res_uuid = _parse_optional_uuid(payload.resume_id, "resume_id")
                res = db.execute(select(Resume).where(Resume.id == res_uuid)).scalar_one_or_none()
                if not res:
                    raise LookupError(f"Resume not found: {payload.resume_id}")
                if res.user_id and res.user_id != user_uuid:
                    raise PermissionError("You do not have permission to access this resume.")
                app.resume_id = res_uuid

        for field in (
            "job_title",
            "company_name",
            "job_category",
            "location",
            "employment_type",
            "application_url",
            "applied_at",
            "deadline_at",
            "recruiter_name",
            "recruiter_email",
            "recruiter_phone",
            "notes",
        ):
            val = getattr(payload, field)
            if val is not None:
                setattr(app, field, val)

        if payload.documents is not None:
            app.documents = [d.model_dump() for d in payload.documents]

        db.commit()
        db.refresh(app)
        return self._to_detail(db, app)

    def update_status(
        self,
        db: Session,
        app_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: ApplicationStatusUpdateRequest,
    ) -> JobApplicationDetail:
        app = self._get_owned_application(db, app_id, user_uuid)
        if not app:
            raise LookupError(f"Job application not found: {app_id}")

        old_status = app.status
        app.status = payload.status
        if payload.applied_at is not None:
            app.applied_at = payload.applied_at
        elif payload.status == "applied" and app.applied_at is None:
            app.applied_at = datetime.now(timezone.utc)

        if old_status != payload.status or payload.note:
            hist = ApplicationStatusHistory(
                application_id=app.id,
                user_id=user_uuid,
                from_status=old_status,
                to_status=payload.status,
                note=payload.note or f"Status updated from {old_status} to {payload.status}.",
            )
            db.add(hist)

        db.commit()
        db.refresh(app)
        return self._to_detail(db, app)

    def delete_application(
        self, db: Session, app_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> bool:
        app = self._get_owned_application(db, app_id, user_uuid)
        if not app:
            return False
        db.delete(app)
        db.commit()
        return True

    # -----------------------------------------------------------------------
    # INTERVIEW MANAGEMENT
    # -----------------------------------------------------------------------

    def add_interview(
        self,
        db: Session,
        app_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: ApplicationInterviewCreateRequest,
    ) -> ApplicationInterviewItem:
        app = self._get_owned_application(db, app_id, user_uuid)
        if not app:
            raise LookupError(f"Job application not found: {app_id}")

        mock_uuid = _parse_optional_uuid(
            payload.mock_interview_session_id, "mock_interview_session_id"
        )
        if mock_uuid is not None:
            mock = db.execute(
                select(InterviewSession).where(InterviewSession.id == mock_uuid)
            ).scalar_one_or_none()
            if not mock:
                raise LookupError(f"Mock interview session not found: {payload.mock_interview_session_id}")
            if mock.user_id != user_uuid:
                raise PermissionError("You do not have permission to link this mock interview.")

        iv = ApplicationInterview(
            application_id=app.id,
            user_id=user_uuid,
            mock_interview_session_id=mock_uuid,
            interview_date=payload.interview_date.strip(),
            interview_time=(payload.interview_time or "").strip() or None,
            interview_type=payload.interview_type.strip(),
            interview_round=payload.interview_round.strip(),
            location_or_url=(payload.location_or_url or "").strip() or None,
            notes=payload.notes,
            result=payload.result,
        )
        db.add(iv)
        db.commit()
        db.refresh(iv)
        return self._to_interview_item(iv)

    def update_interview(
        self,
        db: Session,
        app_id: uuid.UUID,
        interview_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: ApplicationInterviewUpdateRequest,
    ) -> ApplicationInterviewItem:
        app = self._get_owned_application(db, app_id, user_uuid)
        if not app:
            raise LookupError(f"Job application not found: {app_id}")

        iv = db.execute(
            select(ApplicationInterview).where(
                ApplicationInterview.id == interview_id,
                ApplicationInterview.application_id == app.id,
            )
        ).scalar_one_or_none()
        if not iv:
            raise LookupError(f"Interview record not found: {interview_id}")

        for field in (
            "interview_date",
            "interview_time",
            "interview_type",
            "interview_round",
            "location_or_url",
            "notes",
            "result",
        ):
            val = getattr(payload, field)
            if val is not None:
                setattr(iv, field, val)

        if payload.mock_interview_session_id is not None:
            iv.mock_interview_session_id = _parse_optional_uuid(
                payload.mock_interview_session_id, "mock_interview_session_id"
            )

        db.commit()
        db.refresh(iv)
        return self._to_interview_item(iv)

    def delete_interview(
        self,
        db: Session,
        app_id: uuid.UUID,
        interview_id: uuid.UUID,
        user_uuid: uuid.UUID,
    ) -> bool:
        app = self._get_owned_application(db, app_id, user_uuid)
        if not app:
            raise LookupError(f"Job application not found: {app_id}")
        iv = db.execute(
            select(ApplicationInterview).where(
                ApplicationInterview.id == interview_id,
                ApplicationInterview.application_id == app.id,
            )
        ).scalar_one_or_none()
        if not iv:
            return False
        db.delete(iv)
        db.commit()
        return True

    # -----------------------------------------------------------------------
    # REMINDERS & FOLLOW-UPS
    # -----------------------------------------------------------------------

    def list_reminders(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        pending_only: bool = False,
    ) -> List[ApplicationReminderItem]:
        q = (
            select(ApplicationReminder, JobApplication)
            .join(JobApplication, ApplicationReminder.application_id == JobApplication.id)
            .where(ApplicationReminder.user_id == user_uuid)
        )
        if pending_only:
            q = q.where(ApplicationReminder.is_completed.is_(False))
        rows = db.execute(q.order_by(ApplicationReminder.due_at.asc())).all()
        return [self._to_reminder_item(rem, app) for rem, app in rows]

    def add_reminder(
        self,
        db: Session,
        app_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: ApplicationReminderCreateRequest,
    ) -> ApplicationReminderItem:
        app = self._get_owned_application(db, app_id, user_uuid)
        if not app:
            raise LookupError(f"Job application not found: {app_id}")

        rem = ApplicationReminder(
            application_id=app.id,
            user_id=user_uuid,
            reminder_type=payload.reminder_type,
            title=payload.title.strip(),
            due_at=payload.due_at,
            notes=payload.notes,
        )
        db.add(rem)
        db.commit()
        db.refresh(rem)
        return self._to_reminder_item(rem, app)

    def update_reminder(
        self,
        db: Session,
        reminder_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: ApplicationReminderUpdateRequest,
    ) -> ApplicationReminderItem:
        rem = db.execute(
            select(ApplicationReminder).where(ApplicationReminder.id == reminder_id)
        ).scalar_one_or_none()
        if not rem:
            raise LookupError(f"Reminder not found: {reminder_id}")
        if rem.user_id != user_uuid:
            raise PermissionError("You do not have permission to modify this reminder.")

        for field in ("reminder_type", "title", "due_at", "notes"):
            val = getattr(payload, field)
            if val is not None:
                setattr(rem, field, val)
        if payload.is_completed is not None:
            rem.is_completed = payload.is_completed
            rem.completed_at = datetime.now(timezone.utc) if payload.is_completed else None

        db.commit()
        db.refresh(rem)
        app = db.execute(
            select(JobApplication).where(JobApplication.id == rem.application_id)
        ).scalar_one_or_none()
        return self._to_reminder_item(rem, app)

    def delete_reminder(
        self, db: Session, reminder_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> bool:
        rem = db.execute(
            select(ApplicationReminder).where(ApplicationReminder.id == reminder_id)
        ).scalar_one_or_none()
        if not rem:
            return False
        if rem.user_id != user_uuid:
            raise PermissionError("You do not have permission to delete this reminder.")
        db.delete(rem)
        db.commit()
        return True

    # -----------------------------------------------------------------------
    # ANALYTICS & AI INSIGHTS
    # -----------------------------------------------------------------------

    def get_analytics(self, db: Session, user_uuid: uuid.UUID) -> ApplicationAnalyticsData:
        apps = list(
            db.execute(
                select(JobApplication).where(JobApplication.user_id == user_uuid)
            ).scalars().all()
        )
        dashboard = self._compute_dashboard_stats(apps)

        by_status: Dict[str, int] = defaultdict(int)
        by_company_map: Dict[str, int] = defaultdict(int)
        by_category_map: Dict[str, int] = defaultdict(int)
        monthly_map: Dict[str, int] = defaultdict(int)

        interview_reached = 0
        responded = 0

        for a in apps:
            by_status[a.status] += 1
            by_company_map[a.company_name] += 1
            by_category_map[a.job_category or "Engineering"] += 1
            dt = a.applied_at or a.created_at
            if dt:
                monthly_map[dt.strftime("%Y-%m")] += 1

            history_statuses = {h.to_status for h in (a.status_history or [])}
            all_seen = history_statuses | {a.status}
            if (all_seen & _INTERVIEW_REACHED_STATUSES) or len(a.interviews or []) > 0:
                interview_reached += 1
            if all_seen & _RESPONSE_STATUSES:
                responded += 1

        submitted = dashboard.submitted_applications
        interview_conv = round((interview_reached / submitted) * 100.0, 1) if submitted > 0 else 0.0
        offer_conv = round((dashboard.offers_received / submitted) * 100.0, 1) if submitted > 0 else 0.0
        response_rate = round((responded / submitted) * 100.0, 1) if submitted > 0 else 0.0

        by_company = [
            {"company_name": k, "count": v}
            for k, v in sorted(by_company_map.items(), key=lambda x: (-x[1], x[0]))[:15]
        ]
        by_category = [
            {"category": k, "count": v}
            for k, v in sorted(by_category_map.items(), key=lambda x: (-x[1], x[0]))
        ]
        monthly_trends = [
            {"month": k, "count": v}
            for k, v in sorted(monthly_map.items())
        ]

        methodology = {
            "submitted_applications": "Count of applications beyond 'interested' and 'preparing' stages.",
            "interview_conversion_rate": "(Applications reaching interview_scheduled/completed/offer or with scheduled interviews) / submitted_applications * 100.",
            "offer_conversion_rate": "(Applications with status 'offer_received') / submitted_applications * 100.",
            "response_rate": "(Applications reaching under_review, shortlisted, assessment, interview, offer, or rejected) / submitted_applications * 100.",
        }

        return ApplicationAnalyticsData(
            dashboard=dashboard,
            by_status=dict(by_status),
            by_company=by_company,
            by_category=by_category,
            monthly_trends=monthly_trends,
            interview_conversion_rate=interview_conv,
            offer_conversion_rate=offer_conv,
            response_rate=response_rate,
            methodology=methodology,
        )

    def generate_ai_insights(
        self, db: Session, user_uuid: uuid.UUID
    ) -> AIApplicationInsightsOutput:
        analytics = self.get_analytics(db, user_uuid)
        apps = list(
            db.execute(
                select(JobApplication)
                .where(JobApplication.user_id == user_uuid)
                .order_by(JobApplication.updated_at.desc())
                .limit(25)
            ).scalars().all()
        )
        reminders = self.list_reminders(db, user_uuid, pending_only=True)
        gaps = list(
            db.execute(
                select(SkillGapItem)
                .join(SkillGapAnalysis, SkillGapItem.analysis_id == SkillGapAnalysis.id)
                .where(
                    SkillGapAnalysis.user_id == user_uuid,
                    SkillGapItem.comparison_status.in_(["Missing", "Partial", "missing", "partial"]),
                )
                .limit(10)
            ).scalars().all()
        )
        mocks = list(
            db.execute(
                select(InterviewSession)
                .where(InterviewSession.user_id == user_uuid, InterviewSession.status == "completed")
                .order_by(InterviewSession.completed_at.desc())
                .limit(5)
            ).scalars().all()
        )

        d = analytics.dashboard
        metrics_summary = (
            f"Total: {d.total_applications}, Active: {d.active_applications}, "
            f"Submitted: {d.submitted_applications}, Interviews Scheduled: {d.interviews_scheduled}, "
            f"Offers: {d.offers_received}, Rejected: {d.rejected_applications}, "
            f"Response Rate: {analytics.response_rate}%, Interview Conversion: {analytics.interview_conversion_rate}%, "
            f"Offer Conversion: {analytics.offer_conversion_rate}%"
        )
        apps_summary = (
            "\n".join(
                f"- {a.job_title} at {a.company_name} | Status: {a.status} | Updated: {a.updated_at.strftime('%Y-%m-%d')}"
                for a in apps
            )
            or "No applications recorded yet."
        )
        rem_summary = (
            "\n".join(
                f"- [{r.reminder_type}] {r.title} for {r.company_name} (Due: {r.due_at.strftime('%Y-%m-%d %H:%M')}, Overdue: {r.is_overdue})"
                for r in reminders[:10]
            )
            or "No pending reminders."
        )
        ctx_summary = (
            f"Skill Gaps: {', '.join(g.skill_name for g in gaps) or 'None recorded'}\n"
            f"Recent Mock Interviews: "
            + (
                ", ".join(f"{m.interview_type} ({m.overall_score}/100)" for m in mocks)
                or "None completed yet"
            )
        )

        return _run_async_safely(
            self.ai_engine.generate_insights(
                metrics_summary=metrics_summary,
                applications_summary=apps_summary,
                reminders_summary=rem_summary,
                career_context_summary=ctx_summary,
            )
        )


job_application_service = JobApplicationService()
