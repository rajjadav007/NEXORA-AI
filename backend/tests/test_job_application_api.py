"""
Integration & Unit Tests for AI-Powered Job Application Tracking & Management
Phase 7 | Feature 46
"""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.main import app
from app.models.job_application import (
    ApplicationInterview,
    ApplicationReminder,
    ApplicationStatusHistory,
    JobApplication,
)
from app.models.job_description import JobDescription
from app.schemas.job_application import AIApplicationInsightsOutput
from app.services.job_application.ai_insights import ApplicationInsightsAIEngine
from app.services.quality_score.ai_evaluator import OllamaUnavailableError
from tests.test_learning_assistant_api import (
    _cleanup_user as _cleanup_la_user,
    _seed_full_candidate_context,
)

client = TestClient(app)
APPS_ENDPOINT = f"{settings.API_V1_PREFIX}/applications"


def _cleanup_user(user_id: str) -> None:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        for model in (
            ApplicationReminder,
            ApplicationInterview,
            ApplicationStatusHistory,
            JobApplication,
        ):
            rows = db.execute(select(model).where(model.user_id == uid)).scalars().all()
            for row in rows:
                db.delete(row)
        db.commit()
    finally:
        db.close()
    _cleanup_la_user(user_id)


def _seed_job(user_id: str) -> str:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        jd = JobDescription(
            user_id=uid,
            job_title="Staff ML Engineer",
            company_name="DeepMind Labs",
            raw_description="Build production LLM and RL systems with Python and PyTorch.",
            location="London, UK",
            employment_type="Full-time",
            source_url="https://example.com/jobs/staff-ml",
            content_hash=uuid.uuid4().hex,
            mandatory_skills=["Python", "PyTorch"],
            preferred_skills=["LangGraph"],
        )
        db.add(jd)
        db.commit()
        return str(jd.id)
    finally:
        db.close()


def _sample_insights() -> AIApplicationInsightsOutput:
    return AIApplicationInsightsOutput(
        pipeline_summary="You have 2 active applications with 1 interview scheduled.",
        follow_up_opportunities=["Follow up with DeepMind Labs recruiter."],
        preparation_suggestions=["Review PyTorch distributed training concepts."],
        skill_gap_reminders=["Focus on Kubernetes deployment gaps."],
        interview_recommendations=["Complete a technical mock interview before Round 1."],
        trend_analysis="Application velocity is steady with 50% interview conversion.",
    )


