"""Language-specific AST extractors for functions, classes, and imports.

Each extractor navigates the tree-sitter AST for a specific language and
returns normalized dicts ready for DB insertion or embedding.
"""

from __future__ import annotations

from typing import Any

import structlog
from tree_sitter import Node

from app.core.constants import ProgrammingLanguage
from app.services.parser.tree_sitter_parser import find_nodes_by_type, node_text

logger = structlog.get_logger(__name__)

# ─── Type aliases ─────────────────────────────────────────────────────────────

FunctionInfo = dict[str, Any]
ClassInfo = dict[str, Any]
ImportInfo = dict[str, Any]


# ─── Dispatch tables ─────────────────────────────────────────────────────────

_FUNCTION_NODE_TYPES: dict[ProgrammingLanguage, list[str]] = {
    ProgrammingLanguage.PYTHON: ["function_definition", "async_function_definition"],
    ProgrammingLanguage.JAVASCRIPT: [
        "function_declaration", "function_expression",
        "arrow_function", "method_definition",
    ],
    ProgrammingLanguage.TYPESCRIPT: [
        "function_declaration", "function_expression",
        "arrow_function", "method_definition", "abstract_method_signature",
    ],
    ProgrammingLanguage.GO: ["function_declaration", "method_declaration"],
    ProgrammingLanguage.JAVA: ["method_declaration", "constructor_declaration"],
    ProgrammingLanguage.KOTLIN: ["function_declaration", "anonymous_function"],
    ProgrammingLanguage.RUST: ["function_item"],
    ProgrammingLanguage.RUBY: ["method", "singleton_method"],
    ProgrammingLanguage.PHP: ["function_definition", "method_declaration"],
    ProgrammingLanguage.C: ["function_definition"],
    ProgrammingLanguage.CPP: ["function_definition"],
    ProgrammingLanguage.SWIFT: ["function_declaration", "init_declaration"],
}

_CLASS_NODE_TYPES: dict[ProgrammingLanguage, list[str]] = {
    ProgrammingLanguage.PYTHON: ["class_definition"],
    ProgrammingLanguage.JAVASCRIPT: ["class_declaration", "class_expression"],
    ProgrammingLanguage.TYPESCRIPT: ["class_declaration", "class_expression", "interface_declaration"],
    ProgrammingLanguage.GO: ["type_declaration"],  # struct types
    ProgrammingLanguage.JAVA: ["class_declaration", "interface_declaration", "enum_declaration"],
    ProgrammingLanguage.KOTLIN: ["class_declaration", "object_declaration", "interface_declaration"],
    ProgrammingLanguage.RUST: ["struct_item", "impl_item", "trait_item", "enum_item"],
    ProgrammingLanguage.RUBY: ["class", "module"],
    ProgrammingLanguage.PHP: ["class_declaration", "interface_declaration", "trait_declaration"],
    ProgrammingLanguage.CPP: ["class_specifier", "struct_specifier"],
    ProgrammingLanguage.SWIFT: ["class_declaration", "struct_declaration", "protocol_declaration"],
}

_IMPORT_NODE_TYPES: dict[ProgrammingLanguage, list[str]] = {
    ProgrammingLanguage.PYTHON: ["import_statement", "import_from_statement"],
    ProgrammingLanguage.JAVASCRIPT: ["import_statement"],
    ProgrammingLanguage.TYPESCRIPT: ["import_statement"],
    ProgrammingLanguage.GO: ["import_declaration"],
    ProgrammingLanguage.JAVA: ["import_declaration"],
    ProgrammingLanguage.KOTLIN: ["import_header"],
    ProgrammingLanguage.RUST: ["use_declaration"],
    ProgrammingLanguage.RUBY: ["call"],  # require / require_relative
    ProgrammingLanguage.PHP: ["require_expression", "include_expression", "use_declaration"],
    ProgrammingLanguage.C: ["preproc_include"],
    ProgrammingLanguage.CPP: ["preproc_include", "using_declaration"],
    ProgrammingLanguage.SWIFT: ["import_declaration"],
}


# ─── Function Extraction ─────────────────────────────────────────────────────

def extract_functions(
    root: Node,
    source: bytes,
    lang: ProgrammingLanguage,
    file_path: str,
) -> list[FunctionInfo]:
    """Extract all function/method definitions from an AST."""
    node_types = _FUNCTION_NODE_TYPES.get(lang, [])
    functions: list[FunctionInfo] = []

    for node_type in node_types:
        for node in find_nodes_by_type(root, node_type):
            info = _extract_function_info(node, source, lang, file_path)
            if info:
                functions.append(info)

    return functions


