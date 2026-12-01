"""
Integration & Unit Tests for Detailed Skill Gap Identification
Phase 7 | Feature 40: Detailed Skill Gap Identification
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
from app.models.job_description_report import JobDescriptionReport
from app.models.job_match import JobMatch
from app.models.job_requirement_analysis import JobRequirementAnalysis
from app.models.job_skill_classification import JobSkillClassification
from app.models.project import Project
from app.models.resume import Resume
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.models.skills import ResumeSkill
from app.models.user import User
from app.schemas.skill_gap import (
    SkillGapAILearningRec,
    SkillGapAISemanticEval,
    SkillGapAIStructuredOutput,
)
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

client = TestClient(app)
MATCH_ENDPOINT = f"{settings.API_V1_PREFIX}/job-matches"
SKILL_GAP_ENDPOINT = f"{settings.API_V1_PREFIX}/skill-gaps"


def _cleanup_user(user_id: str) -> None:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        for model in (
            SkillGapItem,
            SkillGapAnalysis,
            JobMatch,
            JobDescriptionReport,
            JobSkillClassification,
            JobRequirementAnalysis,
            JobDescription,
            Project,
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
            db.add(User(id=uid, email=f"gap_{user_id[:8]}@nexora.local"))
            db.commit()
        return uid
    finally:
        db.close()


def _seed_resume(
    user_id: str,
    with_skills: bool = True,
    python_months: int = 36,
    include_fastapi_in_desc: bool = False,
    include_soft_skill: bool = False,
) -> str:
    uid = _seed_user(user_id)
    db = SessionLocal()
    try:
        resume = Resume(
            user_id=uid,
            original_filename="candidate_gap_test.pdf",
            storage_key=f"test/{uuid.uuid4()}.pdf",
            file_type="pdf",
            file_size=10240,
            processing_status="COMPLETED",
        )
        db.add(resume)
        db.flush()

        if with_skills:
            skills_to_add = [
                ResumeSkill(
                    resume_id=resume.id,
                    user_id=uid,
                    original_name="Python",
                    canonical_name="Python",
                    category="Programming Languages",
                    skill_type="technical",
                    source_sections=["skills", "experience"],
                    source_evidence=["Built backend services in Python"],
                    occurrence_count=3,
                ),
                ResumeSkill(
                    resume_id=resume.id,
                    user_id=uid,
                    original_name="MySQL",
                    canonical_name="MySQL",
                    category="Databases",
                    skill_type="technical",
                    source_sections=["skills"],
                    source_evidence=["Managed MySQL databases"],
                    occurrence_count=1,
                ),
                ResumeSkill(
                    resume_id=resume.id,
                    user_id=uid,
                    original_name="Docker",
                    canonical_name="Docker",
                    category="Tools",
                    skill_type="tool",
                    source_sections=["skills"],
                    source_evidence=["Containerized local services with Docker"],
                    occurrence_count=1,
                ),
            ]
            if include_soft_skill:
                skills_to_add.append(
                    ResumeSkill(
                        resume_id=resume.id,
                        user_id=uid,
                        original_name="Communication",
                        canonical_name="Communication",
                        category="Soft Skills",
                        skill_type="soft",
                        source_sections=["skills"],
                        source_evidence=["Strong cross-team communication"],
                        occurrence_count=2,
                    )
                )
            db.add_all(skills_to_add)

            responsibilities = ["Led Python API development."]
            if include_fastapi_in_desc:
                responsibilities.append("Designed high-throughput FastAPI microservices.")
            db.add(
                Experience(
                    resume_id=resume.id,
                    user_id=uid,
                    company="Nexora Labs",
                    job_title="Backend Engineer",
                    duration_months=python_months,
                    technologies=["Python"],
                    responsibilities=responsibilities,
                )
            )
            db.add(
                Project(
                    resume_id=resume.id,
                    user_id=uid,
                    project_title="Data Pipeline",
                    normalized_title="data pipeline",
                    project_category="professional",
                    technologies=["Python"],
                    short_description="ETL pipeline in Python",
                )
            )
        db.commit()
        return str(resume.id)
    finally:
        db.close()


def _seed_job(
    user_id: str,
    include_duplicates: bool = False,
    include_soft_and_framework: bool = False,
    with_report: bool = False,
) -> str:
    uid = _seed_user(user_id)
    db = SessionLocal()
    try:
        raw_desc = (
            "Seeking a Backend Engineer with Python (Expert), PostgreSQL, Docker (Advanced), "
            "Kubernetes, and optional Terraform."
        )
        jd = JobDescription(
            user_id=uid,
            job_title="Senior Backend Engineer",
            company_name="Acme Corp",
            raw_description=raw_desc,
            content_hash=uuid.uuid4().hex,
        )
        db.add(jd)
        db.flush()

        tech_skills = [
            {"name": "Python", "category": "Programming Language", "importance": "Mandatory", "evidence": "Must have Python"},
            {"name": "PostgreSQL", "category": "Database", "importance": "Mandatory", "evidence": "PostgreSQL required"},
            {"name": "Docker", "category": "Tool & Platform", "importance": "Preferred", "evidence": "Docker preferred"},
            {"name": "Kubernetes", "category": "Tool & Platform", "importance": "Mandatory", "evidence": "Kubernetes required"},
            {"name": "Terraform", "category": "Tool & Platform", "importance": "Optional", "evidence": "Terraform optional"},
        ]
        if include_duplicates:
            tech_skills.append(
                {"name": "python", "category": "Programming Language", "importance": "Mandatory", "evidence": "Duplicate python"}
            )

        soft_skills = []
        cls_skills = [
            {
                "name": "Python",
                "category": "Programming Language",
                "classification": "Mandatory",
                "expected_proficiency": "Advanced",
                "evidence": "Must have advanced Python",
            },
            {
                "name": "PostgreSQL",
                "category": "Database",
                "classification": "Mandatory",
                "expected_proficiency": "Intermediate",
                "evidence": "PostgreSQL required",
            },
            {
                "name": "Docker",
                "category": "Tool & Platform",
                "classification": "Preferred",
                "expected_proficiency": "Expert",
                "evidence": "Expert Docker preferred",
            },
            {
                "name": "Kubernetes",
                "category": "Tool & Platform",
                "classification": "Mandatory",
                "expected_proficiency": "Intermediate",
                "evidence": "Kubernetes required",
            },
            {
                "name": "Terraform",
                "category": "Tool & Platform",
                "classification": "Optional",
                "expected_proficiency": "Beginner",
                "evidence": "Terraform is optional",
            },
        ]

        if include_soft_and_framework:
            tech_skills.append(
                {"name": "React", "category": "Framework & Library", "importance": "Mandatory", "evidence": "React required"}
            )
            soft_skills.extend([
                {"name": "Communication", "category": "Soft Skill", "importance": "Mandatory", "evidence": "Clear communication"},
                {"name": "Stakeholder Management", "category": "Soft Skill", "importance": "Preferred", "evidence": "Manage stakeholders"},
            ])
            cls_skills.extend([
                {
                    "name": "React",
                    "category": "Framework & Library",
                    "classification": "Mandatory",
                    "expected_proficiency": "Intermediate",
                    "evidence": "React required",
                },
                {
                    "name": "Communication",
                    "category": "Soft Skill",
                    "classification": "Mandatory",
                    "expected_proficiency": "Unspecified",
                    "evidence": "Clear communication",
                },
                {
                    "name": "Stakeholder Management",
                    "category": "Soft Skill",
                    "classification": "Preferred",
                    "expected_proficiency": "Unspecified",
                    "evidence": "Manage stakeholders",
                },
            ])

        db.add(
            JobRequirementAnalysis(
                job_description_id=jd.id,
                user_id=uid,
                technical_skills=tech_skills,
                soft_skills=soft_skills,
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

        if with_report:
            db.add(
                JobDescriptionReport(
                    job_description_id=jd.id,
                    user_id=uid,
                    report_payload={
                        "skill_classification": {
                            "mandatory_skills": [
                                {"name": "FastAPI", "category": "Framework & Library", "classification": "Mandatory", "expected_proficiency": "Intermediate", "evidence": "Feature 38 report mandatory FastAPI"}
                            ],
                            "preferred_skills": [],
                            "optional_skills": [],
                        }
                    },
                    content_hash=jd.content_hash,
                )
            )

        db.commit()
        return str(jd.id)
    finally:
        db.close()


def _create_match(user_id: str, resume_id: str, job_id: str) -> str:
    res = client.post(
        MATCH_ENDPOINT,
        headers={"X-User-Id": user_id},
        json={"resume_id": resume_id, "job_description_id": job_id},
    )
    assert res.status_code == 200, res.text
    return res.json()["data"]["id"]


def test_skill_gap_categories_priority_confidence_and_dedup():
    uid = str(uuid.uuid4())
    try:
        resume_id = _seed_resume(uid, with_skills=True, python_months=36)
        job_id = _seed_job(uid, include_duplicates=True)
        match_id = _create_match(uid, resume_id, job_id)

        resp = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid},
            json={
                "resume_id": resume_id,
                "job_description_id": job_id,
                "match_result_id": match_id,
                "use_ai": False,
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        assert data["match_result_id"] == match_id
        assert data["cached"] is False
        assert 0.0 <= data["skill_coverage_percentage"] <= 100.0
        assert data["ai_summary"]
        assert isinstance(data["learning_recommendations"], list)

        items_by_name = {it["skill_name"]: it for it in data["items"]}
        # Duplicate python prevented -> 5 unique skills
        assert len(data["items"]) == 5

        # Strong Match: Python (Advanced >= Advanced) -> Matched & Low priority
        assert items_by_name["Python"]["gap_category"] == "Strong Match"
        assert items_by_name["Python"]["comparison_status"] == "Matched"
        assert items_by_name["Python"]["priority"] == "Low"
        assert items_by_name["Python"]["candidate_proficiency"] == "Advanced"
        assert items_by_name["Python"]["expected_proficiency"] == "Advanced"
        assert len(items_by_name["Python"]["resume_evidence"]) >= 1

        # Related Skill: PostgreSQL (candidate has MySQL in Database) -> Partially Matched
        assert items_by_name["PostgreSQL"]["gap_category"] == "Related Skill"
        assert items_by_name["PostgreSQL"]["comparison_status"] == "Partially Matched"
        assert items_by_name["PostgreSQL"]["priority"] == "High"  # Mandatory + Related

        # Needs Improvement: Docker (candidate Beginner < Expert expected) -> Partially Matched
        assert items_by_name["Docker"]["gap_category"] == "Needs Improvement"
        assert items_by_name["Docker"]["comparison_status"] == "Partially Matched"
        assert items_by_name["Docker"]["priority"] == "Medium"  # Preferred + Needs Improvement
        assert items_by_name["Docker"]["skill_bucket"] == "Tools & Frameworks"
        assert items_by_name["Docker"]["learning_recommendation"]

        # Related Skill or Missing Skill
        assert items_by_name["Kubernetes"]["gap_category"] in ("Related Skill", "Missing Skill")

        # Optional requirement gets Low priority
        assert items_by_name["Terraform"]["priority"] == "Low"
        assert items_by_name["Terraform"]["priority_tier"] == "Low"

        # Verify summary buckets & coverage math
        summary = data["summary"]
        assert summary["matched_count"] == len(data["matched_skills"]) == 1
        assert summary["partially_matched_count"] == len(data["partially_matched_skills"])
        assert summary["missing_skills_count"] == len(data["missing_skills"])
        expected_cov = round(
            ((summary["matched_count"] + 0.5 * summary["partially_matched_count"]) / 5) * 100.0,
            1,
        )
        assert data["skill_coverage_percentage"] == expected_cov
        assert summary["skill_coverage_percentage"] == expected_cov

        for it in data["items"]:
            assert it["priority"] in ("Critical", "High", "Medium", "Low")
            assert it["priority_tier"] in ("High", "Medium", "Low")
            assert it["comparison_status"] in ("Matched", "Partially Matched", "Missing")
            assert 0.0 <= it["confidence"] <= 1.0
            assert len(it["job_evidence"]) >= 1
            assert it["gap_explanation"]
    finally:
        _cleanup_user(uid)


def test_categorized_missing_technical_tools_soft_and_feature38_reuse():
    uid = str(uuid.uuid4())
    try:
        resume_id = _seed_resume(uid, with_skills=True, include_soft_skill=True)
        job_id = _seed_job(uid, include_soft_and_framework=True, with_report=True)
        match_id = _create_match(uid, resume_id, job_id)

        resp = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid},
            json={
                "resume_id": resume_id,
                "job_description_id": job_id,
                "match_result_id": match_id,
                "use_ai": False,
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        summary = data["summary"]
        items_by_name = {it["skill_name"]: it for it in data["items"]}

        # Feature #38 JobDescriptionReport skill (FastAPI) reused
        assert data["ai_metadata"]["reused_feature_38_report"] is True
        assert "FastAPI" in items_by_name
        assert items_by_name["FastAPI"]["comparison_status"] == "Missing"
        assert "FastAPI" in summary["missing_tools_and_frameworks"]
        assert "React" in summary["missing_tools_and_frameworks"]

        # Soft skills evaluated: Communication matched, Stakeholder Management missing
        assert items_by_name["Communication"]["skill_bucket"] == "Soft Skill"
        assert items_by_name["Communication"]["comparison_status"] == "Matched"
        assert items_by_name["Stakeholder Management"]["skill_bucket"] == "Soft Skill"
        assert items_by_name["Stakeholder Management"]["comparison_status"] == "Missing"
        assert "Stakeholder Management" in summary["missing_soft_skills"]
        assert "Docker" in summary["skills_needing_improvement"]
    finally:
        _cleanup_user(uid)


def test_missing_skill_and_unverifiable_skill():
    uid = str(uuid.uuid4())
    try:
        resume_id = _seed_resume(uid, with_skills=True)
        db = SessionLocal()
        try:
            jd = JobDescription(
                user_id=uuid.UUID(uid),
                job_title="Product Designer",
                company_name="Beta Inc",
                raw_description="Must know Figma and Design Systems.",
                content_hash=uuid.uuid4().hex,
            )
            db.add(jd)
            db.flush()
            db.add(
                JobRequirementAnalysis(
                    job_description_id=jd.id,
                    user_id=uuid.UUID(uid),
                    technical_skills=[
                        {"name": "Figma", "category": "Design", "importance": "Mandatory", "evidence": "Must know Figma"}
                    ],
                    content_hash=jd.content_hash,
                )
            )
            db.commit()
            job_id = str(jd.id)
        finally:
            db.close()

        match_id = _create_match(uid, resume_id, job_id)
        resp = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid},
            json={"resume_id": resume_id, "job_description_id": job_id, "match_result_id": match_id, "use_ai": False},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        item = data["items"][0]
        assert item["gap_category"] == "Missing Skill"
        assert item["comparison_status"] == "Missing"
        assert item["priority"] == "Critical"
        assert item["priority_tier"] == "High"
        assert data["skill_coverage_percentage"] == 0.0
        assert "Figma" in data["summary"]["missing_tools_and_frameworks"]

        # Case 2: Resume has experience but zero extracted skills -> Not Verifiable
        db = SessionLocal()
        try:
            r2 = Resume(
                user_id=uuid.UUID(uid),
                original_filename="no_skills.pdf",
                storage_key=f"test/{uuid.uuid4()}.pdf",
                file_type="pdf",
                file_size=5000,
                processing_status="COMPLETED",
            )
            db.add(r2)
            db.flush()
            db.add(Experience(resume_id=r2.id, user_id=uuid.UUID(uid), company="X", job_title="Dev", duration_months=12))
            db.commit()
            r2_id = str(r2.id)
        finally:
            db.close()

        m2_id = _create_match(uid, r2_id, job_id)
        resp2 = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid},
            json={"resume_id": r2_id, "job_description_id": job_id, "match_result_id": m2_id, "use_ai": False},
        )
        assert resp2.status_code == 200, resp2.text
        item2 = resp2.json()["data"]["items"][0]
        assert item2["gap_category"] == "Not Verifiable"
        assert item2["comparison_status"] == "Missing"
        assert item2["priority"] == "Critical"
    finally:
        _cleanup_user(uid)


def test_invalid_ids_missing_prerequisites_and_unauthorized_access():
    uid1 = str(uuid.uuid4())
    uid2 = str(uuid.uuid4())
    try:
        resume_id = _seed_resume(uid1, with_skills=True)
        job_id = _seed_job(uid1)

        # Invalid UUID format -> 400
        bad_resume = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid1},
            json={"resume_id": "not-a-uuid", "job_description_id": job_id, "use_ai": False},
        )
        assert bad_resume.status_code == 400

        bad_job = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid1},
            json={"resume_id": resume_id, "job_description_id": "bad-job-id", "use_ai": False},
        )
        assert bad_job.status_code == 400

        # Non-existent UUIDs -> 404
        missing_resume = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid1},
            json={"resume_id": str(uuid.uuid4()), "job_description_id": job_id, "use_ai": False},
        )
        assert missing_resume.status_code == 404

        missing_job = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid1},
            json={"resume_id": resume_id, "job_description_id": str(uuid.uuid4()), "use_ai": False},
        )
        assert missing_job.status_code == 404

        # Missing Feature #39 match result -> 422
        resp_no_match = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid1},
            json={"resume_id": resume_id, "job_description_id": job_id, "use_ai": False},
        )
        assert resp_no_match.status_code == 422

        # Missing resume analysis -> 422
        empty_resume_id = _seed_resume(uid1, with_skills=False)
        resp_no_resume_analysis = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid1},
            json={"resume_id": empty_resume_id, "job_description_id": job_id, "use_ai": False},
        )
        assert resp_no_resume_analysis.status_code == 422

        # Create match and analysis for uid1, then test uid2 unauthorized access -> 403
        match_id = _create_match(uid1, resume_id, job_id)
        ok_resp = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid1},
            json={"resume_id": resume_id, "job_description_id": job_id, "match_result_id": match_id, "use_ai": False},
        )
        assert ok_resp.status_code == 200
        analysis_id = ok_resp.json()["data"]["id"]

        _seed_user(uid2)
        unauth_get = client.get(f"{SKILL_GAP_ENDPOINT}/{analysis_id}", headers={"X-User-Id": uid2})
        assert unauth_get.status_code == 403

        unauth_regen = client.post(f"{SKILL_GAP_ENDPOINT}/{analysis_id}/regenerate", headers={"X-User-Id": uid2})
        assert unauth_regen.status_code == 403

        unauth_job = client.get(f"{SKILL_GAP_ENDPOINT}/job/{job_id}", headers={"X-User-Id": uid2})
        assert unauth_job.status_code in (403, 404)
    finally:
        _cleanup_user(uid1)
        _cleanup_user(uid2)


def test_persistence_get_by_job_and_regeneration():
    uid = str(uuid.uuid4())
    try:
        resume_id = _seed_resume(uid, with_skills=True)
        job_id = _seed_job(uid)
        match_id = _create_match(uid, resume_id, job_id)

        first = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid},
            json={"resume_id": resume_id, "job_description_id": job_id, "match_result_id": match_id, "use_ai": False},
        )
        assert first.status_code == 200
        d1 = first.json()["data"]
        assert d1["version_number"] == 1

        # Cached hit
        cached = client.post(
            f"{SKILL_GAP_ENDPOINT}/analyze",
            headers={"X-User-Id": uid},
            json={"resume_id": resume_id, "job_description_id": job_id, "match_result_id": match_id, "use_ai": False},
        )
        assert cached.status_code == 200
        assert cached.json()["data"]["cached"] is True

        # List analyses
        listed = client.get(f"{SKILL_GAP_ENDPOINT}?job_description_id={job_id}", headers={"X-User-Id": uid})
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["data"][0]["skill_coverage_percentage"] == d1["skill_coverage_percentage"]

        # GET by ID and GET by job_id
        by_id = client.get(f"{SKILL_GAP_ENDPOINT}/{d1['id']}", headers={"X-User-Id": uid})
        assert by_id.status_code == 200
        assert by_id.json()["data"]["id"] == d1["id"]

        by_job = client.get(f"{SKILL_GAP_ENDPOINT}/job/{job_id}", headers={"X-User-Id": uid})
        assert by_job.status_code == 200
        assert by_job.json()["data"]["id"] == d1["id"]

        # Regenerate increments version_number
        regen = client.post(
            f"{SKILL_GAP_ENDPOINT}/{d1['id']}/regenerate?use_ai=false",
            headers={"X-User-Id": uid},
        )
        assert regen.status_code == 200
        d2 = regen.json()["data"]
        assert d2["id"] == d1["id"]
        assert d2["version_number"] == 2
        assert d2["cached"] is False
    finally:
        _cleanup_user(uid)


def test_ai_success_and_graceful_fallback_on_ollama_failures():
    uid = str(uuid.uuid4())
    try:
        resume_id = _seed_resume(uid, with_skills=True)
        db = SessionLocal()
        try:
            jd = JobDescription(
                user_id=uuid.UUID(uid),
                job_title="Product Designer",
                company_name="Gamma",
                raw_description="Must know Figma for design systems.",
                content_hash=uuid.uuid4().hex,
            )
            db.add(jd)
            db.flush()
            db.add(
                JobRequirementAnalysis(
                    job_description_id=jd.id,
                    user_id=uuid.UUID(uid),
                    technical_skills=[
                        {"name": "Figma", "category": "Design", "importance": "Mandatory", "evidence": "Must know Figma"}
                    ],
                    content_hash=jd.content_hash,
                )
            )
            db.commit()
            job_id = str(jd.id)
        finally:
            db.close()

        match_id = _create_match(uid, resume_id, job_id)

        # Case 1: LangChain + ChatOllama unavailable -> graceful fallback
        with patch(
            "app.services.skill_gap.service.SkillGapAIAnalyzer.analyze_gaps",
            new=AsyncMock(side_effect=OllamaUnavailableError("Connection refused")),
        ):
            resp_down = client.post(
                f"{SKILL_GAP_ENDPOINT}/analyze",
                headers={"X-User-Id": uid},
                json={"resume_id": resume_id, "job_description_id": job_id, "match_result_id": match_id, "use_ai": True},
            )
        assert resp_down.status_code == 200, resp_down.text
        d_down = resp_down.json()["data"]
        assert d_down["ai_metadata"]["ai_status"] == "fallback"
        assert d_down["items"][0]["gap_category"] == "Missing Skill"
        assert d_down["items"][0]["priority"] == "Critical"
        assert d_down["ai_summary"]
        assert len(d_down["learning_recommendations"]) == 1

        # Case 2: Invalid / malformed LLM structured output -> graceful fallback
        with patch(
            "app.services.skill_gap.service.SkillGapAIAnalyzer.analyze_gaps",
            new=AsyncMock(side_effect=AIOutputValidationError("Malformed JSON")),
        ):
            resp_bad = client.post(
                f"{SKILL_GAP_ENDPOINT}/analyze",
                headers={"X-User-Id": uid},
                json={
                    "resume_id": resume_id,
                    "job_description_id": job_id,
                    "match_result_id": match_id,
                    "regenerate": True,
                    "use_ai": True,
                },
            )
        assert resp_bad.status_code == 200, resp_bad.text
        assert resp_bad.json()["data"]["ai_metadata"]["ai_status"] == "fallback"

        # Case 3: Successful LangChain AI structured output -> AI summary + recommendations persisted
        ai_ok = SkillGapAIStructuredOutput(
            overall_explanation="Candidate lacks Figma design-system tooling required for this product role.",
            unmatched_evaluations=[
                SkillGapAISemanticEval(
                    skill="Figma",
                    gap_category="Missing Skill",
                    related_skill="InventedToolNotInResume",
                    confidence=0.92,
                    explanation="Figma is not evidenced in the candidate's backend-focused resume.",
                    learning_recommendation="Complete Figma Fundamentals and build a reusable component library.",
                )
            ],
            learning_recommendations=[
                SkillGapAILearningRec(
                    skill_name="Figma",
                    reason="Essential UI prototyping tool for the target role.",
                    learning_steps=["Learn Auto Layout and Variants", "Build a 5-screen prototype"],
                    practice_project="Design a responsive SaaS dashboard UI kit in Figma.",
                    estimated_effort="2 weeks",
                )
            ],
        )
        with patch(
            "app.services.skill_gap.service.SkillGapAIAnalyzer.analyze_gaps",
            new=AsyncMock(return_value=ai_ok),
        ):
            resp_ok = client.post(
                f"{SKILL_GAP_ENDPOINT}/analyze",
                headers={"X-User-Id": uid},
                json={
                    "resume_id": resume_id,
                    "job_description_id": job_id,
                    "match_result_id": match_id,
                    "regenerate": True,
                    "use_ai": True,
                },
            )
        assert resp_ok.status_code == 200, resp_ok.text
        d_ok = resp_ok.json()["data"]
        assert d_ok["ai_metadata"]["ai_status"] == "success"
        assert "Figma design-system tooling" in d_ok["ai_summary"]
        assert d_ok["learning_recommendations"][0]["source_type"] == "ai"
        assert d_ok["learning_recommendations"][0]["practice_project"].startswith("Design a responsive")
        # Hallucinated related_skill was stripped
        assert d_ok["items"][0]["resume_evidence"] == []
    finally:
        _cleanup_user(uid)
