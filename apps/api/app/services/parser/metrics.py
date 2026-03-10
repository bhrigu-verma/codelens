"""Code quality and complexity metrics using radon."""

from __future__ import annotations

from typing import Any

import structlog

from app.core.constants import (
    COMPLEXITY_CRITICAL,
    COMPLEXITY_HIGH,
    COMPLEXITY_LOW,
    COMPLEXITY_MEDIUM,
    ProgrammingLanguage,
)

logger = structlog.get_logger(__name__)


def _get_complexity_label(cc: int) -> str:
    if cc <= COMPLEXITY_LOW:
        return "low"
    if cc <= COMPLEXITY_MEDIUM:
        return "medium"
    if cc <= COMPLEXITY_HIGH:
        return "high"
    return "critical"


def compute_file_metrics(
    source: str,
    lang: ProgrammingLanguage,
    functions: list[dict],
) -> dict[str, Any]:
    """Compute file-level quality metrics.

    Uses radon for Python files. For other languages, computes
    proxy metrics from tree-sitter data.

    Returns a dict with:
        - loc: total lines of code
        - sloc: source lines of code (non-blank, non-comment)
        - cyclomatic_complexity: avg per-function cyclomatic complexity
        - cognitive_complexity: sum of cognitive complexity scores
        - maintainability_index: 0–100 scale (Python only)
        - halstead: Halstead metrics dict (Python only)
        - function_metrics: per-function complexity breakdown
    """
    metrics: dict[str, Any] = {
        "loc": source.count("\n") + 1,
        "sloc": _count_sloc(source),
        "function_count": len(functions),
        "cyclomatic_complexity": 0.0,
        "cognitive_complexity": 0.0,
        "maintainability_index": None,
        "halstead": None,
        "function_metrics": [],
    }

    if lang == ProgrammingLanguage.PYTHON:
        _compute_python_metrics(source, metrics, functions)
    else:
        _compute_generic_metrics(source, functions, metrics)

    return metrics


def _count_sloc(source: str) -> int:
    """Count non-blank, non-comment lines."""
    count = 0
    for line in source.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith(("#", "//", "*", "/*")):
            count += 1
    return count


def _compute_python_metrics(
    source: str,
    metrics: dict[str, Any],
    functions: list[dict],
) -> None:
    """Compute Python-specific metrics using radon."""
    try:
        from radon.complexity import cc_visit, cc_rank
        from radon.metrics import mi_visit, h_visit
        from radon.raw import analyze

        # Raw stats
        try:
            raw = analyze(source)
            metrics["loc"] = raw.loc
            metrics["sloc"] = raw.sloc
            metrics["comments"] = raw.comments
            metrics["blank"] = raw.blank
        except Exception:
            pass

        # Cyclomatic complexity per function/method
        try:
            cc_results = cc_visit(source)
            fn_metrics = []
            total_cc = 0
            for block in cc_results:
                cc_val = block.complexity
                total_cc += cc_val
                fn_metrics.append({
                    "name": block.name,
                    "type": block.__class__.__name__.lower(),
                    "line": block.lineno,
                    "cyclomatic_complexity": cc_val,
                    "rank": cc_rank(cc_val),
                    "label": _get_complexity_label(cc_val),
                })
            metrics["function_metrics"] = fn_metrics
            metrics["cyclomatic_complexity"] = (
                total_cc / len(cc_results) if cc_results else 0.0
            )
            metrics["max_cyclomatic_complexity"] = (
                max((f["cyclomatic_complexity"] for f in fn_metrics), default=0)
            )
        except Exception as e:
            logger.debug("radon_cc_failed", error=str(e))

        # Maintainability index
        try:
            mi = mi_visit(source, multi=True)
            metrics["maintainability_index"] = round(mi, 2)
        except Exception as e:
            logger.debug("radon_mi_failed", error=str(e))

        # Halstead metrics
        try:
            h = h_visit(source)
            if h:
                first = h[0]
                metrics["halstead"] = {
                    "vocabulary": first.vocabulary,
                    "length": first.length,
                    "volume": round(first.volume, 2),
                    "difficulty": round(first.difficulty, 2),
                    "effort": round(first.effort, 2),
                    "time": round(first.time, 2),
                    "bugs": round(first.bugs, 4),
                }
        except Exception as e:
            logger.debug("radon_halstead_failed", error=str(e))

    except ImportError:
        logger.warning("radon_not_installed_falling_back")
        _compute_generic_metrics(source, functions, metrics)


def _compute_generic_metrics(
    source: str,
    functions: list[dict],
    metrics: dict[str, Any],
) -> None:
    """Language-agnostic proxy metrics from source text."""
    lines = source.splitlines()
    total_cc = 0

    fn_metrics = []
    for fn in functions:
        start = fn.get("start_line", 1) - 1
        end = fn.get("end_line", start + 1)
        fn_lines = lines[start:end]
        fn_source = "\n".join(fn_lines)

        # Proxy cyclomatic: count branching keywords + 1
        cc = _proxy_cyclomatic(fn_source)
        total_cc += cc
        fn_metrics.append({
            "name": fn.get("name", "anonymous"),
            "type": "function",
            "line": fn.get("start_line", 0),
            "cyclomatic_complexity": cc,
            "rank": _cc_rank_simple(cc),
            "label": _get_complexity_label(cc),
        })

    metrics["function_metrics"] = fn_metrics
    metrics["cyclomatic_complexity"] = (
        total_cc / len(functions) if functions else 0.0
    )
    metrics["max_cyclomatic_complexity"] = (
        max((f["cyclomatic_complexity"] for f in fn_metrics), default=0)
    )


_BRANCH_KEYWORDS = frozenset([
    "if", "elif", "else", "for", "while", "case", "catch",
    "except", "&&", "||", "?", "switch",
])


def _proxy_cyclomatic(source: str) -> int:
    """Rough cyclomatic complexity: count branch keywords + 1."""
    count = 1
    tokens = source.split()
    for token in tokens:
        clean = token.strip("(){}[];,")
        if clean in _BRANCH_KEYWORDS:
            count += 1
    return count


def _cc_rank_simple(cc: int) -> str:
    if cc <= 5:
        return "A"
    if cc <= 10:
        return "B"
    if cc <= 15:
        return "C"
    if cc <= 20:
        return "D"
    if cc <= 25:
        return "E"
    return "F"


def compute_cognitive_complexity(source: str, lang: ProgrammingLanguage) -> int:
    """Compute cognitive complexity (simplified Sonar model).

    Increments for: nesting, recursion, logical operators, jumps.
    """
    lines = source.splitlines()
    total = 0
    nesting = 0

    nesting_starters = frozenset(["if", "else", "elif", "for", "while", "try", "except", "switch"])
    nesting_enders = frozenset(["}", "end"])

    for line in lines:
        stripped = line.strip()
        first_word = stripped.split()[0] if stripped.split() else ""

        if first_word in nesting_starters:
            total += 1 + nesting  # +1 for presence, +nesting for depth
            nesting += 1
        elif first_word in nesting_enders:
            nesting = max(0, nesting - 1)
        elif "&&" in stripped or "||" in stripped:
            total += 1
        elif "break" in stripped or "continue" in stripped or "goto" in stripped:
            total += 1

    return total
