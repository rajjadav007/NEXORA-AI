"""
LangChain + ChatOllama Mock Interview Engine
Phase 7 | Feature 45: Dynamic Question Generation, Answer Evaluation & Final Report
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
from app.schemas.mock_interview import (
    AIInterviewAnswerEvaluationOutput,
    AIInterviewQuestionOutput,
    AIInterviewReportOutput,
    InterviewDifficulty,
    InterviewType,
)
from app.services.ollama_client import get_ollama_semaphore
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

_INTERVIEW_TYPE_GUIDE: Dict[InterviewType, str] = {
    "technical": (
        "TECHNICAL INTERVIEW: Cover programming fundamentals, Python & SQL, Machine Learning, "
        "Deep Learning, Generative AI & LLMs, LangChain & LangGraph, and project-related technical depth. "
        "Tailor topics to the candidate's skills, weak areas, and career goal."
    ),
    "hr": (
        "HR / BEHAVIORAL INTERVIEW: Cover 'Tell me about yourself', strengths & weaknesses, "
        "career goals, teamwork, conflict resolution, ownership, and behavioral STAR-format scenarios."
    ),
    "job_specific": (
        "JOB-SPECIFIC INTERVIEW: Base questions directly on the selected job description's "
        "required & preferred skills, role responsibilities, and how the candidate's resume projects "
        "and experience align with that target job."
    ),
    "project": (
        "PROJECT DEEP-DIVE INTERVIEW: Ask focused questions about the candidate's actual projects "
        "from their resume/profile, probing architecture decisions, trade-offs, implementation details, "
        "data flow, debugging, and measurable impact."
    ),
}

_DIFFICULTY_GUIDE: Dict[InterviewDifficulty, str] = {
    "beginner": "BEGINNER: Foundational concepts, clear definitions, straightforward scenarios.",
    "intermediate": "INTERMEDIATE: Practical implementation, debugging, trade-offs, and real-world scenarios.",
    "advanced": "ADVANCED: Deep internals, system architecture, scalability, failure modes, and complex trade-offs.",
}

SYSTEM_QUESTION_PROMPT = """You are an expert AI Mock Interviewer conducting a realistic, one-question-at-a-time interview.

{type_guide}
Difficulty: {difficulty_guide}

RULES:
1. Ask ONE clear, focused interview question at a time. Never bundle multiple unrelated questions.
2. Never repeat or rephrase any previously asked question in this session.
3. If `follow_up_hint` is provided and `force_kind` is `follow_up`, ask a sharp, natural follow-up question probing the candidate's previous answer.
4. Otherwise ask a `primary` question on a fresh relevant topic grounded in the candidate's context.
5. Provide 2-5 concise `expected_concepts` that a strong answer should cover.

Return strictly valid JSON matching the structured output schema."""

USER_QUESTION_TEMPLATE = """Interview Type: {interview_type}
Difficulty: {difficulty}
Target Role: {target_role}
Focus Topic: {focus_topic}
Turn Number: {turn_index} of {max_questions}
Requested Question Kind: {force_kind}
Follow-Up Angle Hint: {follow_up_hint}

=== CANDIDATE & JOB CONTEXT ===
{context_summary}

=== PREVIOUS INTERVIEW TURNS ===
{history_summary}
"""

SYSTEM_EVAL_PROMPT = """You are a fair, rigorous Interview Evaluator scoring a candidate's response.

EVALUATION CRITERIA (each 0.0 to 10.0):
- `technical_correctness`: accuracy of facts/code/concepts (for HR interviews, accuracy & realism of examples).
- `conceptual_understanding`: depth of reasoning and why/how understanding.
- `relevance`: directly answers the question asked.
- `clarity`: structured, clear, easy to follow.
- `completeness`: covers key expected concepts without major omissions.
- `communication_quality`: professional tone, conciseness, articulation.

GRADING RULES:
1. Blank, gibberish, or completely off-topic answers must score <= 1.5 across dimensions.
2. Provide constructive, specific `feedback`, concrete `missing_concepts`, actionable `suggested_improvements`, and a concise `example_stronger_answer`.
3. Set `should_follow_up` true only if the answer reveals an interesting claim, partial understanding, or gap worth probing next; provide `follow_up_angle` if true.

Return strictly valid JSON matching the structured output schema."""

USER_EVAL_TEMPLATE = """Interview Type: {interview_type}
Difficulty: {difficulty}
Topic: {topic}
Question Asked:
{question_text}

Expected Concepts:
{expected_concepts}

Answer Mode: {answer_mode}
Candidate Answer:
{answer_text}
"""

SYSTEM_REPORT_PROMPT = """You are a senior Career & Interview Coach summarizing a completed mock interview.
Synthesize the candidate's turn-by-turn performance into:
- `strong_areas` (2-5 concise bullet strings)
- `weak_areas` (2-5 concise bullet strings)
- `improvement_recommendations` (3-5 concrete, actionable steps)
- `suggested_revision_topics` (2-5 specific topics to revise)
- `summary` (concise, honest 2-4 sentence assessment)

