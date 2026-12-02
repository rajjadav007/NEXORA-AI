"""
Pydantic Schemas for AI-Powered Job Application Tracking & Management
Phase 7 | Feature 46
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

ApplicationStatus = Literal[
    "interested",
    "preparing",
    "applied",
    "under_review",
    "shortlisted",
    "assessment",
    "interview_scheduled",
    "interview_completed",
    "offer_received",
    "rejected",
    "withdrawn",
]

ApplicationSourceType = Literal["nexora_job", "manual"]

InterviewResult = Literal["pending", "passed", "failed", "rescheduled", "cancelled"]

ReminderType = Literal[
    "application_deadline",
    "upcoming_interview",
    "recruiter_follow_up",
    "assessment_deadline",
    "pending_update",
]


class ApplicationDocumentSchema(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    doc_type: str = Field(default="resume", max_length=60)
    url: Optional[str] = Field(default=None, max_length=2000)
    resume_id: Optional[str] = Field(default=None)


# ---------------------------------------------------------------------------
# STRUCTURED LLM OUTPUT SCHEMA (LangChain + ChatOllama)
# ---------------------------------------------------------------------------

class AIApplicationInsightsOutput(BaseModel):
    """Structured AI insights grounded in real user application records."""

    pipeline_summary: str = Field(..., min_length=10, max_length=2000)
    follow_up_opportunities: List[str] = Field(default_factory=list)
    preparation_suggestions: List[str] = Field(default_factory=list)
    skill_gap_reminders: List[str] = Field(default_factory=list)
    interview_recommendations: List[str] = Field(default_factory=list)
    trend_analysis: str = Field(..., min_length=10, max_length=2000)


# ---------------------------------------------------------------------------
# REQUEST SCHEMAS
# ---------------------------------------------------------------------------

class JobApplicationCreateRequest(BaseModel):
    job_description_id: Optional[str] = Field(default=None)
    resume_id: Optional[str] = Field(default=None)
    job_title: Optional[str] = Field(default=None, max_length=255)
    company_name: Optional[str] = Field(default=None, max_length=255)
    job_category: str = Field(default="Engineering", max_length=80)
    location: Optional[str] = Field(default=None, max_length=255)
    employment_type: Optional[str] = Field(default=None, max_length=60)
    application_url: Optional[str] = Field(default=None, max_length=2000)
    status: ApplicationStatus = Field(default="interested")
    applied_at: Optional[datetime] = Field(default=None)
    deadline_at: Optional[datetime] = Field(default=None)
    recruiter_name: Optional[str] = Field(default=None, max_length=255)
    recruiter_email: Optional[str] = Field(default=None, max_length=255)
    recruiter_phone: Optional[str] = Field(default=None, max_length=80)
    notes: Optional[str] = Field(default=None, max_length=10000)
    documents: List[ApplicationDocumentSchema] = Field(default_factory=list)
    allow_duplicate: bool = Field(default=False)


class JobApplicationUpdateRequest(BaseModel):
    resume_id: Optional[str] = Field(default=None)
    job_title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    company_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    job_category: Optional[str] = Field(default=None, max_length=80)
    location: Optional[str] = Field(default=None, max_length=255)
    employment_type: Optional[str] = Field(default=None, max_length=60)
    application_url: Optional[str] = Field(default=None, max_length=2000)
    applied_at: Optional[datetime] = Field(default=None)
    deadline_at: Optional[datetime] = Field(default=None)
    recruiter_name: Optional[str] = Field(default=None, max_length=255)
    recruiter_email: Optional[str] = Field(default=None, max_length=255)
    recruiter_phone: Optional[str] = Field(default=None, max_length=80)
    notes: Optional[str] = Field(default=None, max_length=10000)
    documents: Optional[List[ApplicationDocumentSchema]] = Field(default=None)


class ApplicationStatusUpdateRequest(BaseModel):
    status: ApplicationStatus
    note: Optional[str] = Field(default=None, max_length=1000)
    applied_at: Optional[datetime] = Field(default=None)


class ApplicationInterviewCreateRequest(BaseModel):
    interview_date: str = Field(..., min_length=4, max_length=20)
    interview_time: Optional[str] = Field(default=None, max_length=20)
    interview_type: str = Field(default="technical", min_length=2, max_length=40)
    interview_round: str = Field(default="Round 1", min_length=1, max_length=80)
    location_or_url: Optional[str] = Field(default=None, max_length=2000)
    notes: Optional[str] = Field(default=None, max_length=5000)
    result: InterviewResult = Field(default="pending")
    mock_interview_session_id: Optional[str] = Field(default=None)


class ApplicationInterviewUpdateRequest(BaseModel):
    interview_date: Optional[str] = Field(default=None, min_length=4, max_length=20)
    interview_time: Optional[str] = Field(default=None, max_length=20)
    interview_type: Optional[str] = Field(default=None, min_length=2, max_length=40)
    interview_round: Optional[str] = Field(default=None, min_length=1, max_length=80)
    location_or_url: Optional[str] = Field(default=None, max_length=2000)
    notes: Optional[str] = Field(default=None, max_length=5000)
    result: Optional[InterviewResult] = Field(default=None)
    mock_interview_session_id: Optional[str] = Field(default=None)


class ApplicationReminderCreateRequest(BaseModel):
    reminder_type: ReminderType = Field(default="recruiter_follow_up")
    title: str = Field(..., min_length=2, max_length=255)
    due_at: datetime
    notes: Optional[str] = Field(default=None, max_length=2000)


class ApplicationReminderUpdateRequest(BaseModel):
    reminder_type: Optional[ReminderType] = Field(default=None)
    title: Optional[str] = Field(default=None, min_length=2, max_length=255)
    due_at: Optional[datetime] = Field(default=None)
    is_completed: Optional[bool] = Field(default=None)
    notes: Optional[str] = Field(default=None, max_length=2000)


# ---------------------------------------------------------------------------
# RESPONSE SCHEMAS
# ---------------------------------------------------------------------------

class ApplicationStatusHistoryItem(BaseModel):
    id: str
    from_status: Optional[str] = None
    to_status: str
    note: Optional[str] = None
    changed_at: datetime


class ApplicationInterviewItem(BaseModel):
    id: str
    application_id: str
    interview_date: str
    interview_time: Optional[str] = None
    interview_type: str
    interview_round: str
    location_or_url: Optional[str] = None
    notes: Optional[str] = None
    result: InterviewResult
    mock_interview_session_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ApplicationReminderItem(BaseModel):
    id: str
    application_id: str
    company_name: Optional[str] = None
    job_title: Optional[str] = None
    reminder_type: ReminderType
    title: str
    due_at: datetime
    is_completed: bool
    completed_at: Optional[datetime] = None
    is_overdue: bool = False
    notes: Optional[str] = None
    created_at: datetime


class JobApplicationSummary(BaseModel):
    id: str
    job_description_id: Optional[str] = None
    resume_id: Optional[str] = None
    job_title: str
    company_name: str
    job_category: str
    location: Optional[str] = None
    employment_type: Optional[str] = None
    application_url: Optional[str] = None
    source_type: ApplicationSourceType
    status: ApplicationStatus
    applied_at: Optional[datetime] = None
    deadline_at: Optional[datetime] = None
    recruiter_name: Optional[str] = None
    recruiter_email: Optional[str] = None
    interview_count: int = 0
    pending_reminders_count: int = 0
    match_score: Optional[float] = None
    created_at: datetime
    updated_at: datetime


class JobApplicationDetail(JobApplicationSummary):
    recruiter_phone: Optional[str] = None
    notes: Optional[str] = None
    documents: List[ApplicationDocumentSchema] = Field(default_factory=list)
    status_history: List[ApplicationStatusHistoryItem] = Field(default_factory=list)
    interviews: List[ApplicationInterviewItem] = Field(default_factory=list)
    reminders: List[ApplicationReminderItem] = Field(default_factory=list)
    integrated_intelligence: Dict[str, Any] = Field(default_factory=dict)


class ApplicationDashboardStats(BaseModel):
    total_applications: int = 0
    active_applications: int = 0
    interviews_scheduled: int = 0
    offers_received: int = 0
    rejected_applications: int = 0
    pending_applications: int = 0
    submitted_applications: int = 0
    application_success_rate: float = 0.0


class ApplicationAnalyticsData(BaseModel):
    dashboard: ApplicationDashboardStats
    by_status: Dict[str, int] = Field(default_factory=dict)
    by_company: List[Dict[str, Any]] = Field(default_factory=list)
    by_category: List[Dict[str, Any]] = Field(default_factory=list)
    monthly_trends: List[Dict[str, Any]] = Field(default_factory=list)
    interview_conversion_rate: float = 0.0
    offer_conversion_rate: float = 0.0
    response_rate: float = 0.0
    methodology: Dict[str, str] = Field(default_factory=dict)


class JobApplicationContextResponse(BaseModel):
    success: bool = True
    message: str
    data: Dict[str, Any]


class JobApplicationListResponse(BaseModel):
    success: bool = True
    message: str
    data: List[JobApplicationSummary]
    total: int
    dashboard: ApplicationDashboardStats


class JobApplicationDetailResponse(BaseModel):
    success: bool = True
    message: str
    data: JobApplicationDetail


class ApplicationAnalyticsResponse(BaseModel):
    success: bool = True
    message: str
    data: ApplicationAnalyticsData


class ApplicationInsightsResponse(BaseModel):
    success: bool = True
    message: str
    data: AIApplicationInsightsOutput


class ApplicationDeleteResponse(BaseModel):
    success: bool = True
    message: str
    deleted_id: str
