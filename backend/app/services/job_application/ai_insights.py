"""
LangChain + ChatOllama AI Application Insights Engine
Phase 7 | Feature 46: AI-Powered Job Application Tracking & Management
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
from app.schemas.job_application import AIApplicationInsightsOutput
from app.services.ollama_client import get_ollama_semaphore
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

SYSTEM_INSIGHTS_PROMPT = """You are an expert AI Career Strategist analyzing a candidate's real job application pipeline.

RULES:
1. Base EVERY insight strictly on the real database statistics, applications, reminders, skill gaps, and mock interview data provided below.
2. NEVER invent fake statistics, companies, or interviews.
3. Highlight specific applications needing follow-up, concrete preparation actions, skill gap reminders, and mock interview recommendations.
4. Keep each bullet concise and actionable.

Return strictly valid JSON matching the structured output schema."""

USER_INSIGHTS_TEMPLATE = """=== REAL APPLICATION METRICS ===
{metrics_summary}

=== APPLICATIONS PIPELINE ===
{applications_summary}

=== DUE / UPCOMING REMINDERS ===
{reminders_summary}

=== SKILL GAPS & MOCK INTERVIEW CONTEXT ===
{career_context_summary}
"""


class ApplicationInsightsAIEngine:
    """LangChain + ChatOllama engine for personalized job application insights."""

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
            ("system", SYSTEM_INSIGHTS_PROMPT),
            ("user", USER_INSIGHTS_TEMPLATE),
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
            raise AIOutputValidationError(f"Unexpected AI insights failure: {exc}") from exc

    async def generate_insights(
        self,
        metrics_summary: str,
        applications_summary: str,
        reminders_summary: str,
        career_context_summary: str,
    ) -> AIApplicationInsightsOutput:
        started = time.perf_counter()
        llm = self._get_llm(temperature=0.2)
        structured_llm = llm.with_structured_output(AIApplicationInsightsOutput)
        messages = self.prompt.format_messages(
            metrics_summary=metrics_summary,
            applications_summary=applications_summary,
            reminders_summary=reminders_summary,
            career_context_summary=career_context_summary,
        )
        out: AIApplicationInsightsOutput = await self._invoke_structured(
            structured_llm, messages, AIApplicationInsightsOutput
        )
        logger.info("Generated application insights in %.2fs", time.perf_counter() - started)
        return out
