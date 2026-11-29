"""
Skill Gap Identification Pydantic Schemas
Phase 7 | Feature 40: Detailed Skill Gap Identification
"""

from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


GapCategory = Literal[
    "Strong Match",
    "Needs Improvement",
    "Missing Skill",
    "Related Skill",
    "Not Verifiable",
]

PriorityLevel = Literal["Critical", "High", "Medium", "Low"]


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
        description="Use local Ollama for semantic interpretation of unmatched skills when needed",
    )


class SkillGapItemSchema(BaseModel):
    """Detailed gap evaluation for a single required skill."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    skill_name: str
    skill_category: str
    requirement_importance: str
    candidate_proficiency: Optional[str] = None
    expected_proficiency: Optional[str] = None
    gap_category: GapCategory
    priority: PriorityLevel
    confidence: float = Field(..., ge=0.0, le=1.0)
    resume_evidence: List[str] = Field(default_factory=list)
    job_evidence: List[str] = Field(default_factory=list)
    gap_explanation: str
    analysis_version: str


class SkillGapSummarySchema(BaseModel):
    """Summary counts across gap categories and priority levels."""

    total_required_skills: int = 0
    strong_match_count: int = 0
    needs_improvement_count: int = 0
    missing_count: int = 0
    related_count: int = 0
    not_verifiable_count: int = 0
    critical_priority_count: int = 0
    high_priority_count: int = 0
    medium_priority_count: int = 0
    low_priority_count: int = 0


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
    summary: SkillGapSummarySchema
    items: List[SkillGapItemSchema] = Field(default_factory=list)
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
