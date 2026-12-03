"""Unit tests for SubprocessWorkflowAuditorAdapter and workflow helpers.

Notes/Architectural Intent:
    Verifies discovery, actionlint JSON parsing, path-filter extraction,
    and WorkflowTestCase evaluation hermetically without requiring Docker.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import yaml

from hexaqual.adapters.runners.workflows_runner import (
    SubprocessWorkflowAuditorAdapter,
    evaluate_workflow_cases,
    extract_path_filter_regexes,
)
from hexaqual.domain.workflows import WorkflowCheckStatus, WorkflowTestCase


def test_discover_and_check_empty_repo(tmp_path: Path) -> None:
    """Verify empty repository skips cleanly without failing."""
    auditor = SubprocessWorkflowAuditorAdapter()
    discovered = auditor.discover_workflow_files(tmp_path)
    report = auditor.check_workflows(tmp_path)
    assert discovered == ()
    assert report.status == WorkflowCheckStatus.SKIP


def test_check_workflows_missing_binary_strict_vs_non_strict(tmp_path: Path) -> None:
    """Verify missing actionlint skips in normal mode and fails in strict mode."""
    wf = tmp_path / ".github" / "workflows" / "ci.yml"
    wf.parent.mkdir(parents=True)
    wf.write_text("name: CI\non: push\njobs: {}\n", encoding="utf-8")

    auditor = SubprocessWorkflowAuditorAdapter()
    with patch("hexaqual.adapters.runners.workflows_runner.find_workflow_tool", return_value=None):
        non_strict = auditor.check_workflows(tmp_path, strict=False)
        strict = auditor.check_workflows(tmp_path, strict=True)
    assert non_strict.status == WorkflowCheckStatus.SKIP
    assert strict.status == WorkflowCheckStatus.FAIL


def test_check_workflows_parses_actionlint_json(tmp_path: Path) -> None:
    """Verify actionlint JSON diagnostics are parsed into WorkflowFinding objects."""
    wf = tmp_path / ".github" / "workflows" / "ci.yml"
    wf.parent.mkdir(parents=True)
    wf.write_text("name: CI\non: push\njobs: {}\n", encoding="utf-8")

    payload = json.dumps(
        [
            {
                "filepath": ".github/workflows/ci.yml",
                "line": 3,
                "column": 1,
                "kind": "syntax-check",
                "message": "invalid",
            }
        ]
    )
    fake_proc = subprocess.CompletedProcess(["actionlint"], 1, stdout=payload, stderr="")
    auditor = SubprocessWorkflowAuditorAdapter()
    with (
        patch(
            "hexaqual.adapters.runners.workflows_runner.find_workflow_tool",
            return_value="/usr/bin/actionlint",
        ),
        patch("subprocess.run", return_value=fake_proc),
    ):
        report = auditor.check_workflows(tmp_path)
    assert report.status == WorkflowCheckStatus.FAIL
    assert len(report.findings) == 1
    assert report.findings[0].line == 3


def test_evaluate_workflow_cases_and_extract_regexes(tmp_path: Path) -> None:
    """Verify WorkflowTestCase evaluation and path-filter regex extraction."""
    ci_yaml = """
jobs:
  changes:
    steps:
      - id: filter
        run: |
          if echo "$CHANGED" | grep -qE '^docs/'; then
            docs="true"
          fi
"""
    ci_data = yaml.safe_load(ci_yaml)
    regexes = extract_path_filter_regexes(ci_data)
    assert "docs" in regexes
    assert regexes["docs"].search("docs/index.md") is not None

    cases = [
        WorkflowTestCase(
            name="ok",
            expected_jobs_run=("quality-gate",),
            expected_jobs_skipped=("mutation-verification",),
        )
    ]
    with patch(
        "hexaqual.adapters.runners.workflows_runner.run_act_list",
        return_value={"quality-gate", "test-suite"},
    ):
        failures = evaluate_workflow_cases(tmp_path, cases, tmp_path)
    assert failures == []
