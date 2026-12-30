"""Unit tests for hexaqual.adapters.hooks.runner."""

from __future__ import annotations

import pytest
from rich.console import Console

from hexaqual.adapters.hooks.runner import (
    HookCheckSpec,
    filter_checks_for_files,
    get_stage_checks,
    run_stage_hooks,
)


def test_get_stage_checks_returns_expected_stages() -> None:
    """Verify pre-commit and pre-push check sets and invalid stage rejection."""
    pre_commit_names = {c.name for c in get_stage_checks("pre-commit")}
    assert "sanity" in pre_commit_names
    assert "usage-docs" in pre_commit_names
    assert "iac" in pre_commit_names
    assert "workflows" in pre_commit_names

    pre_push_names = {c.name for c in get_stage_checks("pre-push")}
    assert pre_push_names == {"sanity", "affected-tests", "linter"}

    with pytest.raises(ValueError, match="Unsupported hook stage"):
        get_stage_checks("invalid-stage")


def test_filter_checks_for_files_matches_patterns_and_skips() -> None:
    """Verify regex filtering, always_run, and explicit skip behavior."""
    checks = [
        HookCheckSpec("always", "pre-commit", lambda _f: None, always_run=True),
        HookCheckSpec(
            "py-only",
            "pre-commit",
            lambda _f: None,
            file_pattern=r"\.py$",
        ),
        HookCheckSpec("skipped", "pre-commit", lambda _f: None, always_run=True),
    ]
    plan = filter_checks_for_files(checks, ["README.md", "src/app.py"], skip={"skipped"})
    by_name = {spec.name: matched for spec, matched in plan}
    assert by_name["always"] == ["README.md", "src/app.py"]
    assert by_name["py-only"] == ["src/app.py"]
    assert by_name["skipped"] is None

    no_match = filter_checks_for_files(checks, ["README.md"])
    no_match_by_name = {spec.name: matched for spec, matched in no_match}
    assert no_match_by_name["py-only"] is None


def test_run_stage_hooks_reports_pass_skip_and_fail() -> None:
    """Verify umbrella runner returns 0 on pass and 1 on failure."""
    executed: list[str] = []

    ok_checks = [
        HookCheckSpec(
            "one",
            "pre-commit",
            lambda _f: executed.append("one"),
            always_run=True,
        ),
        HookCheckSpec(
            "two",
            "pre-commit",
            lambda _f: executed.append("two"),
            file_pattern=r"\.tf$",
        ),
    ]
    code_ok = run_stage_hooks(
        "pre-commit",
        files=["src/main.py"],
        checks=ok_checks,
        console=Console(quiet=True),
    )
    assert code_ok == 0
    assert executed == ["one"]

    def _boom(_f: list[str]) -> None:
        raise RuntimeError("boom")

    fail_checks = [
        HookCheckSpec("broken", "pre-commit", _boom, always_run=True),
    ]
    code_fail = run_stage_hooks(
        "pre-commit",
        files=["src/main.py"],
        checks=fail_checks,
        console=Console(quiet=True),
    )
    assert code_fail == 1
