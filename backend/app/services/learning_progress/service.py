"""
Learning Progress Tracking & Performance Analytics Service
Phase 7 | Feature 42
"""

import calendar as pycalendar
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning_progress import (
    LearningGoal,
    LearningStudyLog,
    LearningTaskProgress,
)
from app.models.roadmap import Roadmap, RoadmapItem
from app.schemas.learning_progress import (
    AvailableRoadmapSummary,
    CalendarDayEntry,
    ConsistencyRating,
    DailyLearningPoint,
    DelayedTaskItem,
    GoalProgressSchema,
    LearningActivityCalendarData,
    LearningAnalyticsData,
    LearningConsistencySchema,
    LearningDashboardData,
    LearningGoalOverviewData,
    LearningGoalSchema,
    LearningGoalUpsertRequest,
    LearningInsightsData,
    MonthlyLearningPoint,
    RoadmapCompletionStatus,
    RoadmapIntegrationSummary,
    RoadmapWeekProgressTimeline,
    SkillInsightItem,
    SkillProgressSchema,
    StudyLogCreateRequest,
    TaskProgressUpdateRequest,
    TrackedTaskSchema,
    WeeklyLearningPoint,
)
from app.schemas.roadmap import (
    PriorityTier,
    RoadmapItemStatus,
    RoadmapSkillPlanSchema,
    RoadmapWeekPlanSchema,
)
from app.services.learning_progress.ai_insights import LearningInsightsAIGenerator
from app.services.roadmap.service import _run_async_safely

logger = logging.getLogger(__name__)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _today_utc() -> date:
    return datetime.now(timezone.utc).date()


def _month_shift(year: int, month: int, delta_months: int) -> Tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta_months
    return total // 12, (total % 12) + 1


def _compute_streaks(active_dates: set[date], today: date) -> Tuple[int, int]:
    """Compute current consecutive streak (ending today or yesterday) and longest streak."""
    if not active_dates:
        return 0, 0

    sorted_dates = sorted(active_dates)
    longest = 1
    run = 1
    for idx in range(1, len(sorted_dates)):
        if (sorted_dates[idx] - sorted_dates[idx - 1]).days == 1:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    current = 0
    cursor = today if today in active_dates else (today - timedelta(days=1))
    while cursor in active_dates:
        current += 1
        cursor -= timedelta(days=1)

    return current, longest


