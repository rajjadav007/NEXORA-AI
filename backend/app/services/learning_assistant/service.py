"""
AI Learning Assistant & Personalized Doubt Solver Service
Phase 7 | Feature 43: Context aggregation, conversation persistence, and Ollama chat orchestration.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.education import Education
from app.models.experience import Experience
from app.models.job_description import JobDescription
from app.models.learning_assistant import LearningConversation, LearningMessage
from app.models.personal_information import ResumePersonalInformation
from app.models.resume import Resume
from app.models.roadmap import Roadmap, RoadmapItem
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.models.skills import ResumeSkill
from app.schemas.learning_assistant import (
    CandidateProfileSummary,
    ChatMessageRequest,
    ChatTurnData,
    ConversationCreateRequest,
    ConversationUpdateRequest,
    DifficultyLevel,
    LearningContextData,
    LearningConversationDetail,
    LearningConversationSummary,
    LearningMessageSchema,
    LearningMode,
    MessageBookmarkRequest,
    RoadmapTopicSummary,
    SavedLearningItem,
    SkillGapSummaryItem,
    WeakTopicSummary,
)
from app.services.learning_assistant.ai_tutor import LearningAssistantAITutor
from app.services.learning_progress import learning_progress_service
from app.services.roadmap.service import _run_async_safely

logger = logging.getLogger(__name__)


def _derive_title(text: str, mode: LearningMode, current_topic: Optional[str] = None) -> str:
    cleaned = " ".join(text.strip().split())
    if len(cleaned) > 64:
        cleaned = cleaned[:61].rstrip() + "..."
    if cleaned:
        return cleaned
    if current_topic:
        return f"{mode.title()}: {current_topic}"[:255]
    return f"{mode.title()} Session"


class LearningAssistantService:
    """Manages personalized context retrieval, persistent chat history, and AI tutoring turns."""

    def __init__(self, ai_tutor: Optional[LearningAssistantAITutor] = None):
        self.ai_tutor = ai_tutor or LearningAssistantAITutor()

    def _get_owned_conversation(
        self, db: Session, conversation_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[LearningConversation]:
        conv = db.execute(
            select(LearningConversation).where(LearningConversation.id == conversation_id)
        ).scalar_one_or_none()
        if not conv:
            return None
        if conv.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this conversation.")
        return conv

    def _get_owned_message(
        self, db: Session, message_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[LearningMessage]:
        msg = db.execute(
            select(LearningMessage).where(LearningMessage.id == message_id)
        ).scalar_one_or_none()
        if not msg:
            return None
        if msg.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this message.")
        return msg

    def _to_message_schema(self, msg: LearningMessage) -> LearningMessageSchema:
        return LearningMessageSchema(
            id=str(msg.id),
            conversation_id=str(msg.conversation_id),
            role=msg.role,  # type: ignore[arg-type]
            mode=msg.mode,  # type: ignore[arg-type]
            content=msg.content,
            is_bookmarked=bool(msg.is_bookmarked),
            is_saved_explanation=bool(msg.is_saved_explanation),
            saved_title=msg.saved_title,
            message_metadata=msg.message_metadata or {},
            created_at=msg.created_at,
        )

    def _to_conversation_summary(
        self, db: Session, conv: LearningConversation
    ) -> LearningConversationSummary:
        msgs = list(
            db.execute(
                select(LearningMessage)
                .where(LearningMessage.conversation_id == conv.id)
                .order_by(LearningMessage.created_at.desc())
            ).scalars().all()
        )
        preview: Optional[str] = None
        if msgs:
            raw_preview = " ".join((msgs[0].content or "").split())
            preview = raw_preview[:100] + ("..." if len(raw_preview) > 100 else "")
        return LearningConversationSummary(
            id=str(conv.id),
            roadmap_id=str(conv.roadmap_id) if conv.roadmap_id else None,
            title=conv.title,
            mode=conv.mode,  # type: ignore[arg-type]
            difficulty=conv.difficulty,  # type: ignore[arg-type]
            current_topic=conv.current_topic,
            message_count=len(msgs),
            last_message_preview=preview,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )

    def get_context(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
        resume_id: Optional[uuid.UUID] = None,
        mode: LearningMode = "explain",
    ) -> LearningContextData:
        """
        Aggregate candidate profile, resume skills, career goal, Feature #40 skill gaps,
        Feature #41 roadmap, and Feature #42 progress without duplicating existing logic.
        """
        roadmap, all_roadmaps = learning_progress_service._resolve_target_roadmap(
            db, user_uuid, roadmap_id
        )

        # Resolve target resume (explicit > roadmap's resume > user's latest resume)
        target_resume: Optional[Resume] = None
        if resume_id is not None:
            target_resume = db.execute(
                select(Resume).where(Resume.id == resume_id)
            ).scalar_one_or_none()
            if not target_resume:
                raise LookupError(f"Resume not found: {resume_id}")
            if target_resume.user_id and target_resume.user_id != user_uuid:
                raise PermissionError("You do not have permission to access this resume.")
        elif roadmap is not None:
            target_resume = db.execute(
                select(Resume).where(Resume.id == roadmap.resume_id)
            ).scalar_one_or_none()
        if target_resume is None:
            target_resume = db.execute(
                select(Resume)
                .where(Resume.user_id == user_uuid)
                .order_by(Resume.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()

        # Candidate profile & resume extracted skills
        profile = CandidateProfileSummary()
        if target_resume is not None:
            profile.resume_filename = target_resume.original_filename
            p_info = db.execute(
                select(ResumePersonalInformation).where(
                    ResumePersonalInformation.resume_id == target_resume.id
                )
            ).scalar_one_or_none()
            if p_info:
                profile.full_name = p_info.full_name

            exps = list(
                db.execute(
                    select(Experience)
                    .where(Experience.resume_id == target_resume.id)
                    .order_by(Experience.is_current.desc(), Experience.created_at.desc())
                ).scalars().all()
            )
            if exps:
                profile.current_role = exps[0].job_title or exps[0].company
                total_months = sum(int(e.duration_months or 0) for e in exps)
                profile.experience_years = round(total_months / 12.0, 1)

            edus = list(
                db.execute(
                    select(Education)
                    .where(Education.resume_id == target_resume.id)
                    .order_by(Education.created_at.desc())
                ).scalars().all()
            )
            if edus:
                deg = edus[0].normalized_degree or edus[0].degree
                field = edus[0].field_of_study
                profile.highest_education = f"{deg} in {field}" if deg and field else (deg or field)

            skills_rows = list(
                db.execute(
                    select(ResumeSkill)
                    .where(ResumeSkill.resume_id == target_resume.id)
                    .order_by(ResumeSkill.occurrence_count.desc(), ResumeSkill.canonical_name)
                ).scalars().all()
            )
            seen_skills = set()
            for sk in skills_rows:
                name = (sk.canonical_name or sk.original_name or "").strip()
                if name and name.lower() not in seen_skills:
                    seen_skills.add(name.lower())
                    profile.extracted_skills.append(name)

        # Feature #40 Skill Gap Analysis
        skill_gap_rec: Optional[SkillGapAnalysis] = None
        if roadmap is not None:
            skill_gap_rec = db.execute(
                select(SkillGapAnalysis).where(
                    SkillGapAnalysis.id == roadmap.skill_gap_analysis_id
                )
            ).scalar_one_or_none()
        elif target_resume is not None:
            skill_gap_rec = db.execute(
                select(SkillGapAnalysis)
                .where(
                    SkillGapAnalysis.user_id == user_uuid,
                    SkillGapAnalysis.resume_id == target_resume.id,
                )
                .order_by(SkillGapAnalysis.updated_at.desc())
                .limit(1)
            ).scalar_one_or_none()

        gap_items_out: List[SkillGapSummaryItem] = []
        skill_coverage: Optional[float] = None
        if skill_gap_rec is not None:
            skill_coverage = round(float(skill_gap_rec.skill_coverage_percentage or 0.0), 1)
            raw_gaps = list(
                db.execute(
                    select(SkillGapItem).where(SkillGapItem.analysis_id == skill_gap_rec.id)
                ).scalars().all()
            )
            prio_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
            raw_gaps.sort(key=lambda g: (prio_order.get(g.priority, 2), g.skill_name))
            for g in raw_gaps:
                if g.comparison_status in ("Missing", "Partial") or g.gap_category != "Strong Match":
                    gap_items_out.append(
                        SkillGapSummaryItem(
                            skill_name=g.skill_name,
                            gap_category=g.gap_category,
                            priority=g.priority,
                            comparison_status=g.comparison_status,
                        )
                    )

        # Target job & Feature #41/#42 Roadmap + Progress
        target_role: Optional[str] = None
        target_company: Optional[str] = None
        jd_id = (
            roadmap.job_description_id
            if roadmap is not None
            else (skill_gap_rec.job_description_id if skill_gap_rec is not None else None)
        )
        if jd_id is not None:
            jd = db.execute(select(JobDescription).where(JobDescription.id == jd_id)).scalar_one_or_none()
            if jd:
                target_role = jd.job_title
                target_company = jd.company_name

        current_topic: Optional[RoadmapTopicSummary] = None
        upcoming_topics: List[RoadmapTopicSummary] = []
        skills_learning: List[str] = []
        weak_topics: List[WeakTopicSummary] = []
        revisions: List[str] = []
        exercises: List[str] = []
        overall_pct = 0.0
        total_hours = 0.0
        streak_days = 0
        skill_level: DifficultyLevel = "intermediate"

        if roadmap is not None:
            if roadmap.current_skill_level in ("beginner", "intermediate", "advanced"):
                skill_level = roadmap.current_skill_level  # type: ignore[assignment]

            items, progress_map, study_logs = learning_progress_service._load_roadmap_context(
                db, user_uuid, roadmap
            )
            analytics, tasks, active_dates, _, completed_by_date = (
                learning_progress_service._compute_analytics_bundle(
                    roadmap, items, progress_map, study_logs
                )
            )
            goal_schema, _ = learning_progress_service._resolve_goal(db, user_uuid, roadmap)
            goal_progress = learning_progress_service._compute_goal_progress(
                goal_schema, analytics, active_dates, completed_by_date
            )
            insights = learning_progress_service._build_insights(
                roadmap, tasks, analytics, active_dates, goal_progress, use_ai=False
            )

            overall_pct = analytics.overall_completion_percentage
            total_hours = analytics.total_learning_hours
            streak_days = insights.learning_consistency.current_streak_days

            active_or_pending = [t for t in tasks if t.status != "completed"]
            in_prog = [t for t in active_or_pending if t.status == "in_progress"]
            ordered_focus = in_prog + [t for t in active_or_pending if t.status == "pending"]
            if ordered_focus:
                first = ordered_focus[0]
                current_topic = RoadmapTopicSummary(
                    item_id=first.id,
                    title=first.title,
                    skill_name=first.skill_name,
                    week_number=first.week_number,
                    day_number=first.day_number,
                    status=first.status,
                    item_type=first.item_type,
                    priority=first.priority,
                    learning_objectives=first.learning_objectives,
                )
                for nxt in ordered_focus[1:4]:
                    upcoming_topics.append(
                        RoadmapTopicSummary(
                            item_id=nxt.id,
                            title=nxt.title,
                            skill_name=nxt.skill_name,
                            week_number=nxt.week_number,
                            day_number=nxt.day_number,
                            status=nxt.status,
                            item_type=nxt.item_type,
                            priority=nxt.priority,
                            learning_objectives=nxt.learning_objectives,
                        )
                    )

            for t in ordered_focus:
                if t.skill_name not in skills_learning:
                    skills_learning.append(t.skill_name)
                if t.item_type in ("practical_exercise", "mini_project", "final_project") and len(exercises) < 4:
                    exercises.append(f"{t.title} ({t.skill_name})")
            if not exercises and ordered_focus:
                exercises = [f"Practice: {t.title} ({t.skill_name})" for t in ordered_focus[:3]]

            delayed_skills = {d.skill_name: d.delay_reason for d in insights.missed_or_delayed_tasks}
            for lp in insights.low_progress_skills:
                reason = delayed_skills.get(
                    lp.skill_name,
                    f"Only {lp.completion_percentage:.0f}% completed ({lp.completed_tasks}/{lp.total_tasks} tasks)",
                )
                weak_topics.append(
                    WeakTopicSummary(
                        skill_name=lp.skill_name,
                        completion_percentage=lp.completion_percentage,
                        priority=lp.priority,
                        reason=reason,
                    )
                )
                revisions.append(f"Revise {lp.skill_name}: {reason}")

        available_roadmaps = [
            {
                "id": str(rm.id),
                "title": rm.title,
                "career_goal": rm.career_goal,
                "status": rm.status,
            }
            for rm in all_roadmaps
        ]

        suggested_prompts = self._build_suggested_prompts(
            mode=mode,
            current_topic=current_topic,
            weak_topics=weak_topics,
            gap_items=gap_items_out,
            target_role=target_role,
        )

        return LearningContextData(
            has_resume=target_resume is not None,
            has_skill_gap=skill_gap_rec is not None,
            has_roadmap=roadmap is not None,
            roadmap_id=str(roadmap.id) if roadmap else None,
            roadmap_title=roadmap.title if roadmap else None,
            career_goal=roadmap.career_goal if roadmap else (f"Target: {target_role}" if target_role else None),
            target_role=target_role,
            target_company=target_company,
            current_skill_level=skill_level,
            preferred_learning_method=roadmap.preferred_learning_method if roadmap else None,
            skill_coverage_percentage=skill_coverage,
            overall_progress_percentage=overall_pct,
            total_learning_hours=total_hours,
            current_streak_days=streak_days,
            candidate_profile=profile,
            current_topic=current_topic,
            upcoming_topics=upcoming_topics,
            skills_currently_learning=skills_learning,
            skill_gaps=gap_items_out[:12],
            weak_topics=weak_topics,
            recommended_revisions=revisions[:4],
            recommended_exercises=exercises[:4],
            suggested_prompts=suggested_prompts,
            available_roadmaps=available_roadmaps,
        )

    def _build_suggested_prompts(
        self,
        mode: LearningMode,
        current_topic: Optional[RoadmapTopicSummary],
        weak_topics: List[WeakTopicSummary],
        gap_items: List[SkillGapSummaryItem],
        target_role: Optional[str],
    ) -> List[str]:
        topic = current_topic.skill_name if current_topic else (
            gap_items[0].skill_name if gap_items else "system design and data structures"
        )
        task_title = current_topic.title if current_topic else topic
        weak = weak_topics[0].skill_name if weak_topics else topic
        role = target_role or "Software Engineer"

        if mode == "code":
            return [
                f"Show a clean production-style code example for {topic} with line-by-line explanation.",
                f"Give me a hands-on coding exercise for '{task_title}' and explain its time/space complexity.",
                f"Help me debug a function related to {weak} — what common bugs should I watch out for?",
            ]
        if mode == "practice":
            return [
                f"Quiz me with 3 MCQs on {topic} based on my roadmap progress.",
                f"Give me a practical coding challenge to strengthen my weak topic: {weak}.",
                f"Test my understanding of '{task_title}' with a scenario question and hints.",
            ]
        if mode == "interview":
            return [
                f"Start a mock technical interview for a {role} role focusing on {topic}.",
                f"Ask me an interview question about {weak} and evaluate my answer.",
                f"What are the top technical questions a {role} gets asked about {topic}?",
            ]
        return [
            f"Explain '{task_title}' ({topic}) simply with a real-world analogy and example.",
            f"Why is {topic} important for a {role} role, and what concepts should I learn next?",
            f"Help me revise {weak} — summarize the core mental model and common pitfalls.",
        ]

    def list_conversations(
        self, db: Session, user_uuid: uuid.UUID
    ) -> List[LearningConversationSummary]:
        convs = list(
            db.execute(
                select(LearningConversation)
                .where(LearningConversation.user_id == user_uuid)
                .order_by(LearningConversation.updated_at.desc())
            ).scalars().all()
        )
        return [self._to_conversation_summary(db, c) for c in convs]

    def create_conversation(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: ConversationCreateRequest,
    ) -> LearningConversationDetail:
        rm_uuid: Optional[uuid.UUID] = None
        if payload.roadmap_id:
            rm_uuid = uuid.UUID(str(payload.roadmap_id).strip())
            rm = learning_progress_service._get_owned_roadmap(db, rm_uuid, user_uuid)
            if not rm:
                raise LookupError(f"Roadmap not found: {payload.roadmap_id}")

        ctx = self.get_context(db, user_uuid, roadmap_id=rm_uuid, mode=payload.mode)
        topic = payload.current_topic or (ctx.current_topic.title if ctx.current_topic else None)
        title = payload.title or _derive_title("", payload.mode, topic)

        conv = LearningConversation(
            user_id=user_uuid,
            roadmap_id=uuid.UUID(ctx.roadmap_id) if ctx.roadmap_id else rm_uuid,
            title=title,
            mode=payload.mode,
            difficulty=payload.difficulty,
            current_topic=topic,
            context_snapshot={
                "career_goal": ctx.career_goal,
                "target_role": ctx.target_role,
                "current_topic": topic,
            },
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return self.get_conversation(db, conv.id, user_uuid)  # type: ignore[return-value]

    def get_conversation(
        self, db: Session, conversation_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[LearningConversationDetail]:
        conv = self._get_owned_conversation(db, conversation_id, user_uuid)
        if not conv:
            return None
        msgs = list(
            db.execute(
                select(LearningMessage)
                .where(LearningMessage.conversation_id == conv.id)
                .order_by(LearningMessage.created_at.asc())
            ).scalars().all()
        )
        return LearningConversationDetail(
            id=str(conv.id),
            roadmap_id=str(conv.roadmap_id) if conv.roadmap_id else None,
            title=conv.title,
            mode=conv.mode,  # type: ignore[arg-type]
            difficulty=conv.difficulty,  # type: ignore[arg-type]
            current_topic=conv.current_topic,
            context_snapshot=conv.context_snapshot or {},
            messages=[self._to_message_schema(m) for m in msgs],
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )

    def update_conversation(
        self,
        db: Session,
        conversation_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: ConversationUpdateRequest,
    ) -> Optional[LearningConversationDetail]:
        conv = self._get_owned_conversation(db, conversation_id, user_uuid)
        if not conv:
            return None
        if payload.title is not None:
            conv.title = payload.title
        if payload.mode is not None:
            conv.mode = payload.mode
        if payload.difficulty is not None:
            conv.difficulty = payload.difficulty
        if payload.current_topic is not None:
            conv.current_topic = payload.current_topic
        if payload.roadmap_id is not None:
            rm_uuid = uuid.UUID(str(payload.roadmap_id).strip())
            rm = learning_progress_service._get_owned_roadmap(db, rm_uuid, user_uuid)
            if not rm:
                raise LookupError(f"Roadmap not found: {payload.roadmap_id}")
            conv.roadmap_id = rm.id
        db.commit()
        db.refresh(conv)
        return self.get_conversation(db, conv.id, user_uuid)

    def clear_conversation(
        self, db: Session, conversation_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[LearningConversationDetail]:
        conv = self._get_owned_conversation(db, conversation_id, user_uuid)
        if not conv:
            return None
        msgs = list(
            db.execute(
                select(LearningMessage).where(LearningMessage.conversation_id == conv.id)
            ).scalars().all()
        )
        for m in msgs:
            db.delete(m)
        conv.updated_at = datetime.now(timezone.utc)
        db.commit()
        return self.get_conversation(db, conv.id, user_uuid)

    def delete_conversation(
        self, db: Session, conversation_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> bool:
        conv = self._get_owned_conversation(db, conversation_id, user_uuid)
        if not conv:
            return False
        db.delete(conv)
        db.commit()
        return True

    def send_message(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: ChatMessageRequest,
        conversation_id: Optional[uuid.UUID] = None,
    ) -> ChatTurnData:
        target_conv_id = conversation_id or (
            uuid.UUID(payload.conversation_id.strip()) if payload.conversation_id else None
        )
        conv: Optional[LearningConversation] = None
        is_new_conv = False

        if target_conv_id is not None:
            conv = self._get_owned_conversation(db, target_conv_id, user_uuid)
            if not conv:
                raise LookupError(f"Conversation not found: {target_conv_id}")

        effective_roadmap_id: Optional[uuid.UUID] = None
        if payload.roadmap_id:
            effective_roadmap_id = uuid.UUID(payload.roadmap_id.strip())
            rm = learning_progress_service._get_owned_roadmap(db, effective_roadmap_id, user_uuid)
            if not rm:
                raise LookupError(f"Roadmap not found: {payload.roadmap_id}")
        elif conv and conv.roadmap_id:
            effective_roadmap_id = conv.roadmap_id

        effective_mode: LearningMode = payload.mode or (conv.mode if conv else "explain")  # type: ignore[assignment]
        effective_difficulty: DifficultyLevel = payload.difficulty or (
            conv.difficulty if conv else "intermediate"
        )  # type: ignore[assignment]

        ctx = self.get_context(
            db, user_uuid, roadmap_id=effective_roadmap_id, mode=effective_mode
        )
        if payload.difficulty is None and conv is None and ctx.has_roadmap:
            effective_difficulty = ctx.current_skill_level

        source_explanation: Optional[str] = None
        if payload.source_message_id:
            src_msg = self._get_owned_message(
                db, uuid.UUID(payload.source_message_id.strip()), user_uuid
            )
            if not src_msg:
                raise LookupError(f"Source message not found: {payload.source_message_id}")
            source_explanation = src_msg.content

        history_rows: List[Dict[str, str]] = []
        if conv is not None:
            existing_msgs = list(
                db.execute(
                    select(LearningMessage)
                    .where(LearningMessage.conversation_id == conv.id)
                    .order_by(LearningMessage.created_at.asc())
                ).scalars().all()
            )
            history_rows = [{"role": m.role, "content": m.content} for m in existing_msgs]

        # Call Ollama via LangChain BEFORE mutating DB so failed Ollama calls leave state clean for retries
        ai_reply, ai_meta = _run_async_safely(
            self.ai_tutor.generate_reply(
                user_message=payload.message,
                mode=effective_mode,
                difficulty=effective_difficulty,
                context=ctx,
                history_rows=history_rows,
                action=payload.action,
                code_snippet=payload.code_snippet,
                code_language=payload.code_language,
                source_explanation=source_explanation,
            )
        )

        topic_name = ctx.current_topic.title if ctx.current_topic else None
        if conv is None:
            is_new_conv = True
            conv = LearningConversation(
                user_id=user_uuid,
                roadmap_id=uuid.UUID(ctx.roadmap_id) if ctx.roadmap_id else effective_roadmap_id,
                title=_derive_title(payload.message, effective_mode, topic_name),
                mode=effective_mode,
                difficulty=effective_difficulty,
                current_topic=topic_name,
                context_snapshot={
                    "career_goal": ctx.career_goal,
                    "target_role": ctx.target_role,
                    "current_topic": topic_name,
                },
            )
            db.add(conv)
            db.flush()
        else:
            conv.mode = effective_mode
            conv.difficulty = effective_difficulty
            if topic_name:
                conv.current_topic = topic_name
            if not history_rows or conv.title in ("New Learning Session", "Explain Session", "Code Session", "Practice Session", "Interview Session"):
                conv.title = _derive_title(payload.message, effective_mode, topic_name)
            conv.updated_at = datetime.now(timezone.utc)

        stored_user_content = payload.message
        if payload.code_snippet:
            lang = payload.code_language or ""
            stored_user_content = f"{payload.message}\n\n```{lang}\n{payload.code_snippet}\n```"

        user_msg = LearningMessage(
            conversation_id=conv.id,
            user_id=user_uuid,
            role="user",
            mode=effective_mode,
            content=stored_user_content,
            message_metadata={
                "difficulty": effective_difficulty,
                "action": payload.action,
                "source_message_id": payload.source_message_id,
            },
        )
        assistant_msg = LearningMessage(
            conversation_id=conv.id,
            user_id=user_uuid,
            role="assistant",
            mode=effective_mode,
            content=ai_reply,
            message_metadata={
                **ai_meta,
                "current_topic": topic_name,
                "target_role": ctx.target_role,
                "source_message_id": payload.source_message_id,
            },
        )
        db.add(user_msg)
        db.add(assistant_msg)
        db.commit()
        db.refresh(conv)
        db.refresh(user_msg)
        db.refresh(assistant_msg)

        return ChatTurnData(
            conversation=self._to_conversation_summary(db, conv),
            user_message=self._to_message_schema(user_msg),
            assistant_message=self._to_message_schema(assistant_msg),
            context_used={
                "is_new_conversation": is_new_conv,
                "roadmap_id": ctx.roadmap_id,
                "target_role": ctx.target_role,
                "current_topic": topic_name,
                "overall_progress_percentage": ctx.overall_progress_percentage,
                "weak_topics": [w.skill_name for w in ctx.weak_topics],
            },
        )

    def update_message_bookmark(
        self,
        db: Session,
        message_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: MessageBookmarkRequest,
    ) -> Optional[LearningMessageSchema]:
        msg = self._get_owned_message(db, message_id, user_uuid)
        if not msg:
            return None
        if payload.is_bookmarked is not None:
            msg.is_bookmarked = payload.is_bookmarked
        if payload.is_saved_explanation is not None:
            msg.is_saved_explanation = payload.is_saved_explanation
        if payload.saved_title is not None:
            msg.saved_title = payload.saved_title
        elif (msg.is_bookmarked or msg.is_saved_explanation) and not msg.saved_title:
            first_line = " ".join((msg.content or "").splitlines()[0].lstrip("#* ").split())
            msg.saved_title = first_line[:120] if first_line else "Saved Note"
        db.commit()
        db.refresh(msg)
        return self._to_message_schema(msg)

    def list_saved_items(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        kind: str = "all",
    ) -> List[SavedLearningItem]:
        query = (
            select(LearningMessage, LearningConversation.title)
            .join(
                LearningConversation,
                LearningMessage.conversation_id == LearningConversation.id,
            )
            .where(LearningMessage.user_id == user_uuid)
        )
        if kind == "bookmarked":
            query = query.where(LearningMessage.is_bookmarked.is_(True))
        elif kind == "saved":
            query = query.where(LearningMessage.is_saved_explanation.is_(True))
        else:
            query = query.where(
                (LearningMessage.is_bookmarked.is_(True))
                | (LearningMessage.is_saved_explanation.is_(True))
            )

        rows = db.execute(query.order_by(LearningMessage.created_at.desc())).all()
        return [
            SavedLearningItem(
                id=str(msg.id),
                conversation_id=str(msg.conversation_id),
                conversation_title=conv_title,
                mode=msg.mode,  # type: ignore[arg-type]
                content=msg.content,
                is_bookmarked=bool(msg.is_bookmarked),
                is_saved_explanation=bool(msg.is_saved_explanation),
                saved_title=msg.saved_title,
                message_metadata=msg.message_metadata or {},
                created_at=msg.created_at,
            )
            for msg, conv_title in rows
        ]


learning_assistant_service = LearningAssistantService()
