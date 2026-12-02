"""
LangChain + ChatOllama Assessment Generator & Answer Evaluator
Phase 7 | Feature 44: AI-Generated Quizzes & Skill Assessment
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
from app.schemas.learning_assessment import (
    AIAnswerEvaluationOutput,
    AIAssessmentStructuredOutput,
    AIGeneratedQuestionSchema,
    AssessmentDifficulty,
    QuestionType,
)
from app.services.ollama_client import get_ollama_semaphore
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

SYSTEM_GENERATION_PROMPT = """You are a senior Technical Assessment Architect.
Generate a high-quality, non-duplicate skill assessment tailored to the candidate's context and parameters.

CRITICAL RULES:
1. Generate EXACTLY {question_count} unique questions. Never repeat or rephrase the same question.
2. Allowed `question_type` values for this assessment: {question_types}. Distribute evenly across the requested types.
3. Difficulty `{difficulty}`:
   - beginner: core definitions, syntax, fundamental concepts, simple code tracing.
   - intermediate: practical implementation, debugging, edge cases, idiomatic patterns.
   - advanced: internals, concurrency, performance, system trade-offs, complex problem solving.
4. Type-specific formatting:
   - `mcq`: MUST provide 4 options with keys "A", "B", "C", "D". `correct_answers` MUST contain 1 or more valid keys (e.g. ["B"] or ["A", "C"]). Set `allow_multiple` true if >1 correct answer. Provide clear `explanation`.
   - `true_false`: `options` empty; `correct_answers` MUST be ["true"] or ["false"]; provide clear `explanation`.
   - `short_answer`: conceptual open-ended question; provide `rubric`, `expected_solution`, and `explanation`.
   - `coding`: programming challenge; provide `problem` in `prompt`, `language`, `starter_code`, `sample_input`, `sample_output`, at least 2 `test_cases`, `expected_solution`, and `explanation`.
5. Ground questions in the requested skill/topic and candidate's career role / roadmap / skill gaps.

Return strictly valid JSON matching the structured output schema."""

USER_GENERATION_TEMPLATE = """Generate a skill assessment:
Skill: {skill_name}
Topic Focus: {topic}
Career Role: {career_role}
Difficulty: {difficulty}
Question Count: {question_count}
Allowed Question Types: {question_types}

=== CANDIDATE & ROADMAP CONTEXT ===
{context_summary}
"""

SYSTEM_EVAL_PROMPT = """You are a fair, rigorous Technical Assessor grading a candidate's answer.
Compare the candidate's answer against the question, rubric, expected solution, and test cases.

GRADING RULES:
1. Do NOT award marks to irrelevant, gibberish, or blank answers (`score_ratio` = 0.0, `is_correct` = false).
2. Award partial credit (`0.2` to `0.8`) for partially correct conceptual understanding with missing edge cases.
3. Award `0.85` to `1.0` (`is_correct` = true) only when core logic/concepts are accurate and complete.
4. Provide concise, constructive `feedback` and list concrete `missing_concepts` if any.
5. For coding questions, evaluate algorithm correctness, edge cases, and complexity conceptually (do not claim code was executed).

Return strictly valid JSON matching the structured output schema."""

USER_EVAL_TEMPLATE = """Evaluate this candidate answer:
Question Type: {question_type}
Skill / Topic: {skill_name} / {topic}
Question:
{prompt}

Rubric / Test Cases:
{rubric_or_tests}

Expected Solution:
{expected_solution}

