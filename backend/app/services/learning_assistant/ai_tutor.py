"""
LangChain + ChatOllama AI Learning Tutor Engine
Phase 7 | Feature 43: AI Learning Assistant & Personalized Doubt Solver
"""

import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, trim_messages
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_ollama import ChatOllama

from app.core.config import settings
from app.schemas.learning_assistant import (
    ChatAction,
    DifficultyLevel,
    LearningContextData,
    LearningMode,
)
from app.services.ollama_client import get_ollama_semaphore
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

_MODE_INSTRUCTIONS: Dict[LearningMode, str] = {
    "explain": (
        "MODE: EXPLAIN MODE (Concept Tutor)\n"
        "- Explain technical concepts clearly in plain language tailored to the candidate's requested difficulty.\n"
        "- Include real-world analogies, step-by-step breakdowns, and concise runnable examples when useful.\n"
        "- Connect the concept to the candidate's current roadmap topic or target role when relevant.\n"
        "- End with 1 short follow-up check question or suggested next angle to explore."
    ),
    "code": (
        "MODE: CODE MODE (Code Generator & Debugger)\n"
        "- Write clean, idiomatic, well-commented code inside fenced markdown code blocks with the language tag (e.g. ```python).\n"
        "- When explaining code, walk through it step-by-step / line-by-line.\n"
        "- When debugging user-submitted code, clearly state: (1) Root Cause / Bugs Found, (2) Fixed Code, (3) Why the Fix Works.\n"
        "- Include Time and Space Complexity (Big-O) whenever algorithms, data structures, or performance matter."
    ),
    "practice": (
        "MODE: PRACTICE MODE (Quizzes, MCQs & Coding Challenges)\n"
        "- Generate focused practice questions, MCQs (4 labeled options A/B/C/D), or hands-on coding challenges.\n"
        "- When presenting a new question or challenge, wait for the candidate's attempt before revealing the full solution unless they explicitly ask for the answer; offer a helpful hint section if appropriate.\n"
        "- When the candidate submits an answer, evaluate it explicitly (Correct / Partially Correct / Incorrect), explain why each wrong option is wrong or where the bug is, and offer the next challenge."
    ),
    "interview": (
        "MODE: INTERVIEW PREPARATION MODE (Interactive Technical Interviewer)\n"
        "- Act as a constructive senior technical interviewer for the candidate's target role and skill gaps.\n"
        "- If starting or continuing practice, ask ONE clear interview question at a time (or a short follow-up probe).\n"
        "- When the candidate submits an answer, evaluate: (1) What Was Strong, (2) Gaps / Missing Points, (3) Concrete Improvement Suggestions & Stronger Framing, then ask the next tailored question."
    ),
}

_DIFFICULTY_GUIDANCE: Dict[DifficultyLevel, str] = {
    "beginner": "DEPTH LEVEL: BEGINNER — Assume foundational familiarity only; define jargon, avoid leaps, use simple step-by-step examples.",
    "intermediate": "DEPTH LEVEL: INTERMEDIATE — Focus on practical implementation, idiomatic patterns, common pitfalls, and real-world trade-offs.",
    "advanced": "DEPTH LEVEL: ADVANCED — Go deep into internals, architecture, edge cases, scalability, concurrency, and performance trade-offs.",
}

SYSTEM_TUTOR_TEMPLATE = """You are Nexora AI Learning Assistant, a personalized technical tutor and doubt solver.

{mode_instructions}

{difficulty_guidance}

PERSONALIZED CANDIDATE CONTEXT (use ONLY these verified facts; never invent skills or progress):
{candidate_context_block}

GENERAL RULES:
1. Ground personalization in the candidate's profile, resume skills, career goal, skill gaps, roadmap topic, and learning progress above.
2. If the candidate has weak/low-progress or delayed topics, proactively suggest brief revision or exercises when relevant to their question.
3. Format responses cleanly in GitHub-flavored Markdown with headings, bullet points, and language-tagged fenced code blocks.
4. Keep explanations accurate, practical, and directly helpful. Never fabricate tool runs or fake metrics.
{trimmed_summary_note}"""


