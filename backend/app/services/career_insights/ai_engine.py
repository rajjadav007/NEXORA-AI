"""
LangChain + ChatOllama AI Career Insights Engine
Phase 7 | Feature 48: AI Career Insights & Personalized Career Recommendations
"""

import json
import logging
import time
from typing import Any, Optional

import httpx
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.career_insight import CareerInsightsAIStructuredOutput
from app.services.ollama_client import get_ollama_semaphore
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)


SYSTEM_CAREER_INSIGHTS_PROMPT = """You are an expert AI Career Strategist for Nexora AI.
Your task is to generate personalized, evidence-based career insights and recommendations from the candidate's real database profile.

STRICT RULES:
1. Base EVERY insight strictly on the provided candidate data, deterministic readiness breakdown, career path matches, and database job market observations.
2. NEVER invent fake readiness scores, fake salary numbers, fake hiring trends, or fake credentials.
3. For every personalized insight item, include a clear `why_relevant` explaining the exact connection to the candidate's skills, projects, assessments, interviews, or target goal.
4. Clearly separate AI-generated market suggestions from factual database observations.
5. Return strictly valid JSON matching the required structured schema."""


USER_CAREER_INSIGHTS_TEMPLATE = """=== CANDIDATE CONTEXT SUMMARY ===
{candidate_summary}

=== DETERMINISTIC READINESS BREAKDOWN ===
{readiness_summary}

=== TOP MATCHED CAREER PATHS ===
{career_paths_summary}

=== DATABASE JOB MARKET OBSERVATIONS ===
{market_summary}

=== TARGET ROLE / CAREER GOAL ===
{goal_summary}

Generate structured personalized insights, role-specific project/learning enhancements, and practical AI market suggestions."""


class CareerInsightsAIEngine:
    """LangChain + ChatOllama integration for Feature #48 Career Intelligence."""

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
            ("system", SYSTEM_CAREER_INSIGHTS_PROMPT),
            ("user", USER_CAREER_INSIGHTS_TEMPLATE),
        ])

    def _get_llm(self, temperature: float = 0.2) -> ChatOllama:
        return ChatOllama(
            base_url=self.base_url,
            model=self.model,
            temperature=temperature,
            timeout=self.timeout,
        )

    async def _invoke_structured(self, structured_llm: Any, messages: Any, schema_cls: Any) -> Any:
        try:
            semaphore = get_ollama_semaphore()
            async with semaphore:
                result = await structured_llm.ainvoke(messages)
            if result is None:
                raise AIOutputValidationError("Local Ollama returned an empty response.")
            if isinstance(result, schema_cls):
                return result
            if isinstance(result, str):
                return schema_cls.model_validate(json.loads(result))
            return schema_cls.model_validate(result)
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
            raise AIOutputValidationError(f"Unexpected AI career insights failure: {exc}") from exc

    async def generate_insights(
        self,
        candidate_summary: str,
        readiness_summary: str,
        career_paths_summary: str,
        market_summary: str,
        goal_summary: str,
    ) -> CareerInsightsAIStructuredOutput:
        started = time.perf_counter()
        llm = self._get_llm(temperature=0.2)
        structured_llm = llm.with_structured_output(CareerInsightsAIStructuredOutput)
        messages = self.prompt.format_messages(
            candidate_summary=candidate_summary,
            readiness_summary=readiness_summary,
            career_paths_summary=career_paths_summary,
            market_summary=market_summary,
            goal_summary=goal_summary,
        )
        result = await self._invoke_structured(
            structured_llm, messages, CareerInsightsAIStructuredOutput
        )
        logger.info(
            "Career insights AI generation completed in %.2fs using model=%s",
            time.perf_counter() - started,
            self.model,
        )
        return result
