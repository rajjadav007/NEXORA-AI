"""
AI Learning Assistant & Personalized Doubt Solver Pydantic Schemas
Phase 7 | Feature 43
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

LearningMode = Literal["explain", "code", "practice", "interview"]
DifficultyLevel = Literal["beginner", "intermediate", "advanced"]
ChatAction = Literal["chat", "debug", "quiz_from_message", "evaluate_answer"]


class CandidateProfileSummary(BaseModel):
    full_name: Optional[str] = None
    current_role: Optional[str] = None
    experience_years: float = 0.0
    highest_education: Optional[str] = None
    resume_filename: Optional[str] = None
    extracted_skills: List[str] = Field(default_factory=list)


class RoadmapTopicSummary(BaseModel):
    item_id: str
    title: str
    skill_name: str
    week_number: int
    day_number: Optional[int] = None
    status: str
    item_type: str
    priority: str
    learning_objectives: List[str] = Field(default_factory=list)


class SkillGapSummaryItem(BaseModel):
    skill_name: str
    gap_category: str
    priority: str
    comparison_status: str


class WeakTopicSummary(BaseModel):
    skill_name: str
    completion_percentage: float
    priority: str
    reason: str


class LearningContextData(BaseModel):
    has_resume: bool = False
    has_skill_gap: bool = False
    has_roadmap: bool = False
    roadmap_id: Optional[str] = None
    roadmap_title: Optional[str] = None
    career_goal: Optional[str] = None
    target_role: Optional[str] = None
    target_company: Optional[str] = None
    current_skill_level: DifficultyLevel = "intermediate"
    preferred_learning_method: Optional[str] = None
    skill_coverage_percentage: Optional[float] = None
    overall_progress_percentage: float = 0.0
    total_learning_hours: float = 0.0
    current_streak_days: int = 0
    candidate_profile: CandidateProfileSummary = Field(default_factory=CandidateProfileSummary)
    current_topic: Optional[RoadmapTopicSummary] = None
    upcoming_topics: List[RoadmapTopicSummary] = Field(default_factory=list)
    skills_currently_learning: List[str] = Field(default_factory=list)
    skill_gaps: List[SkillGapSummaryItem] = Field(default_factory=list)
    weak_topics: List[WeakTopicSummary] = Field(default_factory=list)
    recommended_revisions: List[str] = Field(default_factory=list)
    recommended_exercises: List[str] = Field(default_factory=list)
    suggested_prompts: List[str] = Field(default_factory=list)
    available_roadmaps: List[Dict[str, Any]] = Field(default_factory=list)


class LearningContextResponse(BaseModel):
    success: bool = True
    message: str
    data: LearningContextData


class ConversationCreateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255)
    mode: LearningMode = "explain"
    difficulty: DifficultyLevel = "intermediate"
    roadmap_id: Optional[str] = None
    current_topic: Optional[str] = Field(default=None, max_length=255)

    @field_validator("title", "current_topic")
    @classmethod
    def strip_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ConversationUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    mode: Optional[LearningMode] = None
    difficulty: Optional[DifficultyLevel] = None
    roadmap_id: Optional[str] = None
    current_topic: Optional[str] = Field(default=None, max_length=255)

    @field_validator("title", "current_topic")
    @classmethod
    def strip_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class LearningMessageSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: Literal["user", "assistant"]
    mode: LearningMode = "explain"
    content: str
    is_bookmarked: bool = False
    is_saved_explanation: bool = False
    saved_title: Optional[str] = None
    message_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class LearningConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    roadmap_id: Optional[str] = None
    title: str
    mode: LearningMode = "explain"
    difficulty: DifficultyLevel = "intermediate"
    current_topic: Optional[str] = None
    message_count: int = 0
    last_message_preview: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class LearningConversationDetail(BaseModel):
    id: str
    roadmap_id: Optional[str] = None
    title: str
    mode: LearningMode = "explain"
    difficulty: DifficultyLevel = "intermediate"
    current_topic: Optional[str] = None
    context_snapshot: Dict[str, Any] = Field(default_factory=dict)
    messages: List[LearningMessageSchema] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    success: bool = True
    message: str
    data: List[LearningConversationSummary]
    total: int


class ConversationDetailResponse(BaseModel):
    success: bool = True
    message: str
    data: LearningConversationDetail


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=12000)
    mode: Optional[LearningMode] = None
    difficulty: Optional[DifficultyLevel] = None
    action: ChatAction = "chat"
    code_snippet: Optional[str] = Field(default=None, max_length=15000)
    code_language: Optional[str] = Field(default=None, max_length=40)
    roadmap_id: Optional[str] = None
    source_message_id: Optional[str] = None
    conversation_id: Optional[str] = None

    @field_validator("message")
    @classmethod
    def validate_message_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        return cleaned

    @field_validator("code_snippet", "code_language")
    @classmethod
    def strip_optional_code(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ChatTurnData(BaseModel):
    conversation: LearningConversationSummary
    user_message: LearningMessageSchema
    assistant_message: LearningMessageSchema
    context_used: Dict[str, Any] = Field(default_factory=dict)


class ChatTurnResponse(BaseModel):
    success: bool = True
    message: str
    data: ChatTurnData


class MessageBookmarkRequest(BaseModel):
    is_bookmarked: Optional[bool] = None
    is_saved_explanation: Optional[bool] = None
    saved_title: Optional[str] = Field(default=None, max_length=255)

    @field_validator("saved_title")
    @classmethod
    def strip_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class MessageBookmarkResponse(BaseModel):
    success: bool = True
    message: str
    data: LearningMessageSchema


class SavedLearningItem(BaseModel):
    id: str
    conversation_id: str
    conversation_title: str
    mode: LearningMode
    content: str
    is_bookmarked: bool
    is_saved_explanation: bool
    saved_title: Optional[str] = None
    message_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class SavedLearningListResponse(BaseModel):
    success: bool = True
    message: str
    data: List[SavedLearningItem]
    total: int
