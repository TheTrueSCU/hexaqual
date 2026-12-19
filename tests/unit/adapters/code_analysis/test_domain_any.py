"""Unit tests for AST domain/ports Any gate."""

from __future__ import annotations

from pathlib import Path

from hexaqual.adapters.code_analysis.domain_any import (
    check_file_domain_any,
    is_domain_or_ports_file,
)


def test_is_domain_or_ports_file(tmp_path: Path) -> None:
    """Verify layer path filtering for domain/, ports/, adapters/, and tests/."""
    assert is_domain_or_ports_file(tmp_path / "src" / "pkg" / "domain" / "models.py") is True
    assert is_domain_or_ports_file(tmp_path / "src" / "pkg" / "ports" / "repo.py") is True
    assert is_domain_or_ports_file(tmp_path / "src" / "pkg" / "adapters" / "db.py") is False
    assert is_domain_or_ports_file(tmp_path / "tests" / "unit" / "domain" / "test_m.py") is False
    assert is_domain_or_ports_file(tmp_path / "src" / "pkg" / "domain" / "README.md") is False


def test_check_file_domain_any_flags_and_ignores(tmp_path: Path) -> None:
    """Verify bare Any and typing.Any are flagged while docstrings/adapters are ignored."""
    domain_bad = tmp_path / "src" / "pkg" / "domain" / "bad.py"
    domain_bad.parent.mkdir(parents=True)
    domain_bad.write_text(
        "from typing import Any\nimport typing\n\ndef f(x: Any) -> typing.Any:\n    return x\n",
        encoding="utf-8",
    )
    violations = check_file_domain_any(domain_bad)
    assert len(violations) == 2
    assert "Bare 'Any' is disallowed" in violations[0]

    ports_clean = tmp_path / "src" / "pkg" / "ports" / "clean.py"
    ports_clean.parent.mkdir(parents=True)
    ports_clean.write_text(
        '"""Port docstring mentioning Any exception."""\n\ndef g(x: object) -> object:\n    return x\n',
        encoding="utf-8",
    )
    assert check_file_domain_any(ports_clean) == []
