"""
AI Career Insights & Personalized Career Recommendations Service
Phase 7 | Feature 48: Context Integration, Transparent Readiness Scoring,
Career Path Matching, Job Market Observations, Roadmap Integration & AI Synthesis.
"""

import hashlib
import json
import logging
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.career_insight import CareerInsightAnalysis
from app.models.certifications import Achievement, Certification
from app.models.education import Education
from app.models.experience import Experience
from app.models.job_application import JobApplication
from app.models.job_description import JobDescription
from app.models.job_description_report import JobDescriptionReport
from app.models.job_match import JobMatch
from app.models.job_role_analysis import JobRoleAnalysis
from app.models.learning_progress import LearningGoal, LearningStudyLog, LearningTaskProgress
from app.models.mock_interview import InterviewSession
from app.models.notification import NotificationPreference
from app.models.personal_information import ResumePersonalInformation
from app.models.project import Project
from app.models.resume import Resume
from app.models.roadmap import Roadmap, RoadmapItem
from app.models.skill_assessment import SkillAssessment, SkillAssessmentAttempt
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.models.skills import ResumeSkill
from app.schemas.career_insight import (
    CareerComparisonData,
    CareerComparisonItem,
    CareerContextSummaryData,
    CareerInsightAnalysisData,
    CareerInsightAnalyzeRequest,
    CareerInsightsAIStructuredOutput,
    CareerInsightSummaryItem,
    CareerPathRecommendation,
    CareerReadinessOut,
    JobMarketInsightsOut,
    MarketRoleCount,
    MarketSkillDemand,
    ReadinessCategoryScore,
    RoadmapActionItem,
    RoadmapRecommendationsOut,
)
from app.services.career_insights.ai_engine import CareerInsightsAIEngine
from app.services.career_insights.role_profiles import (
    SUPPORTED_CAREER_ROLES,
    get_role_profile,
)
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)
from app.services.roadmap.service import _run_async_safely

logger = logging.getLogger(__name__)


READINESS_WEIGHTS: Dict[str, Tuple[str, float]] = {
    "technical_skills": ("Technical Skills", 0.25),
    "education": ("Education", 0.10),
    "relevant_experience": ("Relevant Experience", 0.15),
    "project_portfolio": ("Project Portfolio", 0.15),
    "assessment_performance": ("Assessment Performance", 0.15),
    "interview_performance": ("Interview Performance", 0.10),
    "job_alignment": ("Job Requirement Alignment", 0.10),
}


def _norm(value: Optional[str]) -> str:
    return (value or "").strip().lower()


def _parse_optional_uuid(raw: Optional[str], field_name: str) -> Optional[uuid.UUID]:
    if not raw or not str(raw).strip():
        return None
    try:
        return uuid.UUID(str(raw).strip())
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} format.") from exc


def _extract_job_skills(job: JobDescription) -> List[str]:
    skills: List[str] = []
    for raw in (job.mandatory_skills or []) + (job.preferred_skills or []):
        if isinstance(raw, str) and raw.strip():
            skills.append(raw.strip())
        elif isinstance(raw, dict):
            name = raw.get("skill") or raw.get("name") or raw.get("canonical_name")
            if name and str(name).strip():
                skills.append(str(name).strip())
    return skills