def _extract_function_info(
    node: Node,
    source: bytes,
    lang: ProgrammingLanguage,
    file_path: str,
) -> FunctionInfo | None:
    """Extract normalized function info from a single node."""
    name = _get_function_name(node, source, lang)
    if not name:
        return None

    body_text = node_text(node, source)
    params = _get_parameters(node, source, lang)
    docstring = _get_docstring(node, source, lang)
    return_type = _get_return_type(node, source, lang)
    decorators = _get_decorators(node, source, lang)
    is_async = _is_async_function(node, lang)

    start_line = node.start_point[0] + 1  # 1-indexed
    end_line = node.end_point[0] + 1

    return {
        "name": name,
        "qualified_name": name,  # Will be updated with class context if needed
        "file_path": file_path,
        "language": lang,
        "start_line": start_line,
        "end_line": end_line,
        "body": body_text,
        "parameters": params,
        "return_type": return_type,
        "docstring": docstring,
        "decorators": decorators,
        "is_async": is_async,
        "is_method": False,  # Updated by class extractor
        "class_name": None,  # Updated by class extractor
        "node_start_byte": node.start_byte,
        "node_end_byte": node.end_byte,
    }


def _get_function_name(node: Node, source: bytes, lang: ProgrammingLanguage) -> str | None:
    """Extract function name for each language."""
    if lang in (ProgrammingLanguage.PYTHON, ProgrammingLanguage.GO,
                ProgrammingLanguage.JAVA, ProgrammingLanguage.KOTLIN,
                ProgrammingLanguage.RUST, ProgrammingLanguage.RUBY,
                ProgrammingLanguage.PHP, ProgrammingLanguage.C,
                ProgrammingLanguage.CPP, ProgrammingLanguage.SWIFT):
        for child in node.children:
            if child.type == "identifier":
                return node_text(child, source)

    if lang in (ProgrammingLanguage.JAVASCRIPT, ProgrammingLanguage.TYPESCRIPT):
        for child in node.children:
            if child.type in ("identifier", "property_identifier"):
                return node_text(child, source)
        # Arrow functions may be assigned: `const foo = () => {}`
        # Name is inferred from parent assignment
        parent = node.parent
        if parent and parent.type in ("variable_declarator", "assignment_expression"):
            for child in parent.children:
                if child.type == "identifier":
                    return node_text(child, source)
    return None


def _get_parameters(node: Node, source: bytes, lang: ProgrammingLanguage) -> list[str]:
    """Extract parameter names from a function node."""
    params: list[str] = []
    param_types = {
        "parameters", "parameter_list", "formal_parameters",
        "param_list", "function_value_parameters",
    }
    for child in node.children:
        if child.type in param_types:
            for param_node in child.children:
                if param_node.type in (
                    "identifier", "typed_parameter", "parameter",
                    "required_parameter", "optional_parameter",
                    "simple_parameter",
                ):
                    # Get the identifier within typed params
                    ident = next(
                        (c for c in param_node.children if c.type == "identifier"),
                        None,
                    )
                    if ident:
                        params.append(node_text(ident, source))
                    elif param_node.type == "identifier":
                        params.append(node_text(param_node, source))
    return params


def _get_docstring(node: Node, source: bytes, lang: ProgrammingLanguage) -> str | None:
    """Extract docstring/JSDoc from a function body."""
    if lang == ProgrammingLanguage.PYTHON:
        # Python docstrings: first statement in body as string
        for child in node.children:
            if child.type == "block":
                for stmt in child.children:
                    if stmt.type == "expression_statement":
                        for s in stmt.children:
                            if s.type == "string":
                                return node_text(s, source).strip("'\"")
    if lang in (ProgrammingLanguage.JAVASCRIPT, ProgrammingLanguage.TYPESCRIPT):
        # JSDoc comment immediately before function
        prev = node.prev_sibling
        if prev and prev.type == "comment":
            comment = node_text(prev, source)
            if comment.startswith("/**"):
                return comment
    return None


def _get_return_type(node: Node, source: bytes, lang: ProgrammingLanguage) -> str | None:
    """Extract return type annotation if present."""
    for child in node.children:
        if child.type in ("type", "type_annotation", "return_type"):
            return node_text(child, source).lstrip(":").strip()
    return None


def _get_decorators(node: Node, source: bytes, lang: ProgrammingLanguage) -> list[str]:
    """Extract decorator names (Python / TypeScript)."""
    decorators: list[str] = []
    if lang in (ProgrammingLanguage.PYTHON, ProgrammingLanguage.TYPESCRIPT):
        parent = node.parent
        if parent:
            for sibling in parent.children:
                if sibling.end_byte > node.start_byte:
                    break
                if sibling.type in ("decorator", "decorator_expression"):
                    decorators.append(node_text(sibling, source))
    return decorators


def _is_async_function(node: Node, lang: ProgrammingLanguage) -> bool:
    """Check if a function is async."""
    for child in node.children:
        if child.type in ("async", "async_modifier"):
            return True
    return False


# ─── Class Extraction ─────────────────────────────────────────────────────────

def extract_classes(
    root: Node,
    source: bytes,
    lang: ProgrammingLanguage,
    file_path: str,
) -> list[ClassInfo]:
    """Extract all class/interface/struct definitions."""
    node_types = _CLASS_NODE_TYPES.get(lang, [])
    classes: list[ClassInfo] = []

    for node_type in node_types:
        for node in find_nodes_by_type(root, node_type):
            info = _extract_class_info(node, source, lang, file_path)
            if info:
                classes.append(info)

    return classes


