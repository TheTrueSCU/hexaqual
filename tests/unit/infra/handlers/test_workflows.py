"""Unit tests for RunWorkflowAuditHandler.

Notes/Architectural Intent:
    Verifies CQRS handler delegation to ``WorkflowAuditorPort``.
"""

from __future__ import annotations

from pathlib import Path

from hexaqual.domain.workflows import (
    RunWorkflowAuditCommand,
    WorkflowAuditReport,
    WorkflowCheckStatus,
)
from hexaqual.infra.handlers.workflows import RunWorkflowAuditHandler


class _StubAuditor:
    def __init__(self) -> None:
        self.called_with: tuple[Path, tuple[Path, ...], bool] | None = None

    def discover_workflow_files(self, repo_root: Path) -> tuple[Path, ...]:
        return ()

    def check_workflows(
        self,
        repo_root: Path,
        files: tuple[Path, ...] = (),
        strict: bool = False,
    ) -> WorkflowAuditReport:
        self.called_with = (repo_root, files, strict)
        return WorkflowAuditReport(status=WorkflowCheckStatus.PASS)


def test_run_workflow_audit_handler(tmp_path: Path) -> None:
    """Verify handler forwards command arguments to WorkflowAuditorPort."""
    auditor = _StubAuditor()
    handler = RunWorkflowAuditHandler(auditor)
    cmd = RunWorkflowAuditCommand(repo_root=tmp_path, strict=True)
    report = handler.handle(cmd)
    assert report.status == WorkflowCheckStatus.PASS
    assert auditor.called_with == (tmp_path, (), True)
