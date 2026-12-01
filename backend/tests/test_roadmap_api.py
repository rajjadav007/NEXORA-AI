"""
Integration & Unit Tests for Personalized Skill Development Roadmap
Phase 7 | Feature 41: Personalized Skill Development Roadmap
"""

import uuid
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.main import app
from app.models.experience import Experience
from app.models.job_description import JobDescription
from app.models.job_match import JobMatch
from app.models.job_requirement_analysis import JobRequirementAnalysis
from app.models.job_skill_classification import JobSkillClassification
from app.models.resume import Resume
from app.models.roadmap import Roadmap, RoadmapItem
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.models.skills import ResumeSkill
from app.models.user import User
from app.schemas.roadmap import (
    AIRoadmapDailyTask,
    AIRoadmapSkillModule,
    AIRoadmapStructuredOutput,
    AIRoadmapWeek,
    FinalPortfolioProjectSchema,
)
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

client = TestClient(app)
MATCH_ENDPOINT = f"{settings.API_V1_PREFIX}/job-matches"
SKILL_GAP_ENDPOINT = f"{settings.API_V1_PREFIX}/skill-gaps"
ROADMAP_ENDPOINT = f"{settings.API_V1_PREFIX}/roadmaps"


def _cleanup_user(user_id: str) -> None:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        for model in (
            RoadmapItem,
            Roadmap,
            SkillGapItem,
            SkillGapAnalysis,
            JobMatch,
            JobSkillClassification,
            JobRequirementAnalysis,
            JobDescription,
            Experience,
            ResumeSkill,
            Resume,
        ):
            rows = db.execute(select(model).where(model.user_id == uid)).scalars().all()
            for row in rows:
                db.delete(row)
        user = db.execute(select(User).where(User.id == uid)).scalar_one_or_none()
        if user:
            db.delete(user)
        db.commit()
    finally:
        db.close()


def _seed_user(user_id: str) -> uuid.UUID:
    uid = uuid.UUID(user_id)
    db = SessionLocal()
    try:
        user = db.execute(select(User).where(User.id == uid)).scalar_one_or_none()
        if not user:
            db.add(User(id=uid, email=f"rm_{user_id[:8]}@nexora.local"))
            db.commit()
        return uid
    finally:
        db.close()


