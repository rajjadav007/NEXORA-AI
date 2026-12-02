"""
AI-Generated Quizzes & Skill Assessment Service
Phase 7 | Feature 44: Context integration, persistence, deterministic + AI grading, and skill analytics.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning_assistant import LearningConversation
from app.models.skill_assessment import SkillAssessment, SkillAssessmentAttempt
from app.schemas.learning_assessment import (
    AssessmentDetail,
    AssessmentGenerateRequest,
    AssessmentQuestionPublic,
    AssessmentSummary,
    AttemptDetail,
    AttemptHistoryItem,
    AttemptProgressSaveRequest,
    AttemptSubmitRequest,
    QuestionEvaluationResult,
    SkillAnalysisSummary,
    TopicPerformanceItem,
)
from app.services.learning_assessment.ai_engine import AssessmentAIEngine
from app.services.learning_assistant import learning_assistant_service
from app.services.learning_assistant.ai_tutor import format_candidate_context
from app.services.learning_progress import learning_progress_service
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)
from app.services.roadmap.service import _run_async_safely

logger = logging.getLogger(__name__)


def _is_blank_answer(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str):
        return not val.strip()
    if isinstance(val, list):
        return len(val) == 0
    return False


class LearningAssessmentService:
    """Manages personalized assessments, attempt persistence, hybrid grading, and skill analytics."""

    def __init__(self, ai_engine: Optional[AssessmentAIEngine] = None):
        self.ai_engine = ai_engine or AssessmentAIEngine()

    def _get_owned_assessment(
        self, db: Session, assessment_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[SkillAssessment]:
        rec = db.execute(
            select(SkillAssessment).where(SkillAssessment.id == assessment_id)
        ).scalar_one_or_none()
        if not rec:
            return None
        if rec.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this assessment.")
        return rec

    def _get_owned_attempt(
        self, db: Session, attempt_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[SkillAssessmentAttempt]:
        rec = db.execute(
            select(SkillAssessmentAttempt).where(SkillAssessmentAttempt.id == attempt_id)
        ).scalar_one_or_none()
        if not rec:
            return None
        if rec.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this assessment attempt.")
        return rec

    def _to_public_question(self, q: Dict[str, Any]) -> AssessmentQuestionPublic:
        return AssessmentQuestionPublic(
            id=q["id"],
            index=q["index"],
            question_type=q["question_type"],
            prompt=q["prompt"],
            topic=q.get("topic") or q.get("skill_name") or "General",
            skill_name=q.get("skill_name") or "General",
            points=float(q.get("points", 1.0)),
            options=q.get("options") or [],
            allow_multiple=bool(q.get("allow_multiple", False)),
            sample_input=q.get("sample_input"),
            sample_output=q.get("sample_output"),
            test_cases=q.get("test_cases") or [],
            starter_code=q.get("starter_code"),
            language=q.get("language"),
        )

    def _to_assessment_detail(self, rec: SkillAssessment) -> AssessmentDetail:
        return AssessmentDetail(
            id=str(rec.id),
            roadmap_id=str(rec.roadmap_id) if rec.roadmap_id else None,
            title=rec.title,
            skill_name=rec.skill_name,
            topic=rec.topic,
            career_role=rec.career_role,
            difficulty=rec.difficulty,  # type: ignore[arg-type]
            question_count=len(rec.questions or []),
            duration_minutes=rec.duration_minutes,
            question_types=rec.question_types or [],  # type: ignore[arg-type]
            questions=[self._to_public_question(q) for q in (rec.questions or [])],
            created_at=rec.created_at,
        )

    def _to_attempt_detail(
        self, attempt: SkillAssessmentAttempt, assessment: SkillAssessment
    ) -> AttemptDetail:
        details = attempt.evaluation_details or {}
        return AttemptDetail(
            id=str(attempt.id),
            assessment_id=str(assessment.id),
            assessment_title=assessment.title,
            skill_name=assessment.skill_name,
            topic=assessment.topic,
            difficulty=assessment.difficulty,  # type: ignore[arg-type]
            status=attempt.status,  # type: ignore[arg-type]
            answers=attempt.answers or {},
            started_at=attempt.started_at,
            submitted_at=attempt.submitted_at,
            time_taken_seconds=attempt.time_taken_seconds,
            duration_minutes=assessment.duration_minutes,
            total_score=round(float(attempt.total_score), 2),
            max_score=round(float(attempt.max_score), 2),
            percentage=round(float(attempt.percentage), 1),
            correct_count=attempt.correct_count,
            incorrect_count=attempt.incorrect_count,
            unanswered_count=attempt.unanswered_count,
            question_results=[
                QuestionEvaluationResult.model_validate(item)
                for item in (details.get("question_results") or [])
            ],
            topic_performance=[
                TopicPerformanceItem.model_validate(tp)
                for tp in (details.get("topic_performance") or [])
            ],
            skill_analysis=SkillAnalysisSummary.model_validate(
                details.get("skill_analysis") or {}
            ),
        )

    def get_context(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        ctx = learning_assistant_service.get_context(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=roadmap_id,
            mode="practice",
        )
        recent_convs = list(
            db.execute(
                select(LearningConversation)
                .where(LearningConversation.user_id == user_uuid)
                .order_by(LearningConversation.updated_at.desc())
                .limit(5)
            ).scalars().all()
        )
        recent_topics = [
            c.current_topic or c.title
            for c in recent_convs
            if (c.current_topic or c.title)
        ]

        recommended_skills: List[str] = []
        for w in ctx.weak_topics:
            if w.skill_name not in recommended_skills:
                recommended_skills.append(w.skill_name)
        for g in ctx.skill_gaps:
            if g.skill_name not in recommended_skills:
                recommended_skills.append(g.skill_name)
        for sk in ctx.skills_currently_learning:
            if sk not in recommended_skills:
                recommended_skills.append(sk)
        for sk in ctx.candidate_profile.extracted_skills[:8]:
            if sk not in recommended_skills:
                recommended_skills.append(sk)

        return {
            "has_roadmap": ctx.has_roadmap,
            "roadmap_id": ctx.roadmap_id,
            "roadmap_title": ctx.roadmap_title,
            "career_goal": ctx.career_goal,
            "target_role": ctx.target_role,
            "current_skill_level": ctx.current_skill_level,
            "overall_progress_percentage": ctx.overall_progress_percentage,
            "current_topic": ctx.current_topic.model_dump() if ctx.current_topic else None,
            "weak_topics": [w.model_dump() for w in ctx.weak_topics],
            "skill_gaps": [g.model_dump() for g in ctx.skill_gaps],
            "extracted_skills": ctx.candidate_profile.extracted_skills,
            "recent_learning_topics": recent_topics,
            "recommended_skills": recommended_skills[:15],
            "available_roadmaps": ctx.available_roadmaps,
            "prompt_context_text": format_candidate_context(ctx),
        }

    def generate_assessment(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: AssessmentGenerateRequest,
    ) -> AssessmentDetail:
        rm_uuid: Optional[uuid.UUID] = None
        if payload.roadmap_id:
            rm_uuid = uuid.UUID(str(payload.roadmap_id).strip())
            rm = learning_progress_service._get_owned_roadmap(db, rm_uuid, user_uuid)
            if not rm:
                raise LookupError(f"Roadmap not found: {payload.roadmap_id}")

        ctx = self.get_context(db, user_uuid, roadmap_id=rm_uuid)
        recent_str = (
            f"\n- Recent Learning Assistant Topics: {', '.join(ctx['recent_learning_topics'])}"
            if ctx.get("recent_learning_topics")
            else ""
        )
        context_summary = f"{ctx['prompt_context_text']}{recent_str}"
        career_role = payload.career_role or ctx.get("target_role") or ctx.get("career_goal") or "Software Engineer"
        topic = payload.topic or (
            ctx["current_topic"]["title"] if ctx.get("current_topic") else payload.skill_name
        )

        ai_out = _run_async_safely(
            self.ai_engine.generate_assessment(
                skill_name=payload.skill_name,
                topic=topic,
                career_role=career_role,
                difficulty=payload.difficulty,
                question_count=payload.question_count,
                question_types=payload.question_types,
                context_summary=context_summary,
            )
        )

        serialized_questions: List[Dict[str, Any]] = []
        for idx, q in enumerate(ai_out.questions, start=1):
            q_dict = q.model_dump()
            q_dict["id"] = str(uuid.uuid4())
            q_dict["index"] = idx
            serialized_questions.append(q_dict)

        effective_rm = (
            uuid.UUID(ctx["roadmap_id"])
            if ctx.get("roadmap_id")
            else rm_uuid
        )
        rec = SkillAssessment(
            user_id=user_uuid,
            roadmap_id=effective_rm,
            title=ai_out.title,
            skill_name=payload.skill_name,
            topic=topic,
            career_role=career_role,
            difficulty=payload.difficulty,
            question_count=len(serialized_questions),
            duration_minutes=payload.duration_minutes,
            question_types=list(payload.question_types),
            questions=serialized_questions,
            ai_metadata={"model": self.ai_engine.model},
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return self._to_assessment_detail(rec)

    def list_assessments(self, db: Session, user_uuid: uuid.UUID) -> List[AssessmentSummary]:
        records = list(
            db.execute(
                select(SkillAssessment)
                .where(SkillAssessment.user_id == user_uuid)
                .order_by(SkillAssessment.created_at.desc())
            ).scalars().all()
        )
        out: List[AssessmentSummary] = []
        for rec in records:
            submitted = [a for a in rec.attempts if a.status == "submitted"]
            best = max((round(float(a.percentage), 1) for a in submitted), default=None)
            latest_id = str(rec.attempts[0].id) if rec.attempts else None
            out.append(
                AssessmentSummary(
                    id=str(rec.id),
                    roadmap_id=str(rec.roadmap_id) if rec.roadmap_id else None,
                    title=rec.title,
                    skill_name=rec.skill_name,
                    topic=rec.topic,
                    career_role=rec.career_role,
                    difficulty=rec.difficulty,  # type: ignore[arg-type]
                    question_count=len(rec.questions or []),
                    duration_minutes=rec.duration_minutes,
                    question_types=rec.question_types or [],  # type: ignore[arg-type]
                    attempts_count=len(submitted),
                    best_percentage=best,
                    latest_attempt_id=latest_id,
                    created_at=rec.created_at,
                )
            )
        return out

    def get_assessment(
        self, db: Session, assessment_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[AssessmentDetail]:
        rec = self._get_owned_assessment(db, assessment_id, user_uuid)
        if not rec:
            return None
        return self._to_assessment_detail(rec)

    def start_attempt(
        self,
        db: Session,
        assessment_id: uuid.UUID,
        user_uuid: uuid.UUID,
        resume_existing: bool = True,
    ) -> Tuple[AttemptDetail, AssessmentDetail]:
        assessment = self._get_owned_assessment(db, assessment_id, user_uuid)
        if not assessment:
            raise LookupError(f"Assessment not found: {assessment_id}")

        if resume_existing:
            existing = db.execute(
                select(SkillAssessmentAttempt)
                .where(
                    SkillAssessmentAttempt.assessment_id == assessment.id,
                    SkillAssessmentAttempt.user_id == user_uuid,
                    SkillAssessmentAttempt.status == "in_progress",
                )
                .order_by(SkillAssessmentAttempt.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if existing:
                return self._to_attempt_detail(existing, assessment), self._to_assessment_detail(assessment)

        max_score = round(sum(float(q.get("points", 1.0)) for q in (assessment.questions or [])), 2)
        attempt = SkillAssessmentAttempt(
            assessment_id=assessment.id,
            user_id=user_uuid,
            status="in_progress",
            answers={},
            max_score=max_score,
        )
        db.add(attempt)
        db.commit()
        db.refresh(attempt)
        return self._to_attempt_detail(attempt, assessment), self._to_assessment_detail(assessment)

    def save_attempt_progress(
        self,
        db: Session,
        attempt_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: AttemptProgressSaveRequest,
    ) -> AttemptDetail:
        attempt = self._get_owned_attempt(db, attempt_id, user_uuid)
        if not attempt:
            raise LookupError(f"Assessment attempt not found: {attempt_id}")
        if attempt.status == "submitted":
            raise ValueError("Cannot modify an already submitted assessment attempt.")

        merged_answers = dict(attempt.answers or {})
        merged_answers.update(payload.answers or {})
        attempt.answers = merged_answers
        if payload.time_taken_seconds is not None:
            attempt.time_taken_seconds = payload.time_taken_seconds
        db.commit()
        db.refresh(attempt)
        assessment = self._get_owned_assessment(db, attempt.assessment_id, user_uuid)
        assert assessment is not None
        return self._to_attempt_detail(attempt, assessment)

    def _grade_objective(
        self, question: Dict[str, Any], user_answer: Any
    ) -> Tuple[bool, float, str]:
        q_type = question.get("question_type")
        max_pts = float(question.get("points", 1.0))
        correct = [str(c).strip() for c in (question.get("correct_answers") or [])]

        if q_type == "true_false":
            selected = str(user_answer).strip().lower()
            expected = correct[0].lower() if correct else "true"
            is_ok = selected == expected
            return (
                is_ok,
                max_pts if is_ok else 0.0,
                "Correct!" if is_ok else f"Incorrect. Expected '{expected.title()}'.",
            )

        # MCQ (single or multiple)
        if isinstance(user_answer, list):
            selected_set = {str(a).strip().upper() for a in user_answer if str(a).strip()}
        else:
            selected_set = {str(user_answer).strip().upper()} if str(user_answer).strip() else set()
        expected_set = {c.upper() for c in correct}

        if selected_set == expected_set and expected_set:
            return True, max_pts, "Correct answer selected."
        if question.get("allow_multiple") and selected_set and selected_set.issubset(expected_set):
            partial = round(max_pts * (len(selected_set) / len(expected_set)), 2)
            return False, partial, f"Partially correct ({len(selected_set)}/{len(expected_set)} correct options)."
        return False, 0.0, f"Incorrect. Expected: {', '.join(sorted(expected_set))}."

    def submit_attempt(
        self,
        db: Session,
        attempt_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: AttemptSubmitRequest,
    ) -> AttemptDetail:
        attempt = self._get_owned_attempt(db, attempt_id, user_uuid)
        if not attempt:
            raise LookupError(f"Assessment attempt not found: {attempt_id}")
        if attempt.status == "submitted":
            raise ValueError("Duplicate submission prevented: this attempt is already submitted.")

        assessment = self._get_owned_assessment(db, attempt.assessment_id, user_uuid)
        if not assessment:
            raise LookupError(f"Assessment not found: {attempt.assessment_id}")

        merged_answers = dict(attempt.answers or {})
        merged_answers.update(payload.answers or {})

        questions = assessment.questions or []
        question_results: List[QuestionEvaluationResult] = []
        topic_stats: Dict[str, Dict[str, Any]] = {}
        skill_stats: Dict[str, Dict[str, float]] = {}

        total_score = 0.0
        max_score = 0.0
        correct_count = 0
        incorrect_count = 0
        unanswered_count = 0

        for q in questions:
            qid = q["id"]
            q_type = q["question_type"]
            q_topic = q.get("topic") or q.get("skill_name") or assessment.skill_name
            q_skill = q.get("skill_name") or assessment.skill_name
            q_pts = float(q.get("points", 1.0))
            max_score += q_pts

            user_ans = merged_answers.get(qid)
            is_unanswered = _is_blank_answer(user_ans)
            exec_status: Optional[str] = None
            missing_concepts: List[str] = []

            if is_unanswered:
                unanswered_count += 1
                is_correct = False
                pts_awarded = 0.0
                feedback = "Question was left unanswered."
                if q_type == "coding":
                    exec_status = "unsupported_in_sandbox"
            elif q_type in ("mcq", "true_false"):
                is_correct, pts_awarded, feedback = self._grade_objective(q, user_ans)
                if is_correct:
                    correct_count += 1
                else:
                    incorrect_count += 1
            else:
                # short_answer or coding
                ans_text = str(user_ans).strip()
                if q_type == "coding":
                    exec_status = "unsupported_in_sandbox"

                if len(ans_text) < 3:
                    is_correct = False
                    pts_awarded = 0.0
                    feedback = "Answer is too brief or incomplete to demonstrate understanding."
                    incorrect_count += 1
                else:
                    try:
                        ai_eval = _run_async_safely(
                            self.ai_engine.evaluate_subjective_answer(q, ans_text)
                        )
                        is_correct = ai_eval.is_correct
                        pts_awarded = round(q_pts * ai_eval.score_ratio, 2)
                        feedback = ai_eval.feedback
                        if q_type == "coding":
                            feedback = (
                                f"{feedback} (Note: Automated code execution is unsupported in this "
                                "sandbox; evaluated conceptually against problem requirements.)"
                            )
                        missing_concepts = ai_eval.missing_concepts
                        if is_correct:
                            correct_count += 1
                        else:
                            incorrect_count += 1
                    except (OllamaUnavailableError, AIOutputValidationError) as exc:
                        logger.warning("AI subjective evaluation unavailable for %s: %s", qid, exc)
                        is_correct = False
                        pts_awarded = 0.0
                        if q_type == "coding":
                            exec_status = "unsupported_in_sandbox"
                        feedback = (
                            "AI evaluator is temporarily unavailable to grade this subjective response; "
                            "review the expected solution below."
                        )
                        incorrect_count += 1

            total_score += pts_awarded
            question_results.append(
                QuestionEvaluationResult(
                    question_id=qid,
                    index=q["index"],
                    question_type=q_type,
                    prompt=q["prompt"],
                    topic=q_topic,
                    skill_name=q_skill,
                    user_answer=user_ans,
                    correct_answers=[str(x) for x in (q.get("correct_answers") or [])],
                    expected_solution=q.get("expected_solution"),
                    is_correct=is_correct,
                    is_unanswered=is_unanswered,
                    points_awarded=round(pts_awarded, 2),
                    max_points=q_pts,
                    feedback=feedback,
                    explanation=q.get("explanation") or "",
                    missing_concepts=missing_concepts,
                    execution_status=exec_status,
                )
            )

            t_entry = topic_stats.setdefault(
                q_topic, {"correct": 0, "total": 0, "score": 0.0, "max_score": 0.0}
            )
            t_entry["total"] += 1
            t_entry["score"] += pts_awarded
            t_entry["max_score"] += q_pts
            if is_correct:
                t_entry["correct"] += 1

            s_entry = skill_stats.setdefault(q_skill, {"score": 0.0, "max_score": 0.0})
            s_entry["score"] += pts_awarded
            s_entry["max_score"] += q_pts

        total_score = round(total_score, 2)
        max_score = round(max_score, 2)
        percentage = round((total_score / max_score) * 100.0, 1) if max_score > 0 else 0.0

        topic_performance = [
            TopicPerformanceItem(
                topic=tname,
                correct=vals["correct"],
                total=vals["total"],
                score=round(vals["score"], 2),
                max_score=round(vals["max_score"], 2),
                percentage=round((vals["score"] / vals["max_score"]) * 100.0, 1)
                if vals["max_score"] > 0
                else 0.0,
            )
            for tname, vals in topic_stats.items()
        ]

        skill_analysis = self._build_skill_analysis(
            db=db,
            user_uuid=user_uuid,
            assessment=assessment,
            percentage=percentage,
            topic_performance=topic_performance,
            skill_stats=skill_stats,
            question_results=question_results,
        )

        now = datetime.now(timezone.utc)
        elapsed = payload.time_taken_seconds or int((now - attempt.started_at.replace(tzinfo=timezone.utc) if attempt.started_at.tzinfo is None else now - attempt.started_at).total_seconds())
        attempt.status = "submitted"
        attempt.answers = merged_answers
        attempt.submitted_at = now
        attempt.time_taken_seconds = max(0, elapsed)
        attempt.total_score = total_score
        attempt.max_score = max_score
        attempt.percentage = percentage
        attempt.correct_count = correct_count
        attempt.incorrect_count = incorrect_count
        attempt.unanswered_count = unanswered_count
        attempt.evaluation_details = {
            "question_results": [r.model_dump() for r in question_results],
            "topic_performance": [tp.model_dump() for tp in topic_performance],
            "skill_analysis": skill_analysis.model_dump(),
        }

        db.commit()
        db.refresh(attempt)
        return self._to_attempt_detail(attempt, assessment)

    def _build_skill_analysis(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        assessment: SkillAssessment,
        percentage: float,
        topic_performance: List[TopicPerformanceItem],
        skill_stats: Dict[str, Dict[str, float]],
        question_results: List[QuestionEvaluationResult],
    ) -> SkillAnalysisSummary:
        strong_skills: List[str] = []
        weak_skills: List[str] = []
        for sname, vals in skill_stats.items():
            pct = (vals["score"] / vals["max_score"]) * 100.0 if vals["max_score"] > 0 else 0.0
            if pct >= 75.0:
                strong_skills.append(sname)
            elif pct < 60.0:
                weak_skills.append(sname)

        topics_revision = [tp.topic for tp in topic_performance if tp.percentage < 70.0]
        gaps: List[str] = []
        for qr in question_results:
            for mc in qr.missing_concepts:
                if mc not in gaps:
                    gaps.append(mc)
            if not qr.is_correct and qr.topic not in gaps and len(gaps) < 6:
                gaps.append(f"{qr.topic} ({qr.question_type})")

        ctx = learning_assistant_service.get_context(
            db, user_uuid, roadmap_id=assessment.roadmap_id, mode="practice"
        )
        next_assessment: Optional[str] = None
        if weak_skills:
            next_assessment = f"{weak_skills[0]} ({assessment.difficulty} revision)"
        elif ctx.upcoming_topics:
            next_assessment = f"{ctx.upcoming_topics[0].skill_name} — {ctx.upcoming_topics[0].title}"
        elif ctx.skill_gaps:
            next_assessment = f"{ctx.skill_gaps[0].skill_name} (Skill Gap Assessment)"
        elif percentage >= 80.0 and assessment.difficulty != "advanced":
            nxt_diff = "intermediate" if assessment.difficulty == "beginner" else "advanced"
            next_assessment = f"{assessment.skill_name} ({nxt_diff} level)"

        recs: List[str] = []
        if topics_revision:
            recs.append(f"Revise weak topics in AI Learning Assistant: {', '.join(topics_revision[:3])}.")
        if ctx.has_roadmap and ctx.current_topic:
            recs.append(
                f"Continue roadmap task '{ctx.current_topic.title}' ({ctx.current_topic.skill_name}) to reinforce practice."
            )
        if percentage < 60.0:
            recs.append(f"Retake {assessment.skill_name} at {assessment.difficulty} level after reviewing explanations.")
        elif percentage >= 80.0:
            recs.append(f"Strong mastery in {assessment.skill_name}! Move to the next roadmap skill or higher difficulty.")

        return SkillAnalysisSummary(
            strong_skills=strong_skills,
            weak_skills=weak_skills,
            topics_requiring_revision=topics_revision,
            knowledge_gaps=gaps[:6],
            recommended_next_assessment=next_assessment,
            improvement_recommendations=recs,
        )

    def get_attempt(
        self, db: Session, attempt_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[Tuple[AttemptDetail, AssessmentDetail]]:
        attempt = self._get_owned_attempt(db, attempt_id, user_uuid)
        if not attempt:
            return None
        assessment = self._get_owned_assessment(db, attempt.assessment_id, user_uuid)
        if not assessment:
            return None
        return self._to_attempt_detail(attempt, assessment), self._to_assessment_detail(assessment)

    def get_history(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        assessment_id: Optional[uuid.UUID] = None,
    ) -> Tuple[List[AttemptHistoryItem], Dict[str, Any]]:
        query = (
            select(SkillAssessmentAttempt, SkillAssessment)
            .join(
                SkillAssessment,
                SkillAssessmentAttempt.assessment_id == SkillAssessment.id,
            )
            .where(
                SkillAssessmentAttempt.user_id == user_uuid,
                SkillAssessmentAttempt.status == "submitted",
            )
        )
        if assessment_id is not None:
            query = query.where(SkillAssessmentAttempt.assessment_id == assessment_id)

        rows = db.execute(query.order_by(SkillAssessmentAttempt.submitted_at.desc())).all()
        items: List[AttemptHistoryItem] = []
        skill_totals: Dict[str, List[float]] = {}

        for att, assm in rows:
            pct = round(float(att.percentage), 1)
            items.append(
                AttemptHistoryItem(
                    id=str(att.id),
                    assessment_id=str(assm.id),
                    assessment_title=assm.title,
                    skill_name=assm.skill_name,
                    topic=assm.topic,
                    difficulty=assm.difficulty,  # type: ignore[arg-type]
                    status=att.status,  # type: ignore[arg-type]
                    total_score=round(float(att.total_score), 2),
                    max_score=round(float(att.max_score), 2),
                    percentage=pct,
                    correct_count=att.correct_count,
                    incorrect_count=att.incorrect_count,
                    unanswered_count=att.unanswered_count,
                    time_taken_seconds=att.time_taken_seconds,
                    started_at=att.started_at,
                    submitted_at=att.submitted_at,
                )
            )
            skill_totals.setdefault(assm.skill_name, []).append(pct)

        avg_pct = round(sum(i.percentage for i in items) / len(items), 1) if items else 0.0
        best_pct = max((i.percentage for i in items), default=0.0)
        skill_breakdown = [
            {
                "skill_name": sk,
                "attempts": len(pcts),
                "average_percentage": round(sum(pcts) / len(pcts), 1),
                "best_percentage": max(pcts),
            }
            for sk, pcts in skill_totals.items()
        ]
        trend = [
            {
                "attempt_id": i.id,
                "label": i.skill_name,
                "percentage": i.percentage,
                "submitted_at": i.submitted_at.isoformat() if i.submitted_at else None,
            }
            for i in reversed(items[:10])
        ]
        return items, {
            "total_attempts": len(items),
            "average_percentage": avg_pct,
            "best_percentage": best_pct,
            "skill_breakdown": skill_breakdown,
            "score_trend": trend,
        }


learning_assessment_service = LearningAssessmentService()
