"""Unit tests for workflow domain models and commands.

Notes/Architectural Intent:
    Verifies ``WorkflowTestCase``, ``BlastRadiusScenario``, ``WorkflowAuditReport``,
    and ``RunWorkflowAuditCommand`` invariants.
"""

from __future__ import annotations

from pathlib import Path

from hexaqual.domain.workflows import (
    BlastRadiusScenario,
    RunWorkflowAuditCommand,
    WorkflowAuditReport,
    WorkflowCheckStatus,
    WorkflowFinding,
    WorkflowTestCase,
)


def test_workflow_audit_report_passed_property() -> None:
    """Verify passed property is True for PASS/SKIP and False for FAIL."""
    pass_report = WorkflowAuditReport(status=WorkflowCheckStatus.PASS)
    skip_report = WorkflowAuditReport(status=WorkflowCheckStatus.SKIP)
    fail_report = WorkflowAuditReport(
        status=WorkflowCheckStatus.FAIL,
        findings=(WorkflowFinding(tool="actionlint", file_path=".github/workflows/ci.yml"),),
    )
    assert pass_report.passed is True
    assert skip_report.passed is True
    assert fail_report.passed is False


def test_workflow_test_case_build_event_payload() -> None:
    """Verify synthetic webhook payloads for pull_request, push, and explicit override."""
    pr_case = WorkflowTestCase(
        name="pr-labels",
        event_name="pull_request",
        labels=("ci:local-only", "ci:skip-mutation"),
    )
    pr_payload = pr_case.build_event_payload()
    pr_meta = pr_payload["pull_request"]
    assert isinstance(pr_meta, dict)
    assert pr_meta["labels"] == [
        {"name": "ci:local-only"},
        {"name": "ci:skip-mutation"},
    ]

    push_case = WorkflowTestCase(name="push-main", event_name="push")
    push_payload = push_case.build_event_payload()
    assert push_payload["ref"] == "refs/heads/main"

    custom = {"action": "custom"}
    custom_case = WorkflowTestCase(
        name="custom",
        event_name="repository_dispatch",
        event_payload=custom,
    )
    assert custom_case.build_event_payload() == custom


def test_blast_radius_scenario_and_command(tmp_path: Path) -> None:
    """Verify BlastRadiusScenario defaults and RunWorkflowAuditCommand construction."""
    scenario = BlastRadiusScenario(name="docs", files_changed=("README.md",))
    cmd = RunWorkflowAuditCommand(repo_root=tmp_path, strict=True)
    assert scenario.event_name == "pull_request"
    assert cmd.repo_root == tmp_path
    assert cmd.strict is True
