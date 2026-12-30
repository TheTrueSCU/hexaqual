"""Unit tests for hexaqual.cli.hooks_runner."""

from __future__ import annotations

from pathlib import Path

import pytest
from rich.console import Console

from hexaqual.cli.hooks_runner import (
    HookCheckResult,
    HookCheckSpec,
    build_stage_workflow,
    filter_checks_for_files,
    format_markdown_summary,
    get_stage_checks,
    run_stage_hooks,
    write_step_summary,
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


def test_filter_checks_skips_agents_in_ci_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify managed .agents check stays active locally and auto-skips in CI."""
    checks = [
        HookCheckSpec(
            "agents",
            "pre-commit",
            lambda _f: None,
            file_pattern=r"^(\.agents/.*|pyproject\.toml|uv\.lock)$",
        ),
    ]
    monkeypatch.delenv("CI", raising=False)
    local_plan = {s.name: m for s, m in filter_checks_for_files(checks, ["pyproject.toml"])}
    assert local_plan["agents"] == ["pyproject.toml"]

    monkeypatch.setenv("CI", "true")
    ci_plan = {s.name: m for s, m in filter_checks_for_files(checks, ["pyproject.toml"])}
    assert ci_plan["agents"] is None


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
        write_summary=False,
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
        write_summary=False,
    )
    assert code_fail == 1


def test_build_stage_workflow_creates_hexaflow_dag() -> None:
    """Verify build_stage_workflow returns a runnable hexaflow Workflow."""
    results: list[HookCheckResult] = []
    wf = build_stage_workflow(
        "pre-push",
        checks=[
            HookCheckSpec("sanity", "pre-push", lambda _f: None, always_run=True),
            HookCheckSpec("linter", "pre-push", lambda _f: None, always_run=True),
        ],
        results=results,
    )
    state = wf.run()
    assert state is not None
    assert [r.name for r in results] == ["sanity", "linter"]
    assert all(r.status == "PASS" for r in results)


def test_markdown_summary_and_write_step_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Markdown summary formatting and $GITHUB_STEP_SUMMARY writing."""
    md = format_markdown_summary(
        [
            HookCheckResult("sanity", "PASS", 0.42),
            HookCheckResult("agents", "SKIP", 0.0, "No matching files"),
            HookCheckResult("iac", "FAIL", 1.25, "bad | pipe"),
        ],
        "pre-commit",
    )
    assert "### Hexaqual Umbrella Hook (`pre-commit`)" in md
    assert "| `sanity` | ✅ PASS | 0.42s |" in md
    assert "| `agents` | ⏭️ SKIP | 0.00s | No matching files |" in md
    assert "| `iac` | ❌ FAIL | 1.25s | bad \\| pipe |" in md

    summary_file = tmp_path / "summary.md"
    assert write_step_summary(md, path=summary_file) is True
    assert summary_file.read_text(encoding="utf-8").strip() == md.strip()

    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert write_step_summary(md) is False

    env_file = tmp_path / "env_summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(env_file))
    assert write_step_summary(md) is True
    assert "`sanity`" in env_file.read_text(encoding="utf-8")
