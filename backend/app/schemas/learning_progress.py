"""
Learning Progress Tracking & Performance Analytics Pydantic Schemas
Phase 7 | Feature 42
"""

from datetime import date, datetime, timedelta, timezone
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.roadmap import (
    PriorityTier,
    RoadmapItemStatus,
    RoadmapItemType,
    RoadmapSkillPlanSchema,
    RoadmapStatus,
    RoadmapWeekPlanSchema,
)

RoadmapCompletionStatus = Literal["not_started", "in_progress", "completed", "archived"]
ConsistencyRating = Literal["Excellent", "Good", "Developing", "Just Started"]


class TaskProgressUpdateRequest(BaseModel):
    """Update task status, progress percentage, study hours, personal notes, and completion date."""

    status: Optional[RoadmapItemStatus] = None
    progress_percentage: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    actual_hours: Optional[float] = Field(default=None, ge=0.0, le=500.0)
    add_study_hours: Optional[float] = Field(default=None, gt=0.0, le=24.0)
    study_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=4000)
    completed_at: Optional[datetime] = None

    @field_validator("study_date")
    @classmethod
    def validate_study_date(cls, value: Optional[date]) -> Optional[date]:
        if value is not None:
            max_date = datetime.now(timezone.utc).date() + timedelta(days=1)
            if value > max_date:
                raise ValueError("study_date cannot be in the future.")
        return value

    @model_validator(mode="after")
    def validate_fields(self) -> "TaskProgressUpdateRequest":
        if self.actual_hours is not None and self.add_study_hours is not None:
            raise ValueError("Provide either actual_hours or add_study_hours, not both.")
        has_any = any(
            v is not None
            for v in (
                self.status,
                self.progress_percentage,
                self.actual_hours,
                self.add_study_hours,
                self.notes,
                self.completed_at,
            )
        )
        if not has_any:
            raise ValueError("At least one progress field must be provided.")
        return self


class StudyLogCreateRequest(BaseModel):
    """Log daily study duration against a roadmap task."""

    roadmap_item_id: str = Field(..., min_length=1)
    study_date: date = Field(default_factory=lambda: datetime.now(timezone.utc).date())
    study_hours: float = Field(..., gt=0.0, le=24.0)
    notes: Optional[str] = Field(default=None, max_length=4000)

    @field_validator("study_date")
    @classmethod
    def validate_study_date(cls, value: date) -> date:
        max_date = datetime.now(timezone.utc).date() + timedelta(days=1)
        if value > max_date:
            raise ValueError("study_date cannot be in the future.")
        return value


class LearningGoalUpsertRequest(BaseModel):
    """Create or update daily and weekly learning targets."""

    roadmap_id: Optional[str] = None
    daily_study_target_hours: float = Field(..., ge=0.25, le=16.0)
    weekly_study_target_hours: float = Field(..., ge=0.5, le=100.0)
    weekly_tasks_target: int = Field(..., ge=1, le=100)
    active_days_per_week_target: int = Field(default=5, ge=1, le=7)
    target_completion_date: Optional[date] = None