def _seed_pipeline(user_id: str, job_title: str = "Senior Backend Engineer") -> dict:
    uid = _seed_user(user_id)
    db = SessionLocal()
    try:
        resume = Resume(
            user_id=uid,
            original_filename="roadmap_candidate.pdf",
            storage_key=f"test/{uuid.uuid4()}.pdf",
            file_type="pdf",
            file_size=12000,
            processing_status="COMPLETED",
        )
        db.add(resume)
        db.flush()

        db.add_all([
            ResumeSkill(
                resume_id=resume.id,
                user_id=uid,
                original_name="Python",
                canonical_name="Python",
                category="Programming Languages",
                skill_type="technical",
                source_sections=["skills", "experience"],
                source_evidence=["Built Python services"],
                occurrence_count=3,
            ),
            ResumeSkill(
                resume_id=resume.id,
                user_id=uid,
                original_name="Docker",
                canonical_name="Docker",
                category="Tools",
                skill_type="tool",
                source_sections=["skills"],
                source_evidence=["Containerized services"],
                occurrence_count=1,
            ),
        ])
        db.add(
            Experience(
                resume_id=resume.id,
                user_id=uid,
                company="Nexora Corp",
                job_title="Backend Developer",
                duration_months=36,
                technologies=["Python"],
            )
        )

        jd = JobDescription(
            user_id=uid,
            job_title=job_title,
            company_name="Acme Systems",
            raw_description=f"Hiring {job_title} skilled in Python, PostgreSQL, Docker, Kubernetes, FastAPI.",
            content_hash=uuid.uuid4().hex,
        )
        db.add(jd)
        db.flush()

        tech_skills = [
            {"name": "Python", "category": "Programming Language", "importance": "Mandatory", "evidence": "Python required"},
            {"name": "PostgreSQL", "category": "Database", "importance": "Mandatory", "evidence": "PostgreSQL required"},
            {"name": "Docker", "category": "Tool & Platform", "importance": "Preferred", "evidence": "Advanced Docker"},
            {"name": "Kubernetes", "category": "Tool & Platform", "importance": "Mandatory", "evidence": "Kubernetes required"},
            {"name": "FastAPI", "category": "Framework & Library", "importance": "Preferred", "evidence": "FastAPI preferred"},
        ]
        cls_skills = [
            {"name": "Python", "category": "Programming Language", "classification": "Mandatory", "expected_proficiency": "Advanced", "evidence": "Advanced Python"},
            {"name": "PostgreSQL", "category": "Database", "classification": "Mandatory", "expected_proficiency": "Intermediate", "evidence": "PostgreSQL"},
            {"name": "Docker", "category": "Tool & Platform", "classification": "Preferred", "expected_proficiency": "Expert", "evidence": "Expert Docker"},
            {"name": "Kubernetes", "category": "Tool & Platform", "classification": "Mandatory", "expected_proficiency": "Intermediate", "evidence": "Kubernetes"},
            {"name": "FastAPI", "category": "Framework & Library", "classification": "Preferred", "expected_proficiency": "Intermediate", "evidence": "FastAPI"},
        ]
        db.add(
            JobRequirementAnalysis(
                job_description_id=jd.id,
                user_id=uid,
                technical_skills=tech_skills,
                experience={"minimum_years": 3},
                content_hash=jd.content_hash,
            )
        )
        db.add(
            JobSkillClassification(
                job_description_id=jd.id,
                user_id=uid,
                skills=cls_skills,
                content_hash=jd.content_hash,
            )
        )
        db.commit()
        resume_id = str(resume.id)
        job_id = str(jd.id)
    finally:
        db.close()

    m_res = client.post(
        MATCH_ENDPOINT,
        headers={"X-User-Id": user_id},
        json={"resume_id": resume_id, "job_description_id": job_id},
    )
    assert m_res.status_code == 200, m_res.text
    match_id = m_res.json()["data"]["id"]

    g_res = client.post(
        f"{SKILL_GAP_ENDPOINT}/analyze",
        headers={"X-User-Id": user_id},
        json={"resume_id": resume_id, "job_description_id": job_id, "match_result_id": match_id, "use_ai": False},
    )
    assert g_res.status_code == 200, g_res.text
    gap_id = g_res.json()["data"]["id"]

    return {"resume_id": resume_id, "job_id": job_id, "match_id": match_id, "gap_id": gap_id}


