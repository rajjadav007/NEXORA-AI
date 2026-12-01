"""
Personalized Skill Development Roadmap Pydantic Schemas
Phase 7 | Feature 41: Personalized Skill Development Roadmap
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


SkillLevel = Literal["beginner", "intermediate", "advanced"]
LearningMethod = Literal["hands_on", "video_courses", "reading_docs", "project_based", "mixed"]
RoadmapStatus = Literal["active", "completed", "archived"]
RoadmapItemType = Literal["daily_task", "practical_exercise", "mini_project", "final_project"]
RoadmapItemStatus = Literal["pending", "in_progress", "completed"]
PriorityTier = Literal["High", "Medium", "Low"]


class RoadmapGenerateRequest(BaseModel):
    """Request payload to generate or retrieve a personalized learning roadmap."""

    resume_id: str = Field(..., min_length=1, description="UUID of the analyzed resume")
    job_description_id: str = Field(..., min_length=1, description="UUID of the target job description")
    skill_gap_analysis_id: Optional[str] = Field(
        default=None,
        description="Optional UUID of an existing Feature #40 SkillGapAnalysis",
    )
    daily_hours: float = Field(default=2.0, ge=0.5, le=12.0, description="Daily study hours available")
    total_duration_weeks: int = Field(default=4, ge=1, le=24, description="Target roadmap duration in weeks")
    current_skill_level: SkillLevel = Field(default="intermediate")
    preferred_learning_method: LearningMethod = Field(default="hands_on")
    career_goal: Optional[str] = Field(default=None, max_length=255)
    regenerate: bool = Field(default=False)
    use_ai: bool = Field(default=True)


class RoadmapPreferencesUpdateRequest(BaseModel):
    """Update learning preferences for an existing roadmap and optionally regenerate."""

    daily_hours: Optional[float] = Field(default=None, ge=0.5, le=12.0)
    total_duration_weeks: Optional[int] = Field(default=None, ge=1, le=24)
    current_skill_level: Optional[SkillLevel] = None
    preferred_learning_method: Optional[LearningMethod] = None
    career_goal: Optional[str] = Field(default=None, min_length=2, max_length=255)
    regenerate: bool = Field(default=True)
    use_ai: bool = Field(default=True)


class RoadmapItemStatusUpdateRequest(BaseModel):
    """Update completion status of a roadmap task/exercise/project."""

    status: RoadmapItemStatus


class LearningResourceSchema(BaseModel):
    """Verified learning resource entry."""

    title: str
    url: Optional[str] = None
    resource_type: Literal["official_docs", "tutorial", "practice_platform", "project_idea"]


class RoadmapSkillPlanSchema(BaseModel):
    """Ordered skill module within the roadmap."""

    sequence_order: int
    skill_name: str
    priority: PriorityTier
    gap_category: str
    current_proficiency: Optional[str] = None
    target_proficiency: Optional[str] = None
    estimated_hours: float = Field(..., ge=0.5)
    learning_objectives: List[str] = Field(default_factory=list)
    resources: List[LearningResourceSchema] = Field(default_factory=list)
    project_ideas: List[str] = Field(default_factory=list)


class RoadmapItemSchema(BaseModel):
    """Individual daily task, practical exercise, mini-project, or final project."""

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
    resources: List[LearningResourceSchema] = Field(default_factory=list)
    estimated_hours: float
    status: RoadmapItemStatus
    completed_at: Optional[datetime] = None


class RoadmapWeekPlanSchema(BaseModel):
    """Structured weekly learning plan."""

    week_number: int
    theme: str
    focus_skills: List[str] = Field(default_factory=list)
    learning_objectives: List[str] = Field(default_factory=list)
    estimated_hours: float = 0.0
    mini_project_title: Optional[str] = None
    mini_project_description: Optional[str] = None


class FinalPortfolioProjectSchema(BaseModel):
    """Capstone portfolio project integrating target job skills."""

    title: str
    description: str
    target_skills: List[str] = Field(default_factory=list)
    deliverables: List[str] = Field(default_factory=list)
    estimated_hours: float = 8.0


class WeeklyProgressSchema(BaseModel):
    """Completion stats for one week."""

    week_number: int
    total_items: int
    completed_items: int
    in_progress_items: int
    pending_items: int
    completion_percentage: float = Field(..., ge=0.0, le=100.0)


class RoadmapProgressData(BaseModel):
    """Aggregated roadmap progress and upcoming tasks."""

    roadmap_id: str
    status: RoadmapStatus
    total_items: int
    completed_items: int
    in_progress_items: int
    pending_items: int
    completion_percentage: float = Field(..., ge=0.0, le=100.0)
    completed_hours: float = 0.0
    total_estimated_hours: float = 0.0
    weekly_progress: List[WeeklyProgressSchema] = Field(default_factory=list)
    upcoming_tasks: List[RoadmapItemSchema] = Field(default_factory=list)


class RoadmapData(BaseModel):
    """Full personalized skill development roadmap payload."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    resume_id: str
    job_description_id: str
    skill_gap_analysis_id: str
    resume_filename: Optional[str] = None
    job_title: Optional[str] = None
    company_name: Optional[str] = None
    title: str
    description: Optional[str] = None
    career_goal: str
    current_skill_level: SkillLevel
    preferred_learning_method: LearningMethod
    daily_hours: float
    total_duration_weeks: int
    estimated_total_hours: float
    status: RoadmapStatus
    skills_to_learn: List[RoadmapSkillPlanSchema] = Field(default_factory=list)
    weekly_plans: List[RoadmapWeekPlanSchema] = Field(default_factory=list)
    final_portfolio_project: Optional[FinalPortfolioProjectSchema] = None
    items: List[RoadmapItemSchema] = Field(default_factory=list)
    progress: RoadmapProgressData
    ai_metadata: Dict[str, Any] = Field(default_factory=dict)
    version_number: int = 1
    cached: bool = False
    created_at: datetime
    updated_at: datetime


