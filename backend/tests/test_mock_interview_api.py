"""
Integration & Unit Tests for AI Interview Preparation & Mock Interview System
Phase 7 | Feature 45
"""

import uuid
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.main import app
from app.models.job_description import JobDescription
from app.models.mock_interview import InterviewSession, InterviewTurn
from app.models.project import Project
from app.schemas.mock_interview import (
    AI_ESTIMATE_DISCLAIMER,
    AIInterviewAnswerEvaluationOutput,
    AIInterviewQuestionOutput,
    AIInterviewReportOutput,
)
from app.services.mock_interview.ai_engine import InterviewAIEngine
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)
from tests.test_learning_assistant_api import (
    _cleanup_user as _cleanup_la_user,
    _seed_full_candidate_context,
)

client = TestClient(app)
INTERVIEW_ENDPOINT = f"{settings.API_V1_PREFIX}/interviews"


def _cleanup_user(user_id: str) -> None:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        for model in (InterviewTurn, InterviewSession):
            rows = db.execute(select(model).where(model.user_id == uid)).scalars().all()
            for row in rows:
                db.delete(row)
        db.commit()
    finally:
        db.close()
    _cleanup_la_user(user_id)


def _seed_job_and_project(user_id: str, resume_id: str) -> tuple[str, str]:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        rid = uuid.UUID(resume_id)
        job = JobDescription(
            user_id=uid,
            job_title="Senior AI Engineer",
            company_name="Nexora Labs",
            raw_description="Build LLM agents with Python, LangChain, LangGraph, and SQL.",
            content_hash=uuid.uuid4().hex,
            mandatory_skills=["Python", "LangChain", "SQL"],
            preferred_skills=["LangGraph", "Kubernetes"],
        )
        proj = Project(
            user_id=uid,
            resume_id=rid,
            project_title="Multi-Agent RAG Pipeline",
            normalized_title="multi-agent rag pipeline",
            project_category="professional",
            short_description="Built a LangGraph RAG pipeline with FastAPI and pgvector.",
            technologies=["Python", "LangGraph", "FastAPI", "PostgreSQL"],
        )
        db.add(job)
        db.add(proj)
        db.commit()
        return str(job.id), str(proj.id)
    finally:
        db.close()


def _q_out(text: str, topic: str = "Python", kind: str = "primary") -> AIInterviewQuestionOutput:
    return AIInterviewQuestionOutput(
        question_text=text,
        topic=topic,
        question_kind=kind,
        expected_concepts=["Time complexity", "Edge cases", "Data structures"],
        rationale="Tests core engineering depth.",
    )


def _eval_out(follow_up: bool = False) -> AIInterviewAnswerEvaluationOutput:
    return AIInterviewAnswerEvaluationOutput(
        technical_correctness=8.5,
        conceptual_understanding=8.0,
        relevance=9.0,
        clarity=8.5,
        completeness=8.0,
        communication_quality=8.5,
        feedback="Solid explanation with clear structure.",
        missing_concepts=["Memory overhead"],
        suggested_improvements=["Discuss space complexity trade-offs."],
        example_stronger_answer="A stronger answer would mention O(n) space and edge cases.",
        should_follow_up=follow_up,
        follow_up_angle="Probe memory trade-offs in production" if follow_up else None,
    )


def _report_out() -> AIInterviewReportOutput:
    return AIInterviewReportOutput(
        strong_areas=["Clear communication", "Python fundamentals"],
        weak_areas=["Memory complexity analysis"],
        improvement_recommendations=["Practice Big-O space analysis."],
        suggested_revision_topics=["Space-time trade-offs", "LangGraph state persistence"],
        summary="Strong overall performance with room to deepen complexity analysis.",
    )


