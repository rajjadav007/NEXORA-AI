"""
Integration & Unit Tests for AI Career Insights & Personalized Career Recommendations
Phase 7 | Feature 48
"""

import uuid
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.main import app
from app.models.career_insight import CareerInsightAnalysis
from app.models.certifications import Certification
from app.models.education import Education
from app.models.experience import Experience
from app.models.job_description import JobDescription
from app.models.project import Project
from app.models.skill_assessment import SkillAssessment, SkillAssessmentAttempt
from app.models.skills import ResumeSkill
from app.models.mock_interview import InterviewSession
from app.services.career_insights import career_insights_service
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)
from tests.test_learning_assistant_api import (
    _cleanup_user as _cleanup_la_user,
    _seed_full_candidate_context,
)

client = TestClient(app)
ENDPOINT = f"{settings.API_V1_PREFIX}/career-insights"


def _cleanup_user(user_id: str) -> None:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        for model in (
            CareerInsightAnalysis,
            InterviewSession,
            SkillAssessmentAttempt,
            SkillAssessment,
            Certification,
            Project,
            Experience,
            Education,
            ResumeSkill,
        ):
            rows = db.execute(select(model).where(model.user_id == uid)).scalars().all()
            for row in rows:
                db.delete(row)
        db.commit()
    finally:
        db.close()
    _cleanup_la_user(user_id)


def _seed_rich_profile(user_id: str) -> dict:
    seeded = _seed_full_candidate_context(user_id)
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        resume_id = uuid.UUID(seeded["resume_id"])
        job_id = uuid.UUID(seeded["jd_id"])

        for sk_name in ("Python", "FastAPI", "LangChain", "PyTorch", "Docker", "SQL", "React"):
            db.add(
                ResumeSkill(
                    resume_id=resume_id,
                    user_id=uid,
                    original_name=sk_name,
                    canonical_name=sk_name,
                    category="AI & Backend",
                    skill_type="technical",
                    confidence_score=0.95,
                )
            )
        db.add(
            Education(
                resume_id=resume_id,
                user_id=uid,
                degree="B.Tech in Computer Science",
                normalized_degree="Bachelor of Technology",
                degree_level="undergraduate",
                field_of_study="Computer Science",
                institution="Tech University",
            )
        )
        db.add(
            Experience(
                resume_id=resume_id,
                user_id=uid,
                company="Nexora Labs",
                job_title="AI Engineering Intern",
                employment_type="internship",
                duration_months=6,
                technologies=["Python", "FastAPI", "LangChain"],
                measurable_impact=["Reduced API latency by 35%"],
            )
        )
        db.add(
            Project(
                resume_id=resume_id,
                user_id=uid,
                project_title="RAG Career Copilot",
                normalized_title="rag career copilot",
                project_category="personal",
                technologies=["Python", "LangChain", "FastAPI", "React"],
                problem_statement="Candidates lack personalized career guidance.",
                proposed_solution="Built a RAG pipeline with FastAPI and React.",
                domain="AI",
            )
        )
        db.add(
            Certification(
                resume_id=resume_id,
                user_id=uid,
                certification_name="DeepLearning.AI Generative AI",
                normalized_name="deeplearning.ai generative ai",
                issuing_organization="DeepLearning.AI",
            )
        )
        assessment = SkillAssessment(
            user_id=uid,
            title="Python & FastAPI Quiz",
            skill_name="Python",
            difficulty="intermediate",
            question_count=5,
            duration_minutes=15,
        )
        db.add(assessment)
        db.flush()
        db.add(
            SkillAssessmentAttempt(
                assessment_id=assessment.id,
                user_id=uid,
                status="submitted",
                submitted_at=datetime.now(timezone.utc),
                total_score=4.0,
                max_score=5.0,
                percentage=80.0,
                correct_count=4,
                incorrect_count=1,
            )
        )
        db.add(
            InterviewSession(
                user_id=uid,
                resume_id=resume_id,
                job_description_id=job_id,
                interview_type="technical",
                difficulty="intermediate",
                target_role="AI Engineer",
                status="completed",
                overall_score=78.0,
                technical_score=80.0,
                communication_score=76.0,
            )
        )
        # Add an entry-level / internship job without salary to verify honest salary notice
        db.add(
            JobDescription(
                user_id=uid,
                job_title="AI Engineer Intern",
                company_name="StartupX",
                raw_description="Looking for Python and LangChain intern.",
                location="Remote",
                employment_type="internship",
                experience_required="0-1 years",
                salary_info=None,
                content_hash=f"hash-{uuid.uuid4().hex}",
                mandatory_skills=["Python", "LangChain", "SQL"],
                preferred_skills=["Docker"],
            )
        )
        db.commit()
    finally:
        db.close()
    return seeded


def test_career_insights_auth_required():
    res = client.get(f"{ENDPOINT}/context")
    assert res.status_code == 401