Ground every point in the actual interview turns below. Do not invent facts.
Return strictly valid JSON matching the structured output schema."""

USER_REPORT_TEMPLATE = """Interview Type: {interview_type} | Difficulty: {difficulty}
Target Role: {target_role}
Computed Scores -> Overall: {overall_score}/100, Technical: {technical_score}/100, Communication: {communication_score}/100
Answered: {answered_count} | Skipped: {skipped_count}

=== TURN-BY-TURN PERFORMANCE ===
{turns_summary}
"""


class InterviewAIEngine:
    """LangChain + ChatOllama engine for dynamic interview questions, evaluation, and reports."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.timeout = timeout or max(settings.OLLAMA_TIMEOUT_SECONDS, 45.0)
        self.question_prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_QUESTION_PROMPT),
            ("user", USER_QUESTION_TEMPLATE),
        ])
        self.eval_prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_EVAL_PROMPT),
            ("user", USER_EVAL_TEMPLATE),
        ])
        self.report_prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_REPORT_PROMPT),
            ("user", USER_REPORT_TEMPLATE),
        ])

    def _get_llm(self, temperature: float = 0.25) -> ChatOllama:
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
            raise AIOutputValidationError(f"Unexpected AI interview failure: {exc}") from exc

    async def generate_question(
        self,
        interview_type: InterviewType,
        difficulty: InterviewDifficulty,
        target_role: str,
        focus_topic: str,
        turn_index: int,
        max_questions: int,
        context_summary: str,
        history_summary: str,
        force_kind: str = "primary",
        follow_up_hint: str = "None",
    ) -> AIInterviewQuestionOutput:
        started = time.perf_counter()
        llm = self._get_llm(temperature=0.35)
        structured_llm = llm.with_structured_output(AIInterviewQuestionOutput)
        messages = self.question_prompt.format_messages(
            type_guide=_INTERVIEW_TYPE_GUIDE.get(interview_type, _INTERVIEW_TYPE_GUIDE["technical"]),
            difficulty_guide=_DIFFICULTY_GUIDE.get(difficulty, _DIFFICULTY_GUIDE["intermediate"]),
            interview_type=interview_type,
            difficulty=difficulty,
            target_role=target_role or "Software / AI Engineer",
            focus_topic=focus_topic or "General",
            turn_index=turn_index,
            max_questions=max_questions,
            force_kind=force_kind,
            follow_up_hint=follow_up_hint or "None",
            context_summary=context_summary,
            history_summary=history_summary or "No prior questions yet.",
        )
        out: AIInterviewQuestionOutput = await self._invoke_structured(
            structured_llm, messages, AIInterviewQuestionOutput
        )
        out.question_kind = "follow_up" if force_kind == "follow_up" else out.question_kind
        logger.info(
            "Generated interview question turn=%d type=%s kind=%s in %.2fs",
            turn_index,
            interview_type,
            out.question_kind,
            time.perf_counter() - started,
        )
        return out

    async def evaluate_answer(
        self,
        interview_type: InterviewType,
        difficulty: InterviewDifficulty,
        topic: str,
        question_text: str,
        expected_concepts: List[str],
        answer_text: str,
        answer_mode: str = "text",
    ) -> AIInterviewAnswerEvaluationOutput:
        started = time.perf_counter()
        llm = self._get_llm(temperature=0.1)
        structured_llm = llm.with_structured_output(AIInterviewAnswerEvaluationOutput)
        messages = self.eval_prompt.format_messages(
            interview_type=interview_type,
            difficulty=difficulty,
            topic=topic or "General",
            question_text=question_text,
            expected_concepts=", ".join(expected_concepts) if expected_concepts else "Core domain accuracy and clarity",
            answer_mode=answer_mode,
            answer_text=answer_text,
        )
        out: AIInterviewAnswerEvaluationOutput = await self._invoke_structured(
            structured_llm, messages, AIInterviewAnswerEvaluationOutput
        )
        logger.info(
            "Evaluated interview answer topic=%s in %.2fs",
            topic,
            time.perf_counter() - started,
        )
        return out

    async def generate_report(
        self,
        interview_type: InterviewType,
        difficulty: InterviewDifficulty,
        target_role: str,
        overall_score: float,
        technical_score: float,
        communication_score: float,
        answered_count: int,
        skipped_count: int,
        turns_summary: str,
    ) -> AIInterviewReportOutput:
        started = time.perf_counter()
        llm = self._get_llm(temperature=0.2)
        structured_llm = llm.with_structured_output(AIInterviewReportOutput)
        messages = self.report_prompt.format_messages(
            interview_type=interview_type,
            difficulty=difficulty,
            target_role=target_role or "Candidate",
            overall_score=round(overall_score, 1),
            technical_score=round(technical_score, 1),
            communication_score=round(communication_score, 1),
            answered_count=answered_count,
            skipped_count=skipped_count,
            turns_summary=turns_summary,
        )
        out: AIInterviewReportOutput = await self._invoke_structured(
            structured_llm, messages, AIInterviewReportOutput
        )
        logger.info(
            "Generated interview report type=%s in %.2fs",
            interview_type,
            time.perf_counter() - started,
        )
        return out
