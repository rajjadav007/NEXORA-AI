"""
Skill Gap Identification Pydantic Schemas
Phase 7 | Feature 40: Detailed Skill Gap Identification
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


GapCategory = Literal[
    "Strong Match",
    "Needs Improvement",
    "Missing Skill",
    "Related Skill",
    "Not Verifiable",
]

ComparisonStatus = Literal["Matched", "Partially Matched", "Missing"]
SkillBucket = Literal["Technical Skill", "Tools & Frameworks", "Soft Skill"]
PriorityLevel = Literal["Critical", "High", "Medium", "Low"]
NormalizedPriority = Literal["High", "Medium", "Low"]


class SkillGapAnalyzeRequest(BaseModel):
    """Request payload to compute or retrieve a detailed skill gap analysis."""

    resume_id: str = Field(..., min_length=1, description="UUID of the analyzed resume")
    job_description_id: str = Field(..., min_length=1, description="UUID of the analyzed job description")
    match_result_id: Optional[str] = Field(
        default=None,
        description="Optional UUID of an existing Feature #39 JobMatch result",
    )
    regenerate: bool = Field(
        default=False,
        description="Force recomputation even if an up-to-date cached analysis exists",
    )
    use_ai: bool = Field(
        default=True,
        description="Use local Ollama via LangChain for gap explanations and learning recommendations",
    )


class LearningRecommendationItem(BaseModel):
    """Practical learning recommendation for an identified skill gap."""

    skill_name: str
    skill_bucket: SkillBucket = "Technical Skill"
    gap_category: GapCategory
    priority: NormalizedPriority
    reason: str
    learning_steps: List[str] = Field(default_factory=list)
    practice_project: Optional[str] = None
    estimated_effort: Optional[str] = None
    source_type: Literal["ai", "deterministic"] = "deterministic"


class SkillGapItemSchema(BaseModel):
    """Detailed gap evaluation for a single required skill."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    skill_name: str
    skill_category: str
    skill_bucket: SkillBucket = "Technical Skill"
    requirement_importance: str
    candidate_proficiency: Optional[str] = None
    expected_proficiency: Optional[str] = None
    gap_category: GapCategory
    comparison_status: ComparisonStatus = "Missing"
    priority: PriorityLevel
    priority_tier: NormalizedPriority = "Low"
    confidence: float = Field(..., ge=0.0, le=1.0)
    resume_evidence: List[str] = Field(default_factory=list)
    job_evidence: List[str] = Field(default_factory=list)
    gap_explanation: str
    learning_recommendation: Optional[str] = None
    analysis_version: str


class SkillGapSummarySchema(BaseModel):
    """Summary counts, coverage percentage, and categorized gap lists."""

    total_required_skills: int = 0
    skill_coverage_percentage: float = Field(default=0.0, ge=0.0, le=100.0)
    matched_count: int = 0
    partially_matched_count: int = 0
    missing_skills_count: int = 0
    strong_match_count: int = 0
    needs_improvement_count: int = 0
    missing_count: int = 0
    related_count: int = 0
    not_verifiable_count: int = 0
    critical_priority_count: int = 0
    high_priority_count: int = 0
    medium_priority_count: int = 0
    low_priority_count: int = 0
    missing_technical_skills: List[str] = Field(default_factory=list)
    missing_tools_and_frameworks: List[str] = Field(default_factory=list)
    missing_soft_skills: List[str] = Field(default_factory=list)
    skills_needing_improvement: List[str] = Field(default_factory=list)


class SkillGapAnalysisData(BaseModel):
    """Full persisted skill gap analysis payload."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    resume_id: str
    job_description_id: str
    match_result_id: str
    resume_filename: Optional[str] = None
    job_title: Optional[str] = None
    company_name: Optional[str] = None
    skill_coverage_percentage: float = Field(default=0.0, ge=0.0, le=100.0)
    summary: SkillGapSummarySchema
    items: List[SkillGapItemSchema] = Field(default_factory=list)
    matched_skills: List[SkillGapItemSchema] = Field(default_factory=list)
    partially_matched_skills: List[SkillGapItemSchema] = Field(default_factory=list)
    missing_skills: List[SkillGapItemSchema] = Field(default_factory=list)
    ai_summary: Optional[str] = None
    learning_recommendations: List[LearningRecommendationItem] = Field(default_factory=list)
    ai_metadata: Dict[str, Any] = Field(default_factory=dict)
    analysis_version: str
    version_number: int = 1
    cached: bool = False
    created_at: datetime
    updated_at: datetime


class SkillGapAnalysisResponse(BaseModel):
    success: bool = True
    message: str
    data: SkillGapAnalysisData


class SkillGapListItem(BaseModel):
    id: str
    resume_id: str
    job_description_id: str
    match_result_id: str
    resume_filename: Optional[str] = None
    job_title: Optional[str] = None
    company_name: Optional[str] = None
    skill_coverage_percentage: float = 0.0
    summary: SkillGapSummarySchema
    analysis_version: str
    version_number: int
    created_at: datetime
    updated_at: datetime


class SkillGapListResponse(BaseModel):
    success: bool = True
    message: str
    data: List[SkillGapListItem]
    total: int


# ==============================================================================
# STRUCTURED LLM OUTPUT SCHEMAS (LangChain & ChatOllama Pydantic output)
# ==============================================================================


class SkillGapAISemanticEval(BaseModel):
    """Semantic comparison result for an unmatched job skill."""

    skill: str
    gap_category: Literal["Strong Match", "Needs Improvement", "Related Skill", "Missing Skill"]
    related_skill: Optional[str] = None
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    explanation: str
    learning_recommendation: Optional[str] = None


class SkillGapAILearningRec(BaseModel):
    """Practical learning recommendation generated by local Ollama."""

    skill_name: str
    reason: str
    learning_steps: List[str] = Field(default_factory=list)
    practice_project: Optional[str] = None
    estimated_effort: Optional[str] = None


class SkillGapAIStructuredOutput(BaseModel):
    """Enforced schema on ChatOllama / LangChain structured output."""

    overall_explanation: str = Field(..., min_length=10)
    unmatched_evaluations: List[SkillGapAISemanticEval] = Field(default_factory=list)
    learning_recommendations: List[SkillGapAILearningRec] = Field(default_factory=list)