def test_career_insights_end_to_end_and_caching(monkeypatch):
    user_id = str(uuid.uuid4())
    seeded = _seed_rich_profile(user_id)
    headers = {"X-User-Id": user_id}

    async def fake_unavailable(*args, **kwargs):
        raise OllamaUnavailableError("Ollama offline during unit test")

    monkeypatch.setattr(career_insights_service.ai_engine, "generate_insights", fake_unavailable)

    try:
        # 1. Context check
        ctx_res = client.get(f"{ENDPOINT}/context", headers=headers)
        assert ctx_res.status_code == 200
        ctx = ctx_res.json()["data"]
        assert ctx["has_resume"] is True
        assert ctx["technical_skills_count"] >= 7
        assert ctx["projects_count"] >= 1
        assert ctx["assessments_completed"] >= 1
        assert ctx["interviews_completed"] >= 1

        # 2. Analyze (falls back cleanly when Ollama is unavailable)
        analyze_res = client.post(
            f"{ENDPOINT}/analyze",
            headers=headers,
            json={"resume_id": seeded["resume_id"], "target_role": "AI Engineer", "career_goal": "Generative AI Engineer"},
        )
        assert analyze_res.status_code == 200
        body = analyze_res.json()
        assert body["cached"] is False
        data = body["data"]
        assert data["overall_readiness_score"] > 0
        assert len(data["readiness"]["categories"]) == 7
        assert "Weighted deterministic score" in data["readiness"]["methodology_summary"]
        assert data["analysis_metadata"]["ai_status"] == "fallback"

        # Recommended career paths
        roles = [p["role"] for p in data["recommended_paths"]]
        assert "AI Engineer" in roles
        assert "Generative AI Engineer" in roles
        assert "Data Scientist" in roles

        # Job market observations (real DB data, honest salary notice)
        market = data["job_market_insights"]
        assert market["total_jobs_analyzed"] >= 2
        assert len(market["frequently_requested_skills"]) > 0
        assert len(market["internship_opportunities"]) >= 1
        assert market["salary_data_available"] is False
        assert "unavailable" in market["salary_notice"].lower()

        # Roadmap recommendations
        rm_recs = data["roadmap_recommendations"]
        assert rm_recs["linked_roadmap_count"] >= 1

        # 3. Second identical call hits cache
        cached_res = client.post(
            f"{ENDPOINT}/analyze",
            headers=headers,
            json={"resume_id": seeded["resume_id"], "target_role": "AI Engineer", "career_goal": "Generative AI Engineer"},
        )
        assert cached_res.status_code == 200
        assert cached_res.json()["cached"] is True

        # 4. Regenerate increments version_number
        regen_res = client.post(f"{ENDPOINT}/{data['id']}/regenerate", headers=headers)
        assert regen_res.status_code == 200
        assert regen_res.json()["data"]["version_number"] == data["version_number"] + 1

        # 5. History & latest
        hist_res = client.get(ENDPOINT, headers=headers)
        assert hist_res.status_code == 200
        assert hist_res.json()["total"] == 2

        latest_res = client.get(f"{ENDPOINT}/latest", headers=headers)
        assert latest_res.status_code == 200
        assert latest_res.json()["data"]["version_number"] == 2

        # 6. Career comparison
        cmp_res = client.post(
            f"{ENDPOINT}/compare",
            headers=headers,
            json={"roles": ["AI Engineer", "Data Analyst", "Generative AI Engineer"], "resume_id": seeded["resume_id"]},
        )
        assert cmp_res.status_code == 200
        cmp_data = cmp_res.json()["data"]
        assert len(cmp_data["compared_roles"]) == 3
        assert cmp_data["recommended_best_fit"] is not None

        # 7. User isolation: another user cannot access or delete User A's analysis
        other_user = str(uuid.uuid4())
        other_headers = {"X-User-Id": other_user}
        forbidden_get = client.get(f"{ENDPOINT}/{data['id']}", headers=other_headers)
        assert forbidden_get.status_code == 403
        forbidden_del = client.delete(f"{ENDPOINT}/{data['id']}", headers=other_headers)
        assert forbidden_del.status_code == 403

        # 8. Delete own analysis
        del_res = client.delete(f"{ENDPOINT}/{data['id']}", headers=headers)
        assert del_res.status_code == 200
        assert del_res.json()["deleted_id"] == data["id"]
    finally:
        _cleanup_user(user_id)


def test_missing_profile_and_malformed_ai_fallback(monkeypatch):
    user_id = str(uuid.uuid4())
    headers = {"X-User-Id": user_id}

    async def fake_malformed(*args, **kwargs):
        raise AIOutputValidationError("Malformed JSON from Ollama")

    monkeypatch.setattr(career_insights_service.ai_engine, "generate_insights", fake_malformed)

    try:
        res = client.post(
            f"{ENDPOINT}/analyze",
            headers=headers,
            json={"career_goal": "Custom LLM Architect"},
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["overall_readiness_score"] == 0.0
        assert data["readiness"]["readiness_level"] == "Early Foundation"
        assert data["analysis_metadata"]["ai_status"] == "fallback"
        roles = [p["role"] for p in data["recommended_paths"]]
        assert "Custom LLM Architect" in roles
    finally:
        _cleanup_user(user_id)