def test_roadmap_generation_levels_durations_and_mastered_skill_exclusion():
    uid = str(uuid.uuid4())
    try:
        ctx = _seed_pipeline(uid, job_title="Senior Backend Engineer")

        # Beginner level, 2 weeks, 1.5h/day
        r1 = client.post(
            f"{ROADMAP_ENDPOINT}/generate",
            headers={"X-User-Id": uid},
            json={
                "resume_id": ctx["resume_id"],
                "job_description_id": ctx["job_id"],
                "skill_gap_analysis_id": ctx["gap_id"],
                "daily_hours": 1.5,
                "total_duration_weeks": 2,
                "current_skill_level": "beginner",
                "preferred_learning_method": "reading_docs",
                "career_goal": "Backend Platform Engineer",
                "use_ai": False,
            },
        )
        assert r1.status_code == 200, r1.text
        d1 = r1.json()["data"]
        assert d1["cached"] is False
        assert d1["total_duration_weeks"] == 2
        assert d1["daily_hours"] == 1.5
        assert d1["current_skill_level"] == "beginner"
        assert d1["preferred_learning_method"] == "reading_docs"
        assert d1["career_goal"] == "Backend Platform Engineer"
        assert len(d1["weekly_plans"]) == 2
        assert d1["final_portfolio_project"] is not None
        assert len(d1["items"]) > 0

        # Mastered skill (Python) must NOT appear in skills_to_learn
        targeted_names = {s["skill_name"].lower() for s in d1["skills_to_learn"]}
        assert "python" not in targeted_names
        assert "kubernetes" in targeted_names

        # Verified URLs present on resources
        for sk in d1["skills_to_learn"]:
            assert len(sk["resources"]) >= 1
            for res in sk["resources"]:
                assert res["url"].startswith("https://")

        # Duplicate prevention: identical request returns cached=True, same ID
        r1_cached = client.post(
            f"{ROADMAP_ENDPOINT}/generate",
            headers={"X-User-Id": uid},
            json={
                "resume_id": ctx["resume_id"],
                "job_description_id": ctx["job_id"],
                "skill_gap_analysis_id": ctx["gap_id"],
                "daily_hours": 1.5,
                "total_duration_weeks": 2,
                "current_skill_level": "beginner",
                "preferred_learning_method": "reading_docs",
                "career_goal": "Backend Platform Engineer",
                "use_ai": False,
            },
        )
        assert r1_cached.status_code == 200
        assert r1_cached.json()["data"]["id"] == d1["id"]
        assert r1_cached.json()["data"]["cached"] is True

        # Switch to Advanced level & 6 weeks via preferences endpoint
        r2 = client.patch(
            f"{ROADMAP_ENDPOINT}/{d1['id']}/preferences",
            headers={"X-User-Id": uid},
            json={
                "daily_hours": 3.0,
                "total_duration_weeks": 6,
                "current_skill_level": "advanced",
                "preferred_learning_method": "project_based",
                "regenerate": True,
                "use_ai": False,
            },
        )
        assert r2.status_code == 200, r2.text
        d2 = r2.json()["data"]
        assert d2["id"] == d1["id"]
        assert d2["version_number"] == 2
        assert d2["total_duration_weeks"] == 6
        assert d2["current_skill_level"] == "advanced"
        assert len(d2["weekly_plans"]) == 6
    finally:
        _cleanup_user(uid)


def test_task_completion_progress_persistence_and_resume_existing():
    uid = str(uuid.uuid4())
    try:
        ctx = _seed_pipeline(uid, job_title="Cloud Platform Engineer")

        gen = client.post(
            f"{ROADMAP_ENDPOINT}/generate",
            headers={"X-User-Id": uid},
            json={
                "resume_id": ctx["resume_id"],
                "job_description_id": ctx["job_id"],
                "daily_hours": 2.0,
                "total_duration_weeks": 2,
                "current_skill_level": "intermediate",
                "preferred_learning_method": "hands_on",
                "use_ai": False,
            },
        )
        assert gen.status_code == 200
        rm = gen.json()["data"]
        rm_id = rm["id"]
        first_item = rm["items"][0]
        assert rm["progress"]["completed_items"] == 0
        assert rm["progress"]["completion_percentage"] == 0.0

        # Mark first task completed
        patch_res = client.patch(
            f"{ROADMAP_ENDPOINT}/{rm_id}/items/{first_item['id']}",
            headers={"X-User-Id": uid},
            json={"status": "completed"},
        )
        assert patch_res.status_code == 200, patch_res.text
        p_data = patch_res.json()
        assert p_data["data"]["status"] == "completed"
        assert p_data["data"]["completed_at"] is not None
        assert p_data["progress"]["completed_items"] == 1
        assert p_data["progress"]["completion_percentage"] > 0.0

        # Progress persists on GET /{id}/progress and GET /{id}
        prog_res = client.get(f"{ROADMAP_ENDPOINT}/{rm_id}/progress", headers={"X-User-Id": uid})
        assert prog_res.status_code == 200
        assert prog_res.json()["data"]["completed_items"] == 1

        # Complete all remaining items -> roadmap status becomes "completed"
        for it in rm["items"][1:]:
            done_res = client.patch(
                f"{ROADMAP_ENDPOINT}/{rm_id}/items/{it['id']}",
                headers={"X-User-Id": uid},
                json={"status": "completed"},
            )
            assert done_res.status_code == 200

        full_done = client.get(f"{ROADMAP_ENDPOINT}/{rm_id}", headers={"X-User-Id": uid})
        assert full_done.status_code == 200
        assert full_done.json()["data"]["status"] == "completed"
        assert full_done.json()["data"]["progress"]["completion_percentage"] == 100.0

        # List roadmaps to resume existing
        listed = client.get(ROADMAP_ENDPOINT, headers={"X-User-Id": uid})
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["data"][0]["completion_percentage"] == 100.0
    finally:
        _cleanup_user(uid)


