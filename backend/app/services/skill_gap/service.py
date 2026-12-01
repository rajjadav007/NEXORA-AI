"""
Detailed Skill Gap Identification Service
Phase 7 | Feature 40: Evidence-backed skill gap analysis reusing Feature #38 JobDescriptionReport,
Feature #39 JobMatch, structured resume intelligence, and LangChain + Ollama integration.
"""

import asyncio
import concurrent.futures
import hashlib
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Coroutine, Dict, List, Optional, Tuple, TypeVar
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.job_description import JobDescription
from app.models.job_description_report import JobDescriptionReport
from app.models.job_match import JobMatch
from app.models.resume import Resume
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.schemas.skill_gap import (
    ComparisonStatus,
    GapCategory,
    LearningRecommendationItem,
    NormalizedPriority,
    PriorityLevel,
    SkillBucket,
    SkillGapAIStructuredOutput,
    SkillGapAnalysisData,
    SkillGapItemSchema,
    SkillGapSummarySchema,
)
from app.services.job_matching.service import (
    MatchPrerequisiteError,
    _canonicalize_skill,
    job_matching_service,
)
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)
from app.services.skill_gap.ai_analyzer import SkillGapAIAnalyzer
from app.services.skills.dictionary import skill_dictionary

logger = logging.getLogger(__name__)

ANALYSIS_VERSION = "1.1.0"

T = TypeVar("T")

_PROFICIENCY_RANK = {
    "Beginner": 1,
    "Intermediate": 2,
    "Advanced": 3,
    "Expert": 4,
}

_VALID_GAP_CATEGORIES = {
    "Strong Match",
    "Needs Improvement",
    "Missing Skill",
    "Related Skill",
    "Not Verifiable",
}

_TOOLS_AND_FRAMEWORKS_CATEGORIES = {
    "framework & library",
    "frameworks & libraries",
    "ai framework",
    "tool & platform",
    "tools & platforms",
    "tools",
    "tool",
    "cloud & devops",
    "cloud",
}

_SOFT_SKILL_CATEGORIES = {
    "soft skill",
    "soft skills",
    "soft",
}


class SkillGapPrerequisiteError(Exception):
    """Raised when required Feature #39 match, resume analysis, or job analysis is missing."""

    def __init__(self, missing_items: List[str]):
        self.missing_items = missing_items
        super().__init__(
            "Cannot run skill gap analysis because required data is missing: "
            + "; ".join(missing_items)
        )


def _proficiency_from_evidence(
    occurrence_count: int,
    exp_months: int,
    exp_count: int,
    proj_count: int,
    cert_count: int,
) -> str:
    """Deterministically infer candidate proficiency from verified resume evidence."""
    if exp_months >= 48 and (exp_count >= 2 or proj_count >= 1):
        return "Expert"
    if exp_months >= 24 or (exp_count >= 1 and (proj_count >= 1 or cert_count >= 1)):
        return "Advanced"
    if exp_months >= 6 or exp_count >= 1 or proj_count >= 1 or cert_count >= 1 or occurrence_count >= 2:
        return "Intermediate"
    return "Beginner"


def _assign_priority(importance: str, gap_category: GapCategory) -> PriorityLevel:
    """
    Assign priority strictly from job requirement importance and gap severity.
    Strong matches have no gap to close and receive Low priority.
    """
    if gap_category == "Strong Match":
        return "Low"
    imp = (importance or "Unspecified").strip()
    if imp == "Mandatory":
        if gap_category in ("Missing Skill", "Not Verifiable"):
            return "Critical"
        return "High"
    if imp == "Preferred":
        if gap_category == "Missing Skill":
            return "High"
        return "Medium"
    return "Low"


def _priority_tier(priority: str) -> NormalizedPriority:
    """Map granular priority (Critical/High/Medium/Low) onto High/Medium/Low tiers."""
    if priority in ("Critical", "High"):
        return "High"
    if priority == "Medium":
        return "Medium"
    return "Low"


def _comparison_status_from_gap(gap_category: str) -> ComparisonStatus:
    """Map detailed gap category onto Matched / Partially Matched / Missing."""
    if gap_category == "Strong Match":
        return "Matched"
    if gap_category in ("Needs Improvement", "Related Skill"):
        return "Partially Matched"
    return "Missing"


def _classify_skill_bucket(category: str, skill_name: str) -> SkillBucket:
    """Classify a skill into Technical Skill, Tools & Frameworks, or Soft Skill."""
    cat_low = (category or "").strip().lower()
    if cat_low in _SOFT_SKILL_CATEGORIES:
        return "Soft Skill"
    if cat_low in _TOOLS_AND_FRAMEWORKS_CATEGORIES:
        return "Tools & Frameworks"
    dict_match = skill_dictionary.lookup(skill_name)
    if dict_match:
        spec = dict_match[0]
        skill_type = str(spec.get("skill_type", "")).lower()
        spec_cat = str(spec.get("category", "")).lower()
        if skill_type == "soft" or spec_cat in _SOFT_SKILL_CATEGORIES:
            return "Soft Skill"
        if skill_type == "tool" or spec_cat in _TOOLS_AND_FRAMEWORKS_CATEGORIES:
            return "Tools & Frameworks"
    return "Technical Skill"


def _text_mentions_skill(text: Optional[str], skill_name: str, canon_key: str) -> bool:
    if not text:
        return False
    lowered = text.lower()
    for candidate in {skill_name.lower().strip(), canon_key.lower().strip()}:
        if not candidate or len(candidate) < 2:
            continue
        pattern = r"(?<![a-z0-9])" + re.escape(candidate) + r"(?![a-z0-9])"
        if re.search(pattern, lowered):
            return True
    return False


