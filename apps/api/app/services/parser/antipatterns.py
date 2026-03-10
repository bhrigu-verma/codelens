"""Antipattern and code smell detection.

Detects: god class, long method, deep nesting, magic numbers,
duplicate code blocks, dead code, hardcoded secrets.
"""

from __future__ import annotations

import re
from typing import Any

import structlog

from app.core.constants import IssueSeverity, IssueType, ProgrammingLanguage

logger = structlog.get_logger(__name__)

# ─── Thresholds ───────────────────────────────────────────────────────────────
GOD_CLASS_METHOD_THRESHOLD = 20        # More methods than this = god class
GOD_CLASS_LOC_THRESHOLD = 500          # More lines than this = god class
LONG_METHOD_LOC_THRESHOLD = 50         # Lines
LONG_METHOD_CC_THRESHOLD = 15          # Cyclomatic complexity
DEEP_NESTING_THRESHOLD = 4             # Indentation levels
MAGIC_NUMBER_PATTERN = re.compile(
    r"(?<!['\"\w])\b(\d{2,})\b(?!['\"\w])"  # Numbers 10+ not in strings
)
DUPLICATE_MIN_LINES = 8                # Minimum lines for a duplicate block
DUPLICATE_MIN_TOKENS = 50

# Secret patterns (simple heuristic)
_SECRET_PATTERNS = [
    re.compile(r'(?i)(password|passwd|pwd|secret|api_?key|auth_?token)\s*[=:]\s*["\'](?!.*{{)(.{8,})["\']'),
    re.compile(r'(?i)(aws_?access_?key_?id|aws_?secret)\s*[=:]\s*["\'](.{16,})["\']'),
    re.compile(r'-----BEGIN (?:RSA )?PRIVATE KEY-----'),
    re.compile(r'(?i)bearer\s+[A-Za-z0-9\-._~+/]{20,}'),
]


# ─── Public API ───────────────────────────────────────────────────────────────

def detect_antipatterns(
    source: str,
    lang: ProgrammingLanguage,
    file_path: str,
    functions: list[dict],
    classes: list[dict],
    file_metrics: dict,
) -> list[dict[str, Any]]:
    """Run all antipattern detectors and return a flat list of issues."""
    issues: list[dict[str, Any]] = []

    issues.extend(_detect_god_classes(classes, source, file_path))
    issues.extend(_detect_long_methods(functions, source, file_path, file_metrics))
    issues.extend(_detect_deep_nesting(source, file_path))
    issues.extend(_detect_magic_numbers(source, file_path, lang))
    issues.extend(_detect_hardcoded_secrets(source, file_path))
    issues.extend(_detect_duplicate_blocks(functions, source, file_path))

    return issues


# ─── God Class ────────────────────────────────────────────────────────────────

def _detect_god_classes(
    classes: list[dict],
    source: str,
    file_path: str,
) -> list[dict[str, Any]]:
    issues = []
    lines = source.splitlines()
    for cls in classes:
        method_count = cls.get("method_count", 0)
        start = cls.get("start_line", 1)
        end = cls.get("end_line", start)
        class_loc = end - start + 1
        class_lines = lines[start - 1:end]
        sloc = sum(1 for l in class_lines if l.strip() and not l.strip().startswith(("#", "//")))

        reasons = []
        if method_count >= GOD_CLASS_METHOD_THRESHOLD:
            reasons.append(f"{method_count} methods (threshold: {GOD_CLASS_METHOD_THRESHOLD})")
        if sloc >= GOD_CLASS_LOC_THRESHOLD:
            reasons.append(f"{sloc} SLOC (threshold: {GOD_CLASS_LOC_THRESHOLD})")

        if reasons:
            issues.append(_make_issue(
                issue_type=IssueType.GOD_CLASS,
                severity=IssueSeverity.MEDIUM,
                file_path=file_path,
                line=start,
                title=f"God Class: {cls.get('name', '?')}",
                description=f"Class is too large. {'; '.join(reasons)}. "
                            "Consider splitting into smaller, focused classes.",
                suggestion=f"Break `{cls.get('name')}` into multiple classes following Single Responsibility Principle.",
                context={"class_name": cls.get("name"), "methods": method_count, "loc": class_loc},
            ))
    return issues