def _estimate_tokens(messages: List[BaseMessage]) -> int:
    """Deterministic local token estimator (no network/tiktoken dependency)."""
    total = 0
    for msg in messages:
        content = msg.content if isinstance(msg.content, str) else str(msg.content)
        total += max(4, (len(content) // 4) + 6)
    return total


def format_candidate_context(ctx: LearningContextData) -> str:
    """Render integrated Feature #40/#41/#42 and profile context into a compact prompt block."""
    lines: List[str] = []
    profile = ctx.candidate_profile
    if profile.full_name:
        lines.append(f"- Candidate Name: {profile.full_name}")
    if profile.current_role:
        lines.append(f"- Current/Recent Role: {profile.current_role} ({profile.experience_years} yrs exp)")
    if profile.highest_education:
        lines.append(f"- Education: {profile.highest_education}")
    if profile.extracted_skills:
        lines.append(f"- Verified Resume Skills: {', '.join(profile.extracted_skills[:25])}")

    if ctx.career_goal or ctx.target_role:
        role_str = ctx.target_role or "Target Role"
        if ctx.target_company:
            role_str = f"{role_str} at {ctx.target_company}"
        lines.append(f"- Career Goal / Target: {ctx.career_goal or role_str} ({role_str})")

    if ctx.has_skill_gap:
        gap_names = [f"{g.skill_name} [{g.priority}, {g.gap_category}]" for g in ctx.skill_gaps[:10]]
        cov = f"{ctx.skill_coverage_percentage:.1f}%" if ctx.skill_coverage_percentage is not None else "N/A"
        lines.append(f"- Skill Gap Analysis (Coverage {cov}): {', '.join(gap_names) or 'None'}")

    if ctx.has_roadmap:
        lines.append(
            f"- Active Roadmap: {ctx.roadmap_title} | Progress: {ctx.overall_progress_percentage:.1f}% "
            f"| Hours Logged: {ctx.total_learning_hours:.1f}h | Streak: {ctx.current_streak_days}d"
        )
        if ctx.current_topic:
            ct = ctx.current_topic
            lines.append(
                f"- Current Roadmap Topic: Week {ct.week_number} - '{ct.title}' (Skill: {ct.skill_name}, Status: {ct.status})"
            )
        if ctx.skills_currently_learning:
            lines.append(f"- Skills Currently Learning: {', '.join(ctx.skills_currently_learning[:8])}")
        if ctx.upcoming_topics:
            up = [f"{t.title} ({t.skill_name})" for t in ctx.upcoming_topics[:3]]
            lines.append(f"- Upcoming Roadmap Topics: {'; '.join(up)}")
    else:
        lines.append("- Roadmap Status: No personalized roadmap generated yet.")

    if ctx.weak_topics:
        weak = [f"{w.skill_name} ({w.completion_percentage:.0f}% - {w.reason})" for w in ctx.weak_topics[:4]]
        lines.append(f"- Weak / Behind Topics Needing Revision: {'; '.join(weak)}")

    return "\n".join(lines) if lines else "- New candidate with no resume or roadmap uploaded yet."


class LearningAssistantAITutor:
    """LangChain + ChatOllama conversational tutor supporting all 4 learning modes."""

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
            ("system", SYSTEM_TUTOR_TEMPLATE),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{user_input}"),
        ])

    def _get_llm(self, temperature: float = 0.2) -> ChatOllama:
        return ChatOllama(
            base_url=self.base_url,
            model=self.model,
            temperature=temperature,
            timeout=self.timeout,
        )

    def _prepare_history(
        self, history_rows: List[Dict[str, str]]
    ) -> Tuple[List[BaseMessage], str]:
        """Convert stored turns into LangChain messages and trim long histories safely."""
        raw_messages: List[BaseMessage] = []
        for row in history_rows:
            role = row.get("role")
            content = row.get("content", "")
            if not content:
                continue
            if role == "user":
                raw_messages.append(HumanMessage(content=content))
            elif role == "assistant":
                raw_messages.append(AIMessage(content=content))

        if not raw_messages:
            return [], ""

        trimmed = trim_messages(
            raw_messages,
            max_tokens=3000,
            strategy="last",
            token_counter=_estimate_tokens,
            allow_partial=False,
        )

        trimmed_note = ""
        dropped_count = len(raw_messages) - len(trimmed)
        if dropped_count > 0:
            earliest_topics = [
                m.content.splitlines()[0][:80]
                for m in raw_messages[:dropped_count]
                if isinstance(m, HumanMessage) and m.content.strip()
            ][:3]
            if earliest_topics:
                trimmed_note = (
                    f"\nEARLIER CONVERSATION CONTEXT ({dropped_count} older messages omitted for windowing): "
                    f"User previously asked about: {' | '.join(earliest_topics)}"
                )

        return list(trimmed), trimmed_note

    def _compose_user_input(
        self,
        user_message: str,
        action: ChatAction,
        code_snippet: Optional[str] = None,
        code_language: Optional[str] = None,
        source_explanation: Optional[str] = None,
    ) -> str:
        parts: List[str] = []
        if action == "quiz_from_message" and source_explanation:
            parts.append(
                "Generate a 3-question interactive quiz (mix of MCQs and 1 practical prompt) "
                "based on the following saved explanation. Include hints, and invite my answers "
                "before showing solutions:\n\n"
                f"--- REFERENCE EXPLANATION ---\n{source_explanation[:3500]}\n--- END REFERENCE ---"
            )
        elif action == "debug" and code_snippet:
            lang = code_language or ""
            parts.append(
                f"Debug the following code, identify all bugs/errors, provide the corrected code, "
                f"explain the fix, and note time/space complexity:\n\n```{lang}\n{code_snippet}\n```"
            )
        elif action == "evaluate_answer":
            parts.append(f"Evaluate my answer below and provide detailed feedback:\n\n{user_message}")

        if action != "evaluate_answer":
            parts.append(user_message)
            if code_snippet and action != "debug":
                lang = code_language or ""
                parts.append(f"\nSubmitted Code:\n```{lang}\n{code_snippet}\n```")

        return "\n\n".join(parts)

    async def generate_reply(
        self,
        user_message: str,
        mode: LearningMode,
        difficulty: DifficultyLevel,
        context: LearningContextData,
        history_rows: List[Dict[str, str]],
        action: ChatAction = "chat",
        code_snippet: Optional[str] = None,
        code_language: Optional[str] = None,
        source_explanation: Optional[str] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Invoke configured local Ollama model via LangChain ChatOllama.
        Raises OllamaUnavailableError when Ollama cannot be reached or times out.
        Raises AIOutputValidationError if model returns an empty response.
        """
        history_messages, trimmed_note = self._prepare_history(history_rows)
        composed_input = self._compose_user_input(
            user_message=user_message,
            action=action,
            code_snippet=code_snippet,
            code_language=code_language,
            source_explanation=source_explanation,
        )

        formatted_messages = self.prompt.format_messages(
            mode_instructions=_MODE_INSTRUCTIONS.get(mode, _MODE_INSTRUCTIONS["explain"]),
            difficulty_guidance=_DIFFICULTY_GUIDANCE.get(difficulty, _DIFFICULTY_GUIDANCE["intermediate"]),
            candidate_context_block=format_candidate_context(context),
            trimmed_summary_note=trimmed_note,
            history=history_messages,
            user_input=composed_input,
        )

        temperature = 0.15 if mode in ("code", "practice") else 0.3
        llm = self._get_llm(temperature=temperature)

        try:
            logger.info("Invoking ChatOllama (%s) in %s mode", self.model, mode)
            start = time.time()
            semaphore = get_ollama_semaphore()
            async with semaphore:
                response = await llm.ainvoke(formatted_messages)
            latency_ms = int((time.time() - start) * 1000)

            content = response.content if hasattr(response, "content") else str(response)
            if not isinstance(content, str):
                content = str(content)
            content = content.strip()
            if not content:
                raise AIOutputValidationError("Local Ollama model returned an empty reply.")

            meta = {
                "model": self.model,
                "mode": mode,
                "difficulty": difficulty,
                "action": action,
                "latency_ms": latency_ms,
                "history_messages_used": len(history_messages),
            }
            return content, meta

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
        except AIOutputValidationError:
            raise
        except Exception as exc:
            err_msg = str(exc).lower()
            if "connect" in err_msg or "timeout" in err_msg or "refused" in err_msg or "ollama" in err_msg:
                raise OllamaUnavailableError(f"Ollama connection failure: {exc}") from exc
            raise AIOutputValidationError(f"Unexpected AI tutor failure: {exc}") from exc
