"""
Integration & Unit Tests for AI-Generated Quizzes & Skill Assessment
Phase 7 | Feature 44
"""

import uuid
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.main import app
from app.models.learning_assistant import LearningConversation
from app.models.skill_assessment import SkillAssessment, SkillAssessmentAttempt
from app.models.user import User
from app.schemas.learning_assessment import (
    AIAnswerEvaluationOutput,
    AIAssessmentStructuredOutput,
    AIGeneratedQuestionSchema,
    CodingTestCaseSchema,
    MCQOptionSchema,
)
from app.services.learning_assessment.ai_engine import AssessmentAIEngine
from app.services.quality_score.ai_evaluator import OllamaUnavailableError
from tests.test_learning_assistant_api import (
    _cleanup_user as _cleanup_la_user,
    _seed_full_candidate_context,
)

client = TestClient(app)
ASSM_ENDPOINT = f"{settings.API_V1_PREFIX}/assessments"


def _cleanup_user(user_id: str) -> None:
    db = SessionLocal()
    try:
        uid = uuid.UUID(user_id)
        for model in (SkillAssessmentAttempt, SkillAssessment):
            rows = db.execute(select(model).where(model.user_id == uid)).scalars().all()
            for row in rows:
                db.delete(row)
        db.commit()
    finally:
        db.close()
    _cleanup_la_user(user_id)


def _sample_ai_assessment(difficulty: str = "intermediate") -> AIAssessmentStructuredOutput:
    return AIAssessmentStructuredOutput(
        title=f"Kubernetes & Python ({difficulty.title()}) Assessment",
        questions=[
            AIGeneratedQuestionSchema(
                question_type="mcq",
                prompt="Which Kubernetes object manages stateless replicated Pods?",
                topic="Kubernetes Workloads",
                skill_name="Kubernetes",
                points=2.0,
                options=[
                    MCQOptionSchema(key="A", text="Deployment"),
                    MCQOptionSchema(key="B", text="ConfigMap"),
                    MCQOptionSchema(key="C", text="Secret"),
                    MCQOptionSchema(key="D", text="Ingress"),
                ],
                allow_multiple=False,
                correct_answers=["A"],
                explanation="Deployment manages ReplicaSets and stateless Pod rollouts.",
            ),
            # Intentional duplicate prompt to verify deduplication in _validate_and_clean_questions
            AIGeneratedQuestionSchema(
                question_type="mcq",
                prompt="Which Kubernetes object manages stateless replicated Pods?",
                topic="Kubernetes Workloads",
                skill_name="Kubernetes",
                points=2.0,
                options=[
                    MCQOptionSchema(key="A", text="Deployment"),
                    MCQOptionSchema(key="B", text="ConfigMap"),
                    MCQOptionSchema(key="C", text="Secret"),
                    MCQOptionSchema(key="D", text="Ingress"),
                ],
                allow_multiple=False,
                correct_answers=["A"],
                explanation="Duplicate should be filtered.",
            ),
            AIGeneratedQuestionSchema(
                question_type="true_false",
                prompt="A Kubernetes Service of type ClusterIP is reachable from outside the cluster by default.",
                topic="Kubernetes Networking",
                skill_name="Kubernetes",
                points=1.0,
                correct_answers=["false"],
                explanation="ClusterIP is only reachable inside the cluster.",
            ),
            AIGeneratedQuestionSchema(
                question_type="short_answer",
                prompt="Explain the difference between a livenessProbe and a readinessProbe in Kubernetes.",
                topic="Pod Lifecycle",
                skill_name="Kubernetes",
                points=2.0,
                rubric="Liveness restarts unhealthy containers; readiness controls Service traffic routing.",
                expected_solution="Liveness restarts stuck containers; readiness removes Pod from Service endpoints.",
                explanation="Probes prevent downtime and deadlocks.",
            ),
            AIGeneratedQuestionSchema(
                question_type="coding",
                prompt="Write a Python function `dedupe_preserve_order(items)` that removes duplicates while preserving order.",
                topic="Python Data Structures",
                skill_name="Python",
                points=3.0,
                language="python",
                starter_code="def dedupe_preserve_order(items):\n    pass",
                sample_input="[3, 1, 3, 2, 1]",
                sample_output="[3, 1, 2]",
                test_cases=[CodingTestCaseSchema(input="[1, 2, 1]", expected_output="[1, 2]")],
                expected_solution="def dedupe_preserve_order(items):\n    return list(dict.fromkeys(items))",
                explanation="dict.fromkeys preserves insertion order in O(n) time.",
            ),
        ],
    )