class CareerInsightsService:
    """Orchestrates Feature #48 Career Intelligence across all candidate data sources."""

    def __init__(self, ai_engine: Optional[CareerInsightsAIEngine] = None):
        self.ai_engine = ai_engine or CareerInsightsAIEngine()

    # ------------------------------------------------------------------
    # Context Gathering (Features #1-#47)
    # ------------------------------------------------------------------

    def _gather_candidate_context(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        resume_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        resumes = list(
            db.execute(
                select(Resume)
                .where(Resume.user_id == user_uuid)
                .order_by(Resume.created_at.desc())
            )
            .scalars()
            .all()
        )
        primary_resume: Optional[Resume] = None
        if resume_id:
            primary_resume = next((r for r in resumes if r.id == resume_id), None)
            if not primary_resume:
                raise LookupError("Resume not found or access denied.")
        elif resumes:
            primary_resume = resumes[0]

        resume_ids = [r.id for r in resumes]
        target_resume_id = primary_resume.id if primary_resume else None

        personal_info: Optional[ResumePersonalInformation] = None
        skills: List[ResumeSkill] = []
        educations: List[Education] = []
        experiences: List[Experience] = []
        projects: List[Project] = []
        certifications: List[Certification] = []
        achievements: List[Achievement] = []

        if target_resume_id:
            personal_info = db.execute(
                select(ResumePersonalInformation).where(
                    ResumePersonalInformation.resume_id == target_resume_id
                )
            ).scalar_one_or_none()
            skills = list(
                db.execute(
                    select(ResumeSkill).where(ResumeSkill.resume_id == target_resume_id)
                )
                .scalars()
                .all()
            )
            educations = list(
                db.execute(select(Education).where(Education.resume_id == target_resume_id))
                .scalars()
                .all()
            )
            experiences = list(
                db.execute(select(Experience).where(Experience.resume_id == target_resume_id))
                .scalars()
                .all()
            )
            projects = list(
                db.execute(select(Project).where(Project.resume_id == target_resume_id))
                .scalars()
                .all()
            )
            certifications = list(
                db.execute(
                    select(Certification).where(Certification.resume_id == target_resume_id)
                )
                .scalars()
                .all()
            )
            achievements = list(
                db.execute(
                    select(Achievement).where(Achievement.resume_id == target_resume_id)
                )
                .scalars()
                .all()
            )

        jobs = list(
            db.execute(
                select(JobDescription)
                .where(
                    or_(
                        JobDescription.user_id == user_uuid,
                        JobDescription.user_id.is_(None),
                    )
                )
                .order_by(JobDescription.created_at.desc())
            )
            .scalars()
            .all()
        )
        job_ids = [j.id for j in jobs]
        role_analyses: Dict[uuid.UUID, JobRoleAnalysis] = {}
        jd_reports: Dict[uuid.UUID, JobDescriptionReport] = {}
        if job_ids:
            for ra in (
                db.execute(
                    select(JobRoleAnalysis).where(JobRoleAnalysis.job_description_id.in_(job_ids))
                )
                .scalars()
                .all()
            ):
                role_analyses[ra.job_description_id] = ra
            for rep in (
                db.execute(
                    select(JobDescriptionReport).where(
                        JobDescriptionReport.job_description_id.in_(job_ids)
                    )
                )
                .scalars()
                .all()
            ):
                jd_reports[rep.job_description_id] = rep

        job_matches = list(
            db.execute(
                select(JobMatch).where(
                    or_(
                        JobMatch.user_id == user_uuid,
                        JobMatch.resume_id.in_(resume_ids) if resume_ids else False,
                    )
                )
            )
            .scalars()
            .all()
        )

        skill_gap_analyses = list(
            db.execute(
                select(SkillGapAnalysis).where(
                    or_(
                        SkillGapAnalysis.user_id == user_uuid,
                        SkillGapAnalysis.resume_id.in_(resume_ids) if resume_ids else False,
                    )
                )
            )
            .scalars()
            .all()
        )
        gap_ids = [g.id for g in skill_gap_analyses]
        skill_gap_items: List[SkillGapItem] = []
        if gap_ids:
            skill_gap_items = list(
                db.execute(select(SkillGapItem).where(SkillGapItem.analysis_id.in_(gap_ids)))
                .scalars()
                .all()
            )

        roadmaps = list(
            db.execute(
                select(Roadmap)
                .where(
                    or_(
                        Roadmap.user_id == user_uuid,
                        Roadmap.resume_id.in_(resume_ids) if resume_ids else False,
                    )
                )
                .order_by(Roadmap.created_at.desc())
            )
            .scalars()
            .all()
        )
        roadmap_ids = [rm.id for rm in roadmaps]
        roadmap_items: List[RoadmapItem] = []
        if roadmap_ids:
            roadmap_items = list(
                db.execute(select(RoadmapItem).where(RoadmapItem.roadmap_id.in_(roadmap_ids)))
                .scalars()
                .all()
            )

        task_progress = list(
            db.execute(select(LearningTaskProgress).where(LearningTaskProgress.user_id == user_uuid))
            .scalars()
            .all()
        )
        study_logs = list(
            db.execute(select(LearningStudyLog).where(LearningStudyLog.user_id == user_uuid))
            .scalars()
            .all()
        )
        learning_goals = list(
            db.execute(select(LearningGoal).where(LearningGoal.user_id == user_uuid))
            .scalars()
            .all()
        )

        assessments = list(
            db.execute(select(SkillAssessment).where(SkillAssessment.user_id == user_uuid))
            .scalars()
            .all()
        )
        attempts = list(
            db.execute(
                select(SkillAssessmentAttempt).where(SkillAssessmentAttempt.user_id == user_uuid)
            )
            .scalars()
            .all()
        )

        interviews = list(
            db.execute(select(InterviewSession).where(InterviewSession.user_id == user_uuid))
            .scalars()
            .all()
        )

        applications = list(
            db.execute(select(JobApplication).where(JobApplication.user_id == user_uuid))
            .scalars()
            .all()
        )

        notification_pref = db.execute(
            select(NotificationPreference).where(NotificationPreference.user_id == user_uuid)
        ).scalar_one_or_none()

        tech_skills = [s for s in skills if _norm(s.skill_type) != "soft"]
        soft_skills = [s for s in skills if _norm(s.skill_type) == "soft"]

        skill_set = {_norm(s.canonical_name) for s in skills if s.canonical_name}
        for proj in projects:
            for t in proj.technologies or []:
                if isinstance(t, str) and t.strip():
                    skill_set.add(_norm(t))
        for exp in experiences:
            for t in exp.technologies or []:
                if isinstance(t, str) and t.strip():
                    skill_set.add(_norm(t))

        career_prefs: Dict[str, Any] = {}
        if roadmaps:
            latest_rm = roadmaps[0]
            career_prefs.update(
                {
                    "career_goal": latest_rm.career_goal,
                    "skill_level": latest_rm.current_skill_level,
                    "learning_method": latest_rm.preferred_learning_method,
                    "daily_hours": latest_rm.daily_hours,
                }
            )
        if learning_goals:
            lg = learning_goals[0]
            career_prefs["daily_target_hours"] = getattr(lg, "daily_target_hours", None)
            career_prefs["weekly_target_hours"] = getattr(lg, "weekly_target_hours", None)
        if notification_pref:
            career_prefs["career_updates_enabled"] = notification_pref.career_updates_enabled
            career_prefs["reminder_frequency"] = notification_pref.reminder_frequency

        return {
            "resumes": resumes,
            "primary_resume": primary_resume,
            "personal_info": personal_info,
            "skills": skills,
            "tech_skills": tech_skills,
            "soft_skills": soft_skills,
            "skill_set": skill_set,
            "educations": educations,
            "experiences": experiences,
            "projects": projects,
            "certifications": certifications,
            "achievements": achievements,
            "jobs": jobs,
            "role_analyses": role_analyses,
            "jd_reports": jd_reports,
            "job_matches": job_matches,
            "skill_gap_analyses": skill_gap_analyses,
            "skill_gap_items": skill_gap_items,
            "roadmaps": roadmaps,
            "roadmap_items": roadmap_items,
            "task_progress": task_progress,
            "study_logs": study_logs,
            "learning_goals": learning_goals,
            "assessments": assessments,
            "attempts": attempts,
            "interviews": interviews,
            "applications": applications,
            "notification_pref": notification_pref,
            "career_prefs": career_prefs,
        }

    def get_context_summary(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        resume_id: Optional[str] = None,
    ) -> CareerContextSummaryData:
        parsed_resume_id = _parse_optional_uuid(resume_id, "resume_id")
        ctx = self._gather_candidate_context(db, user_uuid, parsed_resume_id)
        completed_attempts = [
            a for a in ctx["attempts"] if a.submitted_at is not None or _norm(a.status) in {"submitted", "completed", "evaluated"}
        ]
        completed_interviews = [
            i for i in ctx["interviews"] if _norm(i.status) == "completed"
        ]
        return CareerContextSummaryData(
            has_resume=bool(ctx["primary_resume"]),
            resumes=[
                {
                    "id": str(r.id),
                    "filename": r.original_filename,
                    "status": r.processing_status,
                }
                for r in ctx["resumes"]
            ],
            primary_resume_id=str(ctx["primary_resume"].id) if ctx["primary_resume"] else None,
            candidate_name=ctx["personal_info"].full_name if ctx["personal_info"] else None,
            technical_skills_count=len(ctx["tech_skills"]),
            soft_skills_count=len(ctx["soft_skills"]),
            education_count=len(ctx["educations"]),
            experience_count=len(ctx["experiences"]),
            projects_count=len(ctx["projects"]),
            certifications_count=len(ctx["certifications"]),
            job_descriptions_count=len(ctx["jobs"]),
            job_matches_count=len(ctx["job_matches"]),
            skill_gaps_count=len(ctx["skill_gap_items"]),
            roadmaps_count=len(ctx["roadmaps"]),
            assessments_completed=len(completed_attempts),
            interviews_completed=len(completed_interviews),
            applications_count=len(ctx["applications"]),
            career_preferences=ctx["career_prefs"],
            supported_roles=list(SUPPORTED_CAREER_ROLES),
        )

    # ------------------------------------------------------------------
    # Deterministic, Explainable Readiness Scoring
    # ------------------------------------------------------------------

    def _compute_readiness(self, ctx: Dict[str, Any]) -> CareerReadinessOut:
        tech_skills = ctx["tech_skills"]
        soft_skills = ctx["soft_skills"]
        educations = ctx["educations"]
        experiences = ctx["experiences"]
        projects = ctx["projects"]
        certifications = ctx["certifications"]
        achievements = ctx["achievements"]
        attempts = [
            a
            for a in ctx["attempts"]
            if a.submitted_at is not None or _norm(a.status) in {"submitted", "completed", "evaluated"}
        ]
        interviews = [i for i in ctx["interviews"] if _norm(i.status) == "completed"]
        job_matches = ctx["job_matches"]
        skill_gap_items = ctx["skill_gap_items"]

        categories: List[ReadinessCategoryScore] = []
        strengths: List[str] = []
        weaknesses: List[str] = []
        improvements: List[str] = []

        # 1. Technical Skills (25%)
        tech_count = len(tech_skills)
        avg_conf = (
            sum(float(s.confidence_score or 0.0) for s in tech_skills) / tech_count
            if tech_count
            else 0.0
        )
        tech_score = min(100.0, round((min(tech_count, 12) / 12.0) * 80.0 + avg_conf * 20.0, 1))
        if tech_count == 0:
            tech_score = 0.0
        categories.append(
            ReadinessCategoryScore(
                category="technical_skills",
                label=READINESS_WEIGHTS["technical_skills"][0],
                score=tech_score,
                weight=READINESS_WEIGHTS["technical_skills"][1],
                weighted_contribution=round(tech_score * READINESS_WEIGHTS["technical_skills"][1], 2),
                evidence={
                    "technical_skills_count": tech_count,
                    "soft_skills_count": len(soft_skills),
                    "avg_confidence": round(avg_conf, 2),
                },
                explanation=f"{tech_count} normalized technical skills (avg confidence {round(avg_conf * 100)}%) evaluated against a 12-skill breadth benchmark.",
            )
        )
        if tech_score >= 70:
            strengths.append(f"Strong technical skill base with {tech_count} verified skills.")
        else:
            weaknesses.append(f"Limited technical skill coverage ({tech_count} skills recorded).")
            improvements.append("Add and verify core role-specific technical skills in your resume.")

        # 2. Education (10%)
        edu_count = len(educations)
        edu_score = 0.0
        if edu_count > 0:
            best_level = 60.0
            for e in educations:
                lvl = _norm(e.degree_level or e.normalized_degree or e.degree)
                if any(k in lvl for k in ("phd", "doctor")):
                    best_level = max(best_level, 98.0)
                elif any(k in lvl for k in ("master", "postgraduate", "m.tech", "msc", "ms")):
                    best_level = max(best_level, 92.0)
                elif any(k in lvl for k in ("bachelor", "undergraduate", "b.tech", "bsc", "bs", "be")):
                    best_level = max(best_level, 82.0)
                else:
                    best_level = max(best_level, 70.0)
                if e.coursework or e.honors:
                    best_level = min(100.0, best_level + 6.0)
            edu_score = round(best_level, 1)
        categories.append(
            ReadinessCategoryScore(
                category="education",
                label=READINESS_WEIGHTS["education"][0],
                score=edu_score,
                weight=READINESS_WEIGHTS["education"][1],
                weighted_contribution=round(edu_score * READINESS_WEIGHTS["education"][1], 2),
                evidence={"education_entries": edu_count},
                explanation=f"{edu_count} education record(s) found; scored by degree level, coursework, and honors." if edu_count else "No education records found in parsed resume.",
            )
        )
        if edu_score == 0:
            weaknesses.append("Missing education history in candidate profile.")
            improvements.append("Add academic qualifications and relevant coursework.")

        # 3. Relevant Experience (15%)
        total_months = sum(int(e.duration_months or 0) for e in experiences)
        if experiences and total_months == 0:
            total_months = len(experiences) * 6
        impact_count = sum(
            len(e.measurable_impact or []) + len(e.technical_contributions or [])
            for e in experiences
        )
        exp_score = 0.0
        if experiences:
            exp_score = min(
                100.0,
                round(min(total_months / 24.0, 1.0) * 70.0 + min(impact_count / 6.0, 1.0) * 30.0, 1),
            )
        categories.append(
            ReadinessCategoryScore(
                category="relevant_experience",
                label=READINESS_WEIGHTS["relevant_experience"][0],
                score=exp_score,
                weight=READINESS_WEIGHTS["relevant_experience"][1],
                weighted_contribution=round(exp_score * READINESS_WEIGHTS["relevant_experience"][1], 2),
                evidence={
                    "experience_entries": len(experiences),
                    "total_months": total_months,
                    "impact_bullets": impact_count,
                },
                explanation=f"{len(experiences)} role(s) totaling ~{total_months} months with {impact_count} quantified/technical impact points.",
            )
        )
        if exp_score >= 65:
            strengths.append(f"Practical work/internship experience ({len(experiences)} role(s), ~{total_months} months).")
        else:
            weaknesses.append("Limited documented work or internship experience.")
            improvements.append("Highlight internships, freelance work, or quantified impact in experience bullets.")

        # 4. Project Portfolio (15%)
        proj_count = len(projects)
        detailed_projs = sum(
            1 for p in projects if (p.technologies and (p.problem_statement or p.proposed_solution))
        )
        cert_bonus = min(15.0, (len(certifications) + len(achievements)) * 5.0)
        proj_score = 0.0
        if proj_count > 0 or cert_bonus > 0:
            proj_score = min(
                100.0,
                round((min(proj_count, 4) / 4.0) * 60.0 + (min(detailed_projs, 3) / 3.0) * 25.0 + cert_bonus, 1),
            )
        categories.append(
            ReadinessCategoryScore(
                category="project_portfolio",
                label=READINESS_WEIGHTS["project_portfolio"][0],
                score=proj_score,
                weight=READINESS_WEIGHTS["project_portfolio"][1],
                weighted_contribution=round(proj_score * READINESS_WEIGHTS["project_portfolio"][1], 2),
                evidence={
                    "projects_count": proj_count,
                    "detailed_projects": detailed_projs,
                    "certifications_count": len(certifications),
                    "achievements_count": len(achievements),
                },
                explanation=f"{proj_count} project(s) ({detailed_projs} with full problem/solution/tech stack) and {len(certifications)} certification(s).",
            )
        )
        if proj_score >= 65:
            strengths.append(f"Solid project portfolio with {proj_count} documented project(s).")
        else:
            weaknesses.append("Project portfolio needs deeper technical documentation or more end-to-end builds.")
            improvements.append("Build and document 2-3 end-to-end AI/software projects with measurable outcomes.")

        # 5. Assessment Performance (15%)
        if attempts:
            avg_assess = sum(float(a.percentage or 0.0) for a in attempts) / len(attempts)
            assess_score = round(min(100.0, avg_assess), 1)
            assess_expl = f"Average score {assess_score}% across {len(attempts)} completed skill assessment(s)."
        else:
            assess_score = 0.0
            assess_expl = "No completed skill assessments yet (Feature #44)."
            weaknesses.append("No verified skill assessment attempts on record.")
            improvements.append("Complete skill assessments to validate proficiency objectively.")
        categories.append(
            ReadinessCategoryScore(
                category="assessment_performance",
                label=READINESS_WEIGHTS["assessment_performance"][0],
                score=assess_score,
                weight=READINESS_WEIGHTS["assessment_performance"][1],
                weighted_contribution=round(assess_score * READINESS_WEIGHTS["assessment_performance"][1], 2),
                evidence={"completed_attempts": len(attempts), "average_percentage": assess_score},
                explanation=assess_expl,
            )
        )
        if attempts and assess_score >= 70:
            strengths.append(f"Verified skill proficiency ({assess_score}% avg across {len(attempts)} assessment(s)).")

        # 6. Interview Performance (10%)
        if interviews:
            avg_int = sum(float(i.overall_score or 0.0) for i in interviews) / len(interviews)
            int_score = round(min(100.0, avg_int), 1)
            int_expl = f"Average score {int_score}% across {len(interviews)} completed mock interview(s)."
        else:
            int_score = 0.0
            int_expl = "No completed mock interviews yet (Feature #45)."
            weaknesses.append("No completed mock interview sessions on record.")
            improvements.append("Run technical and role-specific mock interviews to build interview readiness.")
        categories.append(
            ReadinessCategoryScore(
                category="interview_performance",
                label=READINESS_WEIGHTS["interview_performance"][0],
                score=int_score,
                weight=READINESS_WEIGHTS["interview_performance"][1],
                weighted_contribution=round(int_score * READINESS_WEIGHTS["interview_performance"][1], 2),
                evidence={"completed_interviews": len(interviews), "average_score": int_score},
                explanation=int_expl,
            )
        )
        if interviews and int_score >= 70:
            strengths.append(f"Strong mock interview performance ({int_score}% avg).")

        # 7. Job Requirement Alignment (10%)
        if job_matches:
            avg_match = sum(float(m.overall_match_score or 0.0) for m in job_matches) / len(job_matches)
            align_score = round(min(100.0, avg_match), 1)
            align_expl = f"Average {align_score}% match across {len(job_matches)} evaluated job description(s) (Feature #39)."
        elif ctx["jobs"] and ctx["skill_set"]:
            overlaps: List[float] = []
            for job in ctx["jobs"][:10]:
                req_skills = [_norm(s) for s in _extract_job_skills(job)]
                if req_skills:
                    matched = sum(1 for rs in req_skills if rs in ctx["skill_set"])
                    overlaps.append((matched / len(req_skills)) * 100.0)
            align_score = round(sum(overlaps) / len(overlaps), 1) if overlaps else 0.0
            align_expl = f"Direct skill overlap of {align_score}% against {len(overlaps)} available job description(s)."
        else:
            align_score = 0.0
            align_expl = "No job matches or job descriptions evaluated yet."
            improvements.append("Run Resume-to-Job Matching against target roles to measure requirement alignment.")

        categories.append(
            ReadinessCategoryScore(
                category="job_alignment",
                label=READINESS_WEIGHTS["job_alignment"][0],
                score=align_score,
                weight=READINESS_WEIGHTS["job_alignment"][1],
                weighted_contribution=round(align_score * READINESS_WEIGHTS["job_alignment"][1], 2),
                evidence={
                    "job_matches_count": len(job_matches),
                    "skill_gap_items_count": len(skill_gap_items),
                },
                explanation=align_expl,
            )
        )

        overall = round(sum(c.weighted_contribution for c in categories), 1)
        if overall >= 80:
            level = "Interview-Ready"
        elif overall >= 60:
            level = "Competitive"
        elif overall >= 40:
            level = "Developing"
        else:
            level = "Early Foundation"

        methodology = (
            "Weighted deterministic score across 7 database-backed dimensions: "
            "Technical Skills (25%), Relevant Experience (15%), Project Portfolio (15%), "
            "Assessment Performance (15%), Education (10%), Interview Performance (10%), "
            "and Job Requirement Alignment (10%). Missing activity data scores 0 rather than being estimated."
        )

        return CareerReadinessOut(
            overall_score=overall,
            readiness_level=level,
            methodology_summary=methodology,
            categories=categories,
            strengths=strengths[:6],
            weaknesses=weaknesses[:6],
            improvement_opportunities=improvements[:6],
        )

    # ------------------------------------------------------------------
    # Career Path Matching
    # ------------------------------------------------------------------

    def _evaluate_single_role(
        self,
        role_name: str,
        ctx: Dict[str, Any],
        weekly_hours: float,
    ) -> CareerPathRecommendation:
        profile = get_role_profile(role_name)
        candidate_skills = ctx["skill_set"]
        core = profile["core_skills"]
        secondary = profile["secondary_skills"]

        matched_core = [s for s in core if s in candidate_skills]
        matched_sec = [s for s in secondary if s in candidate_skills]
        missing_core = [s for s in core if s not in candidate_skills]
        missing_sec = [s for s in secondary if s not in candidate_skills]

        core_ratio = len(matched_core) / max(len(core), 1)
        sec_ratio = len(matched_sec) / max(len(secondary), 1)

        # Experience & project relevance bonus (up to 15%)
        keywords = profile.get("keywords", [])
        relevant_proj_count = 0
        for p in ctx["projects"]:
            text = f"{p.project_title} {p.domain or ''} {' '.join(p.technologies or [])}".lower()
            if any(k in text or k in matched_core for k in keywords) or any(
                cs in text for cs in matched_core
            ):
                relevant_proj_count += 1
        relevant_exp_count = 0
        for e in ctx["experiences"]:
            text = f"{e.job_title or ''} {' '.join(e.technologies or [])}".lower()
            if any(k in text for k in keywords) or any(cs in text for cs in matched_core):
                relevant_exp_count += 1

        raw_match = core_ratio * 65.0 + sec_ratio * 20.0 + min(10.0, relevant_proj_count * 5.0) + min(5.0, relevant_exp_count * 5.0)
        match_pct = round(min(100.0, raw_match), 1)

        # Count matching DB jobs
        avail_jobs = 0
        for job in ctx["jobs"]:
            ra = ctx["role_analyses"].get(job.id)
            title_blob = f"{job.job_title} {ra.standardized_role if ra else ''}".lower()
            if any(k in title_blob for k in keywords) or profile["role"].lower() in title_blob:
                avail_jobs += 1

        missing_all = missing_core + missing_sec[:3]
        est_hours = len(missing_core) * 12 + len(missing_sec[:3]) * 6
        est_weeks = max(1, round(est_hours / max(weekly_hours, 4.0))) if missing_all else 0

        reasons: List[str] = []
        if matched_core:
            reasons.append(
                f"Matches {len(matched_core)}/{len(core)} core skills ({', '.join(matched_core[:4])})."
            )
        if relevant_proj_count > 0:
            reasons.append(f"{relevant_proj_count} existing project(s) align with {profile['role']} work.")
        if avail_jobs > 0:
            reasons.append(f"{avail_jobs} matching job opening(s) currently tracked in your workspace.")
        if not reasons:
            reasons.append(f"Potential growth track requiring foundational build-up in {', '.join(core[:3])}.")

        return CareerPathRecommendation(
            role=profile["role"],
            match_percentage=match_pct,
            reasons_for_recommendation=reasons,
            relevant_existing_skills=matched_core + matched_sec,
            missing_skills=missing_all,
            required_experience=profile["required_experience"],
            recommended_projects=list(profile["recommended_projects"]),
            suggested_learning_path=list(profile["learning_path"]),
            available_job_count=avail_jobs,
            estimated_learning_weeks=est_weeks,
        )

    def _compute_career_paths(
        self,
        ctx: Dict[str, Any],
        target_role: Optional[str],
        career_goal: Optional[str],
    ) -> List[CareerPathRecommendation]:
        daily_hours = float(ctx["career_prefs"].get("daily_hours") or 2.0)
        weekly_hours = float(ctx["career_prefs"].get("weekly_target_hours") or daily_hours * 5.0)

        roles_to_eval = list(SUPPORTED_CAREER_ROLES)
        for custom in (target_role, career_goal):
            if custom and custom.strip():
                if not any(r.lower() == custom.strip().lower() for r in roles_to_eval):
                    roles_to_eval.append(custom.strip())

        recs = [self._evaluate_single_role(role, ctx, weekly_hours) for role in roles_to_eval]
        recs.sort(key=lambda r: r.match_percentage, reverse=True)
        return recs

    # ------------------------------------------------------------------
    # Job Market Insights (Real DB Data Only)
    # ------------------------------------------------------------------

    def _compute_job_market_insights(self, ctx: Dict[str, Any]) -> JobMarketInsightsOut:
        jobs: List[JobDescription] = ctx["jobs"]
        role_analyses: Dict[uuid.UUID, JobRoleAnalysis] = ctx["role_analyses"]
        total_jobs = len(jobs)

        if total_jobs == 0:
            return JobMarketInsightsOut(
                total_jobs_analyzed=0,
                frequently_requested_skills=[],
                popular_job_roles=[],
                entry_level_opportunities=[],
                internship_opportunities=[],
                common_job_requirements=[],
                skill_demand_trends=[],
                salary_data_available=False,
                salary_observations=[],
                salary_notice="Reliable salary statistics are unavailable because no job descriptions are stored in the database yet.",
                data_observations=["No job descriptions found in database; add or import job descriptions in Job Discovery to populate market observations."],
                ai_market_suggestions=[],
            )

        skill_counter: Counter = Counter()
        role_counter: Counter = Counter()
        req_counter: Counter = Counter()
        entry_level_opps: List[Dict[str, Any]] = []
        internship_opps: List[Dict[str, Any]] = []
        salary_obs: List[str] = []

        for job in jobs:
            for sk in set(_extract_job_skills(job)):
                skill_counter[sk] += 1

            ra = role_analyses.get(job.id)
            role_label = (ra.standardized_role if ra and ra.standardized_role else job.job_title).strip()
            role_counter[role_label] += 1

            for req in (job.requirements or [])[:5]:
                if isinstance(req, str) and req.strip():
                    req_counter[req.strip()] += 1
                elif isinstance(req, dict):
                    txt = req.get("requirement") or req.get("text") or req.get("description")
                    if txt and str(txt).strip():
                        req_counter[str(txt).strip()] += 1

            exp_text = _norm(job.experience_required)
            title_text = _norm(job.job_title)
            emp_text = _norm(job.employment_type)
            seniority = _norm(ra.seniority) if ra else ""

            if "intern" in title_text or "intern" in emp_text or "intern" in seniority:
                internship_opps.append(
                    {
                        "id": str(job.id),
                        "job_title": job.job_title,
                        "company_name": job.company_name,
                        "location": job.location,
                    }
                )
            elif (
                "entry" in seniority
                or "junior" in seniority
                or "junior" in title_text
                or "entry" in title_text
                or "0-" in exp_text
                or "0 to" in exp_text
                or "1 year" in exp_text
                or "fresher" in exp_text
            ):
                entry_level_opps.append(
                    {
                        "id": str(job.id),
                        "job_title": job.job_title,
                        "company_name": job.company_name,
                        "location": job.location,
                    }
                )

            if job.salary_info and str(job.salary_info).strip():
                salary_obs.append(f"{job.job_title} ({job.company_name}): {job.salary_info.strip()}")

        freq_skills = [
            MarketSkillDemand(
                skill=sk,
                job_count=cnt,
                demand_percentage=round((cnt / total_jobs) * 100.0, 1),
                trend_label="High Demand" if (cnt / total_jobs) >= 0.4 else "Moderate Demand",
            )
            for sk, cnt in skill_counter.most_common(12)
        ]
        pop_roles = [
            MarketRoleCount(role=role, job_count=cnt)
            for role, cnt in role_counter.most_common(8)
        ]
        common_reqs = [req for req, _ in req_counter.most_common(6)]

        trends = [
            f"{item.skill} appears in {item.job_count}/{total_jobs} ({item.demand_percentage}%) tracked job descriptions."
            for item in freq_skills[:5]
        ]

        salary_available = len(salary_obs) > 0
        salary_notice = (
            f"Observed salary details in {len(salary_obs)} of {total_jobs} tracked job(s); no synthetic market salary estimates are generated."
            if salary_available
            else "Reliable salary statistics are unavailable in the current job dataset (no salary ranges provided in tracked job descriptions)."
        )

        observations = [
            f"Analyzed {total_jobs} job description(s) stored in Nexora AI.",
            f"Identified {len(entry_level_opps)} entry-level and {len(internship_opps)} internship opportunity(ies).",
        ]
        if pop_roles:
            observations.append(
                f"Most frequent role in tracked postings: {pop_roles[0].role} ({pop_roles[0].job_count} posting(s))."
            )

        return JobMarketInsightsOut(
            total_jobs_analyzed=total_jobs,
            frequently_requested_skills=freq_skills,
            popular_job_roles=pop_roles,
            entry_level_opportunities=entry_level_opps[:8],
            internship_opportunities=internship_opps[:8],
            common_job_requirements=common_reqs,
            skill_demand_trends=trends,
            salary_data_available=salary_available,
            salary_observations=salary_obs[:8],
            salary_notice=salary_notice,
            data_observations=observations,
            ai_market_suggestions=[],
        )

    # ------------------------------------------------------------------
    # Roadmap Integration (Feature #41 Deduplication)
    # ------------------------------------------------------------------

    def _compute_roadmap_recommendations(
        self,
        ctx: Dict[str, Any],
        paths: List[CareerPathRecommendation],
        readiness: CareerReadinessOut,
        market: JobMarketInsightsOut,
        goal_role: Optional[str],
    ) -> RoadmapRecommendationsOut:
        existing_items: List[RoadmapItem] = ctx["roadmap_items"]
        existing_skill_keys = {_norm(item.skill_name) for item in existing_items if item.skill_name}
        existing_title_keys = {_norm(item.title) for item in existing_items if item.title}

        primary_path = None
        if goal_role:
            primary_path = next(
                (p for p in paths if p.role.lower() == goal_role.strip().lower()), None
            )
        if not primary_path and paths:
            primary_path = paths[0]

        dedup_count = 0
        skills_to_learn: List[RoadmapActionItem] = []
        if primary_path:
            for sk in primary_path.missing_skills[:6]:
                if _norm(sk) in existing_skill_keys:
                    dedup_count += 1
                    continue
                skills_to_learn.append(
                    RoadmapActionItem(
                        title=f"Learn {sk}",
                        category="skill",
                        priority="high",
                        reason=f"Missing skill for target role {primary_path.role}.",
                        estimated_hours=10,
                    )
                )

        projects_to_build: List[RoadmapActionItem] = []
        if primary_path:
            for proj in primary_path.recommended_projects[:3]:
                if _norm(proj) in existing_title_keys:
                    dedup_count += 1
                    continue
                projects_to_build.append(
                    RoadmapActionItem(
                        title=proj,
                        category="project",
                        priority="high",
                        reason=f"Demonstrates applied capability for {primary_path.role}.",
                        estimated_hours=16,
                    )
                )

        certs_to_consider: List[RoadmapActionItem] = []
        if len(ctx["certifications"]) < 2:
            role_label = primary_path.role if primary_path else "AI Engineering"
            certs_to_consider.append(
                RoadmapActionItem(
                    title=f"Complete a recognized {role_label} or Cloud/ML certification",
                    category="certification",
                    priority="medium",
                    reason="Adds external validation to complement your project portfolio.",
                    estimated_hours=20,
                )
            )

        assessments_to_complete: List[RoadmapActionItem] = []
        assessed_skills = {_norm(a.skill_name) for a in ctx["assessments"] if a.skill_name}
        candidate_target_skills = (
            (primary_path.relevant_existing_skills[:2] + primary_path.missing_skills[:2])
            if primary_path
            else ["Python", "SQL"]
        )
        for sk in candidate_target_skills:
            if _norm(sk) not in assessed_skills:
                assessments_to_complete.append(
                    RoadmapActionItem(
                        title=f"Take {sk} Skill Assessment",
                        category="assessment",
                        priority="medium",
                        reason="Validates proficiency in Feature #44 and raises Assessment Performance score.",
                        estimated_hours=1,
                    )
                )

        interview_tasks: List[RoadmapActionItem] = []
        completed_interviews = [i for i in ctx["interviews"] if _norm(i.status) == "completed"]
        if len(completed_interviews) < 2:
            role_label = primary_path.role if primary_path else "Target Role"
            interview_tasks.append(
                RoadmapActionItem(
                    title=f"Complete a Technical Mock Interview for {role_label}",
                    category="interview_prep",
                    priority="high",
                    reason="Builds interview readiness and populates Feature #45 feedback.",
                    estimated_hours=1,
                )
            )

        app_targets: List[RoadmapActionItem] = []
        applied_job_ids = {a.job_description_id for a in ctx["applications"] if a.job_description_id}
        for opp in (market.entry_level_opportunities + market.internship_opportunities)[:4]:
            if uuid.UUID(opp["id"]) not in applied_job_ids:
                app_targets.append(
                    RoadmapActionItem(
                        title=f"Review & apply: {opp['job_title']} at {opp['company_name']}",
                        category="application_target",
                        priority="medium",
                        reason="Matches entry-level/internship criteria in tracked job postings.",
                    )
                )

        return RoadmapRecommendationsOut(
            linked_roadmap_count=len(ctx["roadmaps"]),
            deduplicated_existing_count=dedup_count,
            skills_to_learn=skills_to_learn,
            projects_to_build=projects_to_build,
            certifications_to_consider=certs_to_consider,
            assessments_to_complete=assessments_to_complete[:4],
            interview_preparation_tasks=interview_tasks,
            job_application_targets=app_targets[:4],
        )

    # ------------------------------------------------------------------
    # Deterministic Fallback Insights (when Ollama is unavailable)
    # ------------------------------------------------------------------

    def _build_deterministic_insights(
        self,
        ctx: Dict[str, Any],
        readiness: CareerReadinessOut,
        paths: List[CareerPathRecommendation],
        market: JobMarketInsightsOut,
    ) -> Dict[str, Any]:
        top_role = paths[0] if paths else None
        strengths = [
            {
                "title": s,
                "description": s,
                "why_relevant": "Derived directly from verified database records in your profile.",
                "priority": "high",
            }
            for s in readiness.strengths
        ]
        missing = [
            {
                "title": w,
                "description": w,
                "why_relevant": "Identified from deterministic readiness audit across skills, assessments, and interviews.",
                "priority": "high",
            }
            for w in readiness.weaknesses
        ]
        valuable_skills = []
        if top_role:
            for sk in top_role.missing_skills[:4]:
                valuable_skills.append(
                    {
                        "title": f"Develop {sk}",
                        "description": f"Closing the gap in {sk} increases alignment with {top_role.role}.",
                        "why_relevant": f"Required for {top_role.role} (current match {top_role.match_percentage}%).",
                        "priority": "high",
                    }
                )
        entry_opps = [
            {
                "title": f"{o['job_title']} — {o['company_name']}",
                "description": f"Tracked opportunity in {o.get('location') or 'unspecified location'}.",
                "why_relevant": "Identified as entry-level or internship friendly in your job database.",
                "priority": "medium",
            }
            for o in (market.entry_level_opportunities + market.internship_opportunities)[:4]
        ]
        growth_opps = [
            {
                "title": p.role,
                "description": f"{p.match_percentage}% current match; {p.required_experience}",
                "why_relevant": "; ".join(p.reasons_for_recommendation[:2]),
                "priority": "medium",
            }
            for p in paths[:3]
        ]
        portfolio_sugg = [
            {
                "title": proj,
                "description": f"Recommended portfolio project for {top_role.role if top_role else 'AI Engineering'}.",
                "why_relevant": "Addresses missing practical evidence and strengthens Project Portfolio score.",
                "priority": "high",
            }
            for proj in (top_role.recommended_projects[:2] if top_role else [])
        ]
        interview_prep = [
            {
                "title": imp,
                "description": imp,
                "why_relevant": "Improves readiness score and interview confidence.",
                "priority": "medium",
            }
            for imp in readiness.improvement_opportunities[:3]
        ]
        return {
            "executive_summary": (
                f"Overall career readiness is {readiness.overall_score}/100 ({readiness.readiness_level}). "
                f"Top matched role: {top_role.role} ({top_role.match_percentage}% match)."
                if top_role
                else f"Overall career readiness is {readiness.overall_score}/100 ({readiness.readiness_level})."
            ),
            "current_career_strengths": strengths,
            "missing_qualifications": missing,
            "most_valuable_skills_to_develop": valuable_skills,
            "suitable_entry_level_opportunities": entry_opps,
            "career_growth_opportunities": growth_opps,
            "portfolio_improvement_suggestions": portfolio_sugg,
            "interview_preparation_recommendations": interview_prep,
        }

    # ------------------------------------------------------------------
    # Context Hash & Serialization
    # ------------------------------------------------------------------

    def _compute_context_hash(
        self,
        ctx: Dict[str, Any],
        target_role: Optional[str],
        career_goal: Optional[str],
    ) -> str:
        payload = {
            "resume_id": str(ctx["primary_resume"].id) if ctx["primary_resume"] else None,
            "skills": sorted(ctx["skill_set"]),
            "edu_count": len(ctx["educations"]),
            "exp_count": len(ctx["experiences"]),
            "proj_count": len(ctx["projects"]),
            "cert_count": len(ctx["certifications"]),
            "job_ids": sorted(str(j.id) for j in ctx["jobs"]),
            "match_scores": sorted(round(float(m.overall_match_score or 0.0), 1) for m in ctx["job_matches"]),
            "attempt_scores": sorted(round(float(a.percentage or 0.0), 1) for a in ctx["attempts"]),
            "interview_scores": sorted(round(float(i.overall_score or 0.0), 1) for i in ctx["interviews"]),
            "roadmap_items": len(ctx["roadmap_items"]),
            "target_role": _norm(target_role),
            "career_goal": _norm(career_goal),
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()

    def _to_analysis_data(self, rec: CareerInsightAnalysis) -> CareerInsightAnalysisData:
        return CareerInsightAnalysisData(
            id=str(rec.id),
            user_id=str(rec.user_id),
            resume_id=str(rec.resume_id) if rec.resume_id else None,
            target_role=rec.target_role,
            career_goal=rec.career_goal,
            version_number=rec.version_number,
            context_hash=rec.context_hash,
            overall_readiness_score=rec.overall_readiness_score,
            readiness=CareerReadinessOut.model_validate(rec.readiness_breakdown),
            recommended_paths=[
                CareerPathRecommendation.model_validate(p) for p in (rec.recommended_paths or [])
            ],
            personalized_insights=rec.personalized_insights or {},
            job_market_insights=JobMarketInsightsOut.model_validate(rec.job_market_insights),
            roadmap_recommendations=RoadmapRecommendationsOut.model_validate(
                rec.roadmap_recommendations
            ),
            analysis_metadata=rec.analysis_metadata or {},
            created_at=rec.created_at,
            updated_at=rec.updated_at,
        )

    # ------------------------------------------------------------------
    # Public Service Operations
    # ------------------------------------------------------------------

    def analyze(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        request: CareerInsightAnalyzeRequest,
    ) -> Tuple[CareerInsightAnalysisData, bool]:
        parsed_resume_id = _parse_optional_uuid(request.resume_id, "resume_id")
        ctx = self._gather_candidate_context(db, user_uuid, parsed_resume_id)

        effective_goal = (
            request.career_goal
            or request.target_role
            or ctx["career_prefs"].get("career_goal")
        )
        ctx_hash = self._compute_context_hash(ctx, request.target_role, effective_goal)

        if not request.force_regenerate:
            cached = db.execute(
                select(CareerInsightAnalysis)
                .where(
                    CareerInsightAnalysis.user_id == user_uuid,
                    CareerInsightAnalysis.context_hash == ctx_hash,
                )
                .order_by(CareerInsightAnalysis.created_at.desc())
            ).scalars().first()
            if cached:
                return self._to_analysis_data(cached), True

        readiness = self._compute_readiness(ctx)
        paths = self._compute_career_paths(ctx, request.target_role, effective_goal)
        market = self._compute_job_market_insights(ctx)
        roadmap_recs = self._compute_roadmap_recommendations(
            ctx, paths, readiness, market, effective_goal
        )
        personalized = self._build_deterministic_insights(ctx, readiness, paths, market)

        ai_status = "deterministic"
        ai_used = False
        fallback_reason: Optional[str] = None

        try:
            candidate_summary = json.dumps(
                {
                    "has_resume": bool(ctx["primary_resume"]),
                    "skills": sorted(ctx["skill_set"])[:25],
                    "education_count": len(ctx["educations"]),
                    "experience_count": len(ctx["experiences"]),
                    "projects": [p.project_title for p in ctx["projects"][:6]],
                    "certifications": [c.certification_name for c in ctx["certifications"][:5]],
                    "assessments_completed": len(ctx["attempts"]),
                    "interviews_completed": len(ctx["interviews"]),
                    "applications_count": len(ctx["applications"]),
                },
                indent=2,
            )
            readiness_summary = json.dumps(readiness.model_dump(), indent=2)
            paths_summary = json.dumps([p.model_dump() for p in paths[:4]], indent=2)
            market_summary = json.dumps(market.model_dump(), indent=2)
            goal_summary = f"Target Role: {request.target_role or 'Not specified'} | Career Goal: {effective_goal or 'Not specified'}"

            ai_output: CareerInsightsAIStructuredOutput = _run_async_safely(
                self.ai_engine.generate_insights(
                    candidate_summary=candidate_summary,
                    readiness_summary=readiness_summary,
                    career_paths_summary=paths_summary,
                    market_summary=market_summary,
                    goal_summary=goal_summary,
                )
            )
            ai_used = True
            ai_status = "ollama_enhanced"

            # Merge AI qualitative enhancements while preserving deterministic scores
            if ai_output.executive_summary:
                personalized["executive_summary"] = ai_output.executive_summary
            for field in (
                "current_career_strengths",
                "missing_qualifications",
                "most_valuable_skills_to_develop",
                "suitable_entry_level_opportunities",
                "career_growth_opportunities",
                "portfolio_improvement_suggestions",
                "interview_preparation_recommendations",
            ):
                ai_items = getattr(ai_output, field, None)
                if ai_items:
                    personalized[field] = [item.model_dump() for item in ai_items]

            if ai_output.ai_market_suggestions:
                market.ai_market_suggestions = list(ai_output.ai_market_suggestions)

            # Enhance role reasons/projects if AI provided matching role enhancements
            enh_map = {e.role.lower(): e for e in ai_output.role_enhancements}
            for p in paths:
                enh = enh_map.get(p.role.lower())
                if enh:
                    if enh.reasons:
                        p.reasons_for_recommendation = enh.reasons
                    if enh.recommended_projects:
                        p.recommended_projects = enh.recommended_projects
                    if enh.suggested_learning_path:
                        p.suggested_learning_path = enh.suggested_learning_path

        except (OllamaUnavailableError, AIOutputValidationError) as exc:
            ai_status = "fallback"
            fallback_reason = str(exc)
            logger.warning("Career insights falling back to deterministic mode: %s", exc)
        except Exception as exc:
            ai_status = "fallback"
            fallback_reason = str(exc)
            logger.warning("Unexpected error in AI career insights, using fallback: %s", exc)

        existing_versions = list(
            db.execute(
                select(CareerInsightAnalysis.version_number).where(
                    CareerInsightAnalysis.user_id == user_uuid
                )
            )
            .scalars()
            .all()
        )
        next_version = (max(existing_versions) + 1) if existing_versions else 1

        record = CareerInsightAnalysis(
            user_id=user_uuid,
            resume_id=ctx["primary_resume"].id if ctx["primary_resume"] else None,
            target_role=request.target_role,
            career_goal=effective_goal,
            version_number=next_version,
            context_hash=ctx_hash,
            overall_readiness_score=readiness.overall_score,
            readiness_breakdown=readiness.model_dump(),
            recommended_paths=[p.model_dump() for p in paths],
            personalized_insights=personalized,
            job_market_insights=market.model_dump(),
            roadmap_recommendations=roadmap_recs.model_dump(),
            analysis_metadata={
                "ai_used": ai_used,
                "ai_status": ai_status,
                "model": self.ai_engine.model,
                "fallback_reason": fallback_reason,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return self._to_analysis_data(record), False

    def regenerate(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        analysis_id: uuid.UUID,
    ) -> CareerInsightAnalysisData:
        existing = db.execute(
            select(CareerInsightAnalysis).where(CareerInsightAnalysis.id == analysis_id)
        ).scalar_one_or_none()
        if not existing:
            raise LookupError("Career insight analysis not found.")
        if existing.user_id != user_uuid:
            raise PermissionError("Access denied to career insight analysis.")

        data, _ = self.analyze(
            db=db,
            user_uuid=user_uuid,
            request=CareerInsightAnalyzeRequest(
                resume_id=str(existing.resume_id) if existing.resume_id else None,
                target_role=existing.target_role,
                career_goal=existing.career_goal,
                force_regenerate=True,
            ),
        )
        return data

    def compare_roles(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roles: List[str],
        resume_id: Optional[str] = None,
    ) -> CareerComparisonData:
        parsed_resume_id = _parse_optional_uuid(resume_id, "resume_id")
        ctx = self._gather_candidate_context(db, user_uuid, parsed_resume_id)
        readiness = self._compute_readiness(ctx)
        daily_hours = float(ctx["career_prefs"].get("daily_hours") or 2.0)
        weekly_hours = float(ctx["career_prefs"].get("weekly_target_hours") or daily_hours * 5.0)

        items: List[CareerComparisonItem] = []
        for role in roles:
            rec = self._evaluate_single_role(role, ctx, weekly_hours)
            profile = get_role_profile(role)
            req_skills = profile["core_skills"] + profile["secondary_skills"][:3]
            learning_hours = len(rec.missing_skills) * 10
            role_readiness = round((readiness.overall_score * 0.5) + (rec.match_percentage * 0.5), 1)
            relevant_projs = [
                p.project_title
                for p in ctx["projects"]
                if any(
                    _norm(t) in set(req_skills)
                    for t in (p.technologies or [])
                    if isinstance(t, str)
                )
            ]
            items.append(
                CareerComparisonItem(
                    role=rec.role,
                    match_percentage=rec.match_percentage,
                    career_readiness=role_readiness,
                    required_skills=req_skills,
                    candidate_current_skills=rec.relevant_existing_skills,
                    skill_gaps=rec.missing_skills,
                    learning_effort_hours=learning_hours,
                    learning_effort_weeks=rec.estimated_learning_weeks,
                    relevant_projects=relevant_projs,
                    recommended_projects=rec.recommended_projects,
                    available_opportunities=rec.available_job_count,
                    required_experience=rec.required_experience,
                )
            )

        best_fit = max(items, key=lambda i: i.match_percentage).role if items else None
        fastest = min(items, key=lambda i: i.learning_effort_hours).role if items else None
        summary = (
            f"Compared {len(items)} career paths. Best current fit: {best_fit}; "
            f"lowest learning effort: {fastest}."
            if items
            else "No roles provided for comparison."
        )
        return CareerComparisonData(
            compared_roles=items,
            recommended_best_fit=best_fit,
            fastest_path_role=fastest,
            summary=summary,
        )

    def list_history(
        self,
        db: Session,
        user_uuid: uuid.UUID,
    ) -> List[CareerInsightSummaryItem]:
        records = list(
            db.execute(
                select(CareerInsightAnalysis)
                .where(CareerInsightAnalysis.user_id == user_uuid)
                .order_by(CareerInsightAnalysis.created_at.desc())
            )
            .scalars()
            .all()
        )
        result: List[CareerInsightSummaryItem] = []
        for rec in records:
            top_role = None
            if rec.recommended_paths:
                top_role = rec.recommended_paths[0].get("role")
            result.append(
                CareerInsightSummaryItem(
                    id=str(rec.id),
                    resume_id=str(rec.resume_id) if rec.resume_id else None,
                    target_role=rec.target_role,
                    career_goal=rec.career_goal,
                    version_number=rec.version_number,
                    overall_readiness_score=rec.overall_readiness_score,
                    top_recommended_role=top_role,
                    ai_status=(rec.analysis_metadata or {}).get("ai_status", "deterministic"),
                    created_at=rec.created_at,
                    updated_at=rec.updated_at,
                )
            )
        return result

    def get_latest(
        self,
        db: Session,
        user_uuid: uuid.UUID,
    ) -> Optional[CareerInsightAnalysisData]:
        rec = (
            db.execute(
                select(CareerInsightAnalysis)
                .where(CareerInsightAnalysis.user_id == user_uuid)
                .order_by(CareerInsightAnalysis.created_at.desc())
            )
            .scalars()
            .first()
        )
        return self._to_analysis_data(rec) if rec else None

    def get_by_id(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        analysis_id: uuid.UUID,
    ) -> CareerInsightAnalysisData:
        rec = db.execute(
            select(CareerInsightAnalysis).where(CareerInsightAnalysis.id == analysis_id)
        ).scalar_one_or_none()
        if not rec:
            raise LookupError("Career insight analysis not found.")
        if rec.user_id != user_uuid:
            raise PermissionError("Access denied to career insight analysis.")
        return self._to_analysis_data(rec)

    def delete_analysis(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        analysis_id: uuid.UUID,
    ) -> str:
        rec = db.execute(
            select(CareerInsightAnalysis).where(CareerInsightAnalysis.id == analysis_id)
        ).scalar_one_or_none()
        if not rec:
            raise LookupError("Career insight analysis not found.")
        if rec.user_id != user_uuid:
            raise PermissionError("Access denied to career insight analysis.")
        deleted_id = str(rec.id)
        db.delete(rec)
        db.commit()
        return deleted_id


career_insights_service = CareerInsightsService()