class TrackedTaskSchema(BaseModel):
    """Roadmap task merged with persistent LearningTaskProgress data."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    roadmap_id: str
    week_number: int
    day_number: Optional[int] = None
    sequence_order: int
    skill_name: str
    title: str
    description: str
    item_type: RoadmapItemType
    priority: PriorityTier
    learning_objectives: List[str] = Field(default_factory=list)
    resource_url: Optional[str] = None
    estimated_hours: float
    status: RoadmapItemStatus
    progress_percentage: float = Field(default=0.0, ge=0.0, le=100.0)
    actual_hours: float = Field(default=0.0, ge=0.0)
    notes: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    last_activity_at: Optional[datetime] = None


class DailyLearningPoint(BaseModel):
    date: str
    hours: float
    completed_tasks: int


class WeeklyLearningPoint(BaseModel):
    week_start: str
    week_label: str
    hours: float
    completed_tasks: int
    active_days: int


class MonthlyLearningPoint(BaseModel):
    month: str
    label: str
    hours: float
    completed_tasks: int
    active_days: int


class SkillProgressSchema(BaseModel):
    skill_name: str
    priority: PriorityTier
    gap_category: Optional[str] = None
    total_tasks: int
    completed_tasks: int
    in_progress_tasks: int
    pending_tasks: int
    completion_percentage: float = Field(..., ge=0.0, le=100.0)
    estimated_hours: float
    actual_hours: float
    learning_objectives: List[str] = Field(default_factory=list)


class RoadmapWeekProgressTimeline(BaseModel):
    week_number: int
    theme: str
    focus_skills: List[str] = Field(default_factory=list)
    total_tasks: int
    completed_tasks: int
    in_progress_tasks: int
    pending_tasks: int
    completion_percentage: float = Field(..., ge=0.0, le=100.0)
    estimated_hours: float
    actual_hours: float


class LearningAnalyticsData(BaseModel):
    overall_completion_percentage: float = Field(default=0.0, ge=0.0, le=100.0)
    weighted_completion_percentage: float = Field(default=0.0, ge=0.0, le=100.0)
    total_tasks: int = 0
    completed_tasks: int = 0
    in_progress_tasks: int = 0
    pending_tasks: int = 0
    total_learning_hours: float = 0.0
    estimated_total_hours: float = 0.0
    today_learning_hours: float = 0.0
    current_week_learning_hours: float = 0.0
    current_month_learning_hours: float = 0.0
    roadmap_completion_status: RoadmapCompletionStatus = "not_started"
    daily_learning_time: List[DailyLearningPoint] = Field(default_factory=list)
    weekly_learning_time: List[WeeklyLearningPoint] = Field(default_factory=list)
    monthly_learning_activity: List[MonthlyLearningPoint] = Field(default_factory=list)
    skill_progress: List[SkillProgressSchema] = Field(default_factory=list)
    weekly_breakdown: List[RoadmapWeekProgressTimeline] = Field(default_factory=list)


class CalendarDayEntry(BaseModel):
    date: str
    day_of_month: int
    study_hours: float
    completed_tasks: int
    completed_task_titles: List[str] = Field(default_factory=list)
    is_active: bool
    intensity: int = Field(..., ge=0, le=4)


class LearningActivityCalendarData(BaseModel):
    year: int
    month: int
    days: List[CalendarDayEntry] = Field(default_factory=list)
    active_learning_days: int = 0
    total_active_days: int = 0
    current_streak_days: int = 0
    longest_streak_days: int = 0
    weekly_activity_trends: List[WeeklyLearningPoint] = Field(default_factory=list)


class SkillInsightItem(BaseModel):
    skill_name: str
    completion_percentage: float
    actual_hours: float
    completed_tasks: int
    total_tasks: int
    priority: PriorityTier


class DelayedTaskItem(BaseModel):
    id: str
    title: str
    skill_name: str
    week_number: int
    day_number: Optional[int] = None
    status: RoadmapItemStatus
    priority: PriorityTier
    delay_reason: str


class LearningConsistencySchema(BaseModel):
    active_days_last_14: int = 0
    consistency_rate_pct: float = 0.0
    current_streak_days: int = 0
    longest_streak_days: int = 0
    avg_hours_per_active_day: float = 0.0
    rating: ConsistencyRating = "Just Started"


class LearningInsightsData(BaseModel):
    most_improved_skills: List[SkillInsightItem] = Field(default_factory=list)
    low_progress_skills: List[SkillInsightItem] = Field(default_factory=list)
    learning_consistency: LearningConsistencySchema = Field(default_factory=LearningConsistencySchema)
    missed_or_delayed_tasks: List[DelayedTaskItem] = Field(default_factory=list)
    attention_areas: List[str] = Field(default_factory=list)
    ai_summary: Optional[str] = None
    ai_status: Literal["disabled", "skipped", "success", "fallback"] = "disabled"


class LearningGoalSchema(BaseModel):
    id: Optional[str] = None
    roadmap_id: Optional[str] = None
    daily_study_target_hours: float
    weekly_study_target_hours: float
    weekly_tasks_target: int
    active_days_per_week_target: int
    target_completion_date: Optional[date] = None
    is_custom: bool = False


class GoalProgressSchema(BaseModel):
    daily_hours_logged: float = 0.0
    daily_target_hours: float = 2.0
    daily_progress_pct: float = 0.0
    daily_goal_met: bool = False
    weekly_hours_logged: float = 0.0
    weekly_target_hours: float = 10.0
    weekly_hours_pct: float = 0.0
    weekly_tasks_completed: int = 0
    weekly_tasks_target: int = 5
    weekly_tasks_pct: float = 0.0
    weekly_active_days: int = 0
    active_days_target: int = 5
    weekly_goal_met: bool = False


class LearningGoalOverviewData(BaseModel):
    goal: LearningGoalSchema
    progress: GoalProgressSchema


class AvailableRoadmapSummary(BaseModel):
    id: str
    title: str
    career_goal: str
    status: RoadmapStatus
    completion_percentage: float
    total_duration_weeks: int
    daily_hours: float


class RoadmapIntegrationSummary(BaseModel):
    id: str
    title: str
    career_goal: str
    status: RoadmapStatus
    completion_status: RoadmapCompletionStatus
    daily_hours: float
    total_duration_weeks: int
    estimated_total_hours: float
    skills_objectives: List[RoadmapSkillPlanSchema] = Field(default_factory=list)
    weekly_plans: List[RoadmapWeekPlanSchema] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class LearningDashboardData(BaseModel):
    has_roadmap: bool
    available_roadmaps: List[AvailableRoadmapSummary] = Field(default_factory=list)
    roadmap_summary: Optional[RoadmapIntegrationSummary] = None
    analytics: LearningAnalyticsData = Field(default_factory=LearningAnalyticsData)
    activity_calendar: LearningActivityCalendarData
    insights: LearningInsightsData = Field(default_factory=LearningInsightsData)
    goals: LearningGoalOverviewData
    tasks: List[TrackedTaskSchema] = Field(default_factory=list)


class LearningDashboardResponse(BaseModel):
    success: bool = True
    message: str
    data: LearningDashboardData


class TaskProgressListResponse(BaseModel):
    success: bool = True
    message: str
    data: List[TrackedTaskSchema]
    total: int


class TaskProgressUpdateResponse(BaseModel):
    success: bool = True
    message: str
    data: TrackedTaskSchema
    analytics: LearningAnalyticsData


class StudyLogResponse(BaseModel):
    success: bool = True
    message: str
    data: TrackedTaskSchema
    study_date: date
    logged_hours_on_date: float


class LearningAnalyticsResponse(BaseModel):
    success: bool = True
    message: str
    data: LearningAnalyticsData


class LearningCalendarResponse(BaseModel):
    success: bool = True
    message: str
    data: LearningActivityCalendarData


class LearningInsightsResponse(BaseModel):
    success: bool = True
    message: str
    data: LearningInsightsData


class LearningGoalResponse(BaseModel):
    success: bool = True
    message: str
    data: LearningGoalOverviewData


# Structured LLM output for optional AI-generated progress insights
class AILearningInsightsStructuredOutput(BaseModel):
    summary: str = Field(..., min_length=15, max_length=600)
    priority_actions: List[str] = Field(default_factory=list, max_length=4)
