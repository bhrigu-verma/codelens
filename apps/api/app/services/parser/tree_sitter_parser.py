"""Tree-sitter based multi-language code parser.

Loads language grammars, parses source files into ASTs,
and dispatches to per-language extractors.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import structlog
import tree_sitter_c as tsc
import tree_sitter_cpp as tscpp
import tree_sitter_go as tsgo
import tree_sitter_java as tsjava
import tree_sitter_javascript as tsjs
import tree_sitter_kotlin as tskotlin
import tree_sitter_php as tsphp
import tree_sitter_python as tspython
import tree_sitter_ruby as tsruby
import tree_sitter_rust as tsrust
import tree_sitter_swift as tsswift
import tree_sitter_typescript as tsts
from tree_sitter import Language, Node, Parser

from app.core.constants import (
    EXTENSION_TO_LANGUAGE,
    SKIP_DIRECTORIES,
    ProgrammingLanguage,
)
from app.core.exceptions import ParseError, UnsupportedLanguageError
from app.services.parser.metrics import compute_file_metrics
from app.services.parser.extractors import (
    extract_functions,
    extract_classes,
    extract_imports,
)

logger = structlog.get_logger(__name__)

# ─── Language Registry ────────────────────────────────────────────────────────

_LANGUAGE_MAP: dict[ProgrammingLanguage, Language] = {}


def _init_languages() -> None:
    """Build the language registry once (lazy)."""
    global _LANGUAGE_MAP
    if _LANGUAGE_MAP:
        return

    bindings: list[tuple[ProgrammingLanguage, Any]] = [
        (ProgrammingLanguage.PYTHON, tspython.language()),
        (ProgrammingLanguage.JAVASCRIPT, tsjs.language()),
        (ProgrammingLanguage.TYPESCRIPT, tsts.language_typescript()),
        (ProgrammingLanguage.GO, tsgo.language()),
        (ProgrammingLanguage.JAVA, tsjava.language()),
        (ProgrammingLanguage.KOTLIN, tskotlin.language()),
        (ProgrammingLanguage.RUST, tsrust.language()),
        (ProgrammingLanguage.RUBY, tsruby.language()),
        (ProgrammingLanguage.C, tsc.language()),
        (ProgrammingLanguage.CPP, tscpp.language()),
        (ProgrammingLanguage.SWIFT, tsswift.language()),
    ]
    # PHP has separate module/class grammars — use module
    try:
        _LANGUAGE_MAP[ProgrammingLanguage.PHP] = Language(tsphp.language_php())
    except Exception:
        logger.warning("php_grammar_load_failed")

    for lang, lang_ptr in bindings:
        try:
            _LANGUAGE_MAP[lang] = Language(lang_ptr)
        except Exception as e:
            logger.warning("language_grammar_load_failed", language=lang, error=str(e))


def get_language(lang: ProgrammingLanguage) -> Language:
    _init_languages()
    if lang not in _LANGUAGE_MAP:
        raise UnsupportedLanguageError(f"Language {lang!r} not loaded")
    return _LANGUAGE_MAP[lang]


def detect_language(file_path: str | Path) -> ProgrammingLanguage:
    """Detect programming language from file extension."""
    ext = Path(file_path).suffix.lower()
    return EXTENSION_TO_LANGUAGE.get(ext, ProgrammingLanguage.UNKNOWN)


# ─── ParsedFile Result ────────────────────────────────────────────────────────

class ParsedFile:
    """Result of parsing a single source file."""

    __slots__ = (
        "file_path",
        "language",
        "source",
        "content_hash",
        "tree",
        "functions",
        "classes",
        "imports",
        "metrics",
        "parse_errors",
    )

    def __init__(
        self,
        file_path: str,
        language: ProgrammingLanguage,
        source: str,
        content_hash: str,
        tree: Any,
        functions: list[dict],
        classes: list[dict],
        imports: list[dict],
        metrics: dict,
        parse_errors: list[str],
    ) -> None:
        self.file_path = file_path
        self.language = language
        self.source = source
        self.content_hash = content_hash
        self.tree = tree
        self.functions = functions
        self.classes = classes
        self.imports = imports
        self.metrics = metrics
        self.parse_errors = parse_errors


# ─── Core Parser ─────────────────────────────────────────────────────────────

def parse_file(file_path: str | Path, source: str | None = None) -> ParsedFile:
    """Parse a single source file and extract all symbols + metrics.

    Args:
        file_path: Absolute or relative path to the file.
        source: Source code as a string. If None, the file is read from disk.

    Returns:
        ParsedFile with functions, classes, imports, metrics.

    Raises:
        ParseError: If parsing fails.
        UnsupportedLanguageError: If the language is not supported.
    """
    file_path = Path(file_path)
    lang = detect_language(file_path)

    if lang == ProgrammingLanguage.UNKNOWN:
        raise UnsupportedLanguageError(f"No grammar for file: {file_path.name}")

    if source is None:
        try:
            source = file_path.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            raise ParseError(f"Could not read file {file_path}: {e}") from e

    content_hash = hashlib.sha256(source.encode()).hexdigest()
    source_bytes = source.encode("utf-8")

    try:
        language = get_language(lang)
        parser = Parser(language)
        tree = parser.parse(source_bytes)
    except UnsupportedLanguageError:
        raise
    except Exception as e:
        raise ParseError(f"tree-sitter parse failed for {file_path}: {e}") from e

    parse_errors: list[str] = []
    if tree.root_node.has_error:
        # Collect error nodes for diagnostics
        parse_errors = _collect_error_nodes(tree.root_node, source_bytes)

    # Extract symbols using language-specific extractors
    try:
        functions = extract_functions(tree.root_node, source_bytes, lang, str(file_path))
        classes = extract_classes(tree.root_node, source_bytes, lang, str(file_path))
        imports = extract_imports(tree.root_node, source_bytes, lang)
    except Exception as e:
        logger.warning("symbol_extraction_failed", file=str(file_path), error=str(e))
        functions, classes, imports = [], [], []

    # Compute complexity and quality metrics
    try:
        metrics = compute_file_metrics(source, lang, functions)
    except Exception as e:
        logger.warning("metrics_computation_failed", file=str(file_path), error=str(e))
        metrics = {}

    return ParsedFile(
        file_path=str(file_path),
        language=lang,
        source=source,
        content_hash=content_hash,
        tree=tree,
        functions=functions,
        classes=classes,
        imports=imports,
        metrics=metrics,
        parse_errors=parse_errors,
    )


def parse_repository(
    repo_path: str | Path,
    file_hashes: dict[str, str] | None = None,
) -> list[ParsedFile]:
    """Parse all supported source files in a repository directory.

    Args:
        repo_path: Root directory of the cloned repository.
        file_hashes: Known hash → skip if unchanged (for incremental updates).

    Returns:
        List of ParsedFile results (changed or new files only).
    """
    repo_path = Path(repo_path)
    results: list[ParsedFile] = []
    skipped = 0
    failed = 0

    for file_path in repo_path.rglob("*"):
        if not file_path.is_file():
            continue

        # Skip known irrelevant directories
        parts = set(file_path.relative_to(repo_path).parts)
        if parts & SKIP_DIRECTORIES:
            continue

        lang = detect_language(file_path)
        if lang == ProgrammingLanguage.UNKNOWN:
            continue

        # Skip if content hash unchanged (incremental)
        if file_hashes:
            try:
                source = file_path.read_text(encoding="utf-8", errors="replace")
                current_hash = hashlib.sha256(source.encode()).hexdigest()
                if file_hashes.get(str(file_path.relative_to(repo_path))) == current_hash:
                    skipped += 1
                    continue
            except OSError:
                continue

        try:
            parsed = parse_file(file_path)
            results.append(parsed)
        except (UnsupportedLanguageError, ParseError) as e:
            logger.debug("file_parse_skipped", path=str(file_path), reason=str(e))
            failed += 1
        except Exception as e:
            logger.warning("file_parse_error", path=str(file_path), error=str(e))
            failed += 1

    logger.info(
        "repository_parse_complete",
        parsed=len(results),
        skipped=skipped,
        failed=failed,
        repo=str(repo_path),
    )
    return results


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _collect_error_nodes(node: Node, source: bytes, max_errors: int = 10) -> list[str]:
    """Collect ERROR nodes from the AST for diagnostics."""
    errors: list[str] = []

    def _walk(n: Node) -> None:
        if len(errors) >= max_errors:
            return
        if n.type == "ERROR":
            text = source[n.start_byte:n.end_byte].decode("utf-8", errors="replace")
            errors.append(f"line {n.start_point[0] + 1}: {text[:80]!r}")
        for child in n.children:
            _walk(child)

    _walk(node)
    return errors


def node_text(node: Node, source: bytes) -> str:
    """Extract the text content of a tree-sitter node."""
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def find_nodes_by_type(root: Node, node_type: str) -> list[Node]:
    """BFS traversal to find all nodes of a given type."""
    results: list[Node] = []
    queue = [root]
    while queue:
        current = queue.pop(0)
        if current.type == node_type:
            results.append(current)
        queue.extend(current.children)
    return results
