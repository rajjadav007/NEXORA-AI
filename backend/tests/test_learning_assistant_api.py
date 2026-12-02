"""
Integration & Unit Tests for AI Learning Assistant & Personalized Doubt Solver
Phase 7 | Feature 43
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.main import app
from app.models.education import Education
from app.models.experience import Experience
from app.models.job_description import JobDescription
from app.models.job_match import JobMatch
from app.models.job_requirement_analysis import JobRequirementAnalysis
from app.models.job_skill_classification import JobSkillClassification
from app.models.learning_assistant import LearningConversation, LearningMessage
from app.models.learning_progress import (
    LearningGoal,
    LearningStudyLog,
    LearningTaskProgress,
)
from app.models.personal_information import ResumePersonalInformation
from app.models.resume import Resume
from app.models.roadmap import Roadmap, RoadmapItem
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.models.skills import ResumeSkill
from app.models.user import User
from app.services.learning_assistant.ai_tutor import LearningAssistantAITutor
from app.services.quality_score.ai_evaluator import OllamaUnavailableError

client = TestClient(app)
LA_ENDPOINT = f"{settings.API_V1_PREFIX}/learning-assistant"


def _cleanup_user(user_id: str) -> None:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        for model in (
            LearningMessage,
            LearningConversation,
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
            Education,
            Experience,
            ResumePersonalInformation,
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


def _seed_full_candidate_context(user_id: str) -> dict:
    uid = uuid.UUID(user_id)
    db = SessionLocal()
    try:
        user = db.execute(select(User).where(User.id == uid)).scalar_one_or_none()
        if not user:
            db.add(User(id=uid, email=f"la_{user_id[:8]}@nexora.local"))
            db.commit()

        resume = Resume(
            user_id=uid,
            original_filename="candidate_cv.pdf",
            storage_key=f"test/{uuid.uuid4()}.pdf",
            file_type="pdf",
            file_size=12000,
            processing_status="COMPLETED",
        )
        db.add(resume)
        db.flush()

        db.add(
            ResumePersonalInformation(
                resume_id=resume.id,
                user_id=uid,
                full_name="Aarav Mehta",
                email="aarav@example.com",
            )
        )
        db.add(
            Education(
                resume_id=resume.id,
                user_id=uid,
                degree="B.Tech",
                normalized_degree="Bachelor of Technology",
                field_of_study="Computer Science",
                institution="IIT Delhi",
            )
        )
        db.add(
            Experience(
                resume_id=resume.id,
                user_id=uid,
                company="Nexora",
                job_title="Backend Developer",
                duration_months=18,
                technologies=["Python", "FastAPI"],
            )
        )
        db.add(
            ResumeSkill(
                resume_id=resume.id,
                user_id=uid,
                original_name="Python",
                canonical_name="Python",
                category="Programming Languages",
                skill_type="technical",
                source_sections=["skills"],
                source_evidence=["Python APIs"],
                occurrence_count=3,
            )
        )

        jd = JobDescription(
            user_id=uid,
            job_title="Senior Distributed Systems Engineer",
            company_name="CloudScale",
            raw_description="Build distributed services in Python, Docker, Kubernetes, and Redis.",
            content_hash=uuid.uuid4().hex,
        )
        db.add(jd)
        db.flush()

        match = JobMatch(
            user_id=uid,
            resume_id=resume.id,
            job_description_id=jd.id,
            overall_match_score=65.0,
            score_breakdown={"skill_match_score": 60.0, "experience_match_score": 70.0},
            input_hash=uuid.uuid4().hex,
        )
        db.add(match)
        db.flush()

        gap_analysis = SkillGapAnalysis(
            user_id=uid,
            resume_id=resume.id,
            job_description_id=jd.id,
            match_result_id=match.id,
            summary={"missing_count": 2, "partial_count": 1},
            skill_coverage_percentage=45.0,
            ai_summary="Focus on Kubernetes and Redis.",
            learning_recommendations=[],
            ai_metadata={},
            input_hash=uuid.uuid4().hex,
        )
        db.add(gap_analysis)
        db.flush()

        db.add(
            SkillGapItem(
                analysis_id=gap_analysis.id,
                user_id=uid,
                resume_id=resume.id,
                job_description_id=jd.id,
                match_result_id=match.id,
                skill_name="Kubernetes",
                normalized_skill_key="kubernetes",
                skill_category="Cloud and DevOps",
                requirement_importance="Must Have",
                gap_category="Missing Skill",
                comparison_status="Missing",
                priority="High",
                confidence=0.95,
                gap_explanation="Required for container orchestration.",
            )
        )
        db.add(
            SkillGapItem(
                analysis_id=gap_analysis.id,
                user_id=uid,
                resume_id=resume.id,
                job_description_id=jd.id,
                match_result_id=match.id,
                skill_name="Redis",
                normalized_skill_key="redis",
                skill_category="Databases",
                requirement_importance="Must Have",
                gap_category="Missing Skill",
                comparison_status="Missing",
                priority="Medium",
                confidence=0.9,
                gap_explanation="Required for distributed caching.",
            )
        )

        roadmap = Roadmap(
            user_id=uid,
            resume_id=resume.id,
            job_description_id=jd.id,
            skill_gap_analysis_id=gap_analysis.id,
            title="CloudScale Distributed Systems Roadmap",
            career_goal="Senior Distributed Systems Engineer",
            current_skill_level="intermediate",
            preferred_learning_method="hands_on",
            daily_hours=2.0,
            total_duration_weeks=2,
            estimated_total_hours=12.0,
            status="active",
            roadmap_data={
                "skills_to_learn": [
                    {
                        "skill_name": "Kubernetes",
                        "priority": "High",
                        "gap_category": "Missing Skill",
                        "estimated_hours": 8.0,
                        "learning_objectives": ["Understand Pods and Deployments"],
                    },
                    {
                        "skill_name": "Redis",
                        "priority": "Medium",
                        "gap_category": "Missing Skill",
                        "estimated_hours": 4.0,
                        "learning_objectives": ["Caching patterns & TTL"],
                    },
                ],
                "weekly_plans": [
                    {
                        "week_number": 1,
                        "theme": "Kubernetes Core",
                        "focus_skills": ["Kubernetes"],
                        "learning_objectives": ["Deploy stateless apps"],
                        "tasks": [],
                        "mini_project_title": "K8s API Deployment",
                        "mini_project_description": "Deploy FastAPI app to Minikube",
                    }
                ],
            },
            preferences_hash=uuid.uuid4().hex,
            created_at=datetime.now(timezone.utc) - timedelta(days=5),
        )
        db.add(roadmap)
        db.flush()

        item_active = RoadmapItem(
            roadmap_id=roadmap.id,
            user_id=uid,
            week_number=1,
            day_number=1,
            sequence_order=1,
            skill_name="Kubernetes",
            title="Master Kubernetes Pods & Services",
            description="Understand pod lifecycle, readiness probes, and ClusterIP services.",
            item_type="daily_task",
            priority="High",
            learning_objectives=["Pod lifecycle", "ClusterIP networking"],
            estimated_hours=2.0,
            status="in_progress",
        )
        item_next = RoadmapItem(
            roadmap_id=roadmap.id,
            user_id=uid,
            week_number=1,
            day_number=2,
            sequence_order=2,
            skill_name="Redis",
            title="Build Redis Cache-Aside Pattern",
            description="Implement cache-aside with TTL and eviction handling.",
            item_type="practical_exercise",
            priority="Medium",
            learning_objectives=["TTL strategies", "Cache invalidation"],
            estimated_hours=2.0,
            status="pending",
        )
        db.add_all([item_active, item_next])
        db.flush()

        db.add(
            LearningTaskProgress(
                user_id=uid,
                roadmap_id=roadmap.id,
                roadmap_item_id=item_active.id,
                status="in_progress",
                progress_percentage=40.0,
                actual_hours=1.5,
            )
        )
        db.add(
            LearningStudyLog(
                user_id=uid,
                roadmap_id=roadmap.id,
                roadmap_item_id=item_active.id,
                skill_name="Kubernetes",
                study_date=date.today(),
                study_hours=1.5,
            )
        )
        db.commit()

        return {
            "resume_id": str(resume.id),
            "jd_id": str(jd.id),
            "roadmap_id": str(roadmap.id),
            "item_active_id": str(item_active.id),
        }
    finally:
        db.close()


def test_context_integration_and_roadmap_awareness():
    user_id = str(uuid.uuid4())
    try:
        seeded = _seed_full_candidate_context(user_id)
        resp = client.get(
            f"{LA_ENDPOINT}/context?mode=explain",
            headers={"X-User-Id": user_id},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]

        assert data["has_resume"] is True
        assert data["has_skill_gap"] is True
        assert data["has_roadmap"] is True
        assert data["roadmap_id"] == seeded["roadmap_id"]
        assert data["candidate_profile"]["full_name"] == "Aarav Mehta"
        assert "Python" in data["candidate_profile"]["extracted_skills"]
        assert data["target_role"] == "Senior Distributed Systems Engineer"
        assert data["career_goal"] == "Senior Distributed Systems Engineer"
        assert data["skill_coverage_percentage"] == 45.0
        assert data["current_topic"]["title"] == "Master Kubernetes Pods & Services"
        assert data["current_topic"]["skill_name"] == "Kubernetes"
        assert len(data["weak_topics"]) >= 1
        assert len(data["suggested_prompts"]) == 3
    finally:
        _cleanup_user(user_id)


def test_modes_difficulty_code_debug_quiz_interview_and_persistence():
    user_id = str(uuid.uuid4())
    captured_prompts = []

    async def fake_ainvoke(messages):
        captured_prompts.append(messages)
        user_text = messages[-1].content
        reply = MagicMock()
        if "Debug the following code" in user_text:
            reply.content = (
                "### Root Cause\nZeroDivisionError when `items` is empty.\n\n"
                "```python\ndef avg(items):\n    return sum(items) / len(items) if items else 0\n```\n\n"
                "Time Complexity: O(n), Space Complexity: O(1)."
            )
        elif "3-question interactive quiz" in user_text:
            reply.content = "### Quiz on Kubernetes Pods\n1. **MCQ:** What is the smallest deployable unit in Kubernetes?\nA) Node B) Pod C) Service D) Cluster"
        elif "INTERVIEW PREPARATION MODE" in messages[0].content:
            reply.content = "### Interview Question 1\nExplain how a Kubernetes Service routes traffic to Pods."
        else:
            reply.content = "### Explanation\nA Pod wraps one or more tightly coupled containers.\n\n```yaml\napiVersion: v1\nkind: Pod\n```"
        return reply

    try:
        _seed_full_candidate_context(user_id)

        with patch("app.services.learning_assistant.ai_tutor.ChatOllama") as mock_chat_cls:
            instance = MagicMock()
            instance.ainvoke = AsyncMock(side_effect=fake_ainvoke)
            mock_chat_cls.return_value = instance

            # 1. Explain mode at beginner difficulty (auto-creates conversation)
            r1 = client.post(
                f"{LA_ENDPOINT}/chat",
                headers={"X-User-Id": user_id},
                json={
                    "message": "What is a Kubernetes Pod?",
                    "mode": "explain",
                    "difficulty": "beginner",
                },
            )
            assert r1.status_code == 200
            d1 = r1.json()["data"]
            conv_id = d1["conversation"]["id"]
            assistant_msg_id = d1["assistant_message"]["id"]
            assert "DEPTH LEVEL: BEGINNER" in captured_prompts[-1][0].content
            assert "Aarav Mehta" in captured_prompts[-1][0].content
            assert "Master Kubernetes Pods & Services" in captured_prompts[-1][0].content

            # 2. Follow-up at advanced difficulty in same conversation (checks history passed)
            r2 = client.post(
                f"{LA_ENDPOINT}/conversations/{conv_id}/chat",
                headers={"X-User-Id": user_id},
                json={
                    "message": "Now explain Pod network namespaces at advanced level.",
                    "mode": "explain",
                    "difficulty": "advanced",
                },
            )
            assert r2.status_code == 200
            assert "DEPTH LEVEL: ADVANCED" in captured_prompts[-1][0].content
            # System + 2 history msgs + 1 new human msg = 4 messages
            assert len(captured_prompts[-1]) == 4

            # 3. Code mode debugging
            r3 = client.post(
                f"{LA_ENDPOINT}/conversations/{conv_id}/chat",
                headers={"X-User-Id": user_id},
                json={
                    "message": "Fix my average function",
                    "mode": "code",
                    "action": "debug",
                    "code_language": "python",
                    "code_snippet": "def avg(items):\n    return sum(items) / len(items)",
                },
            )
            assert r3.status_code == 200
            assert "ZeroDivisionError" in r3.json()["data"]["assistant_message"]["content"]

            # 4. Bookmark & Save Explanation + Generate Quiz from explanation
            bm_resp = client.patch(
                f"{LA_ENDPOINT}/messages/{assistant_msg_id}/bookmark",
                headers={"X-User-Id": user_id},
                json={
                    "is_bookmarked": True,
                    "is_saved_explanation": True,
                    "saved_title": "Kubernetes Pod Basics",
                },
            )
            assert bm_resp.status_code == 200
            assert bm_resp.json()["data"]["is_bookmarked"] is True
            assert bm_resp.json()["data"]["is_saved_explanation"] is True

            saved_resp = client.get(f"{LA_ENDPOINT}/saved", headers={"X-User-Id": user_id})
            assert saved_resp.status_code == 200
            assert saved_resp.json()["total"] == 1
            assert saved_resp.json()["data"][0]["saved_title"] == "Kubernetes Pod Basics"

            quiz_resp = client.post(
                f"{LA_ENDPOINT}/conversations/{conv_id}/chat",
                headers={"X-User-Id": user_id},
                json={
                    "message": "Quiz me on this explanation",
                    "mode": "practice",
                    "action": "quiz_from_message",
                    "source_message_id": assistant_msg_id,
                },
            )
            assert quiz_resp.status_code == 200
            assert "Quiz on Kubernetes Pods" in quiz_resp.json()["data"]["assistant_message"]["content"]

            # 5. Interview preparation mode
            iv_resp = client.post(
                f"{LA_ENDPOINT}/conversations/{conv_id}/chat",
                headers={"X-User-Id": user_id},
                json={
                    "message": "Start mock interview",
                    "mode": "interview",
                },
            )
            assert iv_resp.status_code == 200
            assert "Interview Question 1" in iv_resp.json()["data"]["assistant_message"]["content"]

            # 6. Verify persisted conversation history (5 turns = 10 messages)
            detail_resp = client.get(
                f"{LA_ENDPOINT}/conversations/{conv_id}",
                headers={"X-User-Id": user_id},
            )
            assert detail_resp.status_code == 200
            assert len(detail_resp.json()["data"]["messages"]) == 10

            # 7. Clear & Delete conversation
            clear_resp = client.post(
                f"{LA_ENDPOINT}/conversations/{conv_id}/clear",
                headers={"X-User-Id": user_id},
            )
            assert clear_resp.status_code == 200
            assert len(clear_resp.json()["data"]["messages"]) == 0

            del_resp = client.delete(
                f"{LA_ENDPOINT}/conversations/{conv_id}",
                headers={"X-User-Id": user_id},
            )
            assert del_resp.status_code == 200
            assert client.get(
                f"{LA_ENDPOINT}/conversations/{conv_id}",
                headers={"X-User-Id": user_id},
            ).status_code == 404
    finally:
        _cleanup_user(user_id)


def test_long_conversation_history_windowing():
    tutor = LearningAssistantAITutor(base_url="http://localhost:11434", model="qwen2.5:3b")
    long_history = []
    for i in range(40):
        long_history.append({"role": "user", "content": f"Question {i}: " + ("explain kubernetes " * 25)})
        long_history.append({"role": "assistant", "content": f"Answer {i}: " + ("pod container runtime " * 25)})

    trimmed, summary_note = tutor._prepare_history(long_history)
    assert len(trimmed) < len(long_history)
    assert len(trimmed) > 0
    assert "older messages omitted" in summary_note


def test_multi_user_isolation_and_ollama_unavailable_handling():
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())
    try:
        # Unauthenticated check
        assert client.get(f"{LA_ENDPOINT}/conversations").status_code == 401

        # Create conversation as User A
        create_a = client.post(
            f"{LA_ENDPOINT}/conversations",
            headers={"X-User-Id": user_a},
            json={"title": "User A Private Session", "mode": "explain"},
        )
        assert create_a.status_code == 201
        conv_a_id = create_a.json()["data"]["id"]

        # User B cannot read, update, chat in, clear, or delete User A's conversation
        assert client.get(f"{LA_ENDPOINT}/conversations/{conv_a_id}", headers={"X-User-Id": user_b}).status_code == 403
        assert client.patch(
            f"{LA_ENDPOINT}/conversations/{conv_a_id}",
            headers={"X-User-Id": user_b},
            json={"title": "Hijacked"},
        ).status_code == 403
        assert client.post(
            f"{LA_ENDPOINT}/conversations/{conv_a_id}/clear",
            headers={"X-User-Id": user_b},
        ).status_code == 403
        assert client.delete(
            f"{LA_ENDPOINT}/conversations/{conv_a_id}",
            headers={"X-User-Id": user_b},
        ).status_code == 403

        # User B's list does not include User A's conversation
        list_b = client.get(f"{LA_ENDPOINT}/conversations", headers={"X-User-Id": user_b})
        assert list_b.status_code == 200
        assert all(c["id"] != conv_a_id for c in list_b.json()["data"])

        # Validation: blank message rejected
        assert client.post(
            f"{LA_ENDPOINT}/conversations/{conv_a_id}/chat",
            headers={"X-User-Id": user_a},
            json={"message": "   "},
        ).status_code == 422

        # Ollama unavailable -> 503 and NO partial messages saved
        with patch.object(
            LearningAssistantAITutor,
            "generate_reply",
            new=AsyncMock(side_effect=OllamaUnavailableError("Connection refused")),
        ):
            fail_resp = client.post(
                f"{LA_ENDPOINT}/conversations/{conv_a_id}/chat",
                headers={"X-User-Id": user_a},
                json={"message": "Explain CAP theorem"},
            )
            assert fail_resp.status_code == 503
            assert "unavailable" in fail_resp.json()["detail"].lower()

        # Verify conversation still has 0 messages after failed Ollama call
        detail_after_fail = client.get(
            f"{LA_ENDPOINT}/conversations/{conv_a_id}",
            headers={"X-User-Id": user_a},
        )
        assert detail_after_fail.status_code == 200
        assert len(detail_after_fail.json()["data"]["messages"]) == 0
    finally:
        _cleanup_user(user_a)
        _cleanup_user(user_b)
