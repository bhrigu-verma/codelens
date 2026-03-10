"""AI service — Groq (primary) + Gemini (fallback) LLM calls.

Handles:
- Code Q&A with streaming SSE
- Migration generation
- PR review generation  
- Architecture summary
- Commit message generation
- Onboarding assistant
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any

import structlog
from groq import AsyncGroq
from groq import RateLimitError as GroqRateLimitError

from app.config import get_settings
from app.core.exceptions import LLMError, LLMRateLimitError

logger = structlog.get_logger(__name__)

_groq_client: AsyncGroq | None = None


def get_groq() -> AsyncGroq:
    global _groq_client
    if _groq_client is None:
        settings = get_settings()
        _groq_client = AsyncGroq(api_key=settings.groq_api_key)
    return _groq_client


# ─── System Prompts ───────────────────────────────────────────────────────────

_QA_SYSTEM_PROMPT = """You are CodeLens, an expert AI code analyst. You have deep knowledge of software engineering best practices, design patterns, and code quality.

You are answering questions about a specific codebase. Use ONLY the provided code context to answer.
- Be precise and cite specific functions/files when relevant
- If you're unsure, say so rather than hallucinating
- Format code snippets in markdown code blocks with language labels
- Highlight potential issues or improvements when relevant
- Keep answers focused and technical"""

_MIGRATION_SYSTEM_PROMPT = """You are an expert code migration assistant. Your task is to transform source code according to the specified migration type.

Rules:
- Preserve ALL existing functionality — do not add new features
- Follow the target style/paradigm exactly
- Add brief inline comments for non-obvious changes
- Return ONLY the transformed code — no explanations outside code
- If a transformation is not possible, return the original code unchanged with a comment explaining why"""

_PR_REVIEW_SYSTEM_PROMPT = """You are an expert code reviewer with deep knowledge of software quality, security, and best practices.

Analyze the provided diff and give a structured review with:
1. Overall assessment (score 0-100)
2. Issues found (grouped by severity: blocker > major > minor > suggestion)
3. Positive observations
4. Summary

For each issue include:
- File path and line number
- Severity level
- Clear description
- Specific improvement suggestion

Be direct, constructive, and specific. Focus on substance, not style preferences."""

_ARCHITECTURE_SYSTEM_PROMPT = """You are a software architect. Based on the provided code structure analysis, generate a clear architectural overview.

Include:
- High-level architecture description
- Key components and their responsibilities
- Data flow and dependencies
- Technology stack summary
- Architectural patterns observed
- Potential architectural concerns

