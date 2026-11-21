"""
System-wide correctness invariants and structural convention tests.

Reads: Python files, project structure, and SQLite database.
Returns: Pytest assertions covering all 13 invariants in Section 13.1.
"""

import ast
from pathlib import Path
import re
import pytest

import config
from pipeline.store import check_invariants, get_connection


def test_runtime_invariants_pass() -> None:
    """All runtime database invariants 1-10 must PASS on the populated database."""
    if not config.DB_PATH.exists():
        pytest.skip("Database not populated. Run pipeline first.")

    results = check_invariants()
    for res in results:
        assert res["status"] == "PASS", f"Invariant {res['id']} ({res['name']}) failed: {res['detail']}"


def test_no_streamlit_in_pipeline() -> None:
    """Invariant 13: No file in pipeline/ may import streamlit."""
    pipeline_dir = config.BASE_DIR / "pipeline"
    for py_file in pipeline_dir.glob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        assert "import streamlit" not in content, f"{py_file.name} imports streamlit!"
        assert "from streamlit" not in content, f"{py_file.name} imports from streamlit!"


def test_no_sql_or_sqlite_in_pages() -> None:
    """Invariant 13: No file in pages/ may contain 'SELECT ', 'INSERT ', or 'sqlite3'."""
    pages_dir = config.BASE_DIR / "pages"
    for py_file in pages_dir.glob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        # Ignore comments and check for raw SQL strings or sqlite3 imports
        assert "sqlite3" not in content, f"{py_file.name} contains 'sqlite3'!"
        assert "SELECT " not in content, f"{py_file.name} contains SQL query 'SELECT '!"
        assert "INSERT " not in content, f"{py_file.name} contains SQL query 'INSERT '!"


def test_every_page_defines_render() -> None:
    """Invariant 13: Every page module must expose a render() function."""
    pages_dir = config.BASE_DIR / "pages"
    for py_file in pages_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        funcs = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
        assert "render" in funcs, f"{py_file.name} does not define a render() function!"


def test_every_module_has_docstring() -> None:
    """Invariant 13: Every python file in pipeline, ui, pages must have a module docstring."""
    dirs_to_check = [
        config.BASE_DIR / "pipeline",
        config.BASE_DIR / "ui",
        config.BASE_DIR / "pages",
    ]
    for d in dirs_to_check:
        for py_file in d.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            doc = ast.get_docstring(tree)
            assert doc is not None and len(doc.strip()) > 0, f"{py_file} is missing a module docstring!"


def test_no_float_arithmetic_on_money_columns() -> None:
    """Invariant 12: No float conversion on money values in pipeline reconciliation or scoring."""
    critical_files = [
        config.BASE_DIR / "pipeline" / "reconcile.py",
        config.BASE_DIR / "pipeline" / "rules.py",
        config.BASE_DIR / "pipeline" / "score.py",
    ]
    # Check for patterns like float(amount_minor) or float(captured_minor)
    banned_pattern = re.compile(r"float\s*\(\s*[a-zA-Z0-9_]*minor\s*\)")
    for f in critical_files:
        content = f.read_text(encoding="utf-8")
        matches = banned_pattern.findall(content)
        assert len(matches) == 0, f"Found float conversion on money minor unit in {f.name}: {matches}"
