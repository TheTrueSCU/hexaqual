"""Unit tests for ``hexaqual workflows`` CLI commands.

Notes/Architectural Intent:
    Verifies ``workflows check`` and ``workflows test`` CLI invocation via Typer CliRunner.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from hexaqual.cli.main import app
from hexaqual.domain.workflows import WorkflowAuditReport, WorkflowCheckStatus

runner = CliRunner()


def test_workflows_check_cli(tmp_path: Path) -> None:
    """Verify ``hexaqual workflows check`` exits 0 on pass."""
    fake_report = WorkflowAuditReport(status=WorkflowCheckStatus.PASS, message="OK")
    with (
        patch("hexaqual.adapters.workspace.get_repo_root", return_value=tmp_path),
        patch(
            "hexaqual.infra.handlers.workflows.RunWorkflowAuditHandler.handle",
            return_value=fake_report,
        ),
    ):
        result = runner.invoke(app, ["workflows", "check"])
    assert result.exit_code == 0


def test_workflows_test_cli(tmp_path: Path) -> None:
    """Verify ``hexaqual workflows test`` delegates to ``run_workflow_tiers``."""
    with (
        patch("hexaqual.adapters.workspace.get_repo_root", return_value=tmp_path),
        patch(
            "hexaqual.adapters.runners.workflows_runner.run_workflow_tiers",
            return_value=0,
        ) as mock_run,
    ):
        result = runner.invoke(app, ["workflows", "test", "--tier", "logic"])
    assert result.exit_code == 0
    mock_run.assert_called_once()
