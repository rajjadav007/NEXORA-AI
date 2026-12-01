"""
Integration & Unit Tests for Learning Progress Tracking & Performance Analytics
Phase 7 | Feature 42
"""

import uuid
from datetime import datetime, timedelta, timezone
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
from app.models.learning_progress import (
    LearningGoal,
    LearningStudyLog,
    LearningTaskProgress,
)
from app.models.resume import Resume
from app.models.roadmap import Roadmap, RoadmapItem
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.models.skills import ResumeSkill
from app.models.user import User
from app.schemas.learning_progress import AILearningInsightsStructuredOutput
from app.services.quality_score.ai_evaluator import OllamaUnavailableError

client = TestClient(app)
LP_ENDPOINT = f"{settings.API_V1_PREFIX}/learning-progress"
ROADMAP_ENDPOINT = f"{settings.API_V1_PREFIX}/roadmaps"
MATCH_ENDPOINT = f"{settings.API_V1_PREFIX}/job-matches"
SKILL_GAP_ENDPOINT = f"{settings.API_V1_PREFIX}/skill-gaps"


def _cleanup_user(user_id: str) -> None:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        for model in (
            LearningGoal,
            LearningStudyLog,
            LearningTaskProgress,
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


def _seed_roadmap(user_id: str, total_weeks: int = 2) -> dict:
    uid = uuid.UUID(user_id)
    db = SessionLocal()
    try:
        user = db.execute(select(User).where(User.id == uid)).scalar_one_or_none()
        if not user:
            db.add(User(id=uid, email=f"lp_{user_id[:8]}@nexora.local"))
            db.commit()

        resume = Resume(
            user_id=uid,
            original_filename="lp_candidate.pdf",
            storage_key=f"test/{uuid.uuid4()}.pdf",
            file_type="pdf",
            file_size=10240,
            processing_status="COMPLETED",
        )
        db.add(resume)
        db.flush()

        db.add(
            ResumeSkill(
                resume_id=resume.id,
                user_id=uid,
                original_name="Python",
                canonical_name="Python",
                category="Programming Languages",
                skill_type="technical",
                source_sections=["skills"],
                source_evidence=["Python projects"],
                occurrence_count=2,
            )
        )
        db.add(
            Experience(
                resume_id=resume.id,
                user_id=uid,
                company="Nexora",
                job_title="Software Engineer",
                duration_months=24,
                technologies=["Python"],
            )
        )

        jd = JobDescription(
            user_id=uid,
            job_title="Cloud Backend Engineer",
            company_name="ScaleCorp",
            raw_description="Hiring Cloud Backend Engineer skilled in Python, PostgreSQL, Docker, Kubernetes.",
            content_hash=uuid.uuid4().hex,
        )
        db.add(jd)
        db.flush()

        tech_skills = [
            {"name": "Python", "category": "Programming Language", "importance": "Mandatory", "evidence": "Python"},
            {"name": "PostgreSQL", "category": "Database", "importance": "Mandatory", "evidence": "PostgreSQL"},
            {"name": "Docker", "category": "Tool & Platform", "importance": "Mandatory", "evidence": "Docker"},
            {"name": "Kubernetes", "category": "Tool & Platform", "importance": "Preferred", "evidence": "Kubernetes"},
        ]
        cls_skills = [
            {"name": "Python", "category": "Programming Language", "classification": "Mandatory", "expected_proficiency": "Intermediate", "evidence": "Python"},
            {"name": "PostgreSQL", "category": "Database", "classification": "Mandatory", "expected_proficiency": "Intermediate", "evidence": "PostgreSQL"},
            {"name": "Docker", "category": "Tool & Platform", "classification": "Mandatory", "expected_proficiency": "Intermediate", "evidence": "Docker"},
            {"name": "Kubernetes", "category": "Tool & Platform", "classification": "Preferred", "expected_proficiency": "Intermediate", "evidence": "Kubernetes"},
        ]
        db.add(
            JobRequirementAnalysis(
                job_description_id=jd.id,
                user_id=uid,
                technical_skills=tech_skills,
                experience={"minimum_years": 2},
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

    rm_res = client.post(
        f"{ROADMAP_ENDPOINT}/generate",
        headers={"X-User-Id": user_id},
        json={
            "resume_id": resume_id,
            "job_description_id": job_id,
            "skill_gap_analysis_id": gap_id,
            "daily_hours": 2.0,
            "total_duration_weeks": total_weeks,
            "current_skill_level": "intermediate",
            "preferred_learning_method": "hands_on",
            "use_ai": False,
        },
    )
    assert rm_res.status_code == 200, rm_res.text
    return rm_res.json()["data"]


def test_empty_roadmap_scenario_and_auth_checks():
    # Missing auth -> 401
    unauth = client.get(f"{LP_ENDPOINT}/dashboard")
    assert unauth.status_code == 401

    # Invalid UUID -> 400
    bad_user = client.get(f"{LP_ENDPOINT}/dashboard", headers={"X-User-Id": "not-a-uuid"})
    assert bad_user.status_code == 400

    # New user with no roadmaps -> valid empty-state response
    uid = str(uuid.uuid4())
    try:
        res = client.get(f"{LP_ENDPOINT}/dashboard", headers={"X-User-Id": uid})
        assert res.status_code == 200, res.text
        data = res.json()["data"]
        assert data["has_roadmap"] is False
        assert data["roadmap_summary"] is None
        assert data["analytics"]["total_tasks"] == 0
        assert data["analytics"]["overall_completion_percentage"] == 0.0
        assert data["analytics"]["roadmap_completion_status"] == "not_started"
        assert len(data["activity_calendar"]["days"]) >= 28
        assert data["activity_calendar"]["active_learning_days"] == 0
        assert data["tasks"] == []
    finally:
        _cleanup_user(uid)


def test_task_progress_study_time_no_duplicates_and_persistence():
    uid = str(uuid.uuid4())
    try:
        rm = _seed_roadmap(uid)
        items = rm["items"]
        assert len(items) >= 3
        first_item = items[0]
        second_item = items[1]
        today = datetime.now(timezone.utc).date()
        yesterday = today - timedelta(days=1)

        # 1. Update first task to in_progress with study hours and notes
        p1 = client.patch(
            f"{LP_ENDPOINT}/tasks/{first_item['id']}",
            headers={"X-User-Id": uid},
            json={
                "status": "in_progress",
                "progress_percentage": 45.0,
                "actual_hours": 1.5,
                "study_date": yesterday.isoformat(),
                "notes": "Read core docs and built test script.",
            },
        )
        assert p1.status_code == 200, p1.text
        t1 = p1.json()["data"]
        assert t1["status"] == "in_progress"
        assert t1["progress_percentage"] == 45.0
        assert t1["actual_hours"] == 1.5
        assert t1["notes"] == "Read core docs and built test script."

        # 2. Log additional study session today on same task -> updates same row, no duplicate
        s1 = client.post(
            f"{LP_ENDPOINT}/study-logs",
            headers={"X-User-Id": uid},
            json={
                "roadmap_item_id": first_item["id"],
                "study_date": today.isoformat(),
                "study_hours": 1.0,
                "notes": "Finished lab exercises.",
            },
        )
        assert s1.status_code == 200, s1.text
        assert s1.json()["data"]["actual_hours"] == 2.5
        assert s1.json()["logged_hours_on_date"] == 1.0

        # Log second session same day -> increments same daily log row (no duplicate)
        s2 = client.post(
            f"{LP_ENDPOINT}/study-logs",
            headers={"X-User-Id": uid},
            json={
                "roadmap_item_id": first_item["id"],
                "study_date": today.isoformat(),
                "study_hours": 0.5,
            },
        )
        assert s2.status_code == 200, s2.text
        assert s2.json()["data"]["actual_hours"] == 3.0
        assert s2.json()["logged_hours_on_date"] == 1.5

        # 3. Complete first task and record completion date
        p2 = client.patch(
            f"{LP_ENDPOINT}/tasks/{first_item['id']}",
            headers={"X-User-Id": uid},
            json={"status": "completed"},
        )
        assert p2.status_code == 200, p2.text
        assert p2.json()["data"]["status"] == "completed"
        assert p2.json()["data"]["progress_percentage"] == 100.0
        assert p2.json()["data"]["completed_at"] is not None

        # 4. Update second task to in_progress
        p3 = client.patch(
            f"{LP_ENDPOINT}/tasks/{second_item['id']}",
            headers={"X-User-Id": uid},
            json={"status": "in_progress", "actual_hours": 0.75},
        )
        assert p3.status_code == 200, p3.text

        # 5. Verify DB has zero duplicate LearningTaskProgress or LearningStudyLog rows
        db = SessionLocal()
        try:
            prog_rows = db.execute(
                select(LearningTaskProgress).where(
                    LearningTaskProgress.user_id == uuid.UUID(uid),
                    LearningTaskProgress.roadmap_item_id == uuid.UUID(first_item["id"]),
                )
            ).scalars().all()
            assert len(prog_rows) == 1

            log_rows = db.execute(
                select(LearningStudyLog).where(
                    LearningStudyLog.user_id == uuid.UUID(uid),
                    LearningStudyLog.roadmap_item_id == uuid.UUID(first_item["id"]),
                    LearningStudyLog.study_date == today,
                )
            ).scalars().all()
            assert len(log_rows) == 1
            assert log_rows[0].study_hours == 1.5
        finally:
            db.close()

        # 6. Verify dashboard persistence on fresh GET (simulating page refresh)
        dash_res = client.get(
            f"{LP_ENDPOINT}/dashboard?roadmap_id={rm['id']}&year={today.year}&month={today.month}",
            headers={"X-User-Id": uid},
        )
        assert dash_res.status_code == 200, dash_res.text
        dash = dash_res.json()["data"]
        analytics = dash["analytics"]

        assert dash["has_roadmap"] is True
        assert analytics["total_tasks"] == len(items)
        assert analytics["completed_tasks"] == 1
        assert analytics["in_progress_tasks"] == 1
        assert analytics["pending_tasks"] == len(items) - 2
        assert analytics["total_learning_hours"] == 3.75
        assert analytics["roadmap_completion_status"] == "in_progress"
        expected_pct = round((1 / len(items)) * 100.0, 1)
        assert analytics["overall_completion_percentage"] == expected_pct

        # Skill-wise analytics check
        skill_map = {s["skill_name"]: s for s in analytics["skill_progress"]}
        assert first_item["skill_name"] in skill_map
        first_skill_stats = skill_map[first_item["skill_name"]]
        assert first_skill_stats["completed_tasks"] >= 1
        assert first_skill_stats["actual_hours"] >= 3.0
        assert first_skill_stats["completion_percentage"] > 0

        # Calendar & streak check (yesterday + today active = 2-day streak)
        cal = dash["activity_calendar"]
        assert cal["total_active_days"] == 2
        assert cal["current_streak_days"] == 2
        assert len(cal["weekly_activity_trends"]) == 8
        assert len(analytics["daily_learning_time"]) == 14
        assert len(analytics["weekly_learning_time"]) == 8
        assert len(analytics["monthly_learning_activity"]) == 6
    finally:
        _cleanup_user(uid)


def test_goals_upsert_insights_and_delayed_tasks():
    uid = str(uuid.uuid4())
    try:
        rm = _seed_roadmap(uid, total_weeks=2)
        items = rm["items"]

        # Backdate roadmap creation by 10 days to trigger missed/delayed tasks in Week 1
        db = SessionLocal()
        try:
            rm_rec = db.execute(select(Roadmap).where(Roadmap.id == uuid.UUID(rm["id"]))).scalar_one()
            rm_rec.created_at = datetime.now(timezone.utc) - timedelta(days=10)
            db.commit()
        finally:
            db.close()

        # Set goals twice -> must upsert cleanly without duplicate rows
        g1 = client.put(
            f"{LP_ENDPOINT}/goals",
            headers={"X-User-Id": uid},
            json={
                "roadmap_id": rm["id"],
                "daily_study_target_hours": 1.5,
                "weekly_study_target_hours": 8.0,
                "weekly_tasks_target": 3,
                "active_days_per_week_target": 4,
            },
        )
        assert g1.status_code == 200, g1.text

        g2 = client.put(
            f"{LP_ENDPOINT}/goals",
            headers={"X-User-Id": uid},
            json={
                "roadmap_id": rm["id"],
                "daily_study_target_hours": 2.0,
                "weekly_study_target_hours": 10.0,
                "weekly_tasks_target": 4,
                "active_days_per_week_target": 5,
            },
        )
        assert g2.status_code == 200, g2.text
        assert g2.json()["data"]["goal"]["daily_study_target_hours"] == 2.0
        assert g2.json()["data"]["goal"]["weekly_tasks_target"] == 4

        db = SessionLocal()
        try:
            goals = db.execute(
                select(LearningGoal).where(LearningGoal.user_id == uuid.UUID(uid))
            ).scalars().all()
            assert len(goals) == 1
        finally:
            db.close()

        # Log 2.5h today -> daily goal (2.0h) should be marked met
        client.patch(
            f"{LP_ENDPOINT}/tasks/{items[0]['id']}",
            headers={"X-User-Id": uid},
            json={"status": "completed", "actual_hours": 2.5},
        )
        goals_after = client.get(
            f"{LP_ENDPOINT}/goals?roadmap_id={rm['id']}",
            headers={"X-User-Id": uid},
        )
        assert goals_after.status_code == 200
        prog = goals_after.json()["data"]["progress"]
        assert prog["daily_goal_met"] is True
        assert prog["daily_hours_logged"] == 2.5
        assert prog["weekly_tasks_completed"] >= 1

        # Deterministic insights check (includes delayed tasks from Week 1)
        ins_res = client.get(
            f"{LP_ENDPOINT}/insights?roadmap_id={rm['id']}",
            headers={"X-User-Id": uid},
        )
        assert ins_res.status_code == 200, ins_res.text
        ins = ins_res.json()["data"]
        assert len(ins["most_improved_skills"]) >= 1
        assert len(ins["missed_or_delayed_tasks"]) >= 1
        assert len(ins["attention_areas"]) >= 1
        assert ins["ai_status"] == "disabled"

        # Optional Ollama AI insights: mocked success & fallback
        mock_ai = AILearningInsightsStructuredOutput(
            summary="Strong start on your primary skill; address Week 1 pending tasks next.",
            priority_actions=["Finish overdue Week 1 exercises"],
        )
        with patch(
            "app.services.learning_progress.ai_insights.LearningInsightsAIGenerator.generate_insights",
            new=AsyncMock(return_value=mock_ai),
        ):
            ai_ok = client.get(
                f"{LP_ENDPOINT}/insights?roadmap_id={rm['id']}&use_ai=true",
                headers={"X-User-Id": uid},
            )
            assert ai_ok.status_code == 200
            assert ai_ok.json()["data"]["ai_status"] == "success"
            assert "Strong start" in ai_ok.json()["data"]["ai_summary"]

        with patch(
            "app.services.learning_progress.ai_insights.LearningInsightsAIGenerator.generate_insights",
            new=AsyncMock(side_effect=OllamaUnavailableError("offline")),
        ):
            ai_fb = client.get(
                f"{LP_ENDPOINT}/insights?roadmap_id={rm['id']}&use_ai=true",
                headers={"X-User-Id": uid},
            )
            assert ai_fb.status_code == 200
            assert ai_fb.json()["data"]["ai_status"] == "fallback"
            assert len(ai_fb.json()["data"]["attention_areas"]) >= 1
    finally:
        _cleanup_user(uid)


def test_user_isolation_and_invalid_requests():
    owner_uid = str(uuid.uuid4())
    other_uid = str(uuid.uuid4())
    try:
        rm = _seed_roadmap(owner_uid)
        task_id = rm["items"][0]["id"]

        # Other user cannot read dashboard, analytics, calendar, insights, or update tasks for owner's roadmap
        for url in (
            f"{LP_ENDPOINT}/dashboard?roadmap_id={rm['id']}",
            f"{LP_ENDPOINT}/analytics?roadmap_id={rm['id']}",
            f"{LP_ENDPOINT}/calendar?roadmap_id={rm['id']}",
            f"{LP_ENDPOINT}/insights?roadmap_id={rm['id']}",
            f"{LP_ENDPOINT}/goals?roadmap_id={rm['id']}",
        ):
            r = client.get(url, headers={"X-User-Id": other_uid})
            assert r.status_code == 403, f"Expected 403 on {url}, got {r.status_code}"

        r_patch = client.patch(
            f"{LP_ENDPOINT}/tasks/{task_id}",
            headers={"X-User-Id": other_uid},
            json={"status": "completed"},
        )
        assert r_patch.status_code == 403

        r_goal = client.put(
            f"{LP_ENDPOINT}/goals",
            headers={"X-User-Id": other_uid},
            json={
                "roadmap_id": rm["id"],
                "daily_study_target_hours": 2.0,
                "weekly_study_target_hours": 10.0,
                "weekly_tasks_target": 5,
            },
        )
        assert r_goal.status_code == 403

        # Other user's own dashboard remains isolated (empty)
        other_dash = client.get(f"{LP_ENDPOINT}/dashboard", headers={"X-User-Id": other_uid})
        assert other_dash.status_code == 200
        assert other_dash.json()["data"]["has_roadmap"] is False

        # Invalid payloads -> 422
        assert client.patch(
            f"{LP_ENDPOINT}/tasks/{task_id}",
            headers={"X-User-Id": owner_uid},
            json={},
        ).status_code == 422

        assert client.patch(
            f"{LP_ENDPOINT}/tasks/{task_id}",
            headers={"X-User-Id": owner_uid},
            json={"actual_hours": -2.0},
        ).status_code == 422

        assert client.patch(
            f"{LP_ENDPOINT}/tasks/{task_id}",
            headers={"X-User-Id": owner_uid},
            json={"actual_hours": 1.0, "add_study_hours": 1.0},
        ).status_code == 422

        future_date = (datetime.now(timezone.utc).date() + timedelta(days=5)).isoformat()
        assert client.post(
            f"{LP_ENDPOINT}/study-logs",
            headers={"X-User-Id": owner_uid},
            json={"roadmap_item_id": task_id, "study_date": future_date, "study_hours": 1.0},
        ).status_code == 422

        # Non-existent resources -> 404
        missing_id = str(uuid.uuid4())
        assert client.get(
            f"{LP_ENDPOINT}/dashboard?roadmap_id={missing_id}",
            headers={"X-User-Id": owner_uid},
        ).status_code == 404

        assert client.patch(
            f"{LP_ENDPOINT}/tasks/{missing_id}",
            headers={"X-User-Id": owner_uid},
            json={"status": "completed"},
        ).status_code == 404
    finally:
        _cleanup_user(owner_uid)
        _cleanup_user(other_uid)