def _extract_class_info(
    node: Node,
    source: bytes,
    lang: ProgrammingLanguage,
    file_path: str,
) -> ClassInfo | None:
    name = _get_class_name(node, source, lang)
    if not name:
        return None

    body_text = node_text(node, source)
    bases = _get_base_classes(node, source, lang)
    interfaces = _get_implemented_interfaces(node, source, lang)

    # Extract methods from the class body
    function_types = _FUNCTION_NODE_TYPES.get(lang, [])
    methods: list[str] = []
    for ft in function_types:
        for method_node in find_nodes_by_type(node, ft):
            method_name = _get_function_name(method_node, source, lang)
            if method_name:
                methods.append(method_name)

    return {
        "name": name,
        "file_path": file_path,
        "language": lang,
        "start_line": node.start_point[0] + 1,
        "end_line": node.end_point[0] + 1,
        "body": body_text,
        "base_classes": bases,
        "interfaces": interfaces,
        "methods": methods,
        "method_count": len(methods),
        "is_abstract": _is_abstract(node, source),
        "is_interface": node.type in ("interface_declaration", "abstract_method_signature", "trait_item"),
    }


def _get_class_name(node: Node, source: bytes, lang: ProgrammingLanguage) -> str | None:
    for child in node.children:
        if child.type in ("identifier", "type_identifier", "name"):
            return node_text(child, source)
    return None


def _get_base_classes(node: Node, source: bytes, lang: ProgrammingLanguage) -> list[str]:
    bases: list[str] = []
    for child in node.children:
        if child.type in ("argument_list", "superclass", "extends_clause", "type_list"):
            for sub in child.children:
                if sub.type in ("identifier", "type_identifier"):
                    bases.append(node_text(sub, source))
    return bases


def _get_implemented_interfaces(node: Node, source: bytes, lang: ProgrammingLanguage) -> list[str]:
    ifaces: list[str] = []
    for child in node.children:
        if child.type in ("implements_clause", "interface_type_list"):
            for sub in child.children:
                if sub.type in ("identifier", "type_identifier"):
                    ifaces.append(node_text(sub, source))
    return ifaces


def _is_abstract(node: Node, source: bytes) -> bool:
    for child in node.children:
        if child.type in ("abstract", "abstract_modifier"):
            return True
    return False


# ─── Import Extraction ────────────────────────────────────────────────────────

def extract_imports(
    root: Node,
    source: bytes,
    lang: ProgrammingLanguage,
) -> list[ImportInfo]:
    """Extract all import/include/use statements."""
    node_types = _IMPORT_NODE_TYPES.get(lang, [])
    imports: list[ImportInfo] = []

    for node_type in node_types:
        for node in find_nodes_by_type(root, node_type):
            info = _extract_import_info(node, source, lang)
            if info:
                imports.append(info)

    return imports


def _extract_import_info(
    node: Node,
    source: bytes,
    lang: ProgrammingLanguage,
) -> ImportInfo | None:
    raw = node_text(node, source).strip()

    # Normalize module name
    module = _parse_module_name(node, source, lang)
    if not module:
        module = raw

    return {
        "raw": raw,
        "module": module,
        "language": lang,
        "line": node.start_point[0] + 1,
        "is_stdlib": _is_stdlib_import(module, lang),
        "is_relative": module.startswith("."),
    }


def _parse_module_name(node: Node, source: bytes, lang: ProgrammingLanguage) -> str | None:
    """Extract the primary module identifier from an import node."""
    for child in node.children:
        if child.type in ("dotted_name", "module_name", "string", "string_literal",
                           "path", "identifier", "scoped_identifier"):
            text = node_text(child, source).strip("\"'")
            if text and not text.startswith(("import", "from", "require", "use")):
                return text
    return None


# Very simplified — only checks a few common stdlib prefixes
_STDLIB_PREFIXES: dict[ProgrammingLanguage, set[str]] = {
    ProgrammingLanguage.PYTHON: {"os", "sys", "re", "json", "math", "typing", "pathlib",
                                  "collections", "datetime", "functools", "itertools", "io",
                                  "logging", "threading", "asyncio", "abc", "dataclasses"},
    ProgrammingLanguage.GO: {"fmt", "os", "io", "net", "sync", "time", "math", "sort",
                              "strings", "strconv", "bytes", "bufio", "errors", "context"},
    ProgrammingLanguage.JAVASCRIPT: set(),
    ProgrammingLanguage.TYPESCRIPT: set(),
    ProgrammingLanguage.JAVA: {"java.lang", "java.util", "java.io", "java.nio", "java.net"},
    ProgrammingLanguage.RUST: {"std", "core", "alloc"},
}


def _is_stdlib_import(module: str, lang: ProgrammingLanguage) -> bool:
    prefixes = _STDLIB_PREFIXES.get(lang, set())
    root_module = module.split(".")[0].split("/")[0]
    return root_module in prefixes