def test_invalid_inputs_missing_gap_and_unauthorized_access():
    uid1 = str(uuid.uuid4())
    uid2 = str(uuid.uuid4())
    try:
        ctx = _seed_pipeline(uid1)

        # Invalid Pydantic constraints -> 422
        bad_hours = client.post(
            f"{ROADMAP_ENDPOINT}/generate",
            headers={"X-User-Id": uid1},
            json={
                "resume_id": ctx["resume_id"],
                "job_description_id": ctx["job_id"],
                "daily_hours": 0,
                "total_duration_weeks": 4,
            },
        )
        assert bad_hours.status_code == 422

        # Invalid UUID -> 400
        bad_uuid = client.post(
            f"{ROADMAP_ENDPOINT}/generate",
            headers={"X-User-Id": uid1},
            json={"resume_id": "bad-id", "job_description_id": ctx["job_id"]},
        )
        assert bad_uuid.status_code == 400

        # Non-existent UUID -> 404
        not_found = client.post(
            f"{ROADMAP_ENDPOINT}/generate",
            headers={"X-User-Id": uid1},
            json={"resume_id": str(uuid.uuid4()), "job_description_id": ctx["job_id"]},
        )
        assert not_found.status_code == 404

        # Delete SkillGapAnalysis -> 422 missing prerequisite
        db = SessionLocal()
        try:
            gap = db.execute(
                select(SkillGapAnalysis).where(SkillGapAnalysis.id == uuid.UUID(ctx["gap_id"]))
            ).scalar_one()
            db.delete(gap)
            db.commit()
        finally:
            db.close()

        no_gap = client.post(
            f"{ROADMAP_ENDPOINT}/generate",
            headers={"X-User-Id": uid1},
            json={"resume_id": ctx["resume_id"], "job_description_id": ctx["job_id"]},
        )
        assert no_gap.status_code == 422

        # Re-create gap & roadmap, verify user2 cannot access -> 403
        g_res = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid1},
            json={"resume_id": ctx["resume_id"], "job_description_id": ctx["job_id"], "match_result_id": ctx["match_id"], "use_ai": False},
        )
        assert g_res.status_code == 200
        rm_res = client.post(
            f"{ROADMAP_ENDPOINT}/generate",
            headers={"X-User-Id": uid1},
            json={"resume_id": ctx["resume_id"], "job_description_id": ctx["job_id"], "use_ai": False},
        )
        assert rm_res.status_code == 200
        rm_id = rm_res.json()["data"]["id"]
        item_id = rm_res.json()["data"]["items"][0]["id"]

        _seed_user(uid2)
        assert client.get(f"{ROADMAP_ENDPOINT}/{rm_id}", headers={"X-User-Id": uid2}).status_code == 403
        assert client.get(f"{ROADMAP_ENDPOINT}/{rm_id}/progress", headers={"X-User-Id": uid2}).status_code == 403
        assert (
            client.patch(
                f"{ROADMAP_ENDPOINT}/{rm_id}/items/{item_id}",
                headers={"X-User-Id": uid2},
                json={"status": "completed"},
            ).status_code
            == 403
        )
        assert client.delete(f"{ROADMAP_ENDPOINT}/{rm_id}", headers={"X-User-Id": uid2}).status_code == 403
    finally:
        _cleanup_user(uid1)
        _cleanup_user(uid2)