def test_context_generation_dedup_refresh_recovery_and_scoring():
    user_id = str(uuid.uuid4())
    try:
        _seed_full_candidate_context(user_id)
        # Seed a Feature #43 conversation to verify cross-feature context integration
        db = SessionLocal()
        try:
            db.add(
                LearningConversation(
                    user_id=uuid.UUID(user_id),
                    title="Pod Readiness Probe Doubt",
                    mode="explain",
                    current_topic="Master Kubernetes Pods & Services",
                )
            )
            db.commit()
        finally:
            db.close()

        ctx_resp = client.get(f"{ASSM_ENDPOINT}/context", headers={"X-User-Id": user_id})
        assert ctx_resp.status_code == 200
        ctx_data = ctx_resp.json()["data"]
        assert "Kubernetes" in ctx_data["recommended_skills"]
        assert "Master Kubernetes Pods & Services" in ctx_data["recent_learning_topics"]

        # Generate assessment (beginner + deduplication check)
        raw_ai = _sample_ai_assessment("beginner")
        with patch.object(
            AssessmentAIEngine,
            "_invoke_structured",
            new=AsyncMock(return_value=raw_ai),
        ):
            gen_resp = client.post(
                f"{ASSM_ENDPOINT}/generate",
                headers={"X-User-Id": user_id},
                json={
                    "skill_name": "Kubernetes",
                    "difficulty": "beginner",
                    "question_count": 5,
                    "duration_minutes": 20,
                    "question_types": ["mcq", "true_false", "short_answer", "coding"],
                },
            )
        assert gen_resp.status_code == 201
        assm = gen_resp.json()["data"]
        # 5 raw items had 1 duplicate -> 4 unique questions persisted
        assert assm["question_count"] == 4
        assert len(assm["questions"]) == 4
        # Public payload must not leak answers
        assert "correct_answers" not in assm["questions"][0]

        assm_id = assm["id"]
        q_by_type = {q["question_type"]: q for q in assm["questions"]}

        # Start attempt
        start_resp = client.post(
            f"{ASSM_ENDPOINT}/{assm_id}/start?resume=true",
            headers={"X-User-Id": user_id},
        )
        assert start_resp.status_code == 200
        attempt_id = start_resp.json()["data"]["id"]

        # Save partial progress (refresh recovery)
        save_resp = client.patch(
            f"{ASSM_ENDPOINT}/attempts/{attempt_id}/progress",
            headers={"X-User-Id": user_id},
            json={
                "answers": {q_by_type["mcq"]["id"]: "A"},
                "time_taken_seconds": 45,
            },
        )
        assert save_resp.status_code == 200
        assert save_resp.json()["data"]["answers"][q_by_type["mcq"]["id"]] == "A"

        # Resuming returns same in-progress attempt with saved answers
        resume_resp = client.post(
            f"{ASSM_ENDPOINT}/{assm_id}/start?resume=true",
            headers={"X-User-Id": user_id},
        )
        assert resume_resp.status_code == 200
        assert resume_resp.json()["data"]["id"] == attempt_id
        assert resume_resp.json()["data"]["time_taken_seconds"] == 45

        # Submit full answers (MCQ correct, True/False wrong, Short Answer AI-graded, Coding AI-graded)
        async def fake_eval(question, candidate_answer):
            if question["question_type"] == "short_answer":
                return AIAnswerEvaluationOutput(
                    is_correct=True,
                    score_ratio=0.9,
                    feedback="Accurate distinction between liveness and readiness.",
                    missing_concepts=[],
                )
            return AIAnswerEvaluationOutput(
                is_correct=True,
                score_ratio=1.0,
                feedback="Clean O(n) order-preserving deduplication.",
                missing_concepts=[],
            )

        with patch.object(
            AssessmentAIEngine,
            "evaluate_subjective_answer",
            new=AsyncMock(side_effect=fake_eval),
        ):
            sub_resp = client.post(
                f"{ASSM_ENDPOINT}/attempts/{attempt_id}/submit",
                headers={"X-User-Id": user_id},
                json={
                    "answers": {
                        q_by_type["mcq"]["id"]: "A",  # 2/2 pts
                        q_by_type["true_false"]["id"]: "true",  # 0/1 pt (wrong)
                        q_by_type["short_answer"]["id"]: "Liveness restarts dead container; readiness gates traffic.",  # 1.8/2 pts
                        q_by_type["coding"]["id"]: "def dedupe_preserve_order(items):\n    return list(dict.fromkeys(items))",  # 3/3 pts
                    },
                    "time_taken_seconds": 180,
                },
            )
        assert sub_resp.status_code == 200
        res = sub_resp.json()["data"]
        assert res["status"] == "submitted"
        assert res["max_score"] == 8.0
        assert res["total_score"] == 6.8
        assert res["percentage"] == 85.0
        assert res["correct_count"] == 3
        assert res["incorrect_count"] == 1
        assert res["unanswered_count"] == 0

        coding_res = next(r for r in res["question_results"] if r["question_type"] == "coding")
        assert coding_res["execution_status"] == "unsupported_in_sandbox"
        assert "unsupported" in coding_res["feedback"].lower()

        # Duplicate submission prevented (409)
        dup_resp = client.post(
            f"{ASSM_ENDPOINT}/attempts/{attempt_id}/submit",
            headers={"X-User-Id": user_id},
            json={"answers": {}, "time_taken_seconds": 190},
        )
        assert dup_resp.status_code == 409

        # History & Retake
        hist_resp = client.get(f"{ASSM_ENDPOINT}/history", headers={"X-User-Id": user_id})
        assert hist_resp.status_code == 200
        assert hist_resp.json()["total"] == 1
        assert hist_resp.json()["analytics"]["best_percentage"] == 85.0

        retake_resp = client.post(
            f"{ASSM_ENDPOINT}/{assm_id}/start?resume=false",
            headers={"X-User-Id": user_id},
        )
        assert retake_resp.status_code == 200
        assert retake_resp.json()["data"]["id"] != attempt_id
    finally:
        _cleanup_user(user_id)