def test_job_application_full_lifecycle_analytics_and_isolation():
    user_id = str(uuid.uuid4())
    other_user_id = str(uuid.uuid4())
    seeded = _seed_full_candidate_context(user_id)
    job_id = _seed_job(user_id)

    try:
        # 1. Context integration
        ctx_res = client.get(f"{APPS_ENDPOINT}/context", headers={"X-User-Id": user_id})
        assert ctx_res.status_code == 200
        assert len(ctx_res.json()["data"]["nexora_jobs"]) >= 1

        # 2. Create from Nexora job listing
        create_nexora = client.post(
            APPS_ENDPOINT,
            json={
                "job_description_id": job_id,
                "resume_id": seeded["resume_id"],
                "status": "applied",
                "recruiter_name": "Elena Rostova",
                "recruiter_email": "elena@deepmind.example.com",
            },
            headers={"X-User-Id": user_id},
        )
        assert create_nexora.status_code == 201
        app1 = create_nexora.json()["data"]
        app1_id = app1["id"]
        assert app1["source_type"] == "nexora_job"
        assert app1["job_title"] == "Staff ML Engineer"
        assert app1["company_name"] == "DeepMind Labs"
        assert len(app1["status_history"]) == 1

        # 3. Duplicate prevention -> 409
        dup_res = client.post(
            APPS_ENDPOINT,
            json={"job_description_id": job_id, "status": "interested"},
            headers={"X-User-Id": user_id},
        )
        assert dup_res.status_code == 409

        # 4. Manual job application creation + edit
        create_manual = client.post(
            APPS_ENDPOINT,
            json={
                "job_title": "AI Platform Engineer",
                "company_name": "Anthropic",
                "job_category": "AI/ML",
                "status": "applied",
                "application_url": "https://anthropic.com/careers/ai-platform",
                "notes": "Submitted referral.",
            },
            headers={"X-User-Id": user_id},
        )
        assert create_manual.status_code == 201
        app2_id = create_manual.json()["data"]["id"]

        edit_res = client.patch(
            f"{APPS_ENDPOINT}/{app2_id}",
            json={"notes": "Updated referral note.", "documents": [{"name": "Cover Letter", "doc_type": "pdf"}]},
            headers={"X-User-Id": user_id},
        )
        assert edit_res.status_code == 200
        assert edit_res.json()["data"]["notes"] == "Updated referral note."
        assert len(edit_res.json()["data"]["documents"]) == 1

        # 5. Status update & history
        st_res = client.patch(
            f"{APPS_ENDPOINT}/{app1_id}/status",
            json={"status": "interview_scheduled", "note": "Recruiter booked technical screen"},
            headers={"X-User-Id": user_id},
        )
        assert st_res.status_code == 200
        assert st_res.json()["data"]["status"] == "interview_scheduled"
        assert len(st_res.json()["data"]["status_history"]) == 2

        # 6. Search & Filter
        filt_res = client.get(
            f"{APPS_ENDPOINT}?company=DeepMind&status=interview_scheduled",
            headers={"X-User-Id": user_id},
        )
        assert filt_res.status_code == 200
        assert filt_res.json()["total"] == 1
        assert filt_res.json()["dashboard"]["total_applications"] == 2

        # 7. Interview Scheduling
        iv_res = client.post(
            f"{APPS_ENDPOINT}/{app1_id}/interviews",
            json={
                "interview_date": "2026-12-10",
                "interview_time": "14:00",
                "interview_type": "technical",
                "interview_round": "Round 1",
                "location_or_url": "https://meet.example.com/123",
            },
            headers={"X-User-Id": user_id},
        )
        assert iv_res.status_code == 201
        iv_id = iv_res.json()["id"]

        iv_upd = client.patch(
            f"{APPS_ENDPOINT}/{app1_id}/interviews/{iv_id}",
            json={"result": "passed"},
            headers={"X-User-Id": user_id},
        )
        assert iv_upd.status_code == 200
        assert iv_upd.json()["result"] == "passed"

        # 8. Follow-up Reminders (overdue + completion)
        past_due = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        rem_res = client.post(
            f"{APPS_ENDPOINT}/{app1_id}/reminders",
            json={
                "reminder_type": "recruiter_follow_up",
                "title": "Send thank-you note",
                "due_at": past_due,
            },
            headers={"X-User-Id": user_id},
        )
        assert rem_res.status_code == 201
        rem_data = rem_res.json()
        assert rem_data["is_overdue"] is True

        rem_done = client.patch(
            f"{APPS_ENDPOINT}/reminders/{rem_data['id']}",
            json={"is_completed": True},
            headers={"X-User-Id": user_id},
        )
        assert rem_done.status_code == 200
        assert rem_done.json()["is_completed"] is True

        # 9. Real DB Analytics
        an_res = client.get(f"{APPS_ENDPOINT}/analytics", headers={"X-User-Id": user_id})
        assert an_res.status_code == 200
        an_data = an_res.json()["data"]
        assert an_data["dashboard"]["total_applications"] == 2
        assert an_data["interview_conversion_rate"] == 50.0
        assert an_data["response_rate"] == 50.0

        # 10. AI Insights (mocked Ollama) + Ollama 503
        with patch.object(
            ApplicationInsightsAIEngine,
            "generate_insights",
            new=AsyncMock(return_value=_sample_insights()),
        ):
            ins_res = client.post(f"{APPS_ENDPOINT}/insights", headers={"X-User-Id": user_id})
            assert ins_res.status_code == 200
            assert "pipeline_summary" in ins_res.json()["data"]

        with patch.object(
            ApplicationInsightsAIEngine,
            "generate_insights",
            new=AsyncMock(side_effect=OllamaUnavailableError("Offline")),
        ):
            ins_503 = client.post(f"{APPS_ENDPOINT}/insights", headers={"X-User-Id": user_id})
            assert ins_503.status_code == 503

        # 11. Multi-user isolation & invalid IDs
        iso_res = client.get(f"{APPS_ENDPOINT}/{app1_id}", headers={"X-User-Id": other_user_id})
        assert iso_res.status_code == 403

        bad_id = client.get(f"{APPS_ENDPOINT}/not-a-uuid", headers={"X-User-Id": user_id})
        assert bad_id.status_code == 400

        not_found = client.get(f"{APPS_ENDPOINT}/{uuid.uuid4()}", headers={"X-User-Id": user_id})
        assert not_found.status_code == 404

        # 12. Graceful handling if linked JobDescription is deleted
        db = SessionLocal()
        try:
            jd_obj = db.execute(select(JobDescription).where(JobDescription.id == uuid.UUID(job_id))).scalar_one()
            db.delete(jd_obj)
            db.commit()
        finally:
            db.close()

        after_del_jd = client.get(f"{APPS_ENDPOINT}/{app1_id}", headers={"X-User-Id": user_id})
        assert after_del_jd.status_code == 200
        assert after_del_jd.json()["data"]["job_description_id"] is None
        assert after_del_jd.json()["data"]["job_title"] == "Staff ML Engineer"

        # 13. Delete application
        del_res = client.delete(f"{APPS_ENDPOINT}/{app2_id}", headers={"X-User-Id": user_id})
        assert del_res.status_code == 200
    finally:
        _cleanup_user(user_id)