def test_interview_full_flow_dynamic_followup_voice_and_history():
    user_id = str(uuid.uuid4())
    other_user_id = str(uuid.uuid4())
    seeded = _seed_full_candidate_context(user_id)
    job_id, proj_id = _seed_job_and_project(user_id, seeded["resume_id"])

    try:
        # 1. Context Integration
        ctx_res = client.get(
            f"{INTERVIEW_ENDPOINT}/context?roadmap_id={seeded['roadmap_id']}",
            headers={"X-User-Id": user_id},
        )
        assert ctx_res.status_code == 200
        ctx_data = ctx_res.json()["data"]
        assert len(ctx_data["job_descriptions"]) >= 1
        assert len(ctx_data["projects"]) >= 1

        # 2. Start Technical Interview
        with patch.object(
            InterviewAIEngine,
            "generate_question",
            new=AsyncMock(
                side_effect=[
                    _q_out("Explain how Python generators save memory compared to lists.", "Python"),
                    _q_out("How would you handle backpressure in a streaming generator pipeline?", "Python", "follow_up"),
                    _q_out("Describe how LangGraph manages cyclic agent state.", "LangGraph", "primary"),
                    _q_out("What are key trade-offs when indexing high-cardinality SQL columns?", "SQL", "primary"),
                ]
            ),
        ), patch.object(
            InterviewAIEngine,
            "evaluate_answer",
            new=AsyncMock(side_effect=[_eval_out(follow_up=True), _eval_out(follow_up=False)]),
        ), patch.object(
            InterviewAIEngine,
            "generate_report",
            new=AsyncMock(return_value=_report_out()),
        ):
            start_res = client.post(
                f"{INTERVIEW_ENDPOINT}/start",
                json={
                    "interview_type": "technical",
                    "difficulty": "intermediate",
                    "duration_minutes": 15,
                    "job_description_id": job_id,
                    "roadmap_id": seeded["roadmap_id"],
                },
                headers={"X-User-Id": user_id},
            )
            assert start_res.status_code == 201
            sess = start_res.json()["data"]
            session_id = sess["id"]
            turn1 = sess["active_turn"]
            assert turn1["turn_index"] == 1
            assert turn1["question_kind"] == "primary"

            # 3. Submit Voice Answer (edited transcription) -> triggers dynamic follow-up
            ans1 = client.post(
                f"{INTERVIEW_ENDPOINT}/{session_id}/answer",
                json={
                    "turn_id": turn1["id"],
                    "answer_text": "Generators yield items lazily one at a time using __next__.",
                    "answer_mode": "voice",
                    "transcription_edited": True,
                    "time_spent_seconds": 45,
                    "elapsed_seconds": 45,
                },
                headers={"X-User-Id": user_id},
            )
            assert ans1.status_code == 200
            d1 = ans1.json()["data"]
            assert d1["evaluated_turn"]["answer_mode"] == "voice"
            assert d1["evaluated_turn"]["transcription_edited"] is True
            assert d1["next_turn"]["question_kind"] == "follow_up"

            # 4. Duplicate submission prevention
            dup_res = client.post(
                f"{INTERVIEW_ENDPOINT}/{session_id}/answer",
                json={"turn_id": turn1["id"], "answer_text": "Duplicate"},
                headers={"X-User-Id": user_id},
            )
            assert dup_res.status_code == 400

            # 5. Skip Turn 2
            turn2 = d1["next_turn"]
            skip_res = client.post(
                f"{INTERVIEW_ENDPOINT}/{session_id}/answer",
                json={"turn_id": turn2["id"], "skipped": True, "time_spent_seconds": 5},
                headers={"X-User-Id": user_id},
            )
            assert skip_res.status_code == 200
            d2 = skip_res.json()["data"]
            assert d2["evaluated_turn"]["is_skipped"] is True
            assert d2["next_turn"]["turn_index"] == 3

            # 6. Answer Turn 3 & End Interview Early
            turn3 = d2["next_turn"]
            ans3 = client.post(
                f"{INTERVIEW_ENDPOINT}/{session_id}/answer",
                json={
                    "turn_id": turn3["id"],
                    "answer_text": "LangGraph uses a TypedDict state graph with reducer annotations.",
                    "answer_mode": "text",
                    "time_spent_seconds": 60,
                },
                headers={"X-User-Id": user_id},
            )
            assert ans3.status_code == 200

            comp_res = client.post(
                f"{INTERVIEW_ENDPOINT}/{session_id}/complete",
                json={"elapsed_seconds": 120},
                headers={"X-User-Id": user_id},
            )
            assert comp_res.status_code == 200
            comp_data = comp_res.json()["data"]
            assert comp_data["status"] == "completed"
            assert comp_data["report"]["disclaimer"] == AI_ESTIMATE_DISCLAIMER
            assert comp_data["report"]["answered_count"] == 2
            assert comp_data["report"]["skipped_count"] == 1

            # 7. User-level isolation
            iso_res = client.get(
                f"{INTERVIEW_ENDPOINT}/{session_id}",
                headers={"X-User-Id": other_user_id},
            )
            assert iso_res.status_code == 403

            # 8. History & Comparison
            hist_res = client.get(
                f"{INTERVIEW_ENDPOINT}/history",
                headers={"X-User-Id": user_id},
            )
            assert hist_res.status_code == 200
            assert hist_res.json()["total"] == 1
            assert hist_res.json()["analytics"]["completed_sessions"] == 1

        # 9. Restart & Delete
        with patch.object(
            InterviewAIEngine,
            "generate_question",
            new=AsyncMock(return_value=_q_out("Walk me through your Multi-Agent RAG Pipeline architecture.", "Architecture")),
        ):
            restart_res = client.post(
                f"{INTERVIEW_ENDPOINT}/{session_id}/restart",
                headers={"X-User-Id": user_id},
            )
            assert restart_res.status_code == 201
            restarted_id = restart_res.json()["data"]["id"]
            assert restarted_id != session_id

            del_res = client.delete(
                f"{INTERVIEW_ENDPOINT}/{restarted_id}",
                headers={"X-User-Id": user_id},
            )
            assert del_res.status_code == 200
    finally:
        _cleanup_user(user_id)


