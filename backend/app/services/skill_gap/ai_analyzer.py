"""
AI-Powered Skill Gap Explanation & Learning Recommendation Engine
Phase 7 | Feature 40: Uses existing LangChain + ChatOllama local model integration
with graceful deterministic fallback when Ollama is unavailable or output is invalid.
"""

import json
import logging
import time
from typing import Any, Dict, List, Optional

import httpx
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.skill_gap import SkillGapAIStructuredOutput
from app.services.ollama_client import get_ollama_semaphore
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

SYSTEM_SKILL_GAP_PROMPT = """You are a senior Technical Career Coach & Skill Gap Analyst.
Given a candidate's verified resume skills, unmatched job skills, and identified skill gaps for a target role:
1. Write a concise, grounded `overall_explanation` (2-4 sentences) summarizing the candidate's readiness and key skill gaps.
2. For each skill in `unmatched_job_skills`, check if any skill in `candidate_skills` is semantically equivalent or closely transferable:
   - Use ONLY skills actually present in `candidate_skills` (NEVER invent resume skills).
   - Assign `gap_category` as one of: "Strong Match", "Needs Improvement", "Related Skill", "Missing Skill".
   - Provide a clear `explanation` and a short practical `learning_recommendation`.
3. For the highest-priority gaps in `priority_gaps`, provide practical `learning_recommendations`:
   - `skill_name`: exact skill name from `priority_gaps`
   - `reason`: why this skill matters for the target role
   - `learning_steps`: 2-3 concrete, practical steps (official docs, hands-on exercises, building blocks)
   - `practice_project`: one realistic mini-project to build portfolio evidence
   - `estimated_effort`: realistic timeframe (e.g., "1-2 weeks", "3-4 weeks")

Return strictly valid JSON matching the structured output schema."""

USER_SKILL_GAP_TEMPLATE = """Analyze the skill gaps for this target role:

Job Title: {job_title}
Company: {company_name}
Skill Coverage: {coverage_pct}%

=== CANDIDATE VERIFIED SKILLS ===
{candidate_skills_json}

=== UNMATCHED JOB SKILLS TO SEMANTICALLY CHECK ===
{unmatched_skills_json}

=== PRIORITY SKILL GAPS & PARTIAL MATCHES ===
{priority_gaps_json}
"""


class SkillGapAIAnalyzer:
    """LangChain + ChatOllama analyzer for semantic matching, gap explanations, and learning plans."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.timeout = timeout or max(settings.OLLAMA_TIMEOUT_SECONDS, 30.0)

        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_SKILL_GAP_PROMPT),
            ("user", USER_SKILL_GAP_TEMPLATE),
        ])

    def _get_llm(self) -> ChatOllama:
        return ChatOllama(
            base_url=self.base_url,
            model=self.model,
            temperature=0.0,
            timeout=self.timeout,
        )

    async def analyze_gaps(
        self,
        job_title: str,
        company_name: str,
        coverage_pct: float,
        candidate_skills: List[str],
        unmatched_skills: List[Dict[str, Any]],
        priority_gaps: List[Dict[str, Any]],
    ) -> SkillGapAIStructuredOutput:
        """
        Invoke configured local Ollama model via LangChain structured output.
        Raises OllamaUnavailableError on connection/timeout issues.
        Raises AIOutputValidationError on malformed or invalid model responses.
        """
        formatted_prompt = self.prompt.format_messages(
            job_title=job_title or "Target Role",
            company_name=company_name or "Target Company",
            coverage_pct=round(coverage_pct, 1),
            candidate_skills_json=json.dumps(candidate_skills[:40], ensure_ascii=False),
            unmatched_skills_json=json.dumps(
                [
                    {
                        "skill": s["name"],
                        "category": s["category"],
                        "importance": s["importance"],
                    }
                    for s in unmatched_skills[:15]
                ],
                ensure_ascii=False,
            ),
            priority_gaps_json=json.dumps(priority_gaps[:12], ensure_ascii=False),
        )

        llm = self._get_llm()
        structured_llm = llm.with_structured_output(SkillGapAIStructuredOutput)

        try:
            logger.info("Invoking ChatOllama (%s) for skill gap analysis", self.model)
            start = time.time()
            semaphore = get_ollama_semaphore()
            async with semaphore:
                result = await structured_llm.ainvoke(formatted_prompt)
            logger.info("Skill gap AI analysis completed in %.2fs", time.time() - start)

            if result is None:
                raise AIOutputValidationError("Model returned an empty response.")
            if isinstance(result, SkillGapAIStructuredOutput):
                return result
            if isinstance(result, str):
                return SkillGapAIStructuredOutput.model_validate(json.loads(result))
            return SkillGapAIStructuredOutput.model_validate(result)

        except (
            httpx.ConnectError,
            httpx.ConnectTimeout,
            httpx.ReadTimeout,
            httpx.TimeoutException,
            ConnectionError,
            TimeoutError,
            OSError,
        ) as exc:
            raise OllamaUnavailableError(
                f"Local Ollama service unavailable at {self.base_url}: {exc}"
            ) from exc
        except (ValidationError, json.JSONDecodeError, ValueError, TypeError) as exc:
            raise AIOutputValidationError(
                f"Invalid structured output from Ollama model '{self.model}': {exc}"
            ) from exc
        except AIOutputValidationError:
            raise
        except Exception as exc:
            err_msg = str(exc).lower()
            if "connect" in err_msg or "timeout" in err_msg or "refused" in err_msg:
                raise OllamaUnavailableError(f"Ollama connection failure: {exc}") from exc
            raise AIOutputValidationError(f"Unexpected AI evaluation failure: {exc}") from exc
