"""
Pydantic Schemas for AI Interview Preparation & Mock Interview System
Phase 7 | Feature 45
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

InterviewType = Literal["technical", "hr", "job_specific", "project"]
InterviewDifficulty = Literal["beginner", "intermediate", "advanced"]
AnswerMode = Literal["text", "voice"]
QuestionKind = Literal["primary", "follow_up"]
InterviewStatus = Literal["in_progress", "completed"]

AI_ESTIMATE_DISCLAIMER = (
    "AI feedback and scores are estimates for interview practice and preparation only, "
    "not a guaranteed hiring assessment."
)


# ---------------------------------------------------------------------------
# STRUCTURED LLM OUTPUT SCHEMAS (LangChain + ChatOllama)
# ---------------------------------------------------------------------------

class AIInterviewQuestionOutput(BaseModel):
    """Structured output for generating the next dynamic interview question."""

    question_text: str = Field(..., min_length=10, max_length=2000)
    topic: str = Field(..., min_length=2, max_length=160)
    question_kind: QuestionKind = Field(default="primary")
    expected_concepts: List[str] = Field(default_factory=list)
    rationale: str = Field(default="")


class AIInterviewAnswerEvaluationOutput(BaseModel):
    """Structured output for evaluating a candidate's interview answer."""

    technical_correctness: float = Field(..., ge=0.0, le=10.0)
    conceptual_understanding: float = Field(..., ge=0.0, le=10.0)
    relevance: float = Field(..., ge=0.0, le=10.0)
    clarity: float = Field(..., ge=0.0, le=10.0)
    completeness: float = Field(..., ge=0.0, le=10.0)
    communication_quality: float = Field(..., ge=0.0, le=10.0)
    feedback: str = Field(..., min_length=5, max_length=3000)
    missing_concepts: List[str] = Field(default_factory=list)
    suggested_improvements: List[str] = Field(default_factory=list)
    example_stronger_answer: str = Field(..., min_length=5, max_length=3000)
    should_follow_up: bool = Field(default=False)
    follow_up_angle: Optional[str] = Field(default=None, max_length=500)


class AIInterviewReportOutput(BaseModel):
    """Structured output for final interview performance synthesis."""

    strong_areas: List[str] = Field(default_factory=list)
    weak_areas: List[str] = Field(default_factory=list)
    improvement_recommendations: List[str] = Field(default_factory=list)
    suggested_revision_topics: List[str] = Field(default_factory=list)
    summary: str = Field(..., min_length=10, max_length=3000)


# ---------------------------------------------------------------------------
# API REQUEST SCHEMAS
# ---------------------------------------------------------------------------

class InterviewStartRequest(BaseModel):
    interview_type: InterviewType = Field(default="technical")
    difficulty: InterviewDifficulty = Field(default="intermediate")
    duration_minutes: int = Field(default=15, ge=5, le=90)
    job_description_id: Optional[str] = Field(default=None)
    roadmap_id: Optional[str] = Field(default=None)
    resume_id: Optional[str] = Field(default=None)
    project_id: Optional[str] = Field(default=None)
    focus_topic: Optional[str] = Field(default=None, max_length=255)


class InterviewAnswerRequest(BaseModel):
    turn_id: str = Field(..., min_length=1)
    answer_text: Optional[str] = Field(default=None, max_length=10000)
    answer_mode: AnswerMode = Field(default="text")
    transcription_edited: bool = Field(default=False)
    skipped: bool = Field(default=False)
    time_spent_seconds: int = Field(default=0, ge=0, le=7200)
    elapsed_seconds: Optional[int] = Field(default=None, ge=0, le=10800)


class InterviewCompleteRequest(BaseModel):
    elapsed_seconds: Optional[int] = Field(default=None, ge=0, le=10800)


# ---------------------------------------------------------------------------
# API RESPONSE SCHEMAS
# ---------------------------------------------------------------------------