def _run_async_safely(coro: Coroutine[Any, Any, T]) -> T:
    """Execute an async coroutine safely whether or not an event loop is already running."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


def _deterministic_learning_rec(row: Dict[str, Any]) -> LearningRecommendationItem:
    """Build practical, deterministic learning recommendation when AI is off or unavailable."""
    skill_name = row["skill_name"]
    bucket: SkillBucket = row["skill_bucket"]
    gap_cat: GapCategory = row["gap_category"]
    prio: NormalizedPriority = _priority_tier(row["priority"])
    cand_prof = row.get("candidate_proficiency") or "None"
    exp_prof = row.get("expected_proficiency") or "Unspecified"

    if gap_cat == "Needs Improvement":
        reason = (
            f"Deepen '{skill_name}' from {cand_prof} toward {exp_prof} proficiency "
            f"to meet {row['requirement_importance']} job expectations."
        )
        steps = [
            f"Review advanced patterns, performance tuning, and production best practices for {skill_name}.",
            f"Refactor or extend an existing project module using {skill_name} with automated tests.",
            f"Document measurable outcomes and architecture decisions demonstrating {exp_prof}-level use.",
        ]
        effort = "1-2 weeks"
    elif gap_cat == "Related Skill":
        reason = (
            f"Bridge adjacent experience in {row['skill_category']} to '{skill_name}' "
            f"({row['requirement_importance']} requirement)."
        )
        steps = [
            f"Map concepts from your existing {row['skill_category']} skills directly to {skill_name} idioms.",
            f"Follow the official {skill_name} quickstart and build a focused integration example.",
            f"Highlight transferable patterns on your resume alongside your new {skill_name} work.",
        ]
        effort = "1-2 weeks"
    elif bucket == "Soft Skill":
        reason = f"'{skill_name}' is expected for this role and lacks explicit resume evidence."
        steps = [
            f"Prepare 2-3 STAR-format examples demonstrating {skill_name} in team or project delivery.",
            f"Update experience and project bullet points with concrete collaboration or leadership outcomes.",
            f"Practice articulating {skill_name} scenarios clearly in mock behavioral interviews.",
        ]
        effort = "1 week"
    elif bucket == "Tools & Frameworks":
        reason = f"Hands-on experience with {skill_name} is missing for this role's stack."
        steps = [
            f"Complete the official {skill_name} getting-started tutorial and core workflow guide.",
            f"Integrate {skill_name} into a containerized or deployable sample repository.",
            f"Add clear setup docs and verification tests to showcase practical {skill_name} usage.",
        ]
        effort = "2-3 weeks"
    else:
        reason = f"'{skill_name}' is a {row['requirement_importance']} technical requirement with no resume evidence."
        steps = [
            f"Study core fundamentals and standard patterns of {skill_name}.",
            f"Solve targeted coding/design exercises focused on {skill_name}.",
            f"Build and publish a focused portfolio project demonstrating {skill_name} in production-like conditions.",
        ]
        effort = "2-4 weeks"

    practice_project = (
        f"Build a small end-to-end sample module featuring {skill_name} with README benchmarks and tests."
        if bucket != "Soft Skill"
        else f"Document a cross-functional delivery case study highlighting {skill_name} impact."
    )

    return LearningRecommendationItem(
        skill_name=skill_name,
        skill_bucket=bucket,
        gap_category=gap_cat,
        priority=prio,
        reason=reason,
        learning_steps=steps,
        practice_project=practice_project,
        estimated_effort=effort,
        source_type="deterministic",
    )


def _deterministic_overall_summary(
    jd: JobDescription,
    coverage_pct: float,
    matched_count: int,
    partial_count: int,
    missing_count: int,
    top_missing: List[str],
    top_improve: List[str],
) -> str:
    role_label = jd.job_title or "the target role"
    parts = [
        f"Candidate achieves {coverage_pct:.1f}% skill coverage for {role_label} "
        f"({matched_count} matched, {partial_count} partially matched, {missing_count} missing)."
    ]
    if top_missing:
        parts.append(f"Top missing priority skills to acquire: {', '.join(top_missing[:4])}.")
    if top_improve:
        parts.append(f"Skills to strengthen or bridge from related experience: {', '.join(top_improve[:4])}.")
    if not top_missing and not top_improve:
        parts.append("All evaluated job requirements are well supported by verified resume evidence.")
    return " ".join(parts)


class SkillGapService:
    """Deterministic + LangChain/Ollama-assisted Detailed Skill Gap Identification Engine."""

    def __init__(self, ai_analyzer: Optional[SkillGapAIAnalyzer] = None):
        self.ai_analyzer = ai_analyzer or SkillGapAIAnalyzer()

    def _resolve_job_match(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        resume: Resume,
        jd: JobDescription,
        match_result_id: Optional[str] = None,
    ) -> JobMatch:
        if match_result_id:
            try:
                parsed_match_id = uuid.UUID(str(match_result_id).strip())
            except ValueError:
                raise SkillGapPrerequisiteError([f"Invalid match_result_id format: {match_result_id}"])
            match_rec = db.execute(
                select(JobMatch).where(JobMatch.id == parsed_match_id)
            ).scalar_one_or_none()
            if not match_rec:
                raise SkillGapPrerequisiteError([f"Job match result not found: {match_result_id}"])
            if match_rec.user_id and match_rec.user_id != user_uuid:
                raise PermissionError("You do not have permission to access this job match result.")
            if match_rec.resume_id != resume.id or match_rec.job_description_id != jd.id:
                raise SkillGapPrerequisiteError(
                    ["Specified match_result_id does not belong to the given resume and job description."]
                )
            return match_rec

        match_rec = db.execute(
            select(JobMatch).where(
                JobMatch.resume_id == resume.id,
                JobMatch.job_description_id == jd.id,
            )
        ).scalar_one_or_none()
        if not match_rec:
            raise SkillGapPrerequisiteError(
                ["Feature #39 Resume-to-Job Match result (run job matching before skill gap analysis)"]
            )
        return match_rec

    def _load_job_report(self, db: Session, jd: JobDescription) -> Optional[JobDescriptionReport]:
        """Reuse Feature #38 JobDescriptionReport when persisted."""
        return db.execute(
            select(JobDescriptionReport).where(JobDescriptionReport.job_description_id == jd.id)
        ).scalar_one_or_none()

    def _build_enriched_candidate_index(
        self, r_ctx: Dict[str, Any], extra_job_skills: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Extend Feature #39's skill index with proficiency signals from
        ResumeSkill, Experience, Project, and Certification (including descriptions & soft skills).
        """
        base_index = job_matching_service._build_candidate_skill_index(r_ctx)
        by_name = base_index["by_name"]
        by_category = base_index["by_category"]

        stats: Dict[str, Dict[str, int]] = {}
        for key in by_name:
            stats[key] = {
                "occurrence_count": 1,
                "exp_months": 0,
                "exp_count": 0,
                "proj_count": 0,
                "cert_count": 0,
            }

        for sk in r_ctx["skills"]:
            canon_key, _ = _canonicalize_skill(sk.canonical_name)
            if canon_key in stats:
                stats[canon_key]["occurrence_count"] = max(
                    stats[canon_key]["occurrence_count"], sk.occurrence_count or 1
                )

        # Gather narrative text across Experience & Projects once
        exp_texts: List[Tuple[str, int, set, str]] = []
        for exp in r_ctx["experiences"]:
            months = exp.duration_months or 0
            role_label = exp.job_title or exp.company or "Experience"
            exp_tech_keys = {_canonicalize_skill(t)[0] for t in (exp.technologies or [])}
            for key in exp_tech_keys:
                if key in stats:
                    stats[key]["exp_count"] += 1
                    stats[key]["exp_months"] += months
            combined_text = " ".join(
                filter(
                    None,
                    [
                        " ".join(exp.responsibilities or []),
                        " ".join(exp.technical_contributions or []),
                        " ".join(exp.achievements or []),
                    ],
                )
            )
            exp_texts.append((role_label, months, exp_tech_keys, combined_text))
            if combined_text:
                for key, entry in list(by_name.items()):
                    if key not in exp_tech_keys and _text_mentions_skill(combined_text, entry["display"], key):
                        stats[key]["exp_count"] += 1
                        stats[key]["exp_months"] += months
                        ev = f"Experience description ({role_label}): {entry['display']}"
                        if ev not in entry["evidence"]:
                            entry["evidence"].append(ev)

        proj_texts: List[Tuple[str, set, str]] = []
        for proj in r_ctx["projects"]:
            proj_tech_keys = {_canonicalize_skill(t)[0] for t in (proj.technologies or [])}
            for key in proj_tech_keys:
                if key in stats:
                    stats[key]["proj_count"] += 1
            proj_text = " ".join(
                filter(None, [proj.short_description, proj.detailed_description])
            )
            proj_texts.append((proj.project_title, proj_tech_keys, proj_text))
            if proj_text:
                for key, entry in list(by_name.items()):
                    if key not in proj_tech_keys and _text_mentions_skill(proj_text, entry["display"], key):
                        stats[key]["proj_count"] += 1
                        ev = f"Project description ({proj.project_title}): {entry['display']}"
                        if ev not in entry["evidence"]:
                            entry["evidence"].append(ev)

        # Also check soft skills mentioned explicitly in resume experience/project text
        if extra_job_skills:
            for j_sk in extra_job_skills:
                if _classify_skill_bucket(j_sk["category"], j_sk["name"]) != "Soft Skill":
                    continue
                canon_key = j_sk["normalized_key"]
                if canon_key in by_name:
                    continue
                ev_hits: List[str] = []
                exp_hits = 0
                exp_m = 0
                proj_hits = 0
                for role_label, months, _keys, text in exp_texts:
                    if text and _text_mentions_skill(text, j_sk["name"], canon_key):
                        exp_hits += 1
                        exp_m += months
                        ev_hits.append(f"Experience ({role_label}): demonstrates {j_sk['name']}")
                for proj_title, _keys, text in proj_texts:
                    if text and _text_mentions_skill(text, j_sk["name"], canon_key):
                        proj_hits += 1
                        ev_hits.append(f"Project ({proj_title}): demonstrates {j_sk['name']}")
                if ev_hits:
                    by_name[canon_key] = {
                        "display": j_sk["name"],
                        "category": "Soft Skill",
                        "evidence": ev_hits,
                    }
                    by_category.setdefault("soft skill", [])
                    if j_sk["name"] not in by_category["soft skill"]:
                        by_category["soft skill"].append(j_sk["name"])
                    stats[canon_key] = {
                        "occurrence_count": len(ev_hits),
                        "exp_months": exp_m,
                        "exp_count": exp_hits,
                        "proj_count": proj_hits,
                        "cert_count": 0,
                    }

        for cert in r_ctx["certifications"]:
            for rel in cert.related_skills or []:
                name = rel.get("name") if isinstance(rel, dict) else str(rel)
                canon_key, _ = _canonicalize_skill(name)
                if canon_key in stats:
                    stats[canon_key]["cert_count"] += 1

        for key, entry in by_name.items():
            s = stats[key]
            entry["proficiency"] = _proficiency_from_evidence(
                occurrence_count=s["occurrence_count"],
                exp_months=s["exp_months"],
                exp_count=s["exp_count"],
                proj_count=s["proj_count"],
                cert_count=s["cert_count"],
            )
            entry["evidence_sources"] = (
                (1 if s["exp_count"] else 0)
                + (1 if s["proj_count"] else 0)
                + (1 if s["cert_count"] else 0)
                + 1
            )

        return base_index

    def _collect_job_skills_with_details(
        self,
        jd: JobDescription,
        j_ctx: Dict[str, Any],
        jd_report: Optional[JobDescriptionReport] = None,
    ) -> List[Dict[str, Any]]:
        """
        Collect deduplicated job skills (technical, tools/frameworks, soft skills)
        with required/preferred/optional importance, expected proficiency, and evidence,
        reusing Features #36, #37, and #38 outputs.
        """
        req_analysis = j_ctx["req_analysis"]
        skill_cls = j_ctx["skill_cls"]

        merged: Dict[str, Dict[str, Any]] = {}

        def _upsert_skill(
            raw_name: str,
            category: str,
            importance: str,
            expected_proficiency: str = "Unspecified",
            evidence: Optional[str] = None,
        ) -> None:
            name = (raw_name or "").strip()
            if not name:
                return
            canon_key, dict_cat = _canonicalize_skill(name)
            if not canon_key:
                return
            dict_match = skill_dictionary.lookup(name)
            display_name = dict_match[0]["name"] if dict_match else name
            resolved_cat = dict_cat or category or "Other"

            existing = merged.get(canon_key)
            if existing:
                if existing["importance"] == "Unspecified" and importance != "Unspecified":
                    existing["importance"] = importance
                if existing["expected_proficiency"] == "Unspecified" and expected_proficiency != "Unspecified":
                    existing["expected_proficiency"] = expected_proficiency
                if evidence and evidence not in existing["job_evidence"]:
                    existing["job_evidence"].append(evidence)
            else:
                merged[canon_key] = {
                    "name": display_name,
                    "normalized_key": canon_key,
                    "category": resolved_cat,
                    "importance": importance or "Unspecified",
                    "expected_proficiency": expected_proficiency or "Unspecified",
                    "job_evidence": [evidence] if evidence else [],
                }

        # 1. Feature #36: technical_skills + soft_skills
        if req_analysis:
            for item in req_analysis.technical_skills or []:
                _upsert_skill(
                    raw_name=str(item.get("name", "")),
                    category=str(item.get("category") or "Other"),
                    importance=str(item.get("importance") or "Unspecified"),
                    evidence=str(item["evidence"]) if item.get("evidence") else None,
                )
            for item in req_analysis.soft_skills or []:
                _upsert_skill(
                    raw_name=str(item.get("name", "")),
                    category=str(item.get("category") or "Soft Skill"),
                    importance=str(item.get("importance") or "Unspecified"),
                    evidence=str(item["evidence"]) if item.get("evidence") else None,
                )

        # 2. Feature #37: classified skills (Mandatory, Preferred, Optional, Unspecified)
        if skill_cls:
            for item in skill_cls.skills or []:
                cat = str(item.get("category") or "Other")
                if cat == "Domain Knowledge":
                    continue
                _upsert_skill(
                    raw_name=str(item.get("name", "")),
                    category=cat,
                    importance=str(item.get("classification") or "Unspecified"),
                    expected_proficiency=str(item.get("expected_proficiency") or "Unspecified"),
                    evidence=str(item["evidence"]) if item.get("evidence") else None,
                )

        # 3. Feature #38: JobDescriptionReport structured skill classification & buckets
        if jd_report and isinstance(jd_report.report_payload, dict):
            payload = jd_report.report_payload
            cls_section = payload.get("skill_classification") or {}
            for importance_label, key in (
                ("Mandatory", "mandatory_skills"),
                ("Preferred", "preferred_skills"),
                ("Optional", "optional_skills"),
            ):
                for item in cls_section.get(key) or []:
                    if isinstance(item, dict):
                        _upsert_skill(
                            raw_name=str(item.get("name", "")),
                            category=str(item.get("category") or "Other"),
                            importance=str(item.get("classification") or importance_label),
                            expected_proficiency=str(item.get("expected_proficiency") or "Unspecified"),
                            evidence=str(item["evidence"]) if item.get("evidence") else None,
                        )

        # 4. Fallback to JD explicit arrays if upstream extracted skills are empty
        if not merged:
            for s in jd.mandatory_skills or []:
                _upsert_skill(str(s), "Other", "Mandatory")
            for s in jd.preferred_skills or []:
                _upsert_skill(str(s), "Other", "Preferred")

        # Infer baseline expected proficiency from JD seniority/years when missing for Mandatory skills
        inferred_jd_proficiency = "Unspecified"
        min_years = None
        if req_analysis and isinstance(req_analysis.experience, dict):
            min_years = req_analysis.experience.get("minimum_years")
        if isinstance(min_years, (int, float)):
            if min_years >= 5:
                inferred_jd_proficiency = "Advanced"
            elif min_years >= 2:
                inferred_jd_proficiency = "Intermediate"

        enriched: List[Dict[str, Any]] = []
        for entry in merged.values():
            if entry["expected_proficiency"] == "Unspecified" and inferred_jd_proficiency != "Unspecified":
                if entry["importance"] == "Mandatory":
                    entry["expected_proficiency"] = inferred_jd_proficiency
            if not entry["job_evidence"]:
                entry["job_evidence"].append(
                    f"Job requirement ({entry['importance']}): {entry['name']}"
                )
            entry["skill_bucket"] = _classify_skill_bucket(entry["category"], entry["name"])
            enriched.append(entry)

        return enriched

    def _compute_input_hash(
        self,
        resume: Resume,
        jd: JobDescription,
        match_rec: JobMatch,
        jd_report: Optional[JobDescriptionReport],
        use_ai: bool,
    ) -> str:
        parts = [
            ANALYSIS_VERSION,
            str(resume.id),
            str(jd.id),
            str(match_rec.id),
            match_rec.input_hash,
            str(match_rec.version_number),
            jd_report.content_hash if jd_report else "no_report",
            "ai" if use_ai else "det",
        ]
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()

    def _to_data_schema(
        self,
        analysis: SkillGapAnalysis,
        items: List[SkillGapItem],
        resume: Optional[Resume],
        jd: Optional[JobDescription],
        cached: bool = False,
    ) -> SkillGapAnalysisData:
        summary_dict = dict(analysis.summary or {})
        item_schemas = [
            SkillGapItemSchema(
                id=str(it.id),
                skill_name=it.skill_name,
                skill_category=it.skill_category,
                skill_bucket=_classify_skill_bucket(it.skill_category, it.skill_name),
                requirement_importance=it.requirement_importance,
                candidate_proficiency=it.candidate_proficiency,
                expected_proficiency=it.expected_proficiency,
                gap_category=it.gap_category,  # type: ignore[arg-type]
                comparison_status=(
                    it.comparison_status
                    if it.comparison_status in ("Matched", "Partially Matched", "Missing")
                    else _comparison_status_from_gap(it.gap_category)
                ),  # type: ignore[arg-type]
                priority=it.priority,  # type: ignore[arg-type]
                priority_tier=_priority_tier(it.priority),
                confidence=it.confidence,
                resume_evidence=it.resume_evidence or [],
                job_evidence=it.job_evidence or [],
                gap_explanation=it.gap_explanation,
                learning_recommendation=it.learning_recommendation,
                analysis_version=it.analysis_version,
            )
            for it in items
        ]

        matched_skills = [it for it in item_schemas if it.comparison_status == "Matched"]
        partially_matched_skills = [
            it for it in item_schemas if it.comparison_status == "Partially Matched"
        ]
        missing_skills = [it for it in item_schemas if it.comparison_status == "Missing"]

        recs = [
            LearningRecommendationItem.model_validate(r)
            for r in (analysis.learning_recommendations or [])
        ]

        return SkillGapAnalysisData(
            id=str(analysis.id),
            user_id=str(analysis.user_id) if analysis.user_id else "",
            resume_id=str(analysis.resume_id),
            job_description_id=str(analysis.job_description_id),
            match_result_id=str(analysis.match_result_id),
            resume_filename=resume.original_filename if resume else None,
            job_title=jd.job_title if jd else None,
            company_name=jd.company_name if jd else None,
            skill_coverage_percentage=round(float(analysis.skill_coverage_percentage or 0.0), 1),
            summary=SkillGapSummarySchema(**summary_dict),
            items=item_schemas,
            matched_skills=matched_skills,
            partially_matched_skills=partially_matched_skills,
            missing_skills=missing_skills,
            ai_summary=analysis.ai_summary,
            learning_recommendations=recs,
            ai_metadata=analysis.ai_metadata or {},
            analysis_version=analysis.analysis_version,
            version_number=analysis.version_number,
            cached=cached,
            created_at=analysis.created_at,
            updated_at=analysis.updated_at,
        )

    def analyze_and_save(
        self,
        db: Session,
        user_uuid: uuid.UUID,
        resume: Resume,
        jd: JobDescription,
        match_result_id: Optional[str] = None,
        regenerate: bool = False,
        use_ai: bool = True,
    ) -> SkillGapAnalysisData:
        """Compute (or return cached) detailed skill gap analysis and persist to DB."""
        try:
            r_ctx = job_matching_service._load_resume_context(db, resume.id)
            j_ctx = job_matching_service._load_job_context(db, jd)
        except MatchPrerequisiteError as exc:
            raise SkillGapPrerequisiteError(exc.missing_items) from exc

        match_rec = self._resolve_job_match(
            db=db,
            user_uuid=user_uuid,
            resume=resume,
            jd=jd,
            match_result_id=match_result_id,
        )
        jd_report = self._load_job_report(db, jd)

        input_hash = self._compute_input_hash(resume, jd, match_rec, jd_report, use_ai)
        existing = db.execute(
            select(SkillGapAnalysis).where(
                SkillGapAnalysis.resume_id == resume.id,
                SkillGapAnalysis.job_description_id == jd.id,
            )
        ).scalar_one_or_none()

        if existing and not regenerate and existing.input_hash == input_hash:
            items = db.execute(
                select(SkillGapItem)
                .where(SkillGapItem.analysis_id == existing.id)
                .order_by(SkillGapItem.skill_name)
            ).scalars().all()
            return self._to_data_schema(existing, list(items), resume, jd, cached=True)

        job_skills = self._collect_job_skills_with_details(jd, j_ctx, jd_report=jd_report)
        skill_index = self._build_enriched_candidate_index(r_ctx, extra_job_skills=job_skills)
        by_name = skill_index["by_name"]
        by_category = skill_index["by_category"]
        has_any_skills = len(by_name) > 0

        # Pass 1: Deterministic matching
        evaluated: List[Dict[str, Any]] = []
        unmatched_for_ai: List[Dict[str, Any]] = []

        for j_sk in job_skills:
            name = j_sk["name"]
            canon_key = j_sk["normalized_key"]
            cat = j_sk["category"]
            bucket = j_sk["skill_bucket"]
            cat_key = cat.lower()
            importance = j_sk["importance"]
            expected_prof = j_sk["expected_proficiency"]
            job_ev = j_sk["job_evidence"]

            if not has_any_skills:
                gap_cat: GapCategory = "Not Verifiable"
                evaluated.append(
                    {
                        "skill_name": name,
                        "normalized_skill_key": canon_key,
                        "skill_category": cat,
                        "skill_bucket": bucket,
                        "requirement_importance": importance,
                        "candidate_proficiency": "Unknown",
                        "expected_proficiency": expected_prof,
                        "gap_category": gap_cat,
                        "comparison_status": _comparison_status_from_gap(gap_cat),
                        "priority": _assign_priority(importance, gap_cat),
                        "confidence": 0.35,
                        "resume_evidence": [],
                        "job_evidence": job_ev,
                        "gap_explanation": (
                            f"Insufficient extracted skill evidence in the resume to verify '{name}'."
                        ),
                    }
                )
                continue

            if canon_key in by_name:
                cand = by_name[canon_key]
                cand_prof = cand.get("proficiency", "Intermediate")
                cand_rank = _PROFICIENCY_RANK.get(cand_prof, 2)
                exp_rank = _PROFICIENCY_RANK.get(expected_prof, 0)

                if expected_prof != "Unspecified" and exp_rank > cand_rank:
                    gap_cat = "Needs Improvement"
                    conf = 0.85
                    explanation = (
                        f"Candidate demonstrates '{cand['display']}' at {cand_prof} level, "
                        f"which is below the expected {expected_prof} proficiency."
                    )
                else:
                    gap_cat = "Strong Match"
                    conf = round(min(0.98, 0.80 + 0.04 * cand.get("evidence_sources", 1)), 2)
                    explanation = (
                        f"Candidate demonstrates '{cand['display']}' ({cand_prof}) matching "
                        f"the job requirement."
                    )

                evaluated.append(
                    {
                        "skill_name": name,
                        "normalized_skill_key": canon_key,
                        "skill_category": cat,
                        "skill_bucket": bucket,
                        "requirement_importance": importance,
                        "candidate_proficiency": cand_prof,
                        "expected_proficiency": expected_prof,
                        "gap_category": gap_cat,
                        "comparison_status": _comparison_status_from_gap(gap_cat),
                        "priority": _assign_priority(importance, gap_cat),
                        "confidence": conf,
                        "resume_evidence": cand["evidence"][:4],
                        "job_evidence": job_ev,
                        "gap_explanation": explanation,
                    }
                )
                continue

            related = by_category.get(cat_key, []) if cat_key != "other" else []
            if related:
                gap_cat = "Related Skill"
                evaluated.append(
                    {
                        "skill_name": name,
                        "normalized_skill_key": canon_key,
                        "skill_category": cat,
                        "skill_bucket": bucket,
                        "requirement_importance": importance,
                        "candidate_proficiency": "None",
                        "expected_proficiency": expected_prof,
                        "gap_category": gap_cat,
                        "comparison_status": _comparison_status_from_gap(gap_cat),
                        "priority": _assign_priority(importance, gap_cat),
                        "confidence": 0.72,
                        "resume_evidence": [f"Related {cat} skill(s): {', '.join(related[:3])}"],
                        "job_evidence": job_ev,
                        "gap_explanation": (
                            f"'{name}' was not found directly, but candidate has related {cat} "
                            f"experience ({', '.join(related[:3])}) that eases transition."
                        ),
                    }
                )
                continue

            unmatched_for_ai.append(j_sk)

        # Pass 2: LangChain + ChatOllama semantic check, overall explanation & learning recommendations
        ai_output: Optional[SkillGapAIStructuredOutput] = None
        ai_status = "disabled"
        fallback_reason: Optional[str] = None

        if use_ai and job_skills:
            candidate_summary = [v["display"] for v in by_name.values()]
            priority_gaps_preview = [
                {
                    "skill_name": r["skill_name"],
                    "category": r["skill_bucket"],
                    "importance": r["requirement_importance"],
                    "gap_category": r["gap_category"],
                }
                for r in evaluated
                if r["gap_category"] != "Strong Match"
            ] + [
                {
                    "skill_name": s["name"],
                    "category": s["skill_bucket"],
                    "importance": s["importance"],
                    "gap_category": "Missing Skill",
                }
                for s in unmatched_for_ai
            ]

            prelim_total = len(job_skills)
            prelim_matched = sum(1 for r in evaluated if r["comparison_status"] == "Matched")
            prelim_partial = sum(1 for r in evaluated if r["comparison_status"] == "Partially Matched")
            prelim_cov = (
                round(((prelim_matched + 0.5 * prelim_partial) / prelim_total) * 100.0, 1)
                if prelim_total > 0
                else 0.0
            )

            try:
                ai_output = _run_async_safely(
                    self.ai_analyzer.analyze_gaps(
                        job_title=jd.job_title or "Target Role",
                        company_name=jd.company_name or "",
                        coverage_pct=prelim_cov,
                        candidate_skills=candidate_summary,
                        unmatched_skills=unmatched_for_ai,
                        priority_gaps=priority_gaps_preview,
                    )
                )
                ai_status = "success"
            except (OllamaUnavailableError, AIOutputValidationError, Exception) as exc:
                ai_status = "fallback"
                fallback_reason = str(exc)
                logger.warning("LangChain/Ollama skill gap analysis failed, using fallback: %s", exc)

        ai_eval_map: Dict[str, Any] = {}
        ai_rec_map: Dict[str, Any] = {}
        if ai_output:
            cand_lower_set = {v["display"].lower(): v["display"] for v in by_name.values()}
            for ev in ai_output.unmatched_evaluations:
                canon_key, _ = _canonicalize_skill(ev.skill)
                if not canon_key:
                    continue
                # Guard against fabricated candidate skills
                rel_skill = ev.related_skill
                if rel_skill and rel_skill.lower() not in cand_lower_set:
                    rel_skill = None
                ai_eval_map[canon_key] = {
                    "gap_category": ev.gap_category,
                    "related_skill": rel_skill,
                    "confidence": round(max(0.1, min(0.95, ev.confidence)), 2),
                    "explanation": ev.explanation,
                    "learning_recommendation": ev.learning_recommendation,
                }
            for rec in ai_output.learning_recommendations:
                canon_key, _ = _canonicalize_skill(rec.skill_name)
                if canon_key:
                    ai_rec_map[canon_key] = rec

        for j_sk in unmatched_for_ai:
            name = j_sk["name"]
            canon_key = j_sk["normalized_key"]
            cat = j_sk["category"]
            bucket = j_sk["skill_bucket"]
            importance = j_sk["importance"]
            expected_prof = j_sk["expected_proficiency"]
            job_ev = j_sk["job_evidence"]

            ai_eval = ai_eval_map.get(canon_key)
            if ai_eval and ai_eval.get("gap_category") in _VALID_GAP_CATEGORIES:
                gap_cat = ai_eval["gap_category"]
                rel_skill = ai_eval.get("related_skill")
                res_ev = [f"Semantically related resume skill: {rel_skill}"] if rel_skill else []
                conf = float(ai_eval.get("confidence", 0.70))
                explanation = ai_eval.get("explanation") or (
                    f"Semantic evaluation classified '{name}' as {gap_cat}."
                )
                cand_prof = "Intermediate" if gap_cat in ("Strong Match", "Needs Improvement") else "None"
                ai_tip = ai_eval.get("learning_recommendation")
            else:
                gap_cat = "Missing Skill"
                res_ev = []
                conf = 0.88
                cand_prof = "None"
                explanation = (
                    f"No evidence of '{name}' found in candidate's resume skills, "
                    f"experience, projects, or certifications."
                )
                ai_tip = None

            evaluated.append(
                {
                    "skill_name": name,
                    "normalized_skill_key": canon_key,
                    "skill_category": cat,
                    "skill_bucket": bucket,
                    "requirement_importance": importance,
                    "candidate_proficiency": cand_prof,
                    "expected_proficiency": expected_prof,
                    "gap_category": gap_cat,
                    "comparison_status": _comparison_status_from_gap(gap_cat),
                    "priority": _assign_priority(importance, gap_cat),
                    "confidence": conf,
                    "resume_evidence": res_ev,
                    "job_evidence": job_ev,
                    "gap_explanation": explanation,
                    "ai_learning_tip": ai_tip,
                }
            )

        # Deduplicate by normalized_skill_key before persistence
        deduped_map: Dict[str, Dict[str, Any]] = {}
        for row in evaluated:
            key = row["normalized_skill_key"]
            if key not in deduped_map:
                deduped_map[key] = row
        final_rows = list(deduped_map.values())

        # Attach practical learning recommendations per gap item + structured list
        learning_recs: List[LearningRecommendationItem] = []
        prio_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
        gap_rows_sorted = sorted(
            [r for r in final_rows if r["comparison_status"] != "Matched"],
            key=lambda r: (prio_order.get(r["priority"], 4), r["skill_name"].lower()),
        )

        rec_by_key: Dict[str, LearningRecommendationItem] = {}
        for row in gap_rows_sorted:
            key = row["normalized_skill_key"]
            ai_rec = ai_rec_map.get(key)
            if ai_rec:
                rec_item = LearningRecommendationItem(
                    skill_name=row["skill_name"],
                    skill_bucket=row["skill_bucket"],
                    gap_category=row["gap_category"],
                    priority=_priority_tier(row["priority"]),
                    reason=ai_rec.reason,
                    learning_steps=ai_rec.learning_steps[:4] or _deterministic_learning_rec(row).learning_steps,
                    practice_project=ai_rec.practice_project,
                    estimated_effort=ai_rec.estimated_effort or "2 weeks",
                    source_type="ai",
                )
            else:
                rec_item = _deterministic_learning_rec(row)
                if row.get("ai_learning_tip"):
                    rec_item.reason = str(row["ai_learning_tip"])
                    rec_item.source_type = "ai"
            rec_by_key[key] = rec_item
            learning_recs.append(rec_item)

        for row in final_rows:
            rec_item = rec_by_key.get(row["normalized_skill_key"])
            if rec_item:
                steps_str = "; ".join(rec_item.learning_steps[:2])
                row["learning_recommendation"] = f"{rec_item.reason} Next steps: {steps_str}"
            else:
                row["learning_recommendation"] = None

        matched_count = sum(1 for r in final_rows if r["comparison_status"] == "Matched")
        partially_matched_count = sum(1 for r in final_rows if r["comparison_status"] == "Partially Matched")
        missing_skills_count = sum(1 for r in final_rows if r["comparison_status"] == "Missing")
        total_req = len(final_rows)
        coverage_pct = (
            round(((matched_count + 0.5 * partially_matched_count) / total_req) * 100.0, 1)
            if total_req > 0
            else 0.0
        )

        missing_technical = [
            r["skill_name"]
            for r in final_rows
            if r["comparison_status"] == "Missing" and r["skill_bucket"] == "Technical Skill"
        ]
        missing_tools = [
            r["skill_name"]
            for r in final_rows
            if r["comparison_status"] == "Missing" and r["skill_bucket"] == "Tools & Frameworks"
        ]
        missing_soft = [
            r["skill_name"]
            for r in final_rows
            if r["comparison_status"] == "Missing" and r["skill_bucket"] == "Soft Skill"
        ]
        skills_needing_improvement = [
            r["skill_name"] for r in final_rows if r["comparison_status"] == "Partially Matched"
        ]

        summary_obj = SkillGapSummarySchema(
            total_required_skills=total_req,
            skill_coverage_percentage=coverage_pct,
            matched_count=matched_count,
            partially_matched_count=partially_matched_count,
            missing_skills_count=missing_skills_count,
            strong_match_count=sum(1 for r in final_rows if r["gap_category"] == "Strong Match"),
            needs_improvement_count=sum(1 for r in final_rows if r["gap_category"] == "Needs Improvement"),
            missing_count=sum(1 for r in final_rows if r["gap_category"] == "Missing Skill"),
            related_count=sum(1 for r in final_rows if r["gap_category"] == "Related Skill"),
            not_verifiable_count=sum(1 for r in final_rows if r["gap_category"] == "Not Verifiable"),
            critical_priority_count=sum(1 for r in final_rows if r["priority"] == "Critical"),
            high_priority_count=sum(1 for r in final_rows if r["priority"] == "High"),
            medium_priority_count=sum(1 for r in final_rows if r["priority"] == "Medium"),
            low_priority_count=sum(1 for r in final_rows if r["priority"] == "Low"),
            missing_technical_skills=missing_technical,
            missing_tools_and_frameworks=missing_tools,
            missing_soft_skills=missing_soft,
            skills_needing_improvement=skills_needing_improvement,
        )

        ai_summary = (
            ai_output.overall_explanation.strip()
            if ai_output and ai_output.overall_explanation
            else _deterministic_overall_summary(
                jd=jd,
                coverage_pct=coverage_pct,
                matched_count=matched_count,
                partial_count=partially_matched_count,
                missing_count=missing_skills_count,
                top_missing=[r["skill_name"] for r in gap_rows_sorted if r["comparison_status"] == "Missing"],
                top_improve=skills_needing_improvement,
            )
        )
        ai_metadata: Dict[str, Any] = {
            "model_used": settings.OLLAMA_MODEL,
            "ai_status": ai_status,
            "reused_feature_38_report": jd_report is not None,
            "reused_feature_39_match_id": str(match_rec.id),
        }
        if fallback_reason:
            ai_metadata["fallback_reason"] = fallback_reason[:300]

        now = datetime.now(timezone.utc)
        if existing:
            existing.user_id = user_uuid
            existing.match_result_id = match_rec.id
            existing.summary = summary_obj.model_dump()
            existing.skill_coverage_percentage = coverage_pct
            existing.ai_summary = ai_summary
            existing.learning_recommendations = [r.model_dump() for r in learning_recs]
            existing.ai_metadata = ai_metadata
            existing.analysis_version = ANALYSIS_VERSION
            existing.version_number = (existing.version_number or 1) + 1
            existing.input_hash = input_hash
            existing.updated_at = now
            analysis_rec = existing

            old_items = db.execute(
                select(SkillGapItem).where(SkillGapItem.analysis_id == existing.id)
            ).scalars().all()
            for old in old_items:
                db.delete(old)
            db.flush()
        else:
            analysis_rec = SkillGapAnalysis(
                user_id=user_uuid,
                resume_id=resume.id,
                job_description_id=jd.id,
                match_result_id=match_rec.id,
                summary=summary_obj.model_dump(),
                skill_coverage_percentage=coverage_pct,
                ai_summary=ai_summary,
                learning_recommendations=[r.model_dump() for r in learning_recs],
                ai_metadata=ai_metadata,
                analysis_version=ANALYSIS_VERSION,
                version_number=1,
                input_hash=input_hash,
            )
            db.add(analysis_rec)
            db.flush()

        item_records: List[SkillGapItem] = []
        for row in final_rows:
            item_rec = SkillGapItem(
                analysis_id=analysis_rec.id,
                user_id=user_uuid,
                resume_id=resume.id,
                job_description_id=jd.id,
                match_result_id=match_rec.id,
                skill_name=row["skill_name"],
                normalized_skill_key=row["normalized_skill_key"],
                skill_category=row["skill_category"],
                requirement_importance=row["requirement_importance"],
                candidate_proficiency=row["candidate_proficiency"],
                expected_proficiency=row["expected_proficiency"],
                gap_category=row["gap_category"],
                comparison_status=row["comparison_status"],
                priority=row["priority"],
                confidence=row["confidence"],
                resume_evidence=row["resume_evidence"],
                job_evidence=row["job_evidence"],
                gap_explanation=row["gap_explanation"],
                learning_recommendation=row.get("learning_recommendation"),
                analysis_version=ANALYSIS_VERSION,
            )
            db.add(item_rec)
            item_records.append(item_rec)

        db.commit()
        db.refresh(analysis_rec)
        for it in item_records:
            db.refresh(it)

        item_records.sort(key=lambda x: x.skill_name.lower())
        return self._to_data_schema(analysis_rec, item_records, resume, jd, cached=False)

    def get_by_id(
        self, db: Session, analysis_id: uuid.UUID, user_uuid: uuid.UUID
    ) -> Optional[SkillGapAnalysisData]:
        rec = db.execute(
            select(SkillGapAnalysis).where(SkillGapAnalysis.id == analysis_id)
        ).scalar_one_or_none()
        if not rec:
            return None
        if rec.user_id and rec.user_id != user_uuid:
            raise PermissionError("You do not have permission to access this skill gap analysis.")
        items = db.execute(
            select(SkillGapItem)
            .where(SkillGapItem.analysis_id == rec.id)
            .order_by(SkillGapItem.skill_name)
        ).scalars().all()
        resume = db.execute(select(Resume).where(Resume.id == rec.resume_id)).scalar_one_or_none()
        jd = db.execute(select(JobDescription).where(JobDescription.id == rec.job_description_id)).scalar_one_or_none()
        return self._to_data_schema(rec, list(items), resume, jd, cached=True)

    def get_by_job_id(
        self,
        db: Session,
        job_id: uuid.UUID,
        user_uuid: uuid.UUID,
        resume_id: Optional[uuid.UUID] = None,
    ) -> Optional[SkillGapAnalysisData]:
        query = (
            select(SkillGapAnalysis)
            .where(
                SkillGapAnalysis.job_description_id == job_id,
                SkillGapAnalysis.user_id == user_uuid,
            )
            .order_by(SkillGapAnalysis.updated_at.desc())
        )
        if resume_id:
            query = query.where(SkillGapAnalysis.resume_id == resume_id)
        rec = db.execute(query).scalars().first()
        if not rec:
            return None
        items = db.execute(
            select(SkillGapItem)
            .where(SkillGapItem.analysis_id == rec.id)
            .order_by(SkillGapItem.skill_name)
        ).scalars().all()
        resume = db.execute(select(Resume).where(Resume.id == rec.resume_id)).scalar_one_or_none()
        jd = db.execute(select(JobDescription).where(JobDescription.id == rec.job_description_id)).scalar_one_or_none()
        return self._to_data_schema(rec, list(items), resume, jd, cached=True)

    def regenerate_by_id(
        self,
        db: Session,
        analysis_id: uuid.UUID,
        user_uuid: uuid.UUID,
        use_ai: bool = True,
    ) -> Optional[SkillGapAnalysisData]:
        rec = db.execute(
            select(SkillGapAnalysis).where(SkillGapAnalysis.id == analysis_id)
        ).scalar_one_or_none()
        if not rec:
            return None
        if rec.user_id and rec.user_id != user_uuid:
            raise PermissionError("You do not have permission to regenerate this skill gap analysis.")
        resume = db.execute(select(Resume).where(Resume.id == rec.resume_id)).scalar_one_or_none()
        jd = db.execute(select(JobDescription).where(JobDescription.id == rec.job_description_id)).scalar_one_or_none()
        if not resume or not jd:
            raise SkillGapPrerequisiteError(["Associated resume or job description no longer exists."])
        return self.analyze_and_save(
            db=db,
            user_uuid=user_uuid,
            resume=resume,
            jd=jd,
            match_result_id=str(rec.match_result_id),
            regenerate=True,
            use_ai=use_ai,
        )


skill_gap_service = SkillGapService()
