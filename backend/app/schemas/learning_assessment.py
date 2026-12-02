"""
AI-Generated Quizzes & Skill Assessment Pydantic Schemas
Phase 7 | Feature 44
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

AssessmentDifficulty = Literal["beginner", "intermediate", "advanced"]
QuestionType = Literal["mcq", "true_false", "short_answer", "coding"]
AttemptStatus = Literal["in_progress", "submitted"]


class MCQOptionSchema(BaseModel):
    key: Literal["A", "B", "C", "D"]
    text: str = Field(..., min_length=1)


class CodingTestCaseSchema(BaseModel):
    input: str = ""
    expected_output: str = ""


class AIGeneratedQuestionSchema(BaseModel):
    question_type: QuestionType
    prompt: str = Field(..., min_length=10)
    topic: str = Field(..., min_length=1)
    skill_name: str = Field(..., min_length=1)
    points: float = Field(default=1.0, ge=0.5, le=10.0)
    options: List[MCQOptionSchema] = Field(default_factory=list)
    allow_multiple: bool = False
    correct_answers: List[str] = Field(default_factory=list)
    explanation: str = Field(..., min_length=5)
    rubric: Optional[str] = None
    sample_input: Optional[str] = None
    sample_output: Optional[str] = None
    test_cases: List[CodingTestCaseSchema] = Field(default_factory=list)
    starter_code: Optional[str] = None
    expected_solution: Optional[str] = None
    language: Optional[str] = None


class AIAssessmentStructuredOutput(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    questions: List[AIGeneratedQuestionSchema] = Field(..., min_length=1)


class AIAnswerEvaluationOutput(BaseModel):
    is_correct: bool
    score_ratio: float = Field(..., ge=0.0, le=1.0)
    feedback: str = Field(..., min_length=3)
    missing_concepts: List[str] = Field(default_factory=list)


class AssessmentGenerateRequest(BaseModel):
    skill_name: str = Field(..., min_length=1, max_length=160)
    topic: Optional[str] = Field(default=None, max_length=255)
    difficulty: AssessmentDifficulty = "intermediate"
    question_count: int = Field(default=5, ge=2, le=20)
    duration_minutes: int = Field(default=15, ge=3, le=120)
    career_role: Optional[str] = Field(default=None, max_length=255)
    roadmap_id: Optional[str] = None
    question_types: List[QuestionType] = Field(
        default_factory=lambda: ["mcq", "true_false", "short_answer", "coding"]
    )

    @field_validator("skill_name", "topic", "career_role")
    @classmethod
    def strip_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("question_types")
    @classmethod
    def validate_question_types(cls, value: List[QuestionType]) -> List[QuestionType]:
        unique: List[QuestionType] = []
        for qt in value:
            if qt not in unique:
                unique.append(qt)
        if not unique:
            raise ValueError("Select at least one question type.")
        return unique


class AssessmentQuestionPublic(BaseModel):
    """Question payload exposed during active assessment (hides answers/solutions)."""

    id: str
    index: int
    question_type: QuestionType
    prompt: str
    topic: str
    skill_name: str
    points: float
    options: List[MCQOptionSchema] = Field(default_factory=list)
    allow_multiple: bool = False
    sample_input: Optional[str] = None
    sample_output: Optional[str] = None
    test_cases: List[CodingTestCaseSchema] = Field(default_factory=list)
    starter_code: Optional[str] = None
    language: Optional[str] = None


class AssessmentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    roadmap_id: Optional[str] = None
    title: str
    skill_name: str
    topic: Optional[str] = None
    career_role: Optional[str] = None
    difficulty: AssessmentDifficulty
    question_count: int
    duration_minutes: int
    question_types: List[QuestionType] = Field(default_factory=list)
    attempts_count: int = 0
    best_percentage: Optional[float] = None
    latest_attempt_id: Optional[str] = None
    created_at: datetime


class AssessmentDetail(BaseModel):
    id: str
    roadmap_id: Optional[str] = None
    title: str
    skill_name: str
    topic: Optional[str] = None
    career_role: Optional[str] = None
    difficulty: AssessmentDifficulty
    question_count: int
    duration_minutes: int
    question_types: List[QuestionType] = Field(default_factory=list)
    questions: List[AssessmentQuestionPublic] = Field(default_factory=list)
    created_at: datetime


class AttemptProgressSaveRequest(BaseModel):
    answers: Dict[str, Any] = Field(default_factory=dict)
    time_taken_seconds: Optional[int] = Field(default=None, ge=0, le=86400)


class AttemptSubmitRequest(BaseModel):
    answers: Dict[str, Any] = Field(default_factory=dict)
    time_taken_seconds: int = Field(default=0, ge=0, le=86400)


class QuestionEvaluationResult(BaseModel):
    question_id: str
    index: int
    question_type: QuestionType
    prompt: str
    topic: str
    skill_name: str
    user_answer: Any = None
    correct_answers: List[str] = Field(default_factory=list)
    expected_solution: Optional[str] = None
    is_correct: bool = False
    is_unanswered: bool = False
    points_awarded: float = 0.0
    max_points: float = 1.0
    feedback: str
    explanation: str
    missing_concepts: List[str] = Field(default_factory=list)
    execution_status: Optional[str] = None


class TopicPerformanceItem(BaseModel):
    topic: str
    correct: int
    total: int
    score: float
    max_score: float
    percentage: float


class SkillAnalysisSummary(BaseModel):
    strong_skills: List[str] = Field(default_factory=list)
    weak_skills: List[str] = Field(default_factory=list)
    topics_requiring_revision: List[str] = Field(default_factory=list)
    knowledge_gaps: List[str] = Field(default_factory=list)
    recommended_next_assessment: Optional[str] = None
    improvement_recommendations: List[str] = Field(default_factory=list)


class AttemptDetail(BaseModel):
    id: str
    assessment_id: str
    assessment_title: str
    skill_name: str
    topic: Optional[str] = None
    difficulty: AssessmentDifficulty
    status: AttemptStatus
    answers: Dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    submitted_at: Optional[datetime] = None
    time_taken_seconds: int = 0
    duration_minutes: int = 15
    total_score: float = 0.0
    max_score: float = 0.0
    percentage: float = 0.0
    correct_count: int = 0
    incorrect_count: int = 0
    unanswered_count: int = 0
    question_results: List[QuestionEvaluationResult] = Field(default_factory=list)
    topic_performance: List[TopicPerformanceItem] = Field(default_factory=list)
    skill_analysis: SkillAnalysisSummary = Field(default_factory=SkillAnalysisSummary)


class AttemptHistoryItem(BaseModel):
    id: str
    assessment_id: str
    assessment_title: str
    skill_name: str
    topic: Optional[str] = None
    difficulty: AssessmentDifficulty
    status: AttemptStatus
    total_score: float
    max_score: float
    percentage: float
    correct_count: int
    incorrect_count: int
    unanswered_count: int
    time_taken_seconds: int
    started_at: datetime
    submitted_at: Optional[datetime] = None


class AssessmentContextResponse(BaseModel):
    success: bool = True
    message: str
    data: Dict[str, Any]


class AssessmentDetailResponse(BaseModel):
    success: bool = True
    message: str
    data: AssessmentDetail


class AssessmentListResponse(BaseModel):
    success: bool = True
    message: str
    data: List[AssessmentSummary]
    total: int


class AttemptDetailResponse(BaseModel):
    success: bool = True
    message: str
    data: AttemptDetail
    assessment: Optional[AssessmentDetail] = None


class AttemptHistoryResponse(BaseModel):
    success: bool = True
    message: str
    data: List[AttemptHistoryItem]
    total: int
    analytics: Dict[str, Any] = Field(default_factory=dict)
