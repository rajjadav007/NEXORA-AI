"""
Optional AI Progress Insights Generator using LangChain & ChatOllama
Phase 7 | Feature 42: Learning Progress Tracking & Performance Analytics
"""

import json
import logging
from typing import Any, Dict

import httpx
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.learning_progress import AILearningInsightsStructuredOutput
from app.services.ollama_client import get_ollama_semaphore
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

SYSTEM_INSIGHTS_PROMPT = """You are a concise Technical Learning Coach.
Analyze the candidate's actual learning progress metrics and produce a short, practical coaching summary (2-3 sentences) and up to 3 concrete priority actions grounded ONLY in the provided metrics.
Never invent metrics, tasks, or skills that are not present in the input JSON."""

USER_INSIGHTS_TEMPLATE = """Candidate Roadmap: {career_goal}
Metrics Snapshot:
{metrics_json}
"""


class LearningInsightsAIGenerator:
    """LangChain + ChatOllama structured progress insight generator."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.timeout = timeout or min(max(settings.OLLAMA_TIMEOUT_SECONDS, 15.0), 45.0)
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_INSIGHTS_PROMPT),
            ("user", USER_INSIGHTS_TEMPLATE),
        ])

    async def generate_insights(
        self,
        career_goal: str,
        snapshot: Dict[str, Any],
    ) -> AILearningInsightsStructuredOutput:
        messages = self.prompt.format_messages(
            career_goal=career_goal,
            metrics_json=json.dumps(snapshot, ensure_ascii=False),
        )
        llm = ChatOllama(
            base_url=self.base_url,
            model=self.model,
            temperature=0.1,
            timeout=self.timeout,
        )
        structured_llm = llm.with_structured_output(AILearningInsightsStructuredOutput)

        try:
            semaphore = get_ollama_semaphore()
            async with semaphore:
                result = await structured_llm.ainvoke(messages)
            if result is None:
                raise AIOutputValidationError("Empty AI insights response.")
            if isinstance(result, AILearningInsightsStructuredOutput):
                return result
            if isinstance(result, str):
                return AILearningInsightsStructuredOutput.model_validate(json.loads(result))
            return AILearningInsightsStructuredOutput.model_validate(result)
        except (
            httpx.ConnectError,
            httpx.ConnectTimeout,
            httpx.ReadTimeout,
            httpx.TimeoutException,
            ConnectionError,
            TimeoutError,
            OSError,
        ) as exc:
            raise OllamaUnavailableError(f"Ollama unavailable: {exc}") from exc
        except (ValidationError, json.JSONDecodeError, ValueError, TypeError) as exc:
            raise AIOutputValidationError(f"Invalid AI insights output: {exc}") from exc
        except Exception as exc:
            msg = str(exc).lower()
            if "connect" in msg or "timeout" in msg or "refused" in msg:
                raise OllamaUnavailableError(f"Ollama connection failure: {exc}") from exc
            raise AIOutputValidationError(f"Unexpected AI insights error: {exc}") from exc
