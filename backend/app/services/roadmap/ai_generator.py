"""
AI-Powered Personalized Learning Roadmap Generator using LangChain & ChatOllama
Phase 7 | Feature 41: Personalized Skill Development Roadmap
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
from app.schemas.roadmap import AIRoadmapStructuredOutput
from app.services.ollama_client import get_ollama_semaphore
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

SYSTEM_ROADMAP_PROMPT = """You are a senior Technical Career Architect & Curriculum Designer.
Create a realistic, personalized skill development roadmap for a candidate targeting a specific role.

CRITICAL RULES:
1. Target ONLY skills listed in `gap_skills` (Missing and Partially Matched skills). NEVER include or recommend skills listed in `mastered_skills`.
2. Respect the candidate's `current_skill_level` ({current_skill_level}):
   - beginner: start with fundamentals, guided setup, and foundational exercises before architecture/deployment.
   - intermediate: skip trivial syntax basics; focus on idiomatic patterns, integration, testing, and production trade-offs.
   - advanced: focus on deep internals, scalability, performance tuning, security, and production-grade system design.
3. Tailor activities to `preferred_learning_method` ({preferred_learning_method}), `daily_hours` ({daily_hours}h/day), and `total_duration_weeks` ({total_duration_weeks} weeks).
4. Order `skills_sequence` logically: foundational & high-priority mandatory gaps first, then tools/frameworks, then supporting skills.
5. Produce `weekly_plans` covering weeks 1 through {total_duration_weeks}:
   - Each week must include `theme`, `focus_skills`, `learning_objectives`, `tasks` (mix of `daily_task` and `practical_exercise`), and a concrete `mini_project_title` + `mini_project_description`.
6. Include one realistic `final_portfolio_project` combining the learned gap skills for the target role.
7. Do NOT invent or include external URLs; resource links are attached separately from verified documentation.

Return strictly valid JSON matching the structured output schema."""

USER_ROADMAP_TEMPLATE = """Generate a personalized learning roadmap:

Target Role: {job_title} at {company_name}
Career Goal: {career_goal}
Current Skill Level: {current_skill_level}
Preferred Learning Method: {preferred_learning_method}
Daily Hours Available: {daily_hours}
Total Duration Weeks: {total_duration_weeks}

=== ALREADY MASTERED SKILLS (DO NOT RECOMMEND) ===
{mastered_skills_json}

=== IDENTIFIED SKILL GAPS TO LEARN (PRIORITIZED) ===
{gap_skills_json}
"""


class RoadmapAIGenerator:
    """LangChain + ChatOllama structured roadmap generator."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.timeout = timeout or max(settings.OLLAMA_TIMEOUT_SECONDS, 45.0)

        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_ROADMAP_PROMPT),
            ("user", USER_ROADMAP_TEMPLATE),
        ])

    def _get_llm(self) -> ChatOllama:
        return ChatOllama(
            base_url=self.base_url,
            model=self.model,
            temperature=0.1,
            timeout=self.timeout,
        )

    async def generate_roadmap(
        self,
        job_title: str,
        company_name: str,
        career_goal: str,
        current_skill_level: str,
        preferred_learning_method: str,
        daily_hours: float,
        total_duration_weeks: int,
        mastered_skills: List[str],
        gap_skills: List[Dict[str, Any]],
    ) -> AIRoadmapStructuredOutput:
        """
        Invoke configured local Ollama model via LangChain structured output.
        Raises OllamaUnavailableError on connection/timeout failures.
        Raises AIOutputValidationError on invalid structured responses.
        """
        formatted_prompt = self.prompt.format_messages(
            job_title=job_title or "Target Role",
            company_name=company_name or "Target Company",
            career_goal=career_goal,
            current_skill_level=current_skill_level,
            preferred_learning_method=preferred_learning_method,
            daily_hours=daily_hours,
            total_duration_weeks=total_duration_weeks,
            mastered_skills_json=json.dumps(mastered_skills[:40], ensure_ascii=False),
            gap_skills_json=json.dumps(gap_skills[:20], ensure_ascii=False),
        )

        llm = self._get_llm()
        structured_llm = llm.with_structured_output(AIRoadmapStructuredOutput)

        try:
            logger.info("Invoking ChatOllama (%s) for personalized roadmap", self.model)
            start = time.time()
            semaphore = get_ollama_semaphore()
            async with semaphore:
                result = await structured_llm.ainvoke(formatted_prompt)
            logger.info("Roadmap AI generation completed in %.2fs", time.time() - start)

            if result is None:
                raise AIOutputValidationError("Model returned an empty response.")
            if isinstance(result, AIRoadmapStructuredOutput):
                return result
            if isinstance(result, str):
                return AIRoadmapStructuredOutput.model_validate(json.loads(result))
            return AIRoadmapStructuredOutput.model_validate(result)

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
                f"Invalid structured roadmap output from Ollama model '{self.model}': {exc}"
            ) from exc
        except AIOutputValidationError:
            raise
        except Exception as exc:
            err_msg = str(exc).lower()
            if "connect" in err_msg or "timeout" in err_msg or "refused" in err_msg:
                raise OllamaUnavailableError(f"Ollama connection failure: {exc}") from exc
            raise AIOutputValidationError(f"Unexpected AI roadmap failure: {exc}") from exc
