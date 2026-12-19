"""AST-based gate disallowing ``Any`` annotations in ``domain/`` and ``ports/`` modules.

Notes/Architectural Intent:
    Enforces strict domain and port typing boundaries deterministically via
    Python's ``ast`` module so bare ``Any`` cannot creep back into core layers.
"""

from __future__ import annotations

import ast
from pathlib import Path

__all__ = [
    "check_file_domain_any",
    "is_domain_or_ports_file",
]


def is_domain_or_ports_file(py_file: Path) -> bool:
    """Return True if ``py_file`` is a Python module under ``domain/`` or ``ports/``.

    Args:
        py_file: Candidate Python file path.

    Returns:
        True when ``py_file`` has ``.py`` suffix and ``domain`` or ``ports``
        in its path parts (excluding ``tests``).

    Notes/Architectural Intent:
        Restricts the ``Any`` gate to inward hexagonal layers (``domain/`` and
        ``ports/``) without flagging test doubles or outer adapter glue.
    """
    if py_file.suffix != ".py":
        return False
    parts = py_file.parts
    if "tests" in parts:
        return False
    return "domain" in parts or "ports" in parts


def check_file_domain_any(py_file: Path) -> list[str]:
    """Inspect a Python file AST for bare ``Any`` references in ``domain/`` or ``ports/``.

    Args:
        py_file: Path to the Python file to inspect.

    Returns:
        List of formatted ``path:line:col: message`` violation strings.

    Notes/Architectural Intent:
        Uses AST inspection rather than regex so docstrings and comments
        mentioning the word "Any" are never falsely flagged.
    """
    if not is_domain_or_ports_file(py_file) or not py_file.is_file():
        return []

    source = py_file.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(py_file))
    except SyntaxError as exc:
        return [f"{py_file}:{exc.lineno or 1}: SyntaxError while checking Any: {exc.msg}"]

    violations: list[str] = []
    for node in ast.walk(tree):
        is_bare_any = isinstance(node, ast.Name) and node.id == "Any"
        is_typing_any = (
            isinstance(node, ast.Attribute)
            and node.attr == "Any"
            and isinstance(node.value, ast.Name)
            and node.value.id == "typing"
        )
        if is_bare_any or is_typing_any:
            violations.append(
                f"{py_file}:{node.lineno}:{node.col_offset + 1}: "
                "Bare 'Any' is disallowed in domain/ and ports/"
            )

    return sorted(violations)