Be concise but comprehensive. Use bullet points and headers for readability."""


# ─── Core Chat Completion ─────────────────────────────────────────────────────

async def chat_completion(
    messages: list[dict[str, str]],
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    stream: bool = False,
) -> str:
    """Non-streaming chat completion via Groq."""
    settings = get_settings()
    groq = get_groq()

    try:
        response = await groq.chat.completions.create(
            model=model or settings.groq_model,
            messages=messages,
            max_tokens=max_tokens or settings.groq_max_tokens,
            temperature=temperature if temperature is not None else settings.groq_temperature,
            stream=False,
        )
        return response.choices[0].message.content or ""

    except GroqRateLimitError as e:
        logger.warning("groq_rate_limited", error=str(e))
        # Try Gemini fallback
        return await _gemini_fallback(messages, max_tokens)
    except Exception as e:
        logger.error("groq_completion_failed", error=str(e))
        raise LLMError(f"AI completion failed: {e}") from e


async def stream_chat_completion(
    messages: list[dict[str, str]],
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> AsyncGenerator[str, None]:
    """Streaming chat completion via Groq, yields text chunks."""
    settings = get_settings()
    groq = get_groq()

    try:
        stream = await groq.chat.completions.create(
            model=model or settings.groq_model,
            messages=messages,
            max_tokens=max_tokens or settings.groq_max_tokens,
            temperature=temperature if temperature is not None else settings.groq_temperature,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta

    except GroqRateLimitError:
        # Stream fallback message
        yield "⚠️ Rate limit reached. Please try again in a moment."
    except Exception as e:
        logger.error("groq_stream_failed", error=str(e))
        yield f"⚠️ Error generating response: {e}"


async def _gemini_fallback(messages: list[dict], max_tokens: int | None = None) -> str:
    """Fallback to Gemini 1.5 Flash when Groq is rate-limited."""
    settings = get_settings()
    if not settings.google_gemini_api_key:
        raise LLMRateLimitError("Groq rate-limited and no Gemini key configured")

    try:
        import google.generativeai as genai

        genai.configure(api_key=settings.google_gemini_api_key)
        model = genai.GenerativeModel(settings.gemini_model)

        # Convert OpenAI-style messages to Gemini format
        text = "\n\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
        response = model.generate_content(text)
        return response.text or ""
    except Exception as e:
        logger.error("gemini_fallback_failed", error=str(e))
        raise LLMRateLimitError("Both Groq and Gemini unavailable") from e


# ─── Q&A ─────────────────────────────────────────────────────────────────────

async def answer_code_question(
    question: str,
    context: str,
    history: list[dict[str, str]] | None = None,
) -> str:
    """Answer a natural language question about a codebase."""
    messages: list[dict[str, str]] = [{"role": "system", "content": _QA_SYSTEM_PROMPT}]

    if history:
        messages.extend(history[-6:])  # Last 3 exchanges

    messages.append({
        "role": "user",
        "content": f"## Retrieved Code Context\n\n{context}\n\n## Question\n{question}",
    })

    return await chat_completion(messages)


async def stream_answer(
    question: str,
    context: str,
    history: list[dict[str, str]] | None = None,
) -> AsyncGenerator[str, None]:
    """Stream a code Q&A answer."""
    messages: list[dict[str, str]] = [{"role": "system", "content": _QA_SYSTEM_PROMPT}]
    if history:
        messages.extend(history[-6:])
    messages.append({
        "role": "user",
        "content": f"## Retrieved Code Context\n\n{context}\n\n## Question\n{question}",
    })
    async for chunk in stream_chat_completion(messages):
        yield chunk


# ─── Migration ────────────────────────────────────────────────────────────────

async def migrate_code(
    source_code: str,
    migration_type: str,
    file_path: str,
    language: str,
) -> str:
    """Transform source code according to a migration type."""
    messages = [
        {"role": "system", "content": _MIGRATION_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Migration: {migration_type}\n"
                f"File: {file_path} ({language})\n\n"
                f"```{language}\n{source_code}\n```\n\n"
                "Return ONLY the transformed code."
            ),
        },
    ]
    result = await chat_completion(messages, temperature=0.05)
    # Strip markdown code fences if present
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])
    return result


# ─── PR Review ────────────────────────────────────────────────────────────────

async def review_pr_diff(
    diff: str,
    repo_context: str,
    pr_title: str | None = None,
) -> dict[str, Any]:
    """Generate a structured PR review from a unified diff."""
    prompt = f"PR Title: {pr_title or 'N/A'}\n\n"
    if repo_context:
        prompt += f"Repository Context:\n{repo_context}\n\n"
    prompt += f"Diff:\n```diff\n{diff[:8000]}\n```\n\n"
    prompt += (
        "Provide a JSON response with this structure:\n"
        '{"overall_score": <0-100>, "summary": "<text>", '
        '"comments": [{"file": "<path>", "line": <num|null>, "severity": "<blocker|major|minor|suggestion|praise>", '
        '"comment": "<text>", "suggestion": "<text|null>", "category": "<security|performance|style|logic|test>"}]}'
    )

    messages = [
        {"role": "system", "content": _PR_REVIEW_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    raw = await chat_completion(messages, temperature=0.1)

    # Parse JSON response
    try:
        # Extract JSON from potential markdown
        import re
        json_match = re.search(r"\{.*\}", raw, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
    except (json.JSONDecodeError, Exception):
        pass

    return {
        "overall_score": 70,
        "summary": raw,
        "comments": [],
    }


# ─── Architecture Overview ────────────────────────────────────────────────────

async def generate_architecture_overview(
    repo_name: str,
    languages: list[str],
    file_tree_sample: str,
    key_modules: list[str],
    dependency_summary: str,
) -> str:
    """Generate a high-level architecture overview for a repository."""
    prompt = (
        f"Repository: {repo_name}\n"
        f"Languages: {', '.join(languages)}\n"
        f"Key Modules: {', '.join(key_modules[:20])}\n\n"
        f"File Structure Sample:\n{file_tree_sample[:2000]}\n\n"
        f"Dependency Summary:\n{dependency_summary[:1000]}"
    )
    messages = [
        {"role": "system", "content": _ARCHITECTURE_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
    return await chat_completion(messages, max_tokens=2048)


# ─── Commit Message ───────────────────────────────────────────────────────────

async def generate_commit_message(diff: str, context: str | None = None) -> str:
    """Generate a conventional commit message from a diff."""
    prompt = (
        "Generate a Conventional Commits format commit message for this diff.\n"
        "Format: <type>(<scope>): <description>\n\n"
        "Types: feat, fix, refactor, perf, test, docs, chore, ci\n\n"
        f"Diff:\n```diff\n{diff[:4000]}\n```"
    )
    if context:
        prompt += f"\n\nContext: {context}"

    messages = [
        {"role": "system", "content": "You are an expert at writing clear, concise git commit messages."},
        {"role": "user", "content": prompt},
    ]
    result = await chat_completion(messages, max_tokens=256, temperature=0.2)
    return result.strip().splitlines()[0]  # Return only first line


# ─── Onboarding ───────────────────────────────────────────────────────────────

async def generate_onboarding_guide(
    repo_name: str,
    architecture_overview: str,
    entry_points: list[str],
    key_flows: list[str],
) -> str:
    """Generate a developer onboarding guide for a new repository."""
    prompt = (
        f"Create a developer onboarding guide for: {repo_name}\n\n"
        f"Architecture:\n{architecture_overview}\n\n"
        f"Entry Points: {', '.join(entry_points[:10])}\n"
        f"Key Code Flows: {', '.join(key_flows[:5])}"
    )
    messages = [
        {
            "role": "system",
            "content": "You are a senior developer writing documentation to help new team members understand a codebase.",
        },
        {"role": "user", "content": prompt},
    ]
    return await chat_completion(messages, max_tokens=3000, temperature=0.3)
