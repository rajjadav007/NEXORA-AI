from app.database.base import Base
from app.models.system_setting import SystemSetting
from app.models.user import User
from app.models.resume import Resume, ResumeVersion
from app.models.personal_information import ResumePersonalInformation
from app.models.education import Education
from app.models.experience import Experience
from app.models.skills import Skill, SkillAlias, ResumeSkill
from app.models.project import Project
from app.models.certifications import Certification, Achievement
from app.models.quality_score import ResumeQualityScore
from app.models.strength_analysis import ResumeStrengthAnalysis
from app.models.weakness_analysis import ResumeWeaknessAnalysis
from app.models.ats_analysis import ResumeATSAnalysis
from app.models.grammar_analysis import ResumeGrammarAnalysis
from app.models.achievement_analysis import ResumeAchievementAnalysis
from app.models.recommendations import ResumeRecommendationAnalysis
from app.models.improvement_tracker import (
    ResumeAnalysisSnapshot,
    ResumeImprovementTask,
    ResumeTimelineEvent,
)
from app.models.report import ResumeReport
from app.models.job_description import JobDescription
from app.models.job_role_analysis import JobRoleAnalysis
from app.models.job_requirement_analysis import JobRequirementAnalysis
from app.models.job_skill_classification import JobSkillClassification
from app.models.job_description_report import JobDescriptionReport
from app.models.job_match import JobMatch
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.models.roadmap import Roadmap, RoadmapItem
from app.models.learning_progress import (
    LearningGoal,
    LearningStudyLog,
    LearningTaskProgress,
)
from app.models.learning_assistant import (
    LearningConversation,
    LearningMessage,
)
from app.models.skill_assessment import (
    SkillAssessment,
    SkillAssessmentAttempt,
)
from app.models.mock_interview import (
    InterviewSession,
    InterviewTurn,
)
from app.models.job_application import (
    ApplicationInterview,
    ApplicationReminder,
    ApplicationStatusHistory,
    JobApplication,
)
from app.models.notification import (
    Notification,
    NotificationDeliveryLog,
    NotificationPreference,
    PushSubscription,
    ScheduledReminder,
)
from app.models.career_insight import CareerInsightAnalysis

__all__ = [
    "Base",
    "SystemSetting",
    "User",
    "Resume",
    "ResumeVersion",
    "ResumePersonalInformation",
    "Education",
    "Experience",
    "Skill",
    "SkillAlias",
    "ResumeSkill",
    "Project",
    "Certification",
    "Achievement",
    "ResumeQualityScore",
    "ResumeStrengthAnalysis",
    "ResumeWeaknessAnalysis",
    "ResumeATSAnalysis",
    "ResumeGrammarAnalysis",
    "ResumeAchievementAnalysis",
    "ResumeRecommendationAnalysis",
    "ResumeAnalysisSnapshot",
    "ResumeImprovementTask",
    "ResumeTimelineEvent",
    "ResumeReport",
    "JobDescription",
    "JobRoleAnalysis",
    "JobRequirementAnalysis",
    "JobSkillClassification",
    "JobDescriptionReport",
    "JobMatch",
    "SkillGapAnalysis",
    "SkillGapItem",
    "Roadmap",
    "RoadmapItem",
    "LearningTaskProgress",
    "LearningStudyLog",
    "LearningGoal",
    "LearningConversation",
    "LearningMessage",
    "SkillAssessment",
    "SkillAssessmentAttempt",
    "InterviewSession",
    "InterviewTurn",
    "JobApplication",
    "ApplicationStatusHistory",
    "ApplicationInterview",
    "ApplicationReminder",
    "NotificationPreference",
    "Notification",
    "PushSubscription",
    "ScheduledReminder",
    "NotificationDeliveryLog",
    "CareerInsightAnalysis",
]