def test_isolation_unanswered_and_ollama_unavailable():
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())
    try:
        # Unauthenticated rejected
        assert client.get(f"{ASSM_ENDPOINT}").status_code == 401

        # Ollama unavailable during generation -> 503
        with patch.object(
            AssessmentAIEngine,
            "generate_assessment",
            new=AsyncMock(side_effect=OllamaUnavailableError("Connection refused")),
        ):
            fail_gen = client.post(
                f"{ASSM_ENDPOINT}/generate",
                headers={"X-User-Id": user_a},
                json={"skill_name": "Python", "difficulty": "advanced", "question_count": 3},
            )
        assert fail_gen.status_code == 503

        # Create valid assessment for User A
        raw_ai = _sample_ai_assessment("advanced")
        with patch.object(
            AssessmentAIEngine,
            "_invoke_structured",
            new=AsyncMock(return_value=raw_ai),
        ):
            gen_a = client.post(
                f"{ASSM_ENDPOINT}/generate",
                headers={"X-User-Id": user_a},
                json={
                    "skill_name": "Kubernetes",
                    "difficulty": "advanced",
                    "question_count": 4,
                    "question_types": ["mcq", "true_false", "short_answer", "coding"],
                },
            )
        assert gen_a.status_code == 201
        assm_a_id = gen_a.json()["data"]["id"]

        # User B cannot access or start User A's assessment
        assert client.get(f"{ASSM_ENDPOINT}/{assm_a_id}", headers={"X-User-Id": user_b}).status_code == 403
        assert client.post(f"{ASSM_ENDPOINT}/{assm_a_id}/start", headers={"X-User-Id": user_b}).status_code == 403

        # User A starts & submits empty answers -> all unanswered, 0 score, even if Ollama down
        start_a = client.post(f"{ASSM_ENDPOINT}/{assm_a_id}/start", headers={"X-User-Id": user_a})
        att_a_id = start_a.json()["data"]["id"]
        sub_empty = client.post(
            f"{ASSM_ENDPOINT}/attempts/{att_a_id}/submit",
            headers={"X-User-Id": user_a},
            json={"answers": {}, "time_taken_seconds": 10},
        )
        assert sub_empty.status_code == 200
        assert sub_empty.json()["data"]["unanswered_count"] == 4
        assert sub_empty.json()["data"]["total_score"] == 0.0
    finally:
        _cleanup_user(user_a)
        _cleanup_user(user_b)
