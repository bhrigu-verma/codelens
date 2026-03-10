"""Tests for the tree-sitter parser and extractors."""
from __future__ import annotations

import pytest
from app.services.parser.extractors import extract_functions, extract_classes, extract_imports
from app.services.parser.metrics import compute_file_metrics
from app.services.parser.antipatterns import detect_antipatterns
from tests.conftest import SAMPLE_PYTHON, SAMPLE_JAVASCRIPT


# ─── Python parser tests ─────────────────────────────────────────────────────

class TestPythonExtraction:
    def test_extract_functions(self):
        fns = extract_functions(SAMPLE_PYTHON, "python")
        names = [f["name"] for f in fns]
        assert "add" in names
        assert "factorial" in names

    def test_extract_class(self):
        classes = extract_classes(SAMPLE_PYTHON, "python")
        assert len(classes) >= 1
        assert classes[0]["name"] == "Calculator"

    def test_function_has_docstring(self):
        fns = extract_functions(SAMPLE_PYTHON, "python")
        add_fn = next(f for f in fns if f["name"] == "add")
        assert add_fn.get("docstring") is not None

    def test_function_line_numbers(self):
        fns = extract_functions(SAMPLE_PYTHON, "python")
        add_fn = next(f for f in fns if f["name"] == "add")
        assert add_fn["start_line"] >= 1
        assert add_fn["end_line"] >= add_fn["start_line"]

    def test_class_method_count(self):
        classes = extract_classes(SAMPLE_PYTHON, "python")
        calc = next(c for c in classes if c["name"] == "Calculator")
        assert calc["methods_count"] >= 2  # __init__ + compute


class TestPythonMetrics:
    def test_compute_metrics_returns_dict(self):
        metrics = compute_file_metrics(SAMPLE_PYTHON, "python")
        assert "cyclomatic_complexity" in metrics
        assert "loc" in metrics
        assert "sloc" in metrics
        assert metrics["loc"] > 0
        assert metrics["sloc"] > 0

    def test_loc_counts_lines(self):
        metrics = compute_file_metrics(SAMPLE_PYTHON, "python")
        expected_loc = len(SAMPLE_PYTHON.splitlines())
        assert metrics["loc"] == expected_loc

    def test_complexity_positive(self):
        metrics = compute_file_metrics(SAMPLE_PYTHON, "python")
        assert metrics["cyclomatic_complexity"] > 0


class TestAntipatternDetection:
    def test_no_false_positives_on_clean_code(self):
        issues = detect_antipatterns(SAMPLE_PYTHON, "python", "sample.py")
        # Clean short code should have minimal issues
        high_sev = [i for i in issues if i.get("severity") in ("critical", "high")]
        assert len(high_sev) == 0

    def test_detects_hardcoded_secret(self):
        code = 'password = "supersecret123"\napi_key = "sk-abcdefghijklmn"'
        issues = detect_antipatterns(code, "python", "config.py")
        types = [i["issue_type"] for i in issues]
        assert "hardcoded_secret" in types

    def test_detects_magic_number(self):
        code = "\n".join(["x = 1"] + [f"y = {i}" for i in range(10, 20)])
        issues = detect_antipatterns(code, "python", "magic.py")
        types = [i["issue_type"] for i in issues]
        assert "magic_number" in types

    def test_detects_long_method(self):
        long_fn = "def long_func():\n" + "\n".join(
            [f"    x{i} = {i}" for i in range(55)]
        )
        issues = detect_antipatterns(long_fn, "python", "long.py")
        types = [i["issue_type"] for i in issues]
        assert "long_method" in types


# ─── JavaScript parser tests ─────────────────────────────────────────────────

class TestJavaScriptExtraction:
    def test_extract_functions(self):
        fns = extract_functions(SAMPLE_JAVASCRIPT, "javascript")
        names = [f["name"] for f in fns]
        assert "greet" in names

    def test_extract_class(self):
        classes = extract_classes(SAMPLE_JAVASCRIPT, "javascript")
        assert any(c["name"] == "EventEmitter" for c in classes)

    def test_arrow_function(self):
        fns = extract_functions(SAMPLE_JAVASCRIPT, "javascript")
        names = [f["name"] for f in fns]
        assert "double" in names


# ─── Imports extraction tests ─────────────────────────────────────────────────

class TestImportsExtraction:
    def test_python_stdlib_import(self):
        code = "import os\nimport sys\nfrom pathlib import Path"
        imports = extract_imports(code, "python")
        module_names = [i["module"] for i in imports]
        assert "os" in module_names
        assert "sys" in module_names

    def test_js_import(self):
        code = 'import React from "react";\nimport { useState } from "react";'
        imports = extract_imports(code, "javascript")
        assert len(imports) >= 1