class InterviewEvaluationSchema(BaseModel):
    technical_correctness: float = 0.0
    conceptual_understanding: float = 0.0
    relevance: float = 0.0
    clarity: float = 0.0
    completeness: float = 0.0
    communication_quality: float = 0.0
    overall_score: float = 0.0
    feedback: str = ""
    missing_concepts: List[str] = Field(default_factory=list)
    suggested_improvements: List[str] = Field(default_factory=list)
    example_stronger_answer: str = ""


class InterviewTurnSchema(BaseModel):
    id: str
    turn_index: int
    question_kind: QuestionKind = "primary"
    topic: str = "General"
    question_text: str
    expected_concepts: List[str] = Field(default_factory=list)
    answer_text: Optional[str] = None
    answer_mode: AnswerMode = "text"
    transcription_edited: bool = False
    is_skipped: bool = False
    time_spent_seconds: int = 0
    overall_score: Optional[float] = None
    technical_score: Optional[float] = None
    communication_score: Optional[float] = None
    evaluation: Optional[InterviewEvaluationSchema] = None
    answered_at: Optional[datetime] = None
    created_at: datetime


class InterviewReportSchema(BaseModel):
    overall_score: float = 0.0
    technical_performance: float = 0.0
    communication_performance: float = 0.0
    answered_count: int = 0
    skipped_count: int = 0
    total_questions: int = 0
    strong_areas: List[str] = Field(default_factory=list)
    weak_areas: List[str] = Field(default_factory=list)
    improvement_recommendations: List[str] = Field(default_factory=list)
    suggested_revision_topics: List[str] = Field(default_factory=list)
    summary: str = ""
    disclaimer: str = AI_ESTIMATE_DISCLAIMER


class InterviewSessionDetail(BaseModel):
    id: str
    interview_type: InterviewType
    difficulty: InterviewDifficulty
    duration_minutes: int
    target_role: Optional[str] = None
    focus_topic: Optional[str] = None
    job_description_id: Optional[str] = None
    roadmap_id: Optional[str] = None
    resume_id: Optional[str] = None
    status: InterviewStatus
    current_turn_index: int
    max_questions: int
    elapsed_seconds: int
    started_at: datetime
    completed_at: Optional[datetime] = None
    overall_score: float = 0.0
    technical_score: float = 0.0
    communication_score: float = 0.0
    active_turn: Optional[InterviewTurnSchema] = None
    turns: List[InterviewTurnSchema] = Field(default_factory=list)
    report: Optional[InterviewReportSchema] = None
    context_snapshot: Dict[str, Any] = Field(default_factory=dict)


class InterviewSessionDetailResponse(BaseModel):
    success: bool = True
    message: str
    data: InterviewSessionDetail


class InterviewAnswerResponseData(BaseModel):
    session: InterviewSessionDetail
    evaluated_turn: InterviewTurnSchema
    next_turn: Optional[InterviewTurnSchema] = None
    interview_finished: bool = False


class InterviewAnswerResponse(BaseModel):
    success: bool = True
    message: str
    data: InterviewAnswerResponseData


class InterviewSessionSummary(BaseModel):
    id: str
    interview_type: InterviewType
    difficulty: InterviewDifficulty
    duration_minutes: int
    target_role: Optional[str] = None
    focus_topic: Optional[str] = None
    status: InterviewStatus
    total_turns: int = 0
    answered_turns: int = 0
    overall_score: float = 0.0
    technical_score: float = 0.0
    communication_score: float = 0.0
    started_at: datetime
    completed_at: Optional[datetime] = None


class InterviewHistoryAnalytics(BaseModel):
    total_sessions: int = 0
    completed_sessions: int = 0
    average_overall_score: float = 0.0
    average_technical_score: float = 0.0
    average_communication_score: float = 0.0
    best_score: float = 0.0
    by_type: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    recent_trend: List[Dict[str, Any]] = Field(default_factory=list)


class InterviewHistoryResponse(BaseModel):
    success: bool = True
    message: str
    data: List[InterviewSessionSummary]
    total: int
    analytics: InterviewHistoryAnalytics


class InterviewContextResponse(BaseModel):
    success: bool = True
    message: str
    data: Dict[str, Any]


class InterviewDeleteResponse(BaseModel):
    success: bool = True
    message: str
    deleted_id: str
