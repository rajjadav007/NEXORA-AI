from fastapi import APIRouter
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.resumes import router as resumes_router
from app.api.v1.endpoints.personal_info import router as personal_info_router
from app.api.v1.endpoints.education import router as education_router
from app.api.v1.endpoints.experience import router as experience_router
from app.api.v1.endpoints.skills import router as skills_router, dict_router as skills_dict_router
from app.api.v1.endpoints.projects import router as projects_router
from app.api.v1.endpoints.certifications import router as certifications_router
from app.api.v1.endpoints.quality_score import router as quality_score_router
from app.api.v1.endpoints.strength_analysis import router as strength_analysis_router
from app.api.v1.endpoints.weakness_analysis import router as weakness_analysis_router
from app.api.v1.endpoints.ats_analysis import router as ats_analysis_router
from app.api.v1.endpoints.grammar_analysis import router as grammar_analysis_router
from app.api.v1.endpoints.achievement_analysis import router as achievement_analysis_router
from app.api.v1.endpoints.recommendations import router as recommendations_router
from app.api.v1.endpoints.analytics import router as analytics_router
from app.api.v1.endpoints.improvements import router as improvements_router
from app.api.v1.endpoints.reports import router as reports_router
from app.api.v1.endpoints.job_descriptions import router as job_descriptions_router
from app.api.v1.endpoints.job_matches import router as job_matches_router
from app.api.v1.endpoints.skill_gaps import router as skill_gaps_router
from app.api.v1.endpoints.roadmaps import router as roadmaps_router
from app.api.v1.endpoints.learning_progress import router as learning_progress_router
from app.api.v1.endpoints.learning_assistant import router as learning_assistant_router
from app.api.v1.endpoints.assessments import router as assessments_router
from app.api.v1.endpoints.interviews import router as interviews_router
from app.api.v1.endpoints.applications import router as applications_router
from app.api.v1.endpoints.notifications import router as notifications_router
from app.api.v1.endpoints.career_insights import router as career_insights_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(resumes_router, prefix="/resumes", tags=["Resumes"])
api_router.include_router(personal_info_router, prefix="/resumes", tags=["Personal Information"])
api_router.include_router(education_router, prefix="/resumes", tags=["Education Analysis"])
api_router.include_router(experience_router, prefix="/resumes", tags=["Experience Analysis"])
api_router.include_router(skills_router, prefix="/resumes", tags=["Skill Normalization"])
api_router.include_router(skills_dict_router, prefix="/skills", tags=["Skill Dictionary"])
api_router.include_router(projects_router, prefix="/resumes", tags=["Project Intelligence"])
# Achievement analysis router must be included before certifications to avoid /{resume_id}/achievements/{achievement_id} shadowing /analysis
api_router.include_router(achievement_analysis_router, prefix="/resumes", tags=["Resume Achievement Analysis"])
api_router.include_router(certifications_router, prefix="/resumes", tags=["Certifications & Achievements"])
api_router.include_router(quality_score_router, prefix="/resumes", tags=["Resume Quality Score"])
api_router.include_router(strength_analysis_router, prefix="/resumes", tags=["Resume Strength Analysis"])
api_router.include_router(weakness_analysis_router, prefix="/resumes", tags=["Resume Weakness Analysis"])
api_router.include_router(ats_analysis_router, prefix="/resumes", tags=["Resume ATS Compatibility Analysis"])
api_router.include_router(grammar_analysis_router, prefix="/resumes", tags=["Resume Grammar & Clarity Analysis"])
api_router.include_router(recommendations_router, prefix="/resumes", tags=["Resume Improvement Recommendations"])
api_router.include_router(analytics_router, prefix="/resumes", tags=["Resume Analytics Dashboard"])
api_router.include_router(improvements_router, prefix="/resumes", tags=["Resume Improvement Tracker"])
api_router.include_router(reports_router, prefix="/resumes", tags=["AI Resume Report"])
api_router.include_router(job_descriptions_router, prefix="/job-descriptions", tags=["Job Descriptions"])
api_router.include_router(job_matches_router, prefix="/job-matches", tags=["Job Matching"])
api_router.include_router(skill_gaps_router, prefix="/skill-gaps", tags=["Skill Gap Analysis"])
api_router.include_router(roadmaps_router, prefix="/roadmaps", tags=["Personalized Roadmaps"])
api_router.include_router(learning_progress_router, prefix="/learning-progress", tags=["Learning Progress & Analytics"])
api_router.include_router(learning_assistant_router, prefix="/learning-assistant", tags=["AI Learning Assistant"])
api_router.include_router(assessments_router, prefix="/assessments", tags=["Skill Assessments"])
api_router.include_router(interviews_router, prefix="/interviews", tags=["AI Mock Interviews"])
api_router.include_router(applications_router, prefix="/applications", tags=["Job Applications"])
api_router.include_router(notifications_router, prefix="/notifications", tags=["Notifications & Reminders"])
api_router.include_router(career_insights_router, prefix="/career-insights", tags=["AI Career Insights"])
