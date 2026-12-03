"""Unit tests for workflow audit presenters.

Notes/Architectural Intent:
    Verifies Rich, JSON, and Markdown presenter formatting and exit codes.
"""

from __future__ import annotations

import io

from rich.console import Console

from hexaqual.adapters.presenters.workflows import (
    JsonWorkflowPresenterAdapter,
    MarkdownWorkflowPresenterAdapter,
    RichWorkflowPresenterAdapter,
    create_workflow_presenter,
)
from hexaqual.domain.workflows import (
    WorkflowAuditReport,
    WorkflowCheckStatus,
    WorkflowFinding,
)


def test_create_workflow_presenter_variants() -> None:
    """Verify factory selects Rich, JSON, and Markdown presenter adapters."""
    assert isinstance(create_workflow_presenter("table"), RichWorkflowPresenterAdapter)
    assert isinstance(create_workflow_presenter("json"), JsonWorkflowPresenterAdapter)
    assert isinstance(create_workflow_presenter("markdown"), MarkdownWorkflowPresenterAdapter)


def test_presenters_return_codes_and_output() -> None:
    """Verify pass, skip, and fail reports render and return expected exit codes."""
    pass_report = WorkflowAuditReport(
        status=WorkflowCheckStatus.PASS,
        files_checked=(".github/workflows/ci.yml",),
        message="OK",
    )
    skip_report = WorkflowAuditReport(status=WorkflowCheckStatus.SKIP, message="Skipped")
    fail_report = WorkflowAuditReport(
        status=WorkflowCheckStatus.FAIL,
        findings=(
            WorkflowFinding(
                tool="actionlint",
                file_path=".github/workflows/ci.yml",
                line=12,
                kind="expression",
                message="bad expr",
            ),
        ),
        message="Failed",
    )

    buf = io.StringIO()
    console = Console(file=buf, force_terminal=False, width=120)
    for fmt in ("table", "json", "markdown"):
        presenter = create_workflow_presenter(fmt, console=console)
        rc_pass = presenter.present_audit(pass_report)
        rc_skip = presenter.present_audit(skip_report)
        rc_fail = presenter.present_audit(fail_report)
        assert rc_pass == 0
        assert rc_skip == 0
        assert rc_fail == 1
