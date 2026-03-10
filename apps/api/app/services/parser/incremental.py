"""Incremental analysis — only re-parse files changed since last analysis.

Uses git diff to find changed files and compares content hashes
to avoid redundant tree-sitter parsing.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import structlog

from app.core.constants import EXTENSION_TO_LANGUAGE, ProgrammingLanguage

logger = structlog.get_logger(__name__)


def get_changed_files(
    repo_path: str | Path,
    base_commit: str,
    head_commit: str = "HEAD",
) -> list[dict[str, Any]]:
    """Get files changed between two git commits.

    Returns a list of dicts with:
        - path: relative file path
        - status: 'added' | 'modified' | 'deleted' | 'renamed'
        - old_path: old path if renamed
        - language: detected language
    """
    try:
        import git  # GitPython

        repo = git.Repo(str(repo_path))
        base = repo.commit(base_commit)
        head = repo.commit(head_commit)
        diff = base.diff(head)

        changed: list[dict[str, Any]] = []
        for d in diff:
            # Determine file path and status
            if d.deleted_file:
                status = "deleted"
                path = d.a_path
                old_path = None
            elif d.new_file:
                status = "added"
                path = d.b_path
                old_path = None
            elif d.renamed_file:
                status = "renamed"
                path = d.b_path
                old_path = d.a_path
            else:
                status = "modified"
                path = d.b_path
                old_path = None

            lang = _detect_language_from_path(path)
            if lang == ProgrammingLanguage.UNKNOWN:
                continue

            changed.append({
                "path": path,
                "status": status,
                "old_path": old_path,
                "language": lang,
            })

        logger.info(
            "incremental_diff_computed",
            base=base_commit[:8],
            head=head_commit,
            changed_count=len(changed),
        )
        return changed

    except ImportError:
        logger.warning("gitpython_not_available_falling_back_to_hash")
        return []
    except Exception as e:
        logger.error("git_diff_failed", error=str(e))
        return []


def build_file_hash_map(
    repo_path: str | Path,
    file_paths: list[str] | None = None,
) -> dict[str, str]:
    """Build a mapping of relative_path → content_sha256.

    If file_paths is None, scans all supported source files.
    """
    repo_path = Path(repo_path)
    hash_map: dict[str, str] = {}

    paths = (
        [repo_path / p for p in file_paths]
        if file_paths
        else list(repo_path.rglob("*"))
    )

    for abs_path in paths:
        if not abs_path.is_file():
            continue
        lang = _detect_language_from_path(str(abs_path))
        if lang == ProgrammingLanguage.UNKNOWN:
            continue
        try:
            content = abs_path.read_bytes()
            file_hash = hashlib.sha256(content).hexdigest()
            rel_path = str(abs_path.relative_to(repo_path))
            hash_map[rel_path] = file_hash
        except OSError:
            continue

    return hash_map


def filter_changed_files(
    repo_path: str | Path,
    previous_hashes: dict[str, str],
) -> dict[str, str]:
    """Compare current file hashes against previous hashes.

    Returns a dict of relative_path → current_hash for files that
    are new or have changed content.
    """
    current_hashes = build_file_hash_map(repo_path)
    changed: dict[str, str] = {}

    for path, current_hash in current_hashes.items():
        if previous_hashes.get(path) != current_hash:
            changed[path] = current_hash

    deleted = set(previous_hashes.keys()) - set(current_hashes.keys())

    logger.info(
        "incremental_hash_diff",
        new_or_changed=len(changed),
        deleted=len(deleted),
        total=len(current_hashes),
    )
    return changed


def parse_incremental(
    repo_path: str | Path,
    previous_hashes: dict[str, str],
) -> tuple[list[Any], list[str]]:
    """Parse only changed files, skipping unchanged ones.

    Returns:
        (parsed_files, deleted_paths)
    """
    from app.services.parser.tree_sitter_parser import parse_file, ParsedFile

    repo_path = Path(repo_path)
    changed_hashes = filter_changed_files(repo_path, previous_hashes)

    deleted_paths = [
        p for p in previous_hashes
        if p not in build_file_hash_map(repo_path)
    ]

    parsed: list[ParsedFile] = []
    for rel_path in changed_hashes:
        abs_path = repo_path / rel_path
        try:
            pf = parse_file(abs_path)
            parsed.append(pf)
        except Exception as e:
            logger.warning("incremental_parse_failed", path=rel_path, error=str(e))

    logger.info(
        "incremental_parse_complete",
        parsed=len(parsed),
        deleted=len(deleted_paths),
    )
    return parsed, deleted_paths


def _detect_language_from_path(path: str) -> ProgrammingLanguage:
    ext = Path(path).suffix.lower()
    return EXTENSION_TO_LANGUAGE.get(ext, ProgrammingLanguage.UNKNOWN)