# ─── Long Method ─────────────────────────────────────────────────────────────

def _detect_long_methods(
    functions: list[dict],
    source: str,
    file_path: str,
    file_metrics: dict,
) -> list[dict[str, Any]]:
    issues = []
    lines = source.splitlines()
    fn_metrics_by_name = {
        m["name"]: m for m in file_metrics.get("function_metrics", [])
    }

    for fn in functions:
        name = fn.get("name", "?")
        start = fn.get("start_line", 1)
        end = fn.get("end_line", start)
        fn_loc = end - start + 1
        fn_lines = lines[start - 1:end]
        fn_sloc = sum(1 for l in fn_lines if l.strip() and not l.strip().startswith(("#", "//")))

        fm = fn_metrics_by_name.get(name, {})
        cc = fm.get("cyclomatic_complexity", 0)

        if fn_sloc > LONG_METHOD_LOC_THRESHOLD or cc > LONG_METHOD_CC_THRESHOLD:
            severity = IssueSeverity.HIGH if (fn_sloc > 100 or cc > 25) else IssueSeverity.MEDIUM
            reasons = []
            if fn_sloc > LONG_METHOD_LOC_THRESHOLD:
                reasons.append(f"{fn_sloc} SLOC")
            if cc > LONG_METHOD_CC_THRESHOLD:
                reasons.append(f"cyclomatic complexity {cc}")
            issues.append(_make_issue(
                issue_type=IssueType.LONG_METHOD,
                severity=severity,
                file_path=file_path,
                line=start,
                title=f"Long Method: {name}()",
                description=f"Function is too complex: {', '.join(reasons)}.",
                suggestion=f"Extract sub-functions from `{name}` to reduce its size and complexity.",
                context={"function_name": name, "loc": fn_loc, "sloc": fn_sloc, "cyclomatic": cc},
            ))
    return issues


# ─── Deep Nesting ─────────────────────────────────────────────────────────────

def _detect_deep_nesting(source: str, file_path: str) -> list[dict[str, Any]]:
    """Detect lines with excessive indentation nesting."""
    issues = []
    max_nesting = 0
    max_line = 0

    for i, line in enumerate(source.splitlines(), start=1):
        stripped = line.lstrip()
        if not stripped:
            continue
        indent = len(line) - len(stripped)
        # Assume 4-space or 2-space tabs
        nesting = indent // 4 if (indent % 4 == 0 and indent > 0) else indent // 2
        if nesting > max_nesting:
            max_nesting = nesting
            max_line = i

    if max_nesting > DEEP_NESTING_THRESHOLD:
        issues.append(_make_issue(
            issue_type=IssueType.DEEP_NESTING,
            severity=IssueSeverity.MEDIUM,
            file_path=file_path,
            line=max_line,
            title="Deeply Nested Code",
            description=f"Code reaches nesting level {max_nesting} (threshold: {DEEP_NESTING_THRESHOLD}).",
            suggestion="Extract nested blocks into separate functions or use early-return patterns.",
            context={"max_nesting": max_nesting},
        ))
    return issues


# ─── Magic Numbers ────────────────────────────────────────────────────────────

def _detect_magic_numbers(
    source: str,
    file_path: str,
    lang: ProgrammingLanguage,
) -> list[dict[str, Any]]:
    issues = []
    seen = set()

    for i, line in enumerate(source.splitlines(), start=1):
        stripped = line.strip()
        # Skip comments and string-heavy lines
        if stripped.startswith(("#", "//", "*", "/*", '"', "'")):
            continue
        for match in MAGIC_NUMBER_PATTERN.finditer(stripped):
            val = match.group(1)
            # Skip common constants: 0, 1, 2, 10, 100, 1000, power-of-two
            if int(val) in {0, 1, 2, 10, 100, 1000, 255, 256, 1024, 65536}:
                continue
            if val not in seen:
                seen.add(val)
                issues.append(_make_issue(
                    issue_type=IssueType.MAGIC_NUMBER,
                    severity=IssueSeverity.LOW,
                    file_path=file_path,
                    line=i,
                    title=f"Magic Number: {val}",
                    description=f"Literal number `{val}` is used without a named constant.",
                    suggestion=f"Replace `{val}` with a named constant that explains its purpose.",
                    context={"value": val},
                ))
    return issues


