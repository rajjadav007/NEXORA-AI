"""
Personalized Skill Development Roadmap Service
Phase 7 | Feature 41: Builds, customizes, persists, and tracks AI + deterministic
learning roadmaps from candidate resume, job requirements, and Feature #40 skill gaps.
"""

import asyncio
import concurrent.futures
import hashlib
import logging
import math
import uuid
from datetime import datetime, timezone
from typing import Any, Coroutine, Dict, List, Optional, Tuple, TypeVar
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.job_description import JobDescription
from app.models.resume import Resume
from app.models.roadmap import Roadmap, RoadmapItem
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.schemas.roadmap import (
    AIRoadmapStructuredOutput,
    FinalPortfolioProjectSchema,
    LearningMethod,
    PriorityTier,
    RoadmapData,
    RoadmapItemSchema,
    RoadmapItemStatus,
    RoadmapProgressData,
    RoadmapSkillPlanSchema,
    RoadmapStatus,
    RoadmapWeekPlanSchema,
    SkillLevel,
    WeeklyProgressSchema,
)
from app.services.job_matching.service import (
    MatchPrerequisiteError,
    _canonicalize_skill,
    job_matching_service,
)
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)
from app.services.roadmap.ai_generator import RoadmapAIGenerator
from app.services.roadmap.resources import get_verified_resources_for_skill
from app.services.skill_gap.service import _classify_skill_bucket, _priority_tier

logger = logging.getLogger(__name__)

ROADMAP_VERSION = "1.0.0"

T = TypeVar("T")

_PRIORITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}

_METHOD_ACTIVITY_PREFIX = {
    "hands_on": "Hands-on lab",
    "video_courses": "Guided walkthrough & notes",
    "reading_docs": "Official documentation deep-dive",
    "project_based": "Build-and-ship implementation",
    "mixed": "Study & applied practice",
}

_LEVEL_DEPTH_NOTE = {
    "beginner": "Start from core syntax, setup, and guided examples.",
    "intermediate": "Focus on idiomatic patterns, error handling, and integration tests.",
    "advanced": "Focus on internals, performance optimization, security, and production scale.",
}


class RoadmapPrerequisiteError(Exception):
    """Raised when required Feature #40 skill gap analysis or upstream data is missing."""

    def __init__(self, missing_items: List[str]):
        self.missing_items = missing_items
        super().__init__(
            "Cannot generate roadmap because required analysis data is missing: "
            + "; ".join(missing_items)
        )


def _run_async_safely(coro: Coroutine[Any, Any, T]) -> T:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


def _compute_progress(
    roadmap: Roadmap, items: List[RoadmapItem]
) -> RoadmapProgressData:
    total = len(items)
    completed = sum(1 for it in items if it.status == "completed")
    in_progress = sum(1 for it in items if it.status == "in_progress")
    pending = sum(1 for it in items if it.status == "pending")
    pct = round((completed / total) * 100.0, 1) if total > 0 else 0.0
    completed_hours = round(
        sum(float(it.estimated_hours or 0.0) for it in items if it.status == "completed"), 1
    )
    total_hours = round(sum(float(it.estimated_hours or 0.0) for it in items), 1)

    by_week: Dict[int, List[RoadmapItem]] = {}
    for it in items:
        by_week.setdefault(it.week_number, []).append(it)

    weekly_progress: List[WeeklyProgressSchema] = []
    for wk in sorted(by_week.keys()):
        wk_items = by_week[wk]
        wk_total = len(wk_items)
        wk_comp = sum(1 for it in wk_items if it.status == "completed")
        wk_inp = sum(1 for it in wk_items if it.status == "in_progress")
        wk_pend = sum(1 for it in wk_items if it.status == "pending")
        weekly_progress.append(
            WeeklyProgressSchema(
                week_number=wk,
                total_items=wk_total,
                completed_items=wk_comp,
                in_progress_items=wk_inp,
                pending_items=wk_pend,
                completion_percentage=round((wk_comp / wk_total) * 100.0, 1) if wk_total > 0 else 0.0,
            )
        )

    upcoming_raw = [it for it in items if it.status != "completed"][:5]
    upcoming_schemas = [RoadmapService._item_to_schema(it) for it in upcoming_raw]

    return RoadmapProgressData(
        roadmap_id=str(roadmap.id),
        status=roadmap.status,  # type: ignore[arg-type]
        total_items=total,
        completed_items=completed,
        in_progress_items=in_progress,
        pending_items=pending,
        completion_percentage=pct,
        completed_hours=completed_hours,
        total_estimated_hours=total_hours,
        weekly_progress=weekly_progress,
        upcoming_tasks=upcoming_schemas,
    )


