"""
Pydantic Schemas for Feature #48: AI Career Insights & Personalized Career Recommendations
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class CareerInsightAnalyzeRequest(BaseModel):
    resume_id: Optional[str] = Field(default=None, description="Optional primary resume UUID")
    target_role: Optional[str] = Field(default=None, max_length=255)
    career_goal: Optional[str] = Field(default=None, max_length=255)
    force_regenerate: bool = Field(default=False)


class CareerComparisonRequest(BaseModel):
    roles: List[str] = Field(..., min_length=2, max_length=6)
    resume_id: Optional[str] = Field(default=None)


# ---------------------------------------------------------------------------
# Structured AI Output (LangChain + ChatOllama)
# ---------------------------------------------------------------------------


class AIInsightItem(BaseModel):
    title: str
    description: str
    why_relevant: str
    priority: str = Field(default="medium")


class AICareerRoleEnhancement(BaseModel):
    role: str
    reasons: List[str] = Field(default_factory=list)
    recommended_projects: List[str] = Field(default_factory=list)
    suggested_learning_path: List[str] = Field(default_factory=list)


class CareerInsightsAIStructuredOutput(BaseModel):
    executive_summary: str
    role_enhancements: List[AICareerRoleEnhancement] = Field(default_factory=list)
    current_career_strengths: List[AIInsightItem] = Field(default_factory=list)
    missing_qualifications: List[AIInsightItem] = Field(default_factory=list)
    most_valuable_skills_to_develop: List[AIInsightItem] = Field(default_factory=list)
    suitable_entry_level_opportunities: List[AIInsightItem] = Field(default_factory=list)
    career_growth_opportunities: List[AIInsightItem] = Field(default_factory=list)
    portfolio_improvement_suggestions: List[AIInsightItem] = Field(default_factory=list)
    interview_preparation_recommendations: List[AIInsightItem] = Field(default_factory=list)
    ai_market_suggestions: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Response Components
# ---------------------------------------------------------------------------


class ReadinessCategoryScore(BaseModel):
    category: str
    label: str
    score: float
    weight: float
    weighted_contribution: float
    evidence: Dict[str, Any] = Field(default_factory=dict)
    explanation: str


class CareerReadinessOut(BaseModel):
    overall_score: float
    readiness_level: str
    methodology_summary: str
    categories: List[ReadinessCategoryScore] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    improvement_opportunities: List[str] = Field(default_factory=list)


class CareerPathRecommendation(BaseModel):
    role: str
    match_percentage: float
    reasons_for_recommendation: List[str] = Field(default_factory=list)
    relevant_existing_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    required_experience: str
    recommended_projects: List[str] = Field(default_factory=list)
    suggested_learning_path: List[str] = Field(default_factory=list)
    available_job_count: int = 0
    estimated_learning_weeks: int = 0


class MarketSkillDemand(BaseModel):
    skill: str
    job_count: int
    demand_percentage: float
    trend_label: str


class MarketRoleCount(BaseModel):
    role: str
    job_count: int


class JobMarketInsightsOut(BaseModel):
    total_jobs_analyzed: int
    frequently_requested_skills: List[MarketSkillDemand] = Field(default_factory=list)
    popular_job_roles: List[MarketRoleCount] = Field(default_factory=list)
    entry_level_opportunities: List[Dict[str, Any]] = Field(default_factory=list)
    internship_opportunities: List[Dict[str, Any]] = Field(default_factory=list)
    common_job_requirements: List[str] = Field(default_factory=list)
    skill_demand_trends: List[str] = Field(default_factory=list)
    salary_data_available: bool = False
    salary_observations: List[str] = Field(default_factory=list)
    salary_notice: str
    data_observations: List[str] = Field(default_factory=list)
    ai_market_suggestions: List[str] = Field(default_factory=list)


class RoadmapActionItem(BaseModel):
    title: str
    category: str
    priority: str
    reason: str
    estimated_hours: Optional[int] = None


class RoadmapRecommendationsOut(BaseModel):
    linked_roadmap_count: int = 0
    deduplicated_existing_count: int = 0
    skills_to_learn: List[RoadmapActionItem] = Field(default_factory=list)
    projects_to_build: List[RoadmapActionItem] = Field(default_factory=list)
    certifications_to_consider: List[RoadmapActionItem] = Field(default_factory=list)
    assessments_to_complete: List[RoadmapActionItem] = Field(default_factory=list)
    interview_preparation_tasks: List[RoadmapActionItem] = Field(default_factory=list)
    job_application_targets: List[RoadmapActionItem] = Field(default_factory=list)


class CareerComparisonItem(BaseModel):
    role: str
    match_percentage: float
    career_readiness: float
    required_skills: List[str] = Field(default_factory=list)
    candidate_current_skills: List[str] = Field(default_factory=list)
    skill_gaps: List[str] = Field(default_factory=list)
    learning_effort_hours: int
    learning_effort_weeks: int
    relevant_projects: List[str] = Field(default_factory=list)
    recommended_projects: List[str] = Field(default_factory=list)
    available_opportunities: int
    required_experience: str


class CareerComparisonData(BaseModel):
    compared_roles: List[CareerComparisonItem] = Field(default_factory=list)
    recommended_best_fit: Optional[str] = None
    fastest_path_role: Optional[str] = None
    summary: str


class CareerInsightAnalysisData(BaseModel):
    id: str
    user_id: str
    resume_id: Optional[str] = None
    target_role: Optional[str] = None
    career_goal: Optional[str] = None
    version_number: int
    context_hash: str
    overall_readiness_score: float
    readiness: CareerReadinessOut
    recommended_paths: List[CareerPathRecommendation] = Field(default_factory=list)
    personalized_insights: Dict[str, Any] = Field(default_factory=dict)
    job_market_insights: JobMarketInsightsOut
    roadmap_recommendations: RoadmapRecommendationsOut
    analysis_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class CareerInsightSummaryItem(BaseModel):
    id: str
    resume_id: Optional[str] = None
    target_role: Optional[str] = None
    career_goal: Optional[str] = None
    version_number: int
    overall_readiness_score: float
    top_recommended_role: Optional[str] = None
    ai_status: str = "deterministic"
    created_at: datetime
    updated_at: datetime


class CareerContextSummaryData(BaseModel):
    has_resume: bool
    resumes: List[Dict[str, Any]] = Field(default_factory=list)
    primary_resume_id: Optional[str] = None
    candidate_name: Optional[str] = None
    technical_skills_count: int = 0
    soft_skills_count: int = 0
    education_count: int = 0
    experience_count: int = 0
    projects_count: int = 0
    certifications_count: int = 0
    job_descriptions_count: int = 0
    job_matches_count: int = 0
    skill_gaps_count: int = 0
    roadmaps_count: int = 0
    assessments_completed: int = 0
    interviews_completed: int = 0
    applications_count: int = 0
    career_preferences: Dict[str, Any] = Field(default_factory=dict)
    supported_roles: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API Envelope Responses
# ---------------------------------------------------------------------------


class CareerContextResponse(BaseModel):
    success: bool = True
    message: str
    data: CareerContextSummaryData


class CareerInsightAnalysisResponse(BaseModel):
    success: bool = True
    message: str
    cached: bool = False
    data: CareerInsightAnalysisData


class CareerInsightHistoryResponse(BaseModel):
    success: bool = True
    message: str
    total: int
    data: List[CareerInsightSummaryItem] = Field(default_factory=list)


class CareerComparisonResponse(BaseModel):
    success: bool = True
    message: str
    data: CareerComparisonData


class CareerInsightDeleteResponse(BaseModel):
    success: bool = True
    message: str
    deleted_id: str