class RoadmapResponse(BaseModel):
    success: bool = True
    message: str
    data: RoadmapData


class RoadmapProgressResponse(BaseModel):
    success: bool = True
    message: str
    data: RoadmapProgressData


class RoadmapItemResponse(BaseModel):
    success: bool = True
    message: str
    data: RoadmapItemSchema
    progress: RoadmapProgressData


class RoadmapListItem(BaseModel):
    id: str
    resume_id: str
    job_description_id: str
    skill_gap_analysis_id: str
    resume_filename: Optional[str] = None
    job_title: Optional[str] = None
    company_name: Optional[str] = None
    title: str
    career_goal: str
    current_skill_level: SkillLevel
    preferred_learning_method: LearningMethod
    daily_hours: float
    total_duration_weeks: int
    estimated_total_hours: float
    status: RoadmapStatus
    completion_percentage: float = 0.0
    version_number: int
    created_at: datetime
    updated_at: datetime


class RoadmapListResponse(BaseModel):
    success: bool = True
    message: str
    data: List[RoadmapListItem]
    total: int


# ==============================================================================
# STRUCTURED LLM OUTPUT SCHEMAS (LangChain & ChatOllama Pydantic output)
# ==============================================================================


class AIRoadmapSkillModule(BaseModel):
    """AI-generated ordered skill learning module."""

    skill_name: str
    learning_objectives: List[str] = Field(default_factory=list)
    estimated_hours: float = Field(default=6.0, ge=1.0, le=120.0)
    project_ideas: List[str] = Field(default_factory=list)


class AIRoadmapDailyTask(BaseModel):
    """AI-generated daily task or practical exercise."""

    day_in_week: int = Field(default=1, ge=1, le=7)
    skill_name: str
    title: str
    description: str
    item_type: Literal["daily_task", "practical_exercise"] = "daily_task"
    learning_objectives: List[str] = Field(default_factory=list)
    estimated_hours: float = Field(default=1.5, ge=0.5, le=12.0)


class AIRoadmapWeek(BaseModel):
    """AI-generated weekly plan."""

    week_number: int = Field(..., ge=1, le=24)
    theme: str
    focus_skills: List[str] = Field(default_factory=list)
    learning_objectives: List[str] = Field(default_factory=list)
    tasks: List[AIRoadmapDailyTask] = Field(default_factory=list)
    mini_project_title: str
    mini_project_description: str
    mini_project_hours: float = Field(default=3.0, ge=1.0, le=40.0)


class AIRoadmapStructuredOutput(BaseModel):
    """Strict structured output contract enforced on ChatOllama via LangChain."""

    title: str = Field(..., min_length=5)
    description: str = Field(..., min_length=10)
    skills_sequence: List[AIRoadmapSkillModule] = Field(default_factory=list)
    weekly_plans: List[AIRoadmapWeek] = Field(default_factory=list)
    final_portfolio_project: FinalPortfolioProjectSchema