def test_interview_categories_and_ollama_unavailable():
    user_id = str(uuid.uuid4())
    seeded = _seed_full_candidate_context(user_id)
    job_id, proj_id = _seed_job_and_project(user_id, seeded["resume_id"])

    try:
        # Test HR, Job-Specific, and Project categories
        for itype in ("hr", "job_specific", "project"):
            with patch.object(
                InterviewAIEngine,
                "generate_question",
                new=AsyncMock(return_value=_q_out(f"Sample {itype} interview question for testing.", itype)),
            ):
                res = client.post(
                    f"{INTERVIEW_ENDPOINT}/start",
                    json={
                        "interview_type": itype,
                        "difficulty": "advanced",
                        "duration_minutes": 10,
                        "job_description_id": job_id,
                        "project_id": proj_id if itype == "project" else None,
                    },
                    headers={"X-User-Id": user_id},
                )
                assert res.status_code == 201
                assert res.json()["data"]["interview_type"] == itype

        # Test Ollama Unavailable -> 503
        with patch.object(
            InterviewAIEngine,
            "generate_question",
            new=AsyncMock(side_effect=OllamaUnavailableError("Connection refused")),
        ):
            res_503 = client.post(
                f"{INTERVIEW_ENDPOINT}/start",
                json={"interview_type": "technical", "difficulty": "beginner", "duration_minutes": 10},
                headers={"X-User-Id": user_id},
            )
            assert res_503.status_code == 503

        # Test Malformed AI Output -> 502
        with patch.object(
            InterviewAIEngine,
            "generate_question",
            new=AsyncMock(side_effect=AIOutputValidationError("Invalid JSON")),
        ):
            res_502 = client.post(
                f"{INTERVIEW_ENDPOINT}/start",
                json={"interview_type": "technical", "difficulty": "beginner", "duration_minutes": 10},
                headers={"X-User-Id": user_id},
            )
            assert res_502.status_code == 502
    finally:
        _cleanup_user(user_id)