def test_ai_roadmap_success_filters_mastered_and_handles_ollama_failure():
    uid = str(uuid.uuid4())
    try:
        ctx = _seed_pipeline(uid, job_title="Backend Systems Architect")

        # Case 1: Ollama unavailable -> graceful deterministic fallback
        with patch(
            "app.services.roadmap.service.RoadmapAIGenerator.generate_roadmap",
            new=AsyncMock(side_effect=OllamaUnavailableError("Ollama daemon offline")),
        ):
            r_down = client.post(
                f"{ROADMAP_ENDPOINT}/generate",
                headers={"X-User-Id": uid},
                json={
                    "resume_id": ctx["resume_id"],
                    "job_description_id": ctx["job_id"],
                    "total_duration_weeks": 2,
                    "use_ai": True,
                },
            )
        assert r_down.status_code == 200, r_down.text
        d_down = r_down.json()["data"]
        assert d_down["ai_metadata"]["ai_status"] == "fallback"
        assert len(d_down["weekly_plans"]) == 2
        assert len(d_down["items"]) > 0

        # Case 2: Invalid structured output -> graceful fallback
        with patch(
            "app.services.roadmap.service.RoadmapAIGenerator.generate_roadmap",
            new=AsyncMock(side_effect=AIOutputValidationError("Bad JSON")),
        ):
            r_bad = client.post(
                f"{ROADMAP_ENDPOINT}/{d_down['id']}/regenerate?use_ai=true",
                headers={"X-User-Id": uid},
            )
        assert r_bad.status_code == 200
        assert r_bad.json()["data"]["ai_metadata"]["ai_status"] == "fallback"

        # Case 3: AI succeeds and attempts to sneak mastered skill "Python" -> service filters Python out
        ai_ok = AIRoadmapStructuredOutput(
            title="AI-Crafted Backend Architect Roadmap",
            description="Focused multi-week roadmap targeting Kubernetes, PostgreSQL, and FastAPI.",
            skills_sequence=[
                AIRoadmapSkillModule(
                    skill_name="Python",  # mastered -> must be filtered
                    learning_objectives=["Should be excluded"],
                    estimated_hours=4.0,
                ),
                AIRoadmapSkillModule(
                    skill_name="Kubernetes",
                    learning_objectives=["Deploy resilient workloads with Helm and probes"],
                    estimated_hours=10.0,
                    project_ideas=["Deploy a multi-service FastAPI app on local Kubernetes"],
                ),
            ],
            weekly_plans=[
                AIRoadmapWeek(
                    week_number=1,
                    theme="Kubernetes & Container Orchestration",
                    focus_skills=["Kubernetes", "Python"],  # Python filtered
                    learning_objectives=["Configure Pods, Deployments, Services"],
                    tasks=[
                        AIRoadmapDailyTask(
                            day_in_week=1,
                            skill_name="Kubernetes",
                            title="Deploy FastAPI Pod & Service",
                            description="Write Deployment and Service manifests.",
                            item_type="daily_task",
                            estimated_hours=2.0,
                        )
                    ],
                    mini_project_title="K8s Microservice Deployment",
                    mini_project_description="Deploy and scale a containerized service.",
                    mini_project_hours=3.0,
                )
            ],
            final_portfolio_project=FinalPortfolioProjectSchema(
                title="Production Kubernetes + PostgreSQL Platform",
                description="Full-stack API deployed on Kubernetes with PostgreSQL.",
                target_skills=["Kubernetes", "PostgreSQL", "Python"],
                deliverables=["Helm chart", "Automated CI tests"],
                estimated_hours=10.0,
            ),
        )
        with patch(
            "app.services.roadmap.service.RoadmapAIGenerator.generate_roadmap",
            new=AsyncMock(return_value=ai_ok),
        ):
            r_ok = client.post(
                f"{ROADMAP_ENDPOINT}/{d_down['id']}/regenerate?use_ai=true",
                headers={"X-User-Id": uid},
            )
        assert r_ok.status_code == 200, r_ok.text
        d_ok = r_ok.json()["data"]
        assert d_ok["ai_metadata"]["ai_status"] == "success"
        assert d_ok["title"] == "AI-Crafted Backend Architect Roadmap"
        assert "python" not in {s["skill_name"].lower() for s in d_ok["skills_to_learn"]}
        assert "python" not in {s.lower() for s in d_ok["final_portfolio_project"]["target_skills"]}
    finally:
        _cleanup_user(uid)