class RoadmapService:
    """Personalized Skill Development Roadmap Engine."""

    def __init__(self, ai_generator: Optional[RoadmapAIGenerator] = None):
        self.ai_generator = ai_generator or RoadmapAIGenerator()

    @staticmethod
    def _item_to_schema(it: RoadmapItem) -> RoadmapItemSchema:
        return RoadmapItemSchema(
            id=str(it.id),
            roadmap_id=str(it.roadmap_id),
            week_number=it.week_number,
            day_number=it.day_number,
            sequence_order=it.sequence_order,
            skill_name=it.skill_name,
            title=it.title,
            description=it.description,
            item_type=it.item_type,  # type: ignore[arg-type]
            priority=it.priority if it.priority in ("High", "Medium", "Low") else "Medium",  # type: ignore[arg-type]
            learning_objectives=it.learning_objectives or [],
            resource_url=it.resource_url,
            resources=it.resources or [],
            estimated_hours=round(float(it.estimated_hours or 0.0), 1),
            status=it.status,  # type: ignore[arg-type]
            completed_at=it.completed_at,
        )

    def _resolve_skill_gap_analysis(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        resume: Resume,
        jd: JobDescription,
        skill_gap_analysis_id: Optional[str] = None,
    ) -> Tuple[SkillGapAnalysis, List[SkillGapItem]]:
        if skill_gap_analysis_id:
            try:
                parsed_id = uuid.UUID(str(skill_gap_analysis_id).strip())
            except ValueError:
                raise RoadmapPrerequisiteError([f"Invalid skill_gap_analysis_id format: {skill_gap_analysis_id}"])
            gap_rec = db.execute(
                select(SkillGapAnalysis).where(SkillGapAnalysis.id == parsed_id)
            ).scalar_one_or_none()
            if not gap_rec:
                raise RoadmapPrerequisiteError([f"Skill gap analysis not found: {skill_gap_analysis_id}"])
            if gap_rec.user_id and gap_rec.user_id != user_uuid:
                raise PermissionError("You do not have permission to access this skill gap analysis.")
            if gap_rec.resume_id != resume.id or gap_rec.job_description_id != jd.id:
                raise RoadmapPrerequisiteError(
                    ["Specified skill_gap_analysis_id does not belong to the given resume and job description."]
                )
        else:
            gap_rec = db.execute(
                select(SkillGapAnalysis).where(
                    SkillGapAnalysis.resume_id == resume.id,
                    SkillGapAnalysis.job_description_id == jd.id,
                )
            ).scalar_one_or_none()
            if not gap_rec:
                raise RoadmapPrerequisiteError(
                    ["Feature #40 Skill Gap Analysis (run skill gap analysis before generating a roadmap)"]
                )

        items = db.execute(
            select(SkillGapItem).where(SkillGapItem.analysis_id == gap_rec.id)
        ).scalars().all()
        return gap_rec, list(items)

    def _compute_preferences_hash(
        self,
        resume: Resume,
        jd: JobDescription,
        gap_analysis: SkillGapAnalysis,
        career_goal: str,
        current_skill_level: str,
        preferred_learning_method: str,
        daily_hours: float,
        total_duration_weeks: int,
        use_ai: bool,
    ) -> str:
        parts = [
            ROADMAP_VERSION,
            str(resume.id),
            str(jd.id),
            str(gap_analysis.id),
            gap_analysis.input_hash,
            career_goal.strip().lower(),
            current_skill_level,
            preferred_learning_method,
            f"{daily_hours:.2f}",
            str(total_duration_weeks),
            "ai" if use_ai else "det",
        ]
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()

    def _partition_skills(
        self, gap_items: List[SkillGapItem]
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        """Separate mastered skills (excluded) from prioritized gap skills to learn."""
        mastered: List[str] = []
        gaps: List[Dict[str, Any]] = []

        for item in gap_items:
            is_matched = (
                item.comparison_status == "Matched"
                or item.gap_category == "Strong Match"
            )
            if is_matched:
                mastered.append(item.skill_name)
                continue

            bucket = _classify_skill_bucket(item.skill_category, item.skill_name)
            tier: PriorityTier = _priority_tier(item.priority)
            gaps.append(
                {
                    "skill_name": item.skill_name,
                    "normalized_key": _canonicalize_skill(item.skill_name)[0],
                    "skill_category": item.skill_category,
                    "skill_bucket": bucket,
                    "gap_category": item.gap_category,
                    "raw_priority": item.priority,
                    "priority": tier,
                    "current_proficiency": item.candidate_proficiency or "None",
                    "target_proficiency": (
                        item.expected_proficiency
                        if item.expected_proficiency and item.expected_proficiency != "Unspecified"
                        else "Intermediate"
                    ),
                    "explanation": item.gap_explanation,
                }
            )

        gaps.sort(
            key=lambda g: (
                _PRIORITY_ORDER.get(g["raw_priority"], 3),
                0 if g["gap_category"] in ("Missing Skill", "Not Verifiable") else 1,
                g["skill_name"].lower(),
            )
        )
        return mastered, gaps

    def _build_deterministic_plan(
        self,
        jd: JobDescription,
        career_goal: str,
        current_skill_level: SkillLevel,
        preferred_learning_method: LearningMethod,
        daily_hours: float,
        total_duration_weeks: int,
        gap_skills: List[Dict[str, Any]],
    ) -> Tuple[
        str,
        str,
        List[RoadmapSkillPlanSchema],
        List[RoadmapWeekPlanSchema],
        List[Dict[str, Any]],
        FinalPortfolioProjectSchema,
    ]:
        """Deterministic, time-budgeted fallback roadmap builder."""
        role_label = jd.job_title or career_goal or "Target Role"
        title = f"{role_label} Personalized Skill Roadmap"
        description = (
            f"{total_duration_weeks}-week {current_skill_level}-level learning plan "
            f"({daily_hours:.1f}h/day, {preferred_learning_method.replace('_', ' ')}) "
            f"tailored toward {career_goal}."
        )

        weekly_budget = round(daily_hours * 5.0, 1)
        total_budget = round(weekly_budget * total_duration_weeks, 1)

        if not gap_skills:
            # Candidate mastered all listed skills -> interview & capstone reinforcement
            skill_plans: List[RoadmapSkillPlanSchema] = []
            weekly_plans: List[RoadmapWeekPlanSchema] = []
            item_rows: List[Dict[str, Any]] = []
            seq = 1
            for wk in range(1, total_duration_weeks + 1):
                weekly_plans.append(
                    RoadmapWeekPlanSchema(
                        week_number=wk,
                        theme=f"Week {wk}: Architecture Mastery & Role Readiness",
                        focus_skills=[role_label],
                        learning_objectives=[
                            "Synthesize mastered skills into production-grade architecture",
                            "Practice timed system design & scenario walkthroughs",
                        ],
                        estimated_hours=weekly_budget,
                        mini_project_title=f"Week {wk} Portfolio Enhancement",
                        mini_project_description=f"Extend a portfolio repo with automated tests and benchmarks for {role_label}.",
                    )
                )
                task_hours = round(max(0.5, daily_hours), 1)
                item_rows.append(
                    {
                        "week_number": wk,
                        "day_number": (wk - 1) * 5 + 1,
                        "sequence_order": seq,
                        "skill_name": role_label,
                        "title": f"Week {wk}: Case study & architecture review",
                        "description": f"Document a production architecture decision record aligned with {role_label}.",
                        "item_type": "daily_task",
                        "priority": "Medium",
                        "learning_objectives": ["Solidify architectural communication"],
                        "resource_url": "https://roadmap.sh/",
                        "resources": get_verified_resources_for_skill(role_label)["resources"],
                        "estimated_hours": task_hours,
                    }
                )
                seq += 1

            capstone = FinalPortfolioProjectSchema(
                title=f"{role_label} Production Capstone",
                description=f"End-to-end production-ready project showcasing full mastery for {role_label}.",
                target_skills=[role_label],
                deliverables=[
                    "Clean modular repository with README",
                    "Automated test suite and CI checks",
                    "Architecture & benchmark write-up",
                ],
                estimated_hours=round(max(4.0, daily_hours * 4), 1),
            )
            item_rows.append(
                {
                    "week_number": total_duration_weeks,
                    "day_number": total_duration_weeks * 5,
                    "sequence_order": seq,
                    "skill_name": role_label,
                    "title": capstone.title,
                    "description": capstone.description,
                    "item_type": "final_project",
                    "priority": "High",
                    "learning_objectives": capstone.deliverables,
                    "resource_url": "https://roadmap.sh/",
                    "resources": get_verified_resources_for_skill(role_label)["resources"],
                    "estimated_hours": capstone.estimated_hours,
                }
            )
            return title, description, skill_plans, weekly_plans, item_rows, capstone

        # Allocate hours across gap skills proportionally by priority weight
        weights = {"High": 3.0, "Medium": 2.0, "Low": 1.0}
        total_weight = sum(weights.get(g["priority"], 1.0) for g in gap_skills) or 1.0
        usable_hours = max(float(len(gap_skills)) * 2.0, total_budget * 0.8)

        skill_plans = []
        for idx, g in enumerate(gap_skills, start=1):
            res_info = get_verified_resources_for_skill(g["skill_name"], g["skill_bucket"])
            est_h = round(
                max(2.0, usable_hours * (weights.get(g["priority"], 1.0) / total_weight)), 1
            )
            objectives = [
                f"{_LEVEL_DEPTH_NOTE[current_skill_level]}",
                f"Bridge '{g['skill_name']}' from {g['current_proficiency']} to {g['target_proficiency']}.",
                f"Apply {g['skill_name']} in a realistic {role_label} workflow.",
            ]
            skill_plans.append(
                RoadmapSkillPlanSchema(
                    sequence_order=idx,
                    skill_name=g["skill_name"],
                    priority=g["priority"],
                    gap_category=g["gap_category"],
                    current_proficiency=g["current_proficiency"],
                    target_proficiency=g["target_proficiency"],
                    estimated_hours=est_h,
                    learning_objectives=objectives,
                    resources=res_info["resources"],
                    project_ideas=res_info["project_ideas"],
                )
            )

        # Distribute skills across weeks
        weekly_plans = []
        item_rows = []
        seq = 1
        method_label = _METHOD_ACTIVITY_PREFIX.get(preferred_learning_method, "Study & practice")
        task_hours = round(max(0.5, daily_hours), 1)

        for wk in range(1, total_duration_weeks + 1):
            # Pick skills assigned to this week cleanly
            if len(gap_skills) >= total_duration_weeks:
                start_i = math.floor((wk - 1) * len(gap_skills) / total_duration_weeks)
                end_i = math.floor(wk * len(gap_skills) / total_duration_weeks)
                wk_skills = gap_skills[start_i:end_i] or [gap_skills[(wk - 1) % len(gap_skills)]]
            else:
                # Multiple weeks per high-priority skill
                sk_idx = math.floor((wk - 1) * len(gap_skills) / total_duration_weeks)
                wk_skills = [gap_skills[min(sk_idx, len(gap_skills) - 1)]]

            focus_names = [s["skill_name"] for s in wk_skills]
            theme = f"Week {wk}: {', '.join(focus_names[:2])}" + (
                f" (+{len(focus_names) - 2} more)" if len(focus_names) > 2 else ""
            )
            wk_objectives = [
                f"Build {current_skill_level}-appropriate fluency in {', '.join(focus_names)}",
                f"Complete practical exercises and Week {wk} mini-project",
            ]
            mini_title = f"Week {wk} Mini-Project: {focus_names[0]} Applied Module"
            mini_desc = (
                f"Build a focused, tested module applying {', '.join(focus_names)} "
                f"aligned with {role_label} requirements."
            )

            weekly_plans.append(
                RoadmapWeekPlanSchema(
                    week_number=wk,
                    theme=theme,
                    focus_skills=focus_names,
                    learning_objectives=wk_objectives,
                    estimated_hours=weekly_budget,
                    mini_project_title=mini_title,
                    mini_project_description=mini_desc,
                )
            )

            # 4 daily tasks + 1 practical exercise + 1 mini-project per week
            for day_offset in range(1, 5):
                target_sk = wk_skills[(day_offset - 1) % len(wk_skills)]
                res_info = get_verified_resources_for_skill(
                    target_sk["skill_name"], target_sk["skill_bucket"]
                )
                day_num = (wk - 1) * 5 + day_offset
                item_rows.append(
                    {
                        "week_number": wk,
                        "day_number": day_num,
                        "sequence_order": seq,
                        "skill_name": target_sk["skill_name"],
                        "title": f"Day {day_num}: {method_label} — {target_sk['skill_name']}",
                        "description": (
                            f"{_LEVEL_DEPTH_NOTE[current_skill_level]} Complete guided study and "
                            f"annotated notes on {target_sk['skill_name']} ({target_sk['gap_category']})."
                        ),
                        "item_type": "daily_task",
                        "priority": target_sk["priority"],
                        "learning_objectives": [
                            f"Master core {target_sk['skill_name']} concepts for {role_label}"
                        ],
                        "resource_url": res_info["primary_url"],
                        "resources": [r.model_dump() for r in res_info["resources"]],
                        "estimated_hours": task_hours,
                    }
                )
                seq += 1

            # Day 5 practical exercise
            ex_sk = wk_skills[-1]
            ex_res = get_verified_resources_for_skill(ex_sk["skill_name"], ex_sk["skill_bucket"])
            day5 = (wk - 1) * 5 + 5
            item_rows.append(
                {
                    "week_number": wk,
                    "day_number": day5,
                    "sequence_order": seq,
                    "skill_name": ex_sk["skill_name"],
                    "title": f"Day {day5}: Practical Exercise — {ex_sk['skill_name']}",
                    "description": (
                        f"Solve hands-on drills and write verification tests for {ex_sk['skill_name']} "
                        f"using verified practice platforms."
                    ),
                    "item_type": "practical_exercise",
                    "priority": ex_sk["priority"],
                    "learning_objectives": [f"Demonstrate practical problem-solving with {ex_sk['skill_name']}"],
                    "resource_url": ex_res["primary_url"],
                    "resources": [r.model_dump() for r in ex_res["resources"]],
                    "estimated_hours": task_hours,
                }
            )
            seq += 1

            # Weekly mini-project
            main_sk = wk_skills[0]
            main_res = get_verified_resources_for_skill(main_sk["skill_name"], main_sk["skill_bucket"])
            item_rows.append(
                {
                    "week_number": wk,
                    "day_number": day5,
                    "sequence_order": seq,
                    "skill_name": main_sk["skill_name"],
                    "title": mini_title,
                    "description": mini_desc,
                    "item_type": "mini_project",
                    "priority": main_sk["priority"],
                    "learning_objectives": wk_objectives,
                    "resource_url": main_res["primary_url"],
                    "resources": [r.model_dump() for r in main_res["resources"]],
                    "estimated_hours": round(max(2.0, daily_hours * 1.5), 1),
                }
            )
            seq += 1

        top_skills = [g["skill_name"] for g in gap_skills[:5]]
        capstone = FinalPortfolioProjectSchema(
            title=f"{role_label} Capstone Portfolio Project",
            description=(
                f"Build and deploy a production-style application integrating {', '.join(top_skills)} "
                f"to close all high-priority gaps for {role_label}."
            ),
            target_skills=top_skills,
            deliverables=[
                f"Working integration of {', '.join(top_skills)}",
                "Automated test suite and reproducible setup",
                "Architecture README documenting tradeoffs and benchmarks",
            ],
            estimated_hours=round(max(4.0, daily_hours * 3.0), 1),
        )
        lead_sk = gap_skills[0]
        lead_res = get_verified_resources_for_skill(lead_sk["skill_name"], lead_sk["skill_bucket"])
        item_rows.append(
            {
                "week_number": total_duration_weeks,
                "day_number": total_duration_weeks * 5,
                "sequence_order": seq,
                "skill_name": lead_sk["skill_name"],
                "title": capstone.title,
                "description": capstone.description,
                "item_type": "final_project",
                "priority": "High",
                "learning_objectives": capstone.deliverables,
                "resource_url": lead_res["primary_url"],
                "resources": [r.model_dump() for r in lead_res["resources"]],
                "estimated_hours": capstone.estimated_hours,
            }
        )

        return title, description, skill_plans, weekly_plans, item_rows, capstone

    def _merge_ai_roadmap(
        self,
        ai_out: AIRoadmapStructuredOutput,
        mastered_skills: List[str],
        gap_skills: List[Dict[str, Any]],
        jd: JobDescription,
        career_goal: str,
        current_skill_level: SkillLevel,
        preferred_learning_method: LearningMethod,
        daily_hours: float,
        total_duration_weeks: int,
    ) -> Tuple[
        str,
        str,
        List[RoadmapSkillPlanSchema],
        List[RoadmapWeekPlanSchema],
        List[Dict[str, Any]],
        FinalPortfolioProjectSchema,
    ]:
        """
        Validate & enrich AI-generated roadmap with verified URLs and strict mastered-skill filtering.
        Falls back cleanly per missing piece to deterministic structure.
        """
        mastered_keys = {_canonicalize_skill(s)[0] for s in mastered_skills}
        gap_by_key = {g["normalized_key"]: g for g in gap_skills}

        # Build verified skill sequence, excluding mastered skills
        skill_plans: List[RoadmapSkillPlanSchema] = []
        seen_keys = set()
        seq_idx = 1
        for mod in ai_out.skills_sequence:
            c_key, _ = _canonicalize_skill(mod.skill_name)
            if not c_key or c_key in mastered_keys or c_key in seen_keys:
                continue
            seen_keys.add(c_key)
            gap_ref = gap_by_key.get(c_key)
            bucket = gap_ref["skill_bucket"] if gap_ref else _classify_skill_bucket("Other", mod.skill_name)
            res_info = get_verified_resources_for_skill(mod.skill_name, bucket)
            skill_plans.append(
                RoadmapSkillPlanSchema(
                    sequence_order=seq_idx,
                    skill_name=gap_ref["skill_name"] if gap_ref else mod.skill_name,
                    priority=gap_ref["priority"] if gap_ref else "Medium",
                    gap_category=gap_ref["gap_category"] if gap_ref else "Missing Skill",
                    current_proficiency=gap_ref["current_proficiency"] if gap_ref else "None",
                    target_proficiency=gap_ref["target_proficiency"] if gap_ref else "Intermediate",
                    estimated_hours=round(float(mod.estimated_hours), 1),
                    learning_objectives=mod.learning_objectives[:4]
                    or [f"Build proficiency in {mod.skill_name}"],
                    resources=res_info["resources"],
                    project_ideas=mod.project_ideas[:3] or res_info["project_ideas"],
                )
            )
            seq_idx += 1

        # Ensure every gap skill is represented
        for g in gap_skills:
            if g["normalized_key"] not in seen_keys:
                res_info = get_verified_resources_for_skill(g["skill_name"], g["skill_bucket"])
                skill_plans.append(
                    RoadmapSkillPlanSchema(
                        sequence_order=seq_idx,
                        skill_name=g["skill_name"],
                        priority=g["priority"],
                        gap_category=g["gap_category"],
                        current_proficiency=g["current_proficiency"],
                        target_proficiency=g["target_proficiency"],
                        estimated_hours=round(max(2.0, daily_hours * 2.0), 1),
                        learning_objectives=[
                            f"Close '{g['skill_name']}' gap from {g['current_proficiency']} to {g['target_proficiency']}"
                        ],
                        resources=res_info["resources"],
                        project_ideas=res_info["project_ideas"],
                    )
                )
                seq_idx += 1

        # If AI returned invalid/empty weekly plans, fall back to deterministic weeks
        if not ai_out.weekly_plans:
            return self._build_deterministic_plan(
                jd=jd,
                career_goal=career_goal,
                current_skill_level=current_skill_level,
                preferred_learning_method=preferred_learning_method,
                daily_hours=daily_hours,
                total_duration_weeks=total_duration_weeks,
                gap_skills=gap_skills,
            )

        weekly_plans: List[RoadmapWeekPlanSchema] = []
        item_rows: List[Dict[str, Any]] = []
        seq = 1
        fallback_skill = gap_skills[0]["skill_name"] if gap_skills else (jd.job_title or "Core Architecture")
        fallback_bucket = gap_skills[0]["skill_bucket"] if gap_skills else "Technical Skill"

        for wk_obj in sorted(ai_out.weekly_plans, key=lambda w: w.week_number)[:total_duration_weeks]:
            wk_num = min(max(1, wk_obj.week_number), total_duration_weeks)
            clean_focus = [
                s for s in wk_obj.focus_skills if _canonicalize_skill(s)[0] not in mastered_keys
            ] or [fallback_skill]

            wk_tasks = [
                t for t in wk_obj.tasks if _canonicalize_skill(t.skill_name)[0] not in mastered_keys
            ]
            wk_hours = round(
                sum(float(t.estimated_hours) for t in wk_tasks) + float(wk_obj.mini_project_hours or 2.0),
                1,
            )

            weekly_plans.append(
                RoadmapWeekPlanSchema(
                    week_number=wk_num,
                    theme=wk_obj.theme,
                    focus_skills=clean_focus,
                    learning_objectives=wk_obj.learning_objectives[:4],
                    estimated_hours=wk_hours,
                    mini_project_title=wk_obj.mini_project_title,
                    mini_project_description=wk_obj.mini_project_description,
                )
            )

            for t in wk_tasks:
                t_key, _ = _canonicalize_skill(t.skill_name)
                gap_ref = gap_by_key.get(t_key)
                t_bucket = gap_ref["skill_bucket"] if gap_ref else fallback_bucket
                res_info = get_verified_resources_for_skill(t.skill_name, t_bucket)
                day_num = (wk_num - 1) * 5 + min(5, max(1, t.day_in_week))
                item_rows.append(
                    {
                        "week_number": wk_num,
                        "day_number": day_num,
                        "sequence_order": seq,
                        "skill_name": gap_ref["skill_name"] if gap_ref else t.skill_name,
                        "title": t.title[:255],
                        "description": t.description,
                        "item_type": t.item_type,
                        "priority": gap_ref["priority"] if gap_ref else "Medium",
                        "learning_objectives": t.learning_objectives[:4] or wk_obj.learning_objectives[:2],
                        "resource_url": res_info["primary_url"],
                        "resources": [r.model_dump() for r in res_info["resources"]],
                        "estimated_hours": round(float(t.estimated_hours), 1),
                    }
                )
                seq += 1

            # Mini-project item
            mp_sk = clean_focus[0]
            mp_key, _ = _canonicalize_skill(mp_sk)
            mp_gap = gap_by_key.get(mp_key)
            mp_res = get_verified_resources_for_skill(
                mp_sk, mp_gap["skill_bucket"] if mp_gap else fallback_bucket
            )
            item_rows.append(
                {
                    "week_number": wk_num,
                    "day_number": wk_num * 5,
                    "sequence_order": seq,
                    "skill_name": mp_sk,
                    "title": wk_obj.mini_project_title[:255],
                    "description": wk_obj.mini_project_description,
                    "item_type": "mini_project",
                    "priority": mp_gap["priority"] if mp_gap else "Medium",
                    "learning_objectives": wk_obj.learning_objectives[:3],
                    "resource_url": mp_res["primary_url"],
                    "resources": [r.model_dump() for r in mp_res["resources"]],
                    "estimated_hours": round(float(wk_obj.mini_project_hours or 3.0), 1),
                }
            )
            seq += 1

        capstone = ai_out.final_portfolio_project
        capstone_skills = [
            s for s in capstone.target_skills if _canonicalize_skill(s)[0] not in mastered_keys
        ] or [s.skill_name for s in skill_plans[:4]] or [fallback_skill]
        capstone = FinalPortfolioProjectSchema(
            title=capstone.title[:255],
            description=capstone.description,
            target_skills=capstone_skills,
            deliverables=capstone.deliverables[:5],
            estimated_hours=round(float(capstone.estimated_hours or 8.0), 1),
        )
        cap_res = get_verified_resources_for_skill(capstone_skills[0], fallback_bucket)
        item_rows.append(
            {
                "week_number": total_duration_weeks,
                "day_number": total_duration_weeks * 5,
                "sequence_order": seq,
                "skill_name": capstone_skills[0],
                "title": capstone.title,
                "description": capstone.description,
                "item_type": "final_project",
                "priority": "High",
                "learning_objectives": capstone.deliverables,
                "resource_url": cap_res["primary_url"],
                "resources": [r.model_dump() for r in cap_res["resources"]],
                "estimated_hours": capstone.estimated_hours,
            }
        )

        return ai_out.title[:255], ai_out.description, skill_plans, weekly_plans, item_rows, capstone

    def _to_data_schema(
        self,
        roadmap: Roadmap,
        items: List[RoadmapItem],
        resume: Optional[Resume],
        jd: Optional[JobDescription],
        cached: bool = False,
    ) -> RoadmapData:
        rdata = roadmap.roadmap_data or {}
        skill_plans = [
            RoadmapSkillPlanSchema.model_validate(s) for s in (rdata.get("skills_to_learn") or [])
        ]
        weekly_plans = [
            RoadmapWeekPlanSchema.model_validate(w) for w in (rdata.get("weekly_plans") or [])
        ]
        raw_cap = rdata.get("final_portfolio_project")
        capstone = FinalPortfolioProjectSchema.model_validate(raw_cap) if raw_cap else None

        sorted_items = sorted(items, key=lambda x: x.sequence_order)
        item_schemas = [self._item_to_schema(it) for it in sorted_items]
        progress = _compute_progress(roadmap, sorted_items)

        return RoadmapData(
            id=str(roadmap.id),
            user_id=str(roadmap.user_id) if roadmap.user_id else "",
            resume_id=str(roadmap.resume_id),
            job_description_id=str(roadmap.job_description_id),
            skill_gap_analysis_id=str(roadmap.skill_gap_analysis_id),
            resume_filename=resume.original_filename if resume else None,
            job_title=jd.job_title if jd else None,
            company_name=jd.company_name if jd else None,
            title=roadmap.title,
            description=roadmap.description,
            career_goal=roadmap.career_goal,
            current_skill_level=roadmap.current_skill_level,  # type: ignore[arg-type]
            preferred_learning_method=roadmap.preferred_learning_method,  # type: ignore[arg-type]
            daily_hours=round(float(roadmap.daily_hours), 1),
            total_duration_weeks=roadmap.total_duration_weeks,
            estimated_total_hours=round(float(roadmap.estimated_total_hours), 1),
            status=roadmap.status,  # type: ignore[arg-type]
            skills_to_learn=skill_plans,
            weekly_plans=weekly_plans,
            final_portfolio_project=capstone,
            items=item_schemas,
            progress=progress,
            ai_metadata=roadmap.ai_metadata or {},
            version_number=roadmap.version_number,
            cached=cached,
            created_at=roadmap.created_at,
            updated_at=roadmap.updated_at,
        )

    def generate_and_save(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        resume: Resume,
        jd: JobDescription,
        skill_gap_analysis_id: Optional[str] = None,
        daily_hours: float = 2.0,
        total_duration_weeks: int = 4,
        current_skill_level: SkillLevel = "intermediate",
        preferred_learning_method: LearningMethod = "hands_on",
        career_goal: Optional[str] = None,
        regenerate: bool = False,
        use_ai: bool = True,
    ) -> RoadmapData:
        """Generate (or retrieve cached) personalized roadmap and persist to DB."""
        try:
            job_matching_service._load_resume_context(db, resume.id)
            job_matching_service._load_job_context(db, jd)
        except MatchPrerequisiteError as exc:
            raise RoadmapPrerequisiteError(exc.missing_items) from exc

        gap_analysis, gap_items = self._resolve_skill_gap_analysis(
            db=db,
            user_uuid=user_uuid,
            resume=resume,
            jd=jd,
            skill_gap_analysis_id=skill_gap_analysis_id,
        )

        effective_goal = (career_goal or "").strip() or (jd.job_title or "Target Role")
        prefs_hash = self._compute_preferences_hash(
            resume=resume,
            jd=jd,
            gap_analysis=gap_analysis,
            career_goal=effective_goal,
            current_skill_level=current_skill_level,
            preferred_learning_method=preferred_learning_method,
            daily_hours=daily_hours,
            total_duration_weeks=total_duration_weeks,
            use_ai=use_ai,
        )

        existing = db.execute(
            select(Roadmap).where(
                Roadmap.resume_id == resume.id,
                Roadmap.job_description_id == jd.id,
            )
        ).scalar_one_or_none()

        if existing and not regenerate and existing.preferences_hash == prefs_hash:
            items = db.execute(
                select(RoadmapItem)
                .where(RoadmapItem.roadmap_id == existing.id)
                .order_by(RoadmapItem.sequence_order)
            ).scalars().all()
            return self._to_data_schema(existing, list(items), resume, jd, cached=True)

        mastered_skills, gap_skills = self._partition_skills(gap_items)

        ai_status = "disabled"
        fallback_reason: Optional[str] = None
        ai_out: Optional[AIRoadmapStructuredOutput] = None

        if use_ai and gap_skills:
            try:
                ai_out = _run_async_safely(
                    self.ai_generator.generate_roadmap(
                        job_title=jd.job_title or effective_goal,
                        company_name=jd.company_name or "",
                        career_goal=effective_goal,
                        current_skill_level=current_skill_level,
                        preferred_learning_method=preferred_learning_method,
                        daily_hours=daily_hours,
                        total_duration_weeks=total_duration_weeks,
                        mastered_skills=mastered_skills,
                        gap_skills=gap_skills,
                    )
                )
                ai_status = "success"
            except (OllamaUnavailableError, AIOutputValidationError, Exception) as exc:
                ai_status = "fallback"
                fallback_reason = str(exc)
                logger.warning("LangChain/Ollama roadmap generation failed, using fallback: %s", exc)

        if ai_out:
            title, description, skill_plans, weekly_plans, item_rows, capstone = (
                self._merge_ai_roadmap(
                    ai_out=ai_out,
                    mastered_skills=mastered_skills,
                    gap_skills=gap_skills,
                    jd=jd,
                    career_goal=effective_goal,
                    current_skill_level=current_skill_level,
                    preferred_learning_method=preferred_learning_method,
                    daily_hours=daily_hours,
                    total_duration_weeks=total_duration_weeks,
                )
            )
        else:
            title, description, skill_plans, weekly_plans, item_rows, capstone = (
                self._build_deterministic_plan(
                    jd=jd,
                    career_goal=effective_goal,
                    current_skill_level=current_skill_level,
                    preferred_learning_method=preferred_learning_method,
                    daily_hours=daily_hours,
                    total_duration_weeks=total_duration_weeks,
                    gap_skills=gap_skills,
                )
            )

        est_total_hours = round(
            sum(float(r.get("estimated_hours", 0.0)) for r in item_rows), 1
        )
        roadmap_data = {
            "skills_to_learn": [s.model_dump() for s in skill_plans],
            "weekly_plans": [w.model_dump() for w in weekly_plans],
            "final_portfolio_project": capstone.model_dump() if capstone else None,
            "excluded_mastered_skills": mastered_skills,
        }
        ai_metadata: Dict[str, Any] = {
            "model_used": settings.OLLAMA_MODEL,
            "ai_status": ai_status,
            "roadmap_version": ROADMAP_VERSION,
        }
        if fallback_reason:
            ai_metadata["fallback_reason"] = fallback_reason[:300]

        now = datetime.now(timezone.utc)
        if existing:
            existing.user_id = user_uuid
            existing.skill_gap_analysis_id = gap_analysis.id
            existing.title = title
            existing.description = description
            existing.career_goal = effective_goal
            existing.current_skill_level = current_skill_level
            existing.preferred_learning_method = preferred_learning_method
            existing.daily_hours = daily_hours
            existing.total_duration_weeks = total_duration_weeks
            existing.estimated_total_hours = est_total_hours
            existing.status = "active"
            existing.roadmap_data = roadmap_data
            existing.ai_metadata = ai_metadata
            existing.preferences_hash = prefs_hash
            existing.version_number = (existing.version_number or 1) + 1
            existing.updated_at = now
            roadmap_rec = existing

            old_items = db.execute(
                select(RoadmapItem).where(RoadmapItem.roadmap_id == existing.id)
            ).scalars().all()
            for old in old_items:
                db.delete(old)
            db.flush()
        else:
            roadmap_rec = Roadmap(
                user_id=user_uuid,
                resume_id=resume.id,
                job_description_id=jd.id,
                skill_gap_analysis_id=gap_analysis.id,
                title=title,
                description=description,
                career_goal=effective_goal,
                current_skill_level=current_skill_level,
                preferred_learning_method=preferred_learning_method,
                daily_hours=daily_hours,
                total_duration_weeks=total_duration_weeks,
                estimated_total_hours=est_total_hours,
                status="active",
                roadmap_data=roadmap_data,
                ai_metadata=ai_metadata,
                preferences_hash=prefs_hash,
                version_number=1,
            )
            db.add(roadmap_rec)
            db.flush()

        item_records: List[RoadmapItem] = []
        for row in item_rows:
            rec = RoadmapItem(
                roadmap_id=roadmap_rec.id,
                user_id=user_uuid,
                week_number=row["week_number"],
                day_number=row.get("day_number"),
                sequence_order=row["sequence_order"],
                skill_name=row["skill_name"],
                title=row["title"],
                description=row["description"],
                item_type=row["item_type"],
                priority=row["priority"],
                learning_objectives=row.get("learning_objectives") or [],
                resource_url=row.get("resource_url"),
                resources=[
                    r if isinstance(r, dict) else r.model_dump()
                    for r in (row.get("resources") or [])
                ],
                estimated_hours=row["estimated_hours"],
                status="pending",
            )
            db.add(rec)
            item_records.append(rec)

        db.commit()
        db.refresh(roadmap_rec)
        for rec in item_records:
            db.refresh(rec)

        return self._to_data_schema(roadmap_rec, item_records, resume, jd, cached=False)

    def _get_owned_roadmap(
        self, db: Session, roadmap_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[Roadmap]:
        rec = db.execute(select(Roadmap).where(Roadmap.id == roadmap_id)).scalar_one_or_none()
        if not rec:
            return None
        if rec.user_id and rec.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this roadmap.")
        return rec

    def get_by_id(
        self, db: Session, roadmap_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[RoadmapData]:
        rec = self._get_owned_roadmap(db, roadmap_id, user_uuid)
        if not rec:
            return None
        items = db.execute(
            select(RoadmapItem)
            .where(RoadmapItem.roadmap_id == rec.id)
            .order_by(RoadmapItem.sequence_order)
        ).scalars().all()
        resume = db.execute(select(Resume).where(Resume.id == rec.resume_id)).scalar_one_or_none()
        jd = db.execute(select(JobDescription).where(JobDescription.id == rec.job_description_id)).scalar_one_or_none()
        return self._to_data_schema(rec, list(items), resume, jd, cached=True)

    def get_progress(
        self, db: Session, roadmap_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[RoadmapProgressData]:
        rec = self._get_owned_roadmap(db, roadmap_id, user_uuid)
        if not rec:
            return None
        items = db.execute(
            select(RoadmapItem)
            .where(RoadmapItem.roadmap_id == rec.id)
            .order_by(RoadmapItem.sequence_order)
        ).scalars().all()
        return _compute_progress(rec, list(items))

    def update_item_status(
        self,
        db: Session,
        roadmap_id: uuid.UUID,
        item_id: uuid.UUID,
        user_uuid: uuid.UUID,
        new_status: RoadmapItemStatus,
    ) -> Optional[Tuple[RoadmapItemSchema, RoadmapProgressData]]:
        rec = self._get_owned_roadmap(db, roadmap_id, user_uuid)
        if not rec:
            return None
        item = db.execute(
            select(RoadmapItem).where(
                RoadmapItem.id == item_id,
                RoadmapItem.roadmap_id == rec.id,
            )
        ).scalar_one_or_none()
        if not item:
            return None

        completed_at = datetime.now(timezone.utc) if new_status == "completed" else None
        item.status = new_status
        item.completed_at = completed_at
        db.flush()

        from app.services.learning_progress.service import learning_progress_service

        learning_progress_service.sync_item_status_from_roadmap(
            db=db,
            roadmap=rec,
            item=item,
            user_uuid=user_uuid,
            new_status=new_status,
            completed_at=completed_at,
        )
        db.flush()

        all_items = db.execute(
            select(RoadmapItem)
            .where(RoadmapItem.roadmap_id == rec.id)
            .order_by(RoadmapItem.sequence_order)
        ).scalars().all()
        if all_items and all(it.status == "completed" for it in all_items):
            rec.status = "completed"
        else:
            rec.status = "active"

        db.commit()
        db.refresh(item)
        db.refresh(rec)

        return self._item_to_schema(item), _compute_progress(rec, list(all_items))

    def update_preferences_or_regenerate(
        self,
        db: Session,
        roadmap_id: uuid.UUID,
        user_uuid: uuid.UUID,
        daily_hours: Optional[float] = None,
        total_duration_weeks: Optional[int] = None,
        current_skill_level: Optional[SkillLevel] = None,
        preferred_learning_method: Optional[LearningMethod] = None,
        career_goal: Optional[str] = None,
        regenerate: bool = True,
        use_ai: bool = True,
    ) -> Optional[RoadmapData]:
        rec = self._get_owned_roadmap(db, roadmap_id, user_uuid)
        if not rec:
            return None
        resume = db.execute(select(Resume).where(Resume.id == rec.resume_id)).scalar_one_or_none()
        jd = db.execute(select(JobDescription).where(JobDescription.id == rec.job_description_id)).scalar_one_or_none()
        if not resume or not jd:
            raise RoadmapPrerequisiteError(["Associated resume or job description no longer exists."])

        eff_hours = daily_hours if daily_hours is not None else rec.daily_hours
        eff_weeks = total_duration_weeks if total_duration_weeks is not None else rec.total_duration_weeks
        eff_level: SkillLevel = current_skill_level or rec.current_skill_level  # type: ignore[assignment]
        eff_method: LearningMethod = preferred_learning_method or rec.preferred_learning_method  # type: ignore[assignment]
        eff_goal = career_goal if career_goal is not None else rec.career_goal

        if not regenerate:
            rec.daily_hours = eff_hours
            rec.total_duration_weeks = eff_weeks
            rec.current_skill_level = eff_level
            rec.preferred_learning_method = eff_method
            rec.career_goal = eff_goal
            db.commit()
            return self.get_by_id(db, rec.id, user_uuid)

        return self.generate_and_save(
            db=db,
            user_uuid=user_uuid,
            resume=resume,
            jd=jd,
            skill_gap_analysis_id=str(rec.skill_gap_analysis_id),
            daily_hours=eff_hours,
            total_duration_weeks=eff_weeks,
            current_skill_level=eff_level,
            preferred_learning_method=eff_method,
            career_goal=eff_goal,
            regenerate=True,
            use_ai=use_ai,
        )

    def delete_roadmap(
        self, db: Session, roadmap_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> bool:
        rec = self._get_owned_roadmap(db, roadmap_id, user_uuid)
        if not rec:
            return False
        db.delete(rec)
        db.commit()
        return True


roadmap_service = RoadmapService()