# ─── Hardcoded Secrets ────────────────────────────────────────────────────────

def _detect_hardcoded_secrets(source: str, file_path: str) -> list[dict[str, Any]]:
    issues = []
    for i, line in enumerate(source.splitlines(), start=1):
        for pattern in _SECRET_PATTERNS:
            if pattern.search(line):
                issues.append(_make_issue(
                    issue_type=IssueType.HARDCODED_SECRET,
                    severity=IssueSeverity.CRITICAL,
                    file_path=file_path,
                    line=i,
                    title="Hardcoded Secret Detected",
                    description="Sensitive value appears to be hardcoded in source code.",
                    suggestion="Move secrets to environment variables or a secrets manager.",
                    context={"line_preview": line.strip()[:80]},
                ))
                break  # One issue per line
    return issues


# ─── Duplicate Code ───────────────────────────────────────────────────────────

def _detect_duplicate_blocks(
    functions: list[dict],
    source: str,
    file_path: str,
) -> list[dict[str, Any]]:
    """Detect similar function bodies (token-based similarity)."""
    issues = []
    lines = source.splitlines()

    # Build normalized fingerprints
    fingerprints: dict[str, list[tuple[str, int]]] = {}
    for fn in functions:
        name = fn.get("name", "?")
        start = fn.get("start_line", 1)
        end = fn.get("end_line", start)
        fn_lines = lines[start - 1:end]
        if len(fn_lines) < DUPLICATE_MIN_LINES:
            continue
        normalized = _normalize_code_block(fn_lines)
        if len(normalized.split()) < DUPLICATE_MIN_TOKENS:
            continue
        fingerprints.setdefault(normalized, []).append((name, start))

    for normalized, occurrences in fingerprints.items():
        if len(occurrences) >= 2:
            names = [o[0] for o in occurrences]
            lines_list = [o[1] for o in occurrences]
            issues.append(_make_issue(
                issue_type=IssueType.DUPLICATE_CODE,
                severity=IssueSeverity.MEDIUM,
                file_path=file_path,
                line=lines_list[0],
                title=f"Duplicate Code: {names[0]}() and {names[1]}()",
                description=f"Functions {', '.join(names)} have identical or near-identical implementations.",
                suggestion="Extract the shared logic into a reusable helper function.",
                context={"functions": names, "lines": lines_list},
            ))
    return issues


def _normalize_code_block(lines: list[str]) -> str:
    """Normalize a code block for comparison (strip comments, normalize whitespace)."""
    normalized = []
    for line in lines:
        stripped = line.strip()
        # Strip comment lines
        if stripped.startswith(("#", "//", "*", "/*")):
            continue
        # Strip inline comments
        stripped = re.sub(r"#.*$", "", stripped)
        stripped = re.sub(r"//.*$", "", stripped)
        # Normalize string literals
        stripped = re.sub(r'"[^"]*"', '""', stripped)
        stripped = re.sub(r"'[^']*'", "''", stripped)
        # Normalize variable names (optional: can be a heavier transform)
        normalized.append(stripped)
    return " ".join(normalized)


# ─── Helper ───────────────────────────────────────────────────────────────────

def _make_issue(
    issue_type: IssueType,
    severity: IssueSeverity,
    file_path: str,
    line: int,
    title: str,
    description: str,
    suggestion: str,
    context: dict | None = None,
) -> dict[str, Any]:
    return {
        "type": issue_type,
        "severity": severity,
        "file_path": file_path,
        "line": line,
        "title": title,
        "description": description,
        "suggestion": suggestion,
        "context": context or {},
    }
