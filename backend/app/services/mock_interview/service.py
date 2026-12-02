"""
AI Interview Preparation & Mock Interview Service
Phase 7 | Feature 45: Context integration, dynamic interview engine, evaluation, reports, and history.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job_description import JobDescription
from app.models.mock_interview import InterviewSession, InterviewTurn
from app.models.project import Project
from app.models.resume import Resume
from app.models.skill_assessment import SkillAssessment, SkillAssessmentAttempt
from app.schemas.mock_interview import (
    AI_ESTIMATE_DISCLAIMER,
    InterviewAnswerRequest,
    InterviewAnswerResponseData,
    InterviewCompleteRequest,
    InterviewEvaluationSchema,
    InterviewHistoryAnalytics,
    InterviewReportSchema,
    InterviewSessionDetail,
    InterviewSessionSummary,
    InterviewStartRequest,
    InterviewTurnSchema,
)
from app.services.learning_assistant import learning_assistant_service
from app.services.learning_assistant.ai_tutor import format_candidate_context
from app.services.learning_progress import learning_progress_service
from app.services.mock_interview.ai_engine import InterviewAIEngine
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)
from app.services.roadmap.service import _run_async_safely

logger = logging.getLogger(__name__)


def _max_questions_for_duration(duration_minutes: int) -> int:
    return max(4, min(12, round(duration_minutes / 3)))


def _parse_optional_uuid(raw: Optional[str], field_name: str) -> Optional[uuid.UUID]:
    if not raw or not str(raw).strip():
        return None
    try:
        return uuid.UUID(str(raw).strip())
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} format.") from exc


class MockInterviewService:
    """Manages personalized mock interviews, dynamic turns, AI evaluation, and history."""

    def __init__(self, ai_engine: Optional[InterviewAIEngine] = None):
        self.ai_engine = ai_engine or InterviewAIEngine()

    def _get_owned_session(
        self, db: Session, session_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[InterviewSession]:
        rec = db.execute(
            select(InterviewSession).where(InterviewSession.id == session_id)
        ).scalar_one_or_none()
        if not rec:
            return None
        if rec.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this interview session.")
        return rec

    def _to_turn_schema(self, turn: InterviewTurn) -> InterviewTurnSchema:
        eval_schema: Optional[InterviewEvaluationSchema] = None
        if turn.evaluation_data:
            try:
                eval_schema = InterviewEvaluationSchema.model_validate(turn.evaluation_data)
            except Exception:
                eval_schema = None

        return InterviewTurnSchema(
            id=str(turn.id),
            turn_index=turn.turn_index,
            question_kind=turn.question_kind,  # type: ignore[arg-type]
            topic=turn.topic,
            question_text=turn.question_text,
            expected_concepts=turn.expected_concepts or [],
            answer_text=turn.answer_text,
            answer_mode=turn.answer_mode,  # type: ignore[arg-type]
            transcription_edited=bool(turn.transcription_edited),
            is_skipped=bool(turn.is_skipped),
            time_spent_seconds=turn.time_spent_seconds,
            overall_score=round(float(turn.overall_score), 1) if turn.overall_score is not None else None,
            technical_score=round(float(turn.technical_score), 1) if turn.technical_score is not None else None,
            communication_score=round(float(turn.communication_score), 1) if turn.communication_score is not None else None,
            evaluation=eval_schema,
            answered_at=turn.answered_at,
            created_at=turn.created_at,
        )

    def _to_session_detail(self, session: InterviewSession) -> InterviewSessionDetail:
        turns = [self._to_turn_schema(t) for t in (session.turns or [])]
        active_turn: Optional[InterviewTurnSchema] = None
        if session.status == "in_progress":
            for t in reversed(turns):
                if t.answered_at is None and not t.is_skipped:
                    active_turn = t
                    break

        report: Optional[InterviewReportSchema] = None
        if session.report_data:
            try:
                report = InterviewReportSchema.model_validate(session.report_data)
            except Exception:
                report = None

        return InterviewSessionDetail(
            id=str(session.id),
            interview_type=session.interview_type,  # type: ignore[arg-type]
            difficulty=session.difficulty,  # type: ignore[arg-type]
            duration_minutes=session.duration_minutes,
            target_role=session.target_role,
            focus_topic=session.focus_topic,
            job_description_id=str(session.job_description_id) if session.job_description_id else None,
            roadmap_id=str(session.roadmap_id) if session.roadmap_id else None,
            resume_id=str(session.resume_id) if session.resume_id else None,
            status=session.status,  # type: ignore[arg-type]
            current_turn_index=session.current_turn_index,
            max_questions=_max_questions_for_duration(session.duration_minutes),
            elapsed_seconds=session.elapsed_seconds,
            started_at=session.started_at,
            completed_at=session.completed_at,
            overall_score=round(float(session.overall_score or 0.0), 1),
            technical_score=round(float(session.technical_score or 0.0), 1),
            communication_score=round(float(session.communication_score or 0.0), 1),
            active_turn=active_turn,
            turns=turns,
            report=report,
            context_snapshot=session.context_snapshot or {},
        )

    def get_context(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
        job_description_id: Optional[uuid.UUID] = None,
        resume_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        """
        Aggregate candidate profile, resume, extracted skills, career goal,
        job descriptions, Feature #40 skill gaps, #41 roadmap, #42 progress,
        #44 assessment results, and candidate projects.
        """
        ctx = learning_assistant_service.get_context(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=roadmap_id,
            resume_id=resume_id,
            mode="interview",
        )

        # User's job descriptions
        jobs = list(
            db.execute(
                select(JobDescription)
                .where(JobDescription.user_id == user_uuid)
                .order_by(JobDescription.updated_at.desc())
                .limit(20)
            ).scalars().all()
        )
        selected_job: Optional[JobDescription] = None
        if job_description_id is not None:
            selected_job = db.execute(
                select(JobDescription).where(JobDescription.id == job_description_id)
            ).scalar_one_or_none()
            if not selected_job:
                raise LookupError(f"Job description not found: {job_description_id}")
            if selected_job.user_id and selected_job.user_id != user_uuid:
                raise PermissionError("You do not have permission to access this job description.")
        elif jobs:
            selected_job = jobs[0]

        # Candidate projects
        proj_query = select(Project).where(Project.user_id == user_uuid)
        if resume_id is not None:
            proj_query = proj_query.where(Project.resume_id == resume_id)
        projects = list(
            db.execute(proj_query.order_by(Project.created_at.desc()).limit(10)).scalars().all()
        )
        if not projects:
            latest_resume = db.execute(
                select(Resume)
                .where(Resume.user_id == user_uuid)
                .order_by(Resume.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if latest_resume:
                projects = list(
                    db.execute(
                        select(Project)
                        .where(Project.resume_id == latest_resume.id)
                        .order_by(Project.created_at.desc())
                        .limit(10)
                    ).scalars().all()
                )

        # Feature #44 recent assessment attempts
        attempts = list(
            db.execute(
                select(SkillAssessmentAttempt, SkillAssessment)
                .join(SkillAssessment, SkillAssessmentAttempt.assessment_id == SkillAssessment.id)
                .where(
                    SkillAssessmentAttempt.user_id == user_uuid,
                    SkillAssessmentAttempt.status == "submitted",
                )
                .order_by(SkillAssessmentAttempt.submitted_at.desc())
                .limit(5)
            ).all()
        )
        assessment_summary = [
            {
                "skill_name": assm.skill_name,
                "topic": assm.topic,
                "difficulty": assm.difficulty,
                "percentage": round(float(att.percentage or 0.0), 1),
            }
            for att, assm in attempts
        ]

        job_list = [
            {
                "id": str(j.id),
                "job_title": j.job_title,
                "company_name": j.company_name,
                "mandatory_skills": j.mandatory_skills or [],
                "preferred_skills": j.preferred_skills or [],
                "experience_required": j.experience_required,
            }
            for j in jobs
        ]

        selected_job_data = None
        if selected_job is not None:
            selected_job_data = {
                "id": str(selected_job.id),
                "job_title": selected_job.job_title,
                "company_name": selected_job.company_name,
                "mandatory_skills": selected_job.mandatory_skills or [],
                "preferred_skills": selected_job.preferred_skills or [],
                "requirements": selected_job.requirements or [],
                "experience_required": selected_job.experience_required,
                "raw_excerpt": (selected_job.raw_description or "")[:1200],
            }

        project_list = [
            {
                "id": str(p.id),
                "project_title": p.project_title,
                "project_category": p.project_category,
                "short_description": p.short_description or p.detailed_description or "",
                "technologies": p.technologies or [],
                "responsibilities": p.responsibilities or [],
                "measurable_outcomes": p.measurable_outcomes or [],
            }
            for p in projects
        ]

        return {
            "has_roadmap": ctx.has_roadmap,
            "roadmap_id": ctx.roadmap_id,
            "roadmap_title": ctx.roadmap_title,
            "career_goal": ctx.career_goal,
            "target_role": ctx.target_role,
            "current_skill_level": ctx.current_skill_level,
            "overall_progress_percentage": ctx.overall_progress_percentage,
            "candidate_profile": ctx.candidate_profile.model_dump(),
            "extracted_skills": ctx.candidate_profile.extracted_skills,
            "skill_gaps": [g.model_dump() for g in ctx.skill_gaps],
            "weak_topics": [w.model_dump() for w in ctx.weak_topics],
            "available_roadmaps": ctx.available_roadmaps,
            "job_descriptions": job_list,
            "selected_job": selected_job_data,
            "projects": project_list,
            "recent_assessments": assessment_summary,
            "prompt_context_text": format_candidate_context(ctx),
        }

    def _build_prompt_context(
        self,
        ctx_data: Dict[str, Any],
        project_id: Optional[str] = None,
    ) -> str:
        parts: List[str] = [ctx_data.get("prompt_context_text") or "No prior profile context."]

        selected_job = ctx_data.get("selected_job")
        if selected_job:
            parts.append(
                "\nSELECTED JOB DESCRIPTION:\n"
                f"- Role: {selected_job['job_title']} at {selected_job['company_name']}\n"
                f"- Required Skills: {', '.join(str(s) for s in selected_job.get('mandatory_skills', [])[:12]) or 'N/A'}\n"
                f"- Preferred Skills: {', '.join(str(s) for s in selected_job.get('preferred_skills', [])[:10]) or 'N/A'}\n"
                f"- Description Excerpt: {selected_job.get('raw_excerpt', '')[:600]}"
            )

        projects = ctx_data.get("projects") or []
        if project_id:
            matched = [p for p in projects if p["id"] == project_id]
            if matched:
                projects = matched
        if projects:
            proj_lines = ["\nCANDIDATE PROJECTS:"]
            for p in projects[:4]:
                tech = ", ".join(p.get("technologies") or [])
                desc = (p.get("short_description") or "")[:240]
                proj_lines.append(f"- {p['project_title']} [{tech}]: {desc}")
            parts.append("\n".join(proj_lines))

        assessments = ctx_data.get("recent_assessments") or []
        if assessments:
            assm_lines = ["\nRECENT ASSESSMENT RESULTS (Feature #44):"]
            for a in assessments[:4]:
                assm_lines.append(
                    f"- {a['skill_name']} ({a['difficulty']}): {a['percentage']}%"
                )
            parts.append("\n".join(assm_lines))

        return "\n".join(parts)

    def _build_history_summary(self, turns: List[InterviewTurn]) -> str:
        if not turns:
            return "No prior questions yet."
        lines: List[str] = []
        for t in turns[-6:]:
            ans = "[SKIPPED]" if t.is_skipped else ((t.answer_text or "")[:250])
            score = f"{t.overall_score:.1f}/100" if t.overall_score is not None else "Pending"
            lines.append(
                f"Turn {t.turn_index} ({t.question_kind} | {t.topic}): Q: {t.question_text[:220]} | A: {ans} | Score: {score}"
            )
        return "\n".join(lines)

    def start_interview(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: InterviewStartRequest,
    ) -> InterviewSessionDetail:
        job_uuid = _parse_optional_uuid(payload.job_description_id, "job_description_id")
        rm_uuid = _parse_optional_uuid(payload.roadmap_id, "roadmap_id")
        res_uuid = _parse_optional_uuid(payload.resume_id, "resume_id")

        if rm_uuid is not None:
            rm = learning_progress_service._get_owned_roadmap(db, rm_uuid, user_uuid)
            if not rm:
                raise LookupError(f"Roadmap not found: {payload.roadmap_id}")

        ctx_data = self.get_context(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=rm_uuid,
            job_description_id=job_uuid,
            resume_id=res_uuid,
        )

        # Resolve effective target role & focus topic
        selected_job = ctx_data.get("selected_job")
        target_role = (
            (selected_job["job_title"] if selected_job else None)
            or ctx_data.get("target_role")
            or ctx_data.get("career_goal")
            or "Software / AI Engineer"
        )
        focus_topic = (payload.focus_topic or "").strip() or None
        if not focus_topic and payload.project_id:
            for p in ctx_data.get("projects") or []:
                if p["id"] == payload.project_id:
                    focus_topic = p["project_title"]
                    break

        max_questions = _max_questions_for_duration(payload.duration_minutes)
        prompt_ctx = self._build_prompt_context(ctx_data, project_id=payload.project_id)

        first_q = _run_async_safely(
            self.ai_engine.generate_question(
                interview_type=payload.interview_type,
                difficulty=payload.difficulty,
                target_role=target_role,
                focus_topic=focus_topic or "Core Fundamentals",
                turn_index=1,
                max_questions=max_questions,
                context_summary=prompt_ctx,
                history_summary="No prior questions yet.",
                force_kind="primary",
                follow_up_hint="None",
            )
        )

        snapshot = {
            "target_role": target_role,
            "focus_topic": focus_topic,
            "project_id": payload.project_id,
            "extracted_skills": ctx_data.get("extracted_skills", [])[:15],
            "selected_job": selected_job,
            "projects": ctx_data.get("projects", [])[:5],
            "recent_assessments": ctx_data.get("recent_assessments", [])[:5],
            "prompt_context": prompt_ctx,
        }

        session = InterviewSession(
            user_id=user_uuid,
            resume_id=res_uuid,
            job_description_id=uuid.UUID(selected_job["id"]) if selected_job else job_uuid,
            roadmap_id=rm_uuid or (_parse_optional_uuid(ctx_data.get("roadmap_id"), "roadmap_id")),
            interview_type=payload.interview_type,
            difficulty=payload.difficulty,
            duration_minutes=payload.duration_minutes,
            target_role=target_role,
            focus_topic=focus_topic,
            status="in_progress",
            current_turn_index=1,
            elapsed_seconds=0,
            context_snapshot=snapshot,
        )
        db.add(session)
        db.flush()

        turn = InterviewTurn(
            session_id=session.id,
            user_id=user_uuid,
            turn_index=1,
            question_kind="primary",
            topic=first_q.topic,
            question_text=first_q.question_text,
            expected_concepts=first_q.expected_concepts,
        )
        db.add(turn)
        db.commit()
        db.refresh(session)
        return self._to_session_detail(session)

    def get_session(
        self,
        db: Session,
        session_id: uuid.UUID,
        user_uuid: uuid.UUID,
    ) -> Optional[InterviewSessionDetail]:
        session = self._get_owned_session(db, session_id, user_uuid)
        if not session:
            return None
        return self._to_session_detail(session)

    def submit_answer(
        self,
        db: Session,
        session_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: InterviewAnswerRequest,
    ) -> InterviewAnswerResponseData:
        session = self._get_owned_session(db, session_id, user_uuid)
        if not session:
            raise LookupError(f"Interview session not found: {session_id}")
        if session.status == "completed":
            raise ValueError("Interview session is already completed.")

        turn_uuid = _parse_optional_uuid(payload.turn_id, "turn_id")
        turn = db.execute(
            select(InterviewTurn).where(
                InterviewTurn.id == turn_uuid,
                InterviewTurn.session_id == session.id,
            )
        ).scalar_one_or_none()
        if not turn:
            raise LookupError(f"Interview turn not found: {payload.turn_id}")
        if turn.answered_at is not None or turn.is_skipped:
            raise ValueError("This interview question has already been submitted.")

        now = datetime.now(timezone.utc)
        should_follow_up = False
        follow_up_angle = ""

        if payload.skipped:
            turn.is_skipped = True
            turn.answer_text = None
            turn.answer_mode = payload.answer_mode
            turn.transcription_edited = False
            turn.time_spent_seconds = payload.time_spent_seconds
            turn.overall_score = 0.0
            turn.technical_score = 0.0
            turn.communication_score = 0.0
            turn.evaluation_data = InterviewEvaluationSchema(
                feedback="Question skipped by candidate.",
                missing_concepts=turn.expected_concepts or [],
                suggested_improvements=["Review this topic and practice explaining the core concepts."],
                example_stronger_answer="",
            ).model_dump()
            turn.answered_at = now
        else:
            cleaned_answer = (payload.answer_text or "").strip()
            if not cleaned_answer:
                raise ValueError("Answer text is required unless skipping the question.")

            eval_out = _run_async_safely(
                self.ai_engine.evaluate_answer(
                    interview_type=session.interview_type,  # type: ignore[arg-type]
                    difficulty=session.difficulty,  # type: ignore[arg-type]
                    topic=turn.topic,
                    question_text=turn.question_text,
                    expected_concepts=turn.expected_concepts or [],
                    answer_text=cleaned_answer,
                    answer_mode=payload.answer_mode,
                )
            )

            tech_10 = (
                eval_out.technical_correctness
                + eval_out.conceptual_understanding
                + eval_out.completeness
            ) / 3.0
            comm_10 = (
                eval_out.relevance
                + eval_out.clarity
                + eval_out.communication_quality
            ) / 3.0
            overall_10 = (tech_10 * 0.6) + (comm_10 * 0.4)

            eval_schema = InterviewEvaluationSchema(
                technical_correctness=round(eval_out.technical_correctness, 1),
                conceptual_understanding=round(eval_out.conceptual_understanding, 1),
                relevance=round(eval_out.relevance, 1),
                clarity=round(eval_out.clarity, 1),
                completeness=round(eval_out.completeness, 1),
                communication_quality=round(eval_out.communication_quality, 1),
                overall_score=round(overall_10, 1),
                feedback=eval_out.feedback,
                missing_concepts=eval_out.missing_concepts,
                suggested_improvements=eval_out.suggested_improvements,
                example_stronger_answer=eval_out.example_stronger_answer,
            )

            turn.answer_text = cleaned_answer
            turn.answer_mode = payload.answer_mode
            turn.transcription_edited = bool(payload.transcription_edited)
            turn.is_skipped = False
            turn.time_spent_seconds = payload.time_spent_seconds
            turn.overall_score = round(overall_10 * 10.0, 1)
            turn.technical_score = round(tech_10 * 10.0, 1)
            turn.communication_score = round(comm_10 * 10.0, 1)
            turn.evaluation_data = eval_schema.model_dump()
            turn.answered_at = now

            should_follow_up = bool(eval_out.should_follow_up) and turn.question_kind != "follow_up"
            follow_up_angle = eval_out.follow_up_angle or ""

        if payload.elapsed_seconds is not None:
            session.elapsed_seconds = max(session.elapsed_seconds, int(payload.elapsed_seconds))
        else:
            session.elapsed_seconds += payload.time_spent_seconds

        # Commit evaluated turn immediately so answer is safe even if next question fails
        db.commit()
        db.refresh(session)
        db.refresh(turn)

        max_questions = _max_questions_for_duration(session.duration_minutes)
        time_exceeded = session.elapsed_seconds >= (session.duration_minutes * 60)
        interview_finished = (turn.turn_index >= max_questions) or time_exceeded

        next_turn_schema: Optional[InterviewTurnSchema] = None
        if not interview_finished:
            next_idx = turn.turn_index + 1
            prompt_ctx = (session.context_snapshot or {}).get("prompt_context") or ""
            history_summary = self._build_history_summary(list(session.turns))
            force_kind = "follow_up" if should_follow_up else "primary"

            next_q = _run_async_safely(
                self.ai_engine.generate_question(
                    interview_type=session.interview_type,  # type: ignore[arg-type]
                    difficulty=session.difficulty,  # type: ignore[arg-type]
                    target_role=session.target_role or "Candidate",
                    focus_topic=session.focus_topic or "General",
                    turn_index=next_idx,
                    max_questions=max_questions,
                    context_summary=prompt_ctx,
                    history_summary=history_summary,
                    force_kind=force_kind,
                    follow_up_hint=follow_up_angle or "None",
                )
            )
            next_turn = InterviewTurn(
                session_id=session.id,
                user_id=user_uuid,
                turn_index=next_idx,
                question_kind=next_q.question_kind,
                topic=next_q.topic,
                question_text=next_q.question_text,
                expected_concepts=next_q.expected_concepts,
            )
            db.add(next_turn)
            session.current_turn_index = next_idx
            db.commit()
            db.refresh(session)
            db.refresh(next_turn)
            next_turn_schema = self._to_turn_schema(next_turn)

        return InterviewAnswerResponseData(
            session=self._to_session_detail(session),
            evaluated_turn=self._to_turn_schema(turn),
            next_turn=next_turn_schema,
            interview_finished=interview_finished,
        )

    def complete_interview(
        self,
        db: Session,
        session_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: Optional[InterviewCompleteRequest] = None,
    ) -> InterviewSessionDetail:
        session = self._get_owned_session(db, session_id, user_uuid)
        if not session:
            raise LookupError(f"Interview session not found: {session_id}")
        if session.status == "completed" and session.report_data:
            return self._to_session_detail(session)

        if payload and payload.elapsed_seconds is not None:
            session.elapsed_seconds = max(session.elapsed_seconds, int(payload.elapsed_seconds))

        turns = list(session.turns or [])
        answered = [t for t in turns if t.answered_at is not None and not t.is_skipped]
        skipped = [t for t in turns if t.is_skipped]

        if answered:
            overall_score = round(sum(float(t.overall_score or 0.0) for t in answered) / len(answered), 1)
            technical_score = round(sum(float(t.technical_score or 0.0) for t in answered) / len(answered), 1)
            communication_score = round(sum(float(t.communication_score or 0.0) for t in answered) / len(answered), 1)
        else:
            overall_score = 0.0
            technical_score = 0.0
            communication_score = 0.0

        turns_summary = self._build_history_summary(turns)

        strong_areas: List[str] = []
        weak_areas: List[str] = []
        recommendations: List[str] = []
        revision_topics: List[str] = []
        summary_text = ""

        if answered:
            try:
                ai_rep = _run_async_safely(
                    self.ai_engine.generate_report(
                        interview_type=session.interview_type,  # type: ignore[arg-type]
                        difficulty=session.difficulty,  # type: ignore[arg-type]
                        target_role=session.target_role or "Candidate",
                        overall_score=overall_score,
                        technical_score=technical_score,
                        communication_score=communication_score,
                        answered_count=len(answered),
                        skipped_count=len(skipped),
                        turns_summary=turns_summary,
                    )
                )
                strong_areas = ai_rep.strong_areas
                weak_areas = ai_rep.weak_areas
                recommendations = ai_rep.improvement_recommendations
                revision_topics = ai_rep.suggested_revision_topics
                summary_text = ai_rep.summary
            except (OllamaUnavailableError, AIOutputValidationError) as exc:
                logger.warning("Falling back to deterministic report summary: %s", exc)
                strong_areas = [t.topic for t in answered if (t.overall_score or 0) >= 70][:4]
                weak_areas = [t.topic for t in answered if (t.overall_score or 0) < 70][:4]
                revision_topics = weak_areas or [t.topic for t in turns[:3]]
                recommendations = [
                    "Practice structured answers covering core concepts and concrete trade-offs.",
                    "Review missed concepts noted in each question evaluation.",
                ]
                summary_text = (
                    f"Completed {len(answered)} answered and {len(skipped)} skipped questions "
                    f"with an estimated overall score of {overall_score}/100."
                )
        else:
            weak_areas = [t.topic for t in turns[:3]] or ["Core interview readiness"]
            revision_topics = weak_areas
            recommendations = ["Attempt answering questions rather than skipping to receive tailored feedback."]
            summary_text = "Interview ended before any questions were answered."

        report = InterviewReportSchema(
            overall_score=overall_score,
            technical_performance=technical_score,
            communication_performance=communication_score,
            answered_count=len(answered),
            skipped_count=len(skipped),
            total_questions=len(turns),
            strong_areas=strong_areas,
            weak_areas=weak_areas,
            improvement_recommendations=recommendations,
            suggested_revision_topics=revision_topics,
            summary=summary_text,
            disclaimer=AI_ESTIMATE_DISCLAIMER,
        )

        session.status = "completed"
        session.completed_at = datetime.now(timezone.utc)
        session.overall_score = overall_score
        session.technical_score = technical_score
        session.communication_score = communication_score
        session.report_data = report.model_dump()

        db.commit()
        db.refresh(session)
        return self._to_session_detail(session)

    def get_history(
        self,
        db: Session,
        user_uuid: uuid.UUID,
    ) -> Tuple[List[InterviewSessionSummary], InterviewHistoryAnalytics]:
        sessions = list(
            db.execute(
                select(InterviewSession)
                .where(InterviewSession.user_id == user_uuid)
                .order_by(InterviewSession.created_at.desc())
            ).scalars().all()
        )

        items: List[InterviewSessionSummary] = []
        completed = [s for s in sessions if s.status == "completed"]

        by_type: Dict[str, Dict[str, Any]] = {}
        for s in sessions:
            turns = list(s.turns or [])
            answered_cnt = sum(1 for t in turns if t.answered_at is not None and not t.is_skipped)
            items.append(
                InterviewSessionSummary(
                    id=str(s.id),
                    interview_type=s.interview_type,  # type: ignore[arg-type]
                    difficulty=s.difficulty,  # type: ignore[arg-type]
                    duration_minutes=s.duration_minutes,
                    target_role=s.target_role,
                    focus_topic=s.focus_topic,
                    status=s.status,  # type: ignore[arg-type]
                    total_turns=len(turns),
                    answered_turns=answered_cnt,
                    overall_score=round(float(s.overall_score or 0.0), 1),
                    technical_score=round(float(s.technical_score or 0.0), 1),
                    communication_score=round(float(s.communication_score or 0.0), 1),
                    started_at=s.started_at,
                    completed_at=s.completed_at,
                )
            )
            if s.status == "completed":
                bucket = by_type.setdefault(
                    s.interview_type,
                    {"count": 0, "score_sum": 0.0, "average_score": 0.0},
                )
                bucket["count"] += 1
                bucket["score_sum"] += float(s.overall_score or 0.0)
                bucket["average_score"] = round(bucket["score_sum"] / bucket["count"], 1)

        avg_overall = (
            round(sum(float(s.overall_score or 0.0) for s in completed) / len(completed), 1)
            if completed
            else 0.0
        )
        avg_tech = (
            round(sum(float(s.technical_score or 0.0) for s in completed) / len(completed), 1)
            if completed
            else 0.0
        )
        avg_comm = (
            round(sum(float(s.communication_score or 0.0) for s in completed) / len(completed), 1)
            if completed
            else 0.0
        )
        best_score = (
            round(max(float(s.overall_score or 0.0) for s in completed), 1)
            if completed
            else 0.0
        )
        recent_trend = [
            {
                "id": str(s.id),
                "interview_type": s.interview_type,
                "overall_score": round(float(s.overall_score or 0.0), 1),
                "completed_at": s.completed_at.isoformat() if s.completed_at else s.started_at.isoformat(),
            }
            for s in list(reversed(completed[:10]))
        ]

        analytics = InterviewHistoryAnalytics(
            total_sessions=len(sessions),
            completed_sessions=len(completed),
            average_overall_score=avg_overall,
            average_technical_score=avg_tech,
            average_communication_score=avg_comm,
            best_score=best_score,
            by_type=by_type,
            recent_trend=recent_trend,
        )
        return items, analytics

    def restart_interview(
        self,
        db: Session,
        session_id: uuid.UUID,
        user_uuid: uuid.UUID,
    ) -> InterviewSessionDetail:
        existing = self._get_owned_session(db, session_id, user_uuid)
        if not existing:
            raise LookupError(f"Interview session not found: {session_id}")

        req = InterviewStartRequest(
            interview_type=existing.interview_type,  # type: ignore[arg-type]
            difficulty=existing.difficulty,  # type: ignore[arg-type]
            duration_minutes=existing.duration_minutes,
            job_description_id=str(existing.job_description_id) if existing.job_description_id else None,
            roadmap_id=str(existing.roadmap_id) if existing.roadmap_id else None,
            resume_id=str(existing.resume_id) if existing.resume_id else None,
            project_id=(existing.context_snapshot or {}).get("project_id"),
            focus_topic=existing.focus_topic,
        )
        return self.start_interview(db=db, user_uuid=user_uuid, payload=req)

    def delete_interview(
        self,
        db: Session,
        session_id: uuid.UUID,
        user_uuid: uuid.UUID,
    ) -> bool:
        existing = self._get_owned_session(db, session_id, user_uuid)
        if not existing:
            return False
        db.delete(existing)
        db.commit()
        return True


mock_interview_service = MockInterviewService()