Candidate Answer:
{candidate_answer}
"""


class AssessmentAIEngine:
    """LangChain + ChatOllama engine for assessment generation and subjective answer grading."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.timeout = timeout or max(settings.OLLAMA_TIMEOUT_SECONDS, 45.0)
        self.gen_prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_GENERATION_PROMPT),
            ("user", USER_GENERATION_TEMPLATE),
        ])
        self.eval_prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_EVAL_PROMPT),
            ("user", USER_EVAL_TEMPLATE),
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
            raise AIOutputValidationError(f"Unexpected AI assessment failure: {exc}") from exc

    def _validate_and_clean_questions(
        self,
        raw_questions: List[AIGeneratedQuestionSchema],
        allowed_types: List[QuestionType],
        fallback_skill: str,
        fallback_topic: str,
    ) -> List[AIGeneratedQuestionSchema]:
        seen_prompts = set()
        cleaned: List[AIGeneratedQuestionSchema] = []

        for q in raw_questions:
            norm_prompt = " ".join(q.prompt.lower().split())
            if norm_prompt in seen_prompts:
                continue
            if q.question_type not in allowed_types:
                continue

            if q.question_type == "mcq":
                opt_keys = {opt.key for opt in q.options}
                if len(q.options) != 4 or opt_keys != {"A", "B", "C", "D"}:
                    continue
                valid_ans = [a.strip().upper() for a in q.correct_answers if a.strip().upper() in opt_keys]
                valid_ans = list(dict.fromkeys(valid_ans))
                if not valid_ans:
                    continue
                q.correct_answers = valid_ans
                q.allow_multiple = len(valid_ans) > 1 or q.allow_multiple

            elif q.question_type == "true_false":
                ans_norm = [a.strip().lower() for a in q.correct_answers if a.strip().lower() in ("true", "false")]
                if not ans_norm:
                    continue
                q.correct_answers = [ans_norm[0]]
                q.options = []
                q.allow_multiple = False

            if not q.skill_name.strip():
                q.skill_name = fallback_skill
            if not q.topic.strip():
                q.topic = fallback_topic or fallback_skill

            seen_prompts.add(norm_prompt)
            cleaned.append(q)

        if not cleaned:
            raise AIOutputValidationError("Generated assessment contained no valid questions after validation.")
        return cleaned

    async def generate_assessment(
        self,
        skill_name: str,
        topic: str,
        career_role: str,
        difficulty: AssessmentDifficulty,
        question_count: int,
        question_types: List[QuestionType],
        context_summary: str,
    ) -> AIAssessmentStructuredOutput:
        messages = self.gen_prompt.format_messages(
            skill_name=skill_name,
            topic=topic or skill_name,
            career_role=career_role or "Software Engineer",
            difficulty=difficulty,
            question_count=question_count,
            question_types=", ".join(question_types),
            context_summary=context_summary,
        )
        llm = self._get_llm(temperature=0.2)
        structured_llm = llm.with_structured_output(AIAssessmentStructuredOutput)

        start = time.time()
        raw_output: AIAssessmentStructuredOutput = await self._invoke_structured(
            structured_llm, messages, AIAssessmentStructuredOutput
        )
        logger.info("Assessment AI generation completed in %.2fs", time.time() - start)

        cleaned_questions = self._validate_and_clean_questions(
            raw_output.questions,
            allowed_types=question_types,
            fallback_skill=skill_name,
            fallback_topic=topic or skill_name,
        )
        return AIAssessmentStructuredOutput(
            title=raw_output.title.strip(),
            questions=cleaned_questions[:question_count],
        )

    async def evaluate_subjective_answer(
        self,
        question: Dict[str, Any],
        candidate_answer: str,
    ) -> AIAnswerEvaluationOutput:
        rubric_parts = []
        if question.get("rubric"):
            rubric_parts.append(f"Rubric: {question['rubric']}")
        if question.get("test_cases"):
            rubric_parts.append(f"Test Cases: {json.dumps(question['test_cases'], ensure_ascii=False)}")

        messages = self.eval_prompt.format_messages(
            question_type=question.get("question_type", "short_answer"),
            skill_name=question.get("skill_name", ""),
            topic=question.get("topic", ""),
            prompt=question.get("prompt", ""),
            rubric_or_tests="\n".join(rubric_parts) or "Evaluate technical accuracy and completeness.",
            expected_solution=question.get("expected_solution") or question.get("explanation") or "",
            candidate_answer=candidate_answer[:6000],
        )
        llm = self._get_llm(temperature=0.0)
        structured_llm = llm.with_structured_output(AIAnswerEvaluationOutput)

        result: AIAnswerEvaluationOutput = await self._invoke_structured(
            structured_llm, messages, AIAnswerEvaluationOutput
        )
        # Never trust raw AI ratio without strict bounds clamping
        clamped_ratio = max(0.0, min(1.0, float(result.score_ratio)))
        return AIAnswerEvaluationOutput(
            is_correct=bool(result.is_correct) and clamped_ratio >= 0.7,
            score_ratio=round(clamped_ratio, 3),
            feedback=result.feedback.strip(),
            missing_concepts=[c.strip() for c in result.missing_concepts if c and c.strip()],
        )
