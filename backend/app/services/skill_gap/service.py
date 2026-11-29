"""
Detailed Skill Gap Identification Service
Phase 7 | Feature 40: Evidence-backed skill gap analysis reusing Feature #39 JobMatch,
structured resume data, and structured job requirements, with optional Ollama semantic fallback.
"""

import asyncio
import hashlib
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.job_description import JobDescription
from app.models.job_match import JobMatch
from app.models.resume import Resume
from app.models.skill_gap import SkillGapAnalysis, SkillGapItem
from app.schemas.skill_gap import (
    GapCategory,
    PriorityLevel,
    SkillGapAnalysisData,
    SkillGapItemSchema,
    SkillGapSummarySchema,
)
from app.services.job_matching.service import (
    MatchPrerequisiteError,
    _canonicalize_skill,
    job_matching_service,
)
from app.services.skills.dictionary import skill_dictionary
from app.services.ollama_client import post_ollama_chat

logger = logging.getLogger(__name__)

ANALYSIS_VERSION = "1.0.0"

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
    Kept separate from confidence.
    """
    imp = (importance or "Unspecified").strip()
    if imp == "Mandatory":
        if gap_category in ("Missing Skill", "Not Verifiable"):
            return "Critical"
        return "High" if gap_category in ("Needs Improvement", "Related Skill") else "Critical"
    if imp == "Preferred":
        if gap_category == "Missing Skill":
            return "High"
        return "Medium"
    return "Low"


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


class SkillGapService:
    """Deterministic + Ollama-assisted Detailed Skill Gap Identification Engine."""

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

    def _build_enriched_candidate_index(self, r_ctx: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extend Feature #39's skill index with proficiency signals from
        ResumeSkill, Experience, Project, and Certification (including descriptions).
        """
        base_index = job_matching_service._build_candidate_skill_index(r_ctx)
        by_name = base_index["by_name"]

        # Track per-skill evidence counts & months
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

        for exp in r_ctx["experiences"]:
            months = exp.duration_months or 0
            role_label = exp.job_title or exp.company or "Experience"
            exp_tech_keys = {_canonicalize_skill(t)[0] for t in (exp.technologies or [])}
            for key in exp_tech_keys:
                if key in stats:
                    stats[key]["exp_count"] += 1
                    stats[key]["exp_months"] += months

            # Also check responsibilities/technical_contributions/achievements for skills not listed in technologies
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
            if combined_text:
                for key, entry in list(by_name.items()):
                    if key not in exp_tech_keys and _text_mentions_skill(combined_text, entry["display"], key):
                        stats[key]["exp_count"] += 1
                        stats[key]["exp_months"] += months
                        ev = f"Experience description ({role_label}): {entry['display']}"
                        if ev not in entry["evidence"]:
                            entry["evidence"].append(ev)

        for proj in r_ctx["projects"]:
            proj_tech_keys = {_canonicalize_skill(t)[0] for t in (proj.technologies or [])}
            for key in proj_tech_keys:
                if key in stats:
                    stats[key]["proj_count"] += 1
            proj_text = " ".join(
                filter(None, [proj.short_description, proj.detailed_description])
            )
            if proj_text:
                for key, entry in list(by_name.items()):
                    if key not in proj_tech_keys and _text_mentions_skill(proj_text, entry["display"], key):
                        stats[key]["proj_count"] += 1
                        ev = f"Project description ({proj.project_title}): {entry['display']}"
                        if ev not in entry["evidence"]:
                            entry["evidence"].append(ev)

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
        self, jd: JobDescription, j_ctx: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Collect deduplicated required job skills with expected proficiency and job evidence,
        reusing Feature #36 and #37 outputs.
        """
        base_skills = job_matching_service._collect_job_technical_skills(jd, j_ctx)
        req_analysis = j_ctx["req_analysis"]
        skill_cls = j_ctx["skill_cls"]

        # Build lookup maps for evidence and expected proficiency
        cls_map: Dict[str, Dict[str, Any]] = {}
        if skill_cls:
            for item in skill_cls.skills or []:
                canon_key, _ = _canonicalize_skill(str(item.get("name", "")))
                if canon_key:
                    cls_map[canon_key] = item

        req_map: Dict[str, Dict[str, Any]] = {}
        if req_analysis:
            for item in req_analysis.technical_skills or []:
                canon_key, _ = _canonicalize_skill(str(item.get("name", "")))
                if canon_key:
                    req_map[canon_key] = item

        # Infer baseline expected proficiency from JD seniority/years if not explicitly stated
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
        seen_keys = set()
        for sk in base_skills:
            name = sk["name"]
            canon_key, dict_cat = _canonicalize_skill(name)
            if not canon_key or canon_key in seen_keys:
                continue
            seen_keys.add(canon_key)

            dict_match = skill_dictionary.lookup(name)
            display_name = dict_match[0]["name"] if dict_match else name

            cls_item = cls_map.get(canon_key, {})
            req_item = req_map.get(canon_key, {})

            expected_prof = cls_item.get("expected_proficiency") or "Unspecified"
            if expected_prof == "Unspecified" and inferred_jd_proficiency != "Unspecified":
                if sk.get("importance") == "Mandatory":
                    expected_prof = inferred_jd_proficiency

            job_ev: List[str] = []
            if cls_item.get("evidence"):
                job_ev.append(str(cls_item["evidence"]))
            if req_item.get("evidence") and str(req_item["evidence"]) not in job_ev:
                job_ev.append(str(req_item["evidence"]))
            if not job_ev:
                job_ev.append(
                    f"Job requirement ({sk.get('importance', 'Unspecified')}): {name}"
                )

            enriched.append(
                {
                    "name": display_name,
                    "normalized_key": canon_key,
                    "category": dict_cat or sk.get("category") or "Other",
                    "importance": sk.get("importance") or "Unspecified",
                    "expected_proficiency": expected_prof,
                    "job_evidence": job_ev,
                }
            )
        return enriched

    async def _semantic_interpret_unmatched(
        self,
        unmatched_skills: List[Dict[str, Any]],
        candidate_skills_summary: List[str],
    ) -> Dict[str, Dict[str, Any]]:
        """
        Use local Ollama only for skills that could not be matched deterministically.
        Returns a mapping of normalized_key -> {gap_category, explanation, related_skill, confidence}.
        Gracefully returns {} on Ollama unavailability or invalid/incomplete JSON output.
        """
        if not unmatched_skills or not candidate_skills_summary:
            return {}

        prompt_payload = {
            "candidate_skills": candidate_skills_summary[:40],
            "unmatched_job_skills": [
                {"skill": s["name"], "category": s["category"], "importance": s["importance"]}
                for s in unmatched_skills[:15]
            ],
        }
        system_msg = (
            "You are a technical skill gap analyzer. Compare unmatched job skills against "
            "candidate skills. Return ONLY valid JSON with key 'evaluations' containing a list of objects: "
            '{"skill": str, "gap_category": "Strong Match"|"Needs Improvement"|"Related Skill"|"Missing Skill", '
            '"related_skill": str|null, "confidence": float_0_to_1, "explanation": str}. '
            "Do not invent skills not in candidate_skills."
        )
        payload = {
            "model": settings.OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": json.dumps(prompt_payload, ensure_ascii=False)},
            ],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.0},
        }
        try:
            resp = await post_ollama_chat(
                base_url=settings.OLLAMA_BASE_URL,
                payload=payload,
                timeout=max(settings.OLLAMA_TIMEOUT_SECONDS, 15.0),
            )
            if resp.status_code != 200:
                return {}
            body = resp.json()
            content = body.get("message", {}).get("content", "")
            parsed = json.loads(content)
            evaluations = parsed.get("evaluations")
            if not isinstance(evaluations, list):
                return {}

            results: Dict[str, Dict[str, Any]] = {}
            for ev in evaluations:
                if not isinstance(ev, dict):
                    continue
                skill_name = str(ev.get("skill") or "").strip()
                gap_cat = str(ev.get("gap_category") or "").strip()
                if not skill_name or gap_cat not in _VALID_GAP_CATEGORIES:
                    continue
                canon_key, _ = _canonicalize_skill(skill_name)
                try:
                    conf = float(ev.get("confidence", 0.7))
                except (TypeError, ValueError):
                    conf = 0.7
                conf = max(0.1, min(0.95, conf))
                results[canon_key] = {
                    "gap_category": gap_cat,
                    "related_skill": ev.get("related_skill"),
                    "confidence": round(conf, 2),
                    "explanation": str(ev.get("explanation") or "").strip(),
                }
            return results
        except Exception as exc:
            logger.warning("Ollama semantic skill gap fallback skipped: %s", exc)
            return {}

    def _run_semantic_sync(
        self,
        unmatched_skills: List[Dict[str, Any]],
        candidate_skills_summary: List[str],
    ) -> Dict[str, Dict[str, Any]]:
        if not unmatched_skills or not candidate_skills_summary:
            return {}
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            # Avoid nested event loop issues in async callers
            return {}
        return asyncio.run(
            self._semantic_interpret_unmatched(unmatched_skills, candidate_skills_summary)
        )

    def _compute_input_hash(
        self,
        resume: Resume,
        jd: JobDescription,
        match_rec: JobMatch,
        use_ai: bool,
    ) -> str:
        parts = [
            ANALYSIS_VERSION,
            str(resume.id),
            str(jd.id),
            str(match_rec.id),
            match_rec.input_hash,
            str(match_rec.version_number),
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
        summary_dict = analysis.summary or {}
        return SkillGapAnalysisData(
            id=str(analysis.id),
            user_id=str(analysis.user_id) if analysis.user_id else "",
            resume_id=str(analysis.resume_id),
            job_description_id=str(analysis.job_description_id),
            match_result_id=str(analysis.match_result_id),
            resume_filename=resume.original_filename if resume else None,
            job_title=jd.job_title if jd else None,
            company_name=jd.company_name if jd else None,
            summary=SkillGapSummarySchema(**summary_dict),
            items=[
                SkillGapItemSchema(
                    id=str(it.id),
                    skill_name=it.skill_name,
                    skill_category=it.skill_category,
                    requirement_importance=it.requirement_importance,
                    candidate_proficiency=it.candidate_proficiency,
                    expected_proficiency=it.expected_proficiency,
                    gap_category=it.gap_category,  # type: ignore[arg-type]
                    priority=it.priority,  # type: ignore[arg-type]
                    confidence=it.confidence,
                    resume_evidence=it.resume_evidence or [],
                    job_evidence=it.job_evidence or [],
                    gap_explanation=it.gap_explanation,
                    analysis_version=it.analysis_version,
                )
                for it in items
            ],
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

        input_hash = self._compute_input_hash(resume, jd, match_rec, use_ai)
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

        skill_index = self._build_enriched_candidate_index(r_ctx)
        by_name = skill_index["by_name"]
        by_category = skill_index["by_category"]
        has_any_skills = len(by_name) > 0

        job_skills = self._collect_job_skills_with_details(jd, j_ctx)

        # Deterministic pass first
        evaluated: List[Dict[str, Any]] = []
        unmatched_for_ai: List[Dict[str, Any]] = []

        for j_sk in job_skills:
            name = j_sk["name"]
            canon_key = j_sk["normalized_key"]
            cat = j_sk["category"]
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
                        "requirement_importance": importance,
                        "candidate_proficiency": "Unknown",
                        "expected_proficiency": expected_prof,
                        "gap_category": gap_cat,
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
                        "requirement_importance": importance,
                        "candidate_proficiency": cand_prof,
                        "expected_proficiency": expected_prof,
                        "gap_category": gap_cat,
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
                        "requirement_importance": importance,
                        "candidate_proficiency": "None",
                        "expected_proficiency": expected_prof,
                        "gap_category": gap_cat,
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

            # Candidate for semantic AI check or Missing Skill
            unmatched_for_ai.append(j_sk)

        # Optional Ollama semantic interpretation for remaining unmatched skills
        ai_results: Dict[str, Dict[str, Any]] = {}
        if use_ai and unmatched_for_ai and has_any_skills:
            candidate_summary = [v["display"] for v in by_name.values()]
            ai_results = self._run_semantic_sync(unmatched_for_ai, candidate_summary)

        for j_sk in unmatched_for_ai:
            name = j_sk["name"]
            canon_key = j_sk["normalized_key"]
            cat = j_sk["category"]
            importance = j_sk["importance"]
            expected_prof = j_sk["expected_proficiency"]
            job_ev = j_sk["job_evidence"]

            ai_eval = ai_results.get(canon_key)
            if ai_eval and ai_eval.get("gap_category") in _VALID_GAP_CATEGORIES:
                gap_cat = ai_eval["gap_category"]  # type: ignore[assignment]
                rel_skill = ai_eval.get("related_skill")
                res_ev = [f"Semantically related resume skill: {rel_skill}"] if rel_skill else []
                conf = float(ai_eval.get("confidence", 0.70))
                explanation = ai_eval.get("explanation") or (
                    f"Semantic evaluation classified '{name}' as {gap_cat}."
                )
                cand_prof = "Intermediate" if gap_cat in ("Strong Match", "Needs Improvement") else "None"
            else:
                gap_cat = "Missing Skill"
                res_ev = []
                conf = 0.88
                cand_prof = "None"
                explanation = (
                    f"No evidence of '{name}' found in candidate's resume skills, "
                    f"experience, projects, or certifications."
                )

            evaluated.append(
                {
                    "skill_name": name,
                    "normalized_skill_key": canon_key,
                    "skill_category": cat,
                    "requirement_importance": importance,
                    "candidate_proficiency": cand_prof,
                    "expected_proficiency": expected_prof,
                    "gap_category": gap_cat,
                    "priority": _assign_priority(importance, gap_cat),
                    "confidence": conf,
                    "resume_evidence": res_ev,
                    "job_evidence": job_ev,
                    "gap_explanation": explanation,
                }
            )

        # Deduplicate by normalized_skill_key before persistence
        deduped_map: Dict[str, Dict[str, Any]] = {}
        for row in evaluated:
            key = row["normalized_skill_key"]
            if key not in deduped_map:
                deduped_map[key] = row
        final_rows = list(deduped_map.values())

        summary_obj = SkillGapSummarySchema(
            total_required_skills=len(final_rows),
            strong_match_count=sum(1 for r in final_rows if r["gap_category"] == "Strong Match"),
            needs_improvement_count=sum(1 for r in final_rows if r["gap_category"] == "Needs Improvement"),
            missing_count=sum(1 for r in final_rows if r["gap_category"] == "Missing Skill"),
            related_count=sum(1 for r in final_rows if r["gap_category"] == "Related Skill"),
            not_verifiable_count=sum(1 for r in final_rows if r["gap_category"] == "Not Verifiable"),
            critical_priority_count=sum(1 for r in final_rows if r["priority"] == "Critical"),
            high_priority_count=sum(1 for r in final_rows if r["priority"] == "High"),
            medium_priority_count=sum(1 for r in final_rows if r["priority"] == "Medium"),
            low_priority_count=sum(1 for r in final_rows if r["priority"] == "Low"),
        )

        now = datetime.now(timezone.utc)
        if existing:
            existing.user_id = user_uuid
            existing.match_result_id = match_rec.id
            existing.summary = summary_obj.model_dump()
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
                priority=row["priority"],
                confidence=row["confidence"],
                resume_evidence=row["resume_evidence"],
                job_evidence=row["job_evidence"],
                gap_explanation=row["gap_explanation"],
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