class LearningProgressService:
    """Manages persistent task progress, study logs, analytics, calendar, insights, and goals."""

    def __init__(self, ai_generator: Optional[LearningInsightsAIGenerator] = None):
        self.ai_generator = ai_generator or LearningInsightsAIGenerator()

    def _get_owned_roadmap(
        self, db: Session, roadmap_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[Roadmap]:
        rec = db.execute(select(Roadmap).where(Roadmap.id == roadmap_id)).scalar_one_or_none()
        if not rec:
            return None
        if rec.user_id and rec.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this roadmap.")
        return rec

    def _resolve_target_roadmap(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
    ) -> Tuple[Optional[Roadmap], List[Roadmap]]:
        roadmaps = list(
            db.execute(
                select(Roadmap)
                .where(Roadmap.user_id == user_uuid)
                .order_by(Roadmap.updated_at.desc())
            ).scalars().all()
        )
        if roadmap_id is not None:
            rec = self._get_owned_roadmap(db, roadmap_id, user_uuid)
            if not rec:
                raise LookupError(f"Roadmap not found: {roadmap_id}")
            return rec, roadmaps
        if not roadmaps:
            return None, []
        active = next((r for r in roadmaps if r.status == "active"), roadmaps[0])
        return active, roadmaps

    def _load_roadmap_context(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap: Roadmap,
    ) -> Tuple[List[RoadmapItem], Dict[uuid.UUID, LearningTaskProgress], List[LearningStudyLog]]:
        items = list(
            db.execute(
                select(RoadmapItem)
                .where(RoadmapItem.roadmap_id == roadmap.id)
                .order_by(RoadmapItem.sequence_order)
            ).scalars().all()
        )
        progress_rows = list(
            db.execute(
                select(LearningTaskProgress).where(
                    LearningTaskProgress.user_id == user_uuid,
                    LearningTaskProgress.roadmap_id == roadmap.id,
                )
            ).scalars().all()
        )
        progress_map = {row.roadmap_item_id: row for row in progress_rows}

        study_logs = list(
            db.execute(
                select(LearningStudyLog).where(
                    LearningStudyLog.user_id == user_uuid,
                    LearningStudyLog.roadmap_id == roadmap.id,
                )
            ).scalars().all()
        )
        return items, progress_map, study_logs

    def _merge_task(
        self,
        item: RoadmapItem,
        prog: Optional[LearningTaskProgress],
    ) -> TrackedTaskSchema:
        status_val: RoadmapItemStatus = (prog.status if prog else item.status)  # type: ignore[assignment]
        if status_val not in ("pending", "in_progress", "completed"):
            status_val = "pending"

        if prog is not None:
            pct = float(prog.progress_percentage)
            actual_hours = round(float(prog.actual_hours), 2)
            notes = prog.notes
            started_at = _ensure_utc(prog.started_at)
            completed_at = _ensure_utc(prog.completed_at)
            last_activity_at = _ensure_utc(prog.last_activity_at)
        else:
            pct = 100.0 if status_val == "completed" else (25.0 if status_val == "in_progress" else 0.0)
            actual_hours = 0.0
            notes = None
            started_at = None
            completed_at = _ensure_utc(item.completed_at)
            last_activity_at = completed_at

        priority_val: PriorityTier = (
            item.priority if item.priority in ("High", "Medium", "Low") else "Medium"  # type: ignore[assignment]
        )
        return TrackedTaskSchema(
            id=str(item.id),
            roadmap_id=str(item.roadmap_id),
            week_number=item.week_number,
            day_number=item.day_number,
            sequence_order=item.sequence_order,
            skill_name=item.skill_name,
            title=item.title,
            description=item.description,
            item_type=item.item_type,  # type: ignore[arg-type]
            priority=priority_val,
            learning_objectives=item.learning_objectives or [],
            resource_url=item.resource_url,
            estimated_hours=round(float(item.estimated_hours or 0.0), 1),
            status=status_val,
            progress_percentage=round(pct, 1),
            actual_hours=actual_hours,
            notes=notes,
            started_at=started_at,
            completed_at=completed_at,
            last_activity_at=last_activity_at,
        )

    def _upsert_study_log(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: uuid.UUID,
        item: RoadmapItem,
        study_date: date,
        hours_delta: float,
        notes: Optional[str] = None,
    ) -> float:
        """Atomically adjust or create daily study log for (user, item, study_date) without duplicates."""
        existing = db.execute(
            select(LearningStudyLog).where(
                LearningStudyLog.user_id == user_uuid,
                LearningStudyLog.roadmap_item_id == item.id,
                LearningStudyLog.study_date == study_date,
            )
        ).scalar_one_or_none()

        if hours_delta >= 0:
            if existing:
                existing.study_hours = round(float(existing.study_hours) + hours_delta, 2)
                if notes is not None:
                    existing.notes = notes
                db.flush()
                return float(existing.study_hours)
            if hours_delta == 0:
                return 0.0
            row = LearningStudyLog(
                user_id=user_uuid,
                roadmap_id=roadmap_id,
                roadmap_item_id=item.id,
                skill_name=item.skill_name,
                study_date=study_date,
                study_hours=round(hours_delta, 2),
                notes=notes,
            )
            db.add(row)
            db.flush()
            return float(row.study_hours)

        # Negative adjustment (user lowered actual_hours): subtract newest-first so log sum stays exact
        remaining_cut = abs(hours_delta)
        logs = list(
            db.execute(
                select(LearningStudyLog)
                .where(
                    LearningStudyLog.user_id == user_uuid,
                    LearningStudyLog.roadmap_item_id == item.id,
                )
                .order_by(LearningStudyLog.study_date.desc())
            ).scalars().all()
        )
        for log in logs:
            if remaining_cut <= 0:
                break
            cur = float(log.study_hours)
            if cur <= remaining_cut:
                remaining_cut = round(remaining_cut - cur, 2)
                db.delete(log)
            else:
                log.study_hours = round(cur - remaining_cut, 2)
                remaining_cut = 0.0
        db.flush()
        return 0.0

    def sync_item_status_from_roadmap(
        self,
        db: Session,
        roadmap: Roadmap,
        item: RoadmapItem,
        user_uuid: uuid.UUID,
        new_status: RoadmapItemStatus,
        completed_at: Optional[datetime],
    ) -> None:
        """Keep LearningTaskProgress in sync when Feature #41 PATCH /roadmaps/{id}/items/{item_id} is called."""
        now = datetime.now(timezone.utc)
        prog = db.execute(
            select(LearningTaskProgress).where(
                LearningTaskProgress.user_id == user_uuid,
                LearningTaskProgress.roadmap_item_id == item.id,
            )
        ).scalar_one_or_none()
        pct = 100.0 if new_status == "completed" else (25.0 if new_status == "in_progress" else 0.0)
        if prog:
            prog.status = new_status
            prog.progress_percentage = pct if new_status in ("completed", "pending") else max(prog.progress_percentage, 25.0)
            prog.completed_at = completed_at if new_status == "completed" else None
            if prog.started_at is None and new_status in ("in_progress", "completed"):
                prog.started_at = now
            prog.last_activity_at = now
        else:
            db.add(
                LearningTaskProgress(
                    user_id=user_uuid,
                    roadmap_id=roadmap.id,
                    roadmap_item_id=item.id,
                    status=new_status,
                    progress_percentage=pct,
                    actual_hours=0.0,
                    started_at=now if new_status in ("in_progress", "completed") else None,
                    completed_at=completed_at if new_status == "completed" else None,
                    last_activity_at=now,
                )
            )

    def update_task_progress(
        self,
        db: Session,
        item_id: uuid.UUID,
        user_uuid: uuid.UUID,
        payload: TaskProgressUpdateRequest,
    ) -> Tuple[TrackedTaskSchema, LearningAnalyticsData]:
        item = db.execute(select(RoadmapItem).where(RoadmapItem.id == item_id)).scalar_one_or_none()
        if not item:
            raise LookupError(f"Roadmap task not found: {item_id}")

        roadmap = self._get_owned_roadmap(db, item.roadmap_id, user_uuid)
        if not roadmap:
            raise LookupError(f"Roadmap not found for task: {item_id}")

        now = datetime.now(timezone.utc)
        prog = db.execute(
            select(LearningTaskProgress).where(
                LearningTaskProgress.user_id == user_uuid,
                LearningTaskProgress.roadmap_item_id == item.id,
            )
        ).scalar_one_or_none()

        old_status: RoadmapItemStatus = (prog.status if prog else item.status)  # type: ignore[assignment]
        old_actual = float(prog.actual_hours) if prog else 0.0
        old_pct = float(prog.progress_percentage) if prog else (100.0 if old_status == "completed" else 0.0)

        # Resolve target study hours
        study_date = payload.study_date or now.date()
        if payload.add_study_hours is not None:
            new_actual = round(old_actual + float(payload.add_study_hours), 2)
            hours_delta = round(float(payload.add_study_hours), 2)
        elif payload.actual_hours is not None:
            new_actual = round(float(payload.actual_hours), 2)
            hours_delta = round(new_actual - old_actual, 2)
        else:
            new_actual = old_actual
            hours_delta = 0.0

        # Resolve new status
        if payload.status is not None:
            new_status = payload.status
        elif payload.progress_percentage is not None and payload.progress_percentage >= 100.0:
            new_status = "completed"
        elif (
            (payload.progress_percentage is not None and payload.progress_percentage > 0.0)
            or hours_delta > 0
        ) and old_status == "pending":
            new_status = "in_progress"
        else:
            new_status = old_status

        # Resolve progress percentage
        if new_status == "completed":
            new_pct = 100.0
        elif new_status == "pending" and payload.progress_percentage is None:
            new_pct = 0.0
        elif payload.progress_percentage is not None:
            new_pct = round(float(payload.progress_percentage), 1)
        elif new_status == "in_progress":
            if old_pct > 0 and old_pct < 100:
                new_pct = old_pct
            elif new_actual > 0 and float(item.estimated_hours or 0) > 0:
                new_pct = min(90.0, round((new_actual / float(item.estimated_hours)) * 100.0, 1))
            else:
                new_pct = 25.0
        else:
            new_pct = old_pct

        # Resolve dates
        if new_status == "completed":
            completed_at = _ensure_utc(payload.completed_at) or (
                _ensure_utc(prog.completed_at) if prog and prog.completed_at else now
            )
        else:
            completed_at = None

        started_at = _ensure_utc(prog.started_at) if prog else None
        if started_at is None and (new_status in ("in_progress", "completed") or new_actual > 0):
            started_at = now

        if prog is None:
            prog = LearningTaskProgress(
                user_id=user_uuid,
                roadmap_id=roadmap.id,
                roadmap_item_id=item.id,
                status=new_status,
                progress_percentage=new_pct,
                actual_hours=new_actual,
                notes=payload.notes,
                started_at=started_at,
                completed_at=completed_at,
                last_activity_at=now,
            )
            db.add(prog)
        else:
            prog.status = new_status
            prog.progress_percentage = new_pct
            prog.actual_hours = new_actual
            if payload.notes is not None:
                prog.notes = payload.notes
            prog.started_at = started_at
            prog.completed_at = completed_at
            prog.last_activity_at = now

        if hours_delta != 0:
            self._upsert_study_log(
                db=db,
                user_uuid=user_uuid,
                roadmap_id=roadmap.id,
                item=item,
                study_date=study_date,
                hours_delta=hours_delta,
            )

        # Keep Feature #41 RoadmapItem & Roadmap.status synchronized
        item.status = new_status
        item.completed_at = completed_at
        db.flush()

        all_items = list(
            db.execute(select(RoadmapItem).where(RoadmapItem.roadmap_id == roadmap.id)).scalars().all()
        )
        if roadmap.status != "archived":
            roadmap.status = "completed" if all_items and all(it.status == "completed" for it in all_items) else "active"

        db.commit()
        db.refresh(prog)
        db.refresh(item)
        db.refresh(roadmap)

        analytics = self.get_analytics(db=db, user_uuid=user_uuid, roadmap_id=roadmap.id)
        return self._merge_task(item, prog), analytics

    def log_study_session(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: StudyLogCreateRequest,
    ) -> Tuple[TrackedTaskSchema, float]:
        item_uuid = uuid.UUID(str(payload.roadmap_item_id).strip())
        update_req = TaskProgressUpdateRequest(
            add_study_hours=payload.study_hours,
            study_date=payload.study_date,
            notes=payload.notes,
        )
        task_schema, _ = self.update_task_progress(
            db=db,
            item_id=item_uuid,
            user_uuid=user_uuid,
            payload=update_req,
        )
        log = db.execute(
            select(LearningStudyLog).where(
                LearningStudyLog.user_id == user_uuid,
                LearningStudyLog.roadmap_item_id == item_uuid,
                LearningStudyLog.study_date == payload.study_date,
            )
        ).scalar_one_or_none()
        return task_schema, round(float(log.study_hours), 2) if log else round(payload.study_hours, 2)

    def _compute_analytics_bundle(
        self,
        roadmap: Optional[Roadmap],
        items: List[RoadmapItem],
        progress_map: Dict[uuid.UUID, LearningTaskProgress],
        study_logs: List[LearningStudyLog],
    ) -> Tuple[LearningAnalyticsData, List[TrackedTaskSchema], set[date], Dict[date, float], Dict[date, List[str]]]:
        today = _today_utc()
        if not roadmap:
            return (
                LearningAnalyticsData(),
                [],
                set(),
                {},
                {},
            )

        tasks = [self._merge_task(it, progress_map.get(it.id)) for it in items]
        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.status == "completed")
        in_progress_tasks = sum(1 for t in tasks if t.status == "in_progress")
        pending_tasks = sum(1 for t in tasks if t.status == "pending")

        overall_pct = round((completed_tasks / total_tasks) * 100.0, 1) if total_tasks > 0 else 0.0
        weighted_pct = (
            round(sum(t.progress_percentage for t in tasks) / total_tasks, 1)
            if total_tasks > 0
            else 0.0
        )

        hours_by_date: Dict[date, float] = {}
        for log in study_logs:
            hours_by_date[log.study_date] = round(
                hours_by_date.get(log.study_date, 0.0) + float(log.study_hours or 0.0), 2
            )

        completed_by_date: Dict[date, List[str]] = {}
        for t in tasks:
            if t.status == "completed" and t.completed_at is not None:
                cdate = t.completed_at.date()
                completed_by_date.setdefault(cdate, []).append(t.title)

        active_dates: set[date] = {d for d, hrs in hours_by_date.items() if hrs > 0} | set(
            completed_by_date.keys()
        )

        # Total learning hours from persistent task actual_hours (and logs stay in sync)
        total_learning_hours = round(sum(t.actual_hours for t in tasks), 2)
        estimated_total_hours = round(sum(t.estimated_hours for t in tasks), 1)

        # Roadmap completion status
        if roadmap.status == "archived":
            completion_status: RoadmapCompletionStatus = "archived"
        elif total_tasks > 0 and completed_tasks == total_tasks:
            completion_status = "completed"
        elif completed_tasks > 0 or in_progress_tasks > 0 or total_learning_hours > 0:
            completion_status = "in_progress"
        else:
            completion_status = "not_started"

        # Current day / week / month learning hours
        today_hours = round(hours_by_date.get(today, 0.0), 2)
        week_start = today - timedelta(days=today.weekday())
        current_week_hours = round(
            sum(
                hrs
                for d, hrs in hours_by_date.items()
                if week_start <= d <= week_start + timedelta(days=6)
            ),
            2,
        )
        current_month_hours = round(
            sum(
                hrs
                for d, hrs in hours_by_date.items()
                if d.year == today.year and d.month == today.month
            ),
            2,
        )

        # Daily series: last 14 days
        daily_series: List[DailyLearningPoint] = []
        for offset in range(13, -1, -1):
            d = today - timedelta(days=offset)
            daily_series.append(
                DailyLearningPoint(
                    date=d.isoformat(),
                    hours=round(hours_by_date.get(d, 0.0), 2),
                    completed_tasks=len(completed_by_date.get(d, [])),
                )
            )

        # Weekly series: last 8 weeks (Monday-start)
        weekly_series: List[WeeklyLearningPoint] = []
        for wk_offset in range(7, -1, -1):
            w_start = week_start - timedelta(weeks=wk_offset)
            w_end = w_start + timedelta(days=6)
            w_hours = round(
                sum(hrs for d, hrs in hours_by_date.items() if w_start <= d <= w_end), 2
            )
            w_comp = sum(
                len(titles) for d, titles in completed_by_date.items() if w_start <= d <= w_end
            )
            w_active = sum(1 for d in active_dates if w_start <= d <= w_end)
            weekly_series.append(
                WeeklyLearningPoint(
                    week_start=w_start.isoformat(),
                    week_label=w_start.strftime("%b %d"),
                    hours=w_hours,
                    completed_tasks=w_comp,
                    active_days=w_active,
                )
            )

        # Monthly series: last 6 months
        monthly_series: List[MonthlyLearningPoint] = []
        for m_offset in range(-5, 1):
            yr, mo = _month_shift(today.year, today.month, m_offset)
            m_hours = round(
                sum(hrs for d, hrs in hours_by_date.items() if d.year == yr and d.month == mo),
                2,
            )
            m_comp = sum(
                len(titles)
                for d, titles in completed_by_date.items()
                if d.year == yr and d.month == mo
            )
            m_active = sum(1 for d in active_dates if d.year == yr and d.month == mo)
            monthly_series.append(
                MonthlyLearningPoint(
                    month=f"{yr:04d}-{mo:02d}",
                    label=date(yr, mo, 1).strftime("%b %Y"),
                    hours=m_hours,
                    completed_tasks=m_comp,
                    active_days=m_active,
                )
            )

        # Skill-wise completion & objectives (enriched from Feature #41 roadmap_data.skills_to_learn)
        skill_meta: Dict[str, dict] = {}
        skill_order: List[str] = []
        for sk in (roadmap.roadmap_data or {}).get("skills_to_learn") or []:
            name = sk.get("skill_name")
            if name:
                skill_meta[name] = sk
                skill_order.append(name)

        tasks_by_skill: Dict[str, List[TrackedTaskSchema]] = {}
        for t in tasks:
            if t.skill_name not in tasks_by_skill:
                tasks_by_skill[t.skill_name] = []
                if t.skill_name not in skill_order:
                    skill_order.append(t.skill_name)
            tasks_by_skill[t.skill_name].append(t)

        skill_progress: List[SkillProgressSchema] = []
        for sname in skill_order:
            stasks = tasks_by_skill.get(sname, [])
            meta = skill_meta.get(sname, {})
            if not stasks and not meta:
                continue
            s_total = len(stasks)
            s_comp = sum(1 for t in stasks if t.status == "completed")
            s_inp = sum(1 for t in stasks if t.status == "in_progress")
            s_pend = sum(1 for t in stasks if t.status == "pending")
            s_pct = round((s_comp / s_total) * 100.0, 1) if s_total > 0 else 0.0
            s_est = round(sum(t.estimated_hours for t in stasks), 1) or float(meta.get("estimated_hours", 0.0))
            s_act = round(sum(t.actual_hours for t in stasks), 2)
            prio = meta.get("priority") or (stasks[0].priority if stasks else "Medium")
            if prio not in ("High", "Medium", "Low"):
                prio = "Medium"
            skill_progress.append(
                SkillProgressSchema(
                    skill_name=sname,
                    priority=prio,  # type: ignore[arg-type]
                    gap_category=meta.get("gap_category"),
                    total_tasks=s_total,
                    completed_tasks=s_comp,
                    in_progress_tasks=s_inp,
                    pending_tasks=s_pend,
                    completion_percentage=s_pct,
                    estimated_hours=s_est,
                    actual_hours=s_act,
                    learning_objectives=meta.get("learning_objectives") or [],
                )
            )

        # Weekly roadmap completion timeline
        week_plans_map = {
            wp.get("week_number"): wp
            for wp in ((roadmap.roadmap_data or {}).get("weekly_plans") or [])
            if wp.get("week_number") is not None
        }
        tasks_by_week: Dict[int, List[TrackedTaskSchema]] = {}
        for t in tasks:
            tasks_by_week.setdefault(t.week_number, []).append(t)

        all_weeks = sorted(set(week_plans_map.keys()) | set(tasks_by_week.keys()))
        weekly_breakdown: List[RoadmapWeekProgressTimeline] = []
        for wk in all_weeks:
            wtasks = tasks_by_week.get(wk, [])
            wp = week_plans_map.get(wk, {})
            wt = len(wtasks)
            wc = sum(1 for t in wtasks if t.status == "completed")
            wi = sum(1 for t in wtasks if t.status == "in_progress")
            wpend = sum(1 for t in wtasks if t.status == "pending")
            weekly_breakdown.append(
                RoadmapWeekProgressTimeline(
                    week_number=wk,
                    theme=wp.get("theme") or f"Week {wk}",
                    focus_skills=wp.get("focus_skills") or [],
                    total_tasks=wt,
                    completed_tasks=wc,
                    in_progress_tasks=wi,
                    pending_tasks=wpend,
                    completion_percentage=round((wc / wt) * 100.0, 1) if wt > 0 else 0.0,
                    estimated_hours=round(sum(t.estimated_hours for t in wtasks), 1),
                    actual_hours=round(sum(t.actual_hours for t in wtasks), 2),
                )
            )

        analytics = LearningAnalyticsData(
            overall_completion_percentage=overall_pct,
            weighted_completion_percentage=weighted_pct,
            total_tasks=total_tasks,
            completed_tasks=completed_tasks,
            in_progress_tasks=in_progress_tasks,
            pending_tasks=pending_tasks,
            total_learning_hours=total_learning_hours,
            estimated_total_hours=estimated_total_hours,
            today_learning_hours=today_hours,
            current_week_learning_hours=current_week_hours,
            current_month_learning_hours=current_month_hours,
            roadmap_completion_status=completion_status,
            daily_learning_time=daily_series,
            weekly_learning_time=weekly_series,
            monthly_learning_activity=monthly_series,
            skill_progress=skill_progress,
            weekly_breakdown=weekly_breakdown,
        )
        return analytics, tasks, active_dates, hours_by_date, completed_by_date

    def _build_calendar(
        self,
        year: int,
        month: int,
        daily_target: float,
        active_dates: set[date],
        hours_by_date: Dict[date, float],
        completed_by_date: Dict[date, List[str]],
        weekly_trends: List[WeeklyLearningPoint],
    ) -> LearningActivityCalendarData:
        _, num_days = pycalendar.monthrange(year, month)
        today = _today_utc()
        days: List[CalendarDayEntry] = []
        month_active_days = 0
        target = max(daily_target, 0.5)

        for day_num in range(1, num_days + 1):
            d = date(year, month, day_num)
            hrs = round(hours_by_date.get(d, 0.0), 2)
            titles = completed_by_date.get(d, [])
            comp_count = len(titles)
            is_active = hrs > 0 or comp_count > 0
            if is_active:
                month_active_days += 1

            if not is_active:
                intensity = 0
            elif hrs >= target * 1.25 or comp_count >= 3:
                intensity = 4
            elif hrs >= target * 0.75 or comp_count >= 2:
                intensity = 3
            elif hrs >= target * 0.35 or comp_count >= 1:
                intensity = 2
            else:
                intensity = 1

            days.append(
                CalendarDayEntry(
                    date=d.isoformat(),
                    day_of_month=day_num,
                    study_hours=hrs,
                    completed_tasks=comp_count,
                    completed_task_titles=titles,
                    is_active=is_active,
                    intensity=intensity,
                )
            )

        current_streak, longest_streak = _compute_streaks(active_dates, today)
        return LearningActivityCalendarData(
            year=year,
            month=month,
            days=days,
            active_learning_days=month_active_days,
            total_active_days=len(active_dates),
            current_streak_days=current_streak,
            longest_streak_days=longest_streak,
            weekly_activity_trends=weekly_trends,
        )

    def _resolve_goal(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap: Optional[Roadmap],
    ) -> Tuple[LearningGoalSchema, Optional[LearningGoal]]:
        goal_rec: Optional[LearningGoal] = None
        if roadmap:
            goal_rec = db.execute(
                select(LearningGoal).where(
                    LearningGoal.user_id == user_uuid,
                    LearningGoal.roadmap_id == roadmap.id,
                )
            ).scalar_one_or_none()
        if not goal_rec:
            goal_rec = db.execute(
                select(LearningGoal).where(
                    LearningGoal.user_id == user_uuid,
                    LearningGoal.roadmap_id.is_(None),
                )
            ).scalar_one_or_none()

        if goal_rec:
            return (
                LearningGoalSchema(
                    id=str(goal_rec.id),
                    roadmap_id=str(goal_rec.roadmap_id) if goal_rec.roadmap_id else None,
                    daily_study_target_hours=round(float(goal_rec.daily_study_target_hours), 2),
                    weekly_study_target_hours=round(float(goal_rec.weekly_study_target_hours), 2),
                    weekly_tasks_target=goal_rec.weekly_tasks_target,
                    active_days_per_week_target=goal_rec.active_days_per_week_target,
                    target_completion_date=goal_rec.target_completion_date,
                    is_custom=True,
                ),
                goal_rec,
            )

        default_daily = round(float(roadmap.daily_hours), 1) if roadmap else 2.0
        default_weekly_hours = round(default_daily * 5.0, 1)
        return (
            LearningGoalSchema(
                id=None,
                roadmap_id=str(roadmap.id) if roadmap else None,
                daily_study_target_hours=default_daily,
                weekly_study_target_hours=default_weekly_hours,
                weekly_tasks_target=5,
                active_days_per_week_target=5,
                target_completion_date=None,
                is_custom=False,
            ),
            None,
        )

    def _compute_goal_progress(
        self,
        goal: LearningGoalSchema,
        analytics: LearningAnalyticsData,
        active_dates: set[date],
        completed_by_date: Dict[date, List[str]],
    ) -> GoalProgressSchema:
        today = _today_utc()
        week_start = today - timedelta(days=today.weekday())
        week_end = week_start + timedelta(days=6)

        daily_hours = analytics.today_learning_hours
        daily_pct = (
            min(100.0, round((daily_hours / goal.daily_study_target_hours) * 100.0, 1))
            if goal.daily_study_target_hours > 0
            else 0.0
        )

        weekly_hours = analytics.current_week_learning_hours
        weekly_hours_pct = (
            min(100.0, round((weekly_hours / goal.weekly_study_target_hours) * 100.0, 1))
            if goal.weekly_study_target_hours > 0
            else 0.0
        )

        weekly_tasks_completed = sum(
            len(titles) for d, titles in completed_by_date.items() if week_start <= d <= week_end
        )
        weekly_tasks_pct = (
            min(100.0, round((weekly_tasks_completed / goal.weekly_tasks_target) * 100.0, 1))
            if goal.weekly_tasks_target > 0
            else 0.0
        )

        weekly_active_days = sum(1 for d in active_dates if week_start <= d <= week_end)
        weekly_goal_met = (
            weekly_hours >= goal.weekly_study_target_hours
            and weekly_tasks_completed >= goal.weekly_tasks_target
            and weekly_active_days >= goal.active_days_per_week_target
        )

        return GoalProgressSchema(
            daily_hours_logged=daily_hours,
            daily_target_hours=goal.daily_study_target_hours,
            daily_progress_pct=daily_pct,
            daily_goal_met=daily_hours >= goal.daily_study_target_hours,
            weekly_hours_logged=weekly_hours,
            weekly_target_hours=goal.weekly_study_target_hours,
            weekly_hours_pct=weekly_hours_pct,
            weekly_tasks_completed=weekly_tasks_completed,
            weekly_tasks_target=goal.weekly_tasks_target,
            weekly_tasks_pct=weekly_tasks_pct,
            weekly_active_days=weekly_active_days,
            active_days_target=goal.active_days_per_week_target,
            weekly_goal_met=weekly_goal_met,
        )

    def _build_insights(
        self,
        roadmap: Optional[Roadmap],
        tasks: List[TrackedTaskSchema],
        analytics: LearningAnalyticsData,
        active_dates: set[date],
        goal_progress: GoalProgressSchema,
        use_ai: bool = False,
    ) -> LearningInsightsData:
        if not roadmap or not tasks:
            return LearningInsightsData(
                learning_consistency=LearningConsistencySchema(),
                attention_areas=["Generate a personalized roadmap in Career Roadmap to start tracking progress."],
                ai_status="disabled",
            )

        today = _today_utc()
        # Most improved skills
        improved_candidates = [
            s for s in analytics.skill_progress if s.completion_percentage > 0 or s.actual_hours > 0
        ]
        improved_candidates.sort(
            key=lambda s: (s.completion_percentage, s.actual_hours, s.completed_tasks),
            reverse=True,
        )
        most_improved = [
            SkillInsightItem(
                skill_name=s.skill_name,
                completion_percentage=s.completion_percentage,
                actual_hours=s.actual_hours,
                completed_tasks=s.completed_tasks,
                total_tasks=s.total_tasks,
                priority=s.priority,
            )
            for s in improved_candidates[:3]
        ]

        # Skills with low progress
        prio_rank = {"High": 0, "Medium": 1, "Low": 2}
        low_candidates = [s for s in analytics.skill_progress if s.completion_percentage < 50.0]
        low_candidates.sort(
            key=lambda s: (s.completion_percentage, prio_rank.get(s.priority, 1), -s.total_tasks)
        )
        low_progress = [
            SkillInsightItem(
                skill_name=s.skill_name,
                completion_percentage=s.completion_percentage,
                actual_hours=s.actual_hours,
                completed_tasks=s.completed_tasks,
                total_tasks=s.total_tasks,
                priority=s.priority,
            )
            for s in low_candidates[:3]
        ]

        # Consistency metrics
        window_start = today - timedelta(days=13)
        active_last_14 = sum(1 for d in active_dates if window_start <= d <= today)
        consistency_pct = round((active_last_14 / 14.0) * 100.0, 1)
        current_streak, longest_streak = _compute_streaks(active_dates, today)
        avg_hours = (
            round(analytics.total_learning_hours / len(active_dates), 2)
            if active_dates
            else 0.0
        )
        if active_last_14 >= 10 or current_streak >= 7:
            rating: ConsistencyRating = "Excellent"
        elif active_last_14 >= 5 or current_streak >= 3:
            rating = "Good"
        elif len(active_dates) >= 1:
            rating = "Developing"
        else:
            rating = "Just Started"

        consistency = LearningConsistencySchema(
            active_days_last_14=active_last_14,
            consistency_rate_pct=consistency_pct,
            current_streak_days=current_streak,
            longest_streak_days=longest_streak,
            avg_hours_per_active_day=avg_hours,
            rating=rating,
        )

        # Missed or delayed tasks relative to roadmap start date
        rm_created = _ensure_utc(roadmap.created_at)
        start_date = rm_created.date() if rm_created else today
        days_elapsed = max(0, (today - start_date).days)
        expected_week = min(roadmap.total_duration_weeks, (days_elapsed // 7) + 1)
        expected_day = days_elapsed + 1

        delayed: List[DelayedTaskItem] = []
        if days_elapsed > 0:
            for t in tasks:
                if t.status == "completed":
                    continue
                if t.week_number < expected_week:
                    reason = f"Scheduled for Week {t.week_number} (roadmap currently in Week {expected_week})."
                elif t.day_number is not None and t.day_number < expected_day and t.week_number <= expected_week:
                    reason = f"Scheduled Day {t.day_number} has passed."
                else:
                    continue
                delayed.append(
                    DelayedTaskItem(
                        id=t.id,
                        title=t.title,
                        skill_name=t.skill_name,
                        week_number=t.week_number,
                        day_number=t.day_number,
                        status=t.status,
                        priority=t.priority,
                        delay_reason=reason,
                    )
                )

        # Actionable attention areas derived strictly from real state
        attention: List[str] = []
        if delayed:
            attention.append(
                f"{len(delayed)} scheduled task(s) are behind pace — prioritize '{delayed[0].title}' ({delayed[0].skill_name})."
            )
        high_low = [s for s in low_progress if s.priority == "High"]
        if high_low:
            attention.append(
                f"High-priority skill '{high_low[0].skill_name}' is at {high_low[0].completion_percentage}% completion."
            )
        elif low_progress:
            attention.append(
                f"Focus next on '{low_progress[0].skill_name}' ({low_progress[0].completion_percentage}% complete)."
            )
        if not goal_progress.daily_goal_met and analytics.pending_tasks + analytics.in_progress_tasks > 0:
            remaining_today = round(
                max(0.0, goal_progress.daily_target_hours - goal_progress.daily_hours_logged), 2
            )
            if remaining_today > 0:
                attention.append(
                    f"Log {remaining_today}h more today to hit your {goal_progress.daily_target_hours}h daily target."
                )
        if not attention:
            if analytics.overall_completion_percentage >= 100.0:
                attention.append("All roadmap tasks completed. Consider generating a new target-role roadmap.")
            else:
                attention.append("Momentum is steady. Keep completing tasks and logging study hours daily.")

        ai_summary: Optional[str] = None
        ai_status = "disabled"
        has_meaningful_activity = (
            analytics.completed_tasks > 0
            or analytics.total_learning_hours > 0
            or len(delayed) > 0
        )
        if use_ai:
            if not has_meaningful_activity:
                ai_status = "skipped"
            else:
                try:
                    snapshot = {
                        "overall_completion_percentage": analytics.overall_completion_percentage,
                        "completed_tasks": analytics.completed_tasks,
                        "total_tasks": analytics.total_tasks,
                        "total_learning_hours": analytics.total_learning_hours,
                        "most_improved_skills": [s.skill_name for s in most_improved],
                        "low_progress_skills": [
                            {"skill": s.skill_name, "pct": s.completion_percentage}
                            for s in low_progress
                        ],
                        "delayed_tasks_count": len(delayed),
                        "streak_days": current_streak,
                    }
                    ai_out = _run_async_safely(
                        self.ai_generator.generate_insights(
                            career_goal=roadmap.career_goal,
                            snapshot=snapshot,
                        )
                    )
                    ai_summary = ai_out.summary
                    for act in ai_out.priority_actions:
                        if act and act not in attention:
                            attention.append(act)
                    ai_status = "success"
                except Exception as exc:
                    logger.warning("Optional AI insights generation fell back: %s", exc)
                    ai_status = "fallback"

        return LearningInsightsData(
            most_improved_skills=most_improved,
            low_progress_skills=low_progress,
            learning_consistency=consistency,
            missed_or_delayed_tasks=delayed[:10],
            attention_areas=attention[:6],
            ai_summary=ai_summary,
            ai_status=ai_status,  # type: ignore[arg-type]
        )

    def get_dashboard(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
        year: Optional[int] = None,
        month: Optional[int] = None,
        use_ai: bool = False,
    ) -> LearningDashboardData:
        today = _today_utc()
        cal_year = year or today.year
        cal_month = month or today.month

        roadmap, all_roadmaps = self._resolve_target_roadmap(db, user_uuid, roadmap_id)

        available_roadmaps: List[AvailableRoadmapSummary] = []
        for rm in all_roadmaps:
            rm_items = list(
                db.execute(select(RoadmapItem).where(RoadmapItem.roadmap_id == rm.id)).scalars().all()
            )
            rm_total = len(rm_items)
            rm_comp = sum(1 for it in rm_items if it.status == "completed")
            available_roadmaps.append(
                AvailableRoadmapSummary(
                    id=str(rm.id),
                    title=rm.title,
                    career_goal=rm.career_goal,
                    status=rm.status,  # type: ignore[arg-type]
                    completion_percentage=round((rm_comp / rm_total) * 100.0, 1) if rm_total > 0 else 0.0,
                    total_duration_weeks=rm.total_duration_weeks,
                    daily_hours=round(float(rm.daily_hours), 1),
                )
            )

        if not roadmap:
            goal_schema, _ = self._resolve_goal(db, user_uuid, None)
            empty_analytics = LearningAnalyticsData()
            empty_cal = self._build_calendar(
                cal_year,
                cal_month,
                goal_schema.daily_study_target_hours,
                set(),
                {},
                {},
                empty_analytics.weekly_learning_time,
            )
            empty_goal_prog = self._compute_goal_progress(goal_schema, empty_analytics, set(), {})
            empty_insights = self._build_insights(None, [], empty_analytics, set(), empty_goal_prog, False)
            return LearningDashboardData(
                has_roadmap=False,
                available_roadmaps=[],
                roadmap_summary=None,
                analytics=empty_analytics,
                activity_calendar=empty_cal,
                insights=empty_insights,
                goals=LearningGoalOverviewData(goal=goal_schema, progress=empty_goal_prog),
                tasks=[],
            )

        items, progress_map, study_logs = self._load_roadmap_context(db, user_uuid, roadmap)
        analytics, tasks, active_dates, hours_by_date, completed_by_date = self._compute_analytics_bundle(
            roadmap, items, progress_map, study_logs
        )
        goal_schema, _ = self._resolve_goal(db, user_uuid, roadmap)
        goal_progress = self._compute_goal_progress(goal_schema, analytics, active_dates, completed_by_date)
        calendar_data = self._build_calendar(
            cal_year,
            cal_month,
            goal_schema.daily_study_target_hours,
            active_dates,
            hours_by_date,
            completed_by_date,
            analytics.weekly_learning_time,
        )
        insights = self._build_insights(
            roadmap, tasks, analytics, active_dates, goal_progress, use_ai=use_ai
        )

        rm_data = roadmap.roadmap_data or {}
        roadmap_summary = RoadmapIntegrationSummary(
            id=str(roadmap.id),
            title=roadmap.title,
            career_goal=roadmap.career_goal,
            status=roadmap.status,  # type: ignore[arg-type]
            completion_status=analytics.roadmap_completion_status,
            daily_hours=round(float(roadmap.daily_hours), 1),
            total_duration_weeks=roadmap.total_duration_weeks,
            estimated_total_hours=round(float(roadmap.estimated_total_hours), 1),
            skills_objectives=[
                RoadmapSkillPlanSchema.model_validate(s)
                for s in (rm_data.get("skills_to_learn") or [])
            ],
            weekly_plans=[
                RoadmapWeekPlanSchema.model_validate(w)
                for w in (rm_data.get("weekly_plans") or [])
            ],
            created_at=roadmap.created_at,
            updated_at=roadmap.updated_at,
        )

        return LearningDashboardData(
            has_roadmap=True,
            available_roadmaps=available_roadmaps,
            roadmap_summary=roadmap_summary,
            analytics=analytics,
            activity_calendar=calendar_data,
            insights=insights,
            goals=LearningGoalOverviewData(goal=goal_schema, progress=goal_progress),
            tasks=tasks,
        )

    def list_tasks(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
        status_filter: Optional[RoadmapItemStatus] = None,
        week_number: Optional[int] = None,
    ) -> List[TrackedTaskSchema]:
        roadmap, _ = self._resolve_target_roadmap(db, user_uuid, roadmap_id)
        if not roadmap:
            return []
        items, progress_map, _ = self._load_roadmap_context(db, user_uuid, roadmap)
        tasks = [self._merge_task(it, progress_map.get(it.id)) for it in items]
        if status_filter:
            tasks = [t for t in tasks if t.status == status_filter]
        if week_number is not None:
            tasks = [t for t in tasks if t.week_number == week_number]
        return tasks

    def get_analytics(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
    ) -> LearningAnalyticsData:
        roadmap, _ = self._resolve_target_roadmap(db, user_uuid, roadmap_id)
        if not roadmap:
            return LearningAnalyticsData()
        items, progress_map, study_logs = self._load_roadmap_context(db, user_uuid, roadmap)
        analytics, _, _, _, _ = self._compute_analytics_bundle(roadmap, items, progress_map, study_logs)
        return analytics

    def get_calendar(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
        year: Optional[int] = None,
        month: Optional[int] = None,
    ) -> LearningActivityCalendarData:
        today = _today_utc()
        cal_year = year or today.year
        cal_month = month or today.month
        roadmap, _ = self._resolve_target_roadmap(db, user_uuid, roadmap_id)
        goal_schema, _ = self._resolve_goal(db, user_uuid, roadmap)
        if not roadmap:
            return self._build_calendar(
                cal_year, cal_month, goal_schema.daily_study_target_hours, set(), {}, {}, []
            )
        items, progress_map, study_logs = self._load_roadmap_context(db, user_uuid, roadmap)
        analytics, _, active_dates, hours_by_date, completed_by_date = self._compute_analytics_bundle(
            roadmap, items, progress_map, study_logs
        )
        return self._build_calendar(
            cal_year,
            cal_month,
            goal_schema.daily_study_target_hours,
            active_dates,
            hours_by_date,
            completed_by_date,
            analytics.weekly_learning_time,
        )

    def get_insights(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
        use_ai: bool = False,
    ) -> LearningInsightsData:
        roadmap, _ = self._resolve_target_roadmap(db, user_uuid, roadmap_id)
        if not roadmap:
            return LearningInsightsData(
                attention_areas=["Generate a personalized roadmap in Career Roadmap to start tracking progress."],
                ai_status="disabled",
            )
        items, progress_map, study_logs = self._load_roadmap_context(db, user_uuid, roadmap)
        analytics, tasks, active_dates, _, completed_by_date = self._compute_analytics_bundle(
            roadmap, items, progress_map, study_logs
        )
        goal_schema, _ = self._resolve_goal(db, user_uuid, roadmap)
        goal_progress = self._compute_goal_progress(goal_schema, analytics, active_dates, completed_by_date)
        return self._build_insights(
            roadmap, tasks, analytics, active_dates, goal_progress, use_ai=use_ai
        )

    def get_goals(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        roadmap_id: Optional[uuid.UUID] = None,
    ) -> LearningGoalOverviewData:
        roadmap, _ = self._resolve_target_roadmap(db, user_uuid, roadmap_id)
        goal_schema, _ = self._resolve_goal(db, user_uuid, roadmap)
        if not roadmap:
            empty_analytics = LearningAnalyticsData()
            return LearningGoalOverviewData(
                goal=goal_schema,
                progress=self._compute_goal_progress(goal_schema, empty_analytics, set(), {}),
            )
        items, progress_map, study_logs = self._load_roadmap_context(db, user_uuid, roadmap)
        analytics, _, active_dates, _, completed_by_date = self._compute_analytics_bundle(
            roadmap, items, progress_map, study_logs
        )
        goal_progress = self._compute_goal_progress(goal_schema, analytics, active_dates, completed_by_date)
        return LearningGoalOverviewData(goal=goal_schema, progress=goal_progress)

    def upsert_goal(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        payload: LearningGoalUpsertRequest,
    ) -> LearningGoalOverviewData:
        target_roadmap: Optional[Roadmap] = None
        target_roadmap_uuid: Optional[uuid.UUID] = None
        if payload.roadmap_id:
            target_roadmap_uuid = uuid.UUID(str(payload.roadmap_id).strip())
            target_roadmap = self._get_owned_roadmap(db, target_roadmap_uuid, user_uuid)
            if not target_roadmap:
                raise LookupError(f"Roadmap not found: {payload.roadmap_id}")

        if target_roadmap_uuid is not None:
            existing = db.execute(
                select(LearningGoal).where(
                    LearningGoal.user_id == user_uuid,
                    LearningGoal.roadmap_id == target_roadmap_uuid,
                )
            ).scalar_one_or_none()
        else:
            existing = db.execute(
                select(LearningGoal).where(
                    LearningGoal.user_id == user_uuid,
                    LearningGoal.roadmap_id.is_(None),
                )
            ).scalar_one_or_none()

        if existing:
            existing.daily_study_target_hours = round(float(payload.daily_study_target_hours), 2)
            existing.weekly_study_target_hours = round(float(payload.weekly_study_target_hours), 2)
            existing.weekly_tasks_target = payload.weekly_tasks_target
            existing.active_days_per_week_target = payload.active_days_per_week_target
            existing.target_completion_date = payload.target_completion_date
            goal_rec = existing
        else:
            goal_rec = LearningGoal(
                user_id=user_uuid,
                roadmap_id=target_roadmap_uuid,
                daily_study_target_hours=round(float(payload.daily_study_target_hours), 2),
                weekly_study_target_hours=round(float(payload.weekly_study_target_hours), 2),
                weekly_tasks_target=payload.weekly_tasks_target,
                active_days_per_week_target=payload.active_days_per_week_target,
                target_completion_date=payload.target_completion_date,
            )
            db.add(goal_rec)

        db.commit()
        db.refresh(goal_rec)

        return self.get_goals(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=target_roadmap.id if target_roadmap else None,
        )


learning_progress_service = LearningProgressService()
