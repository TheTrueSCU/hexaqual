"""Unit tests for workflow validation port contracts.

Notes/Architectural Intent:
    Verifies ``WorkflowAuditorPort`` runtime protocol checking and
    ``WorkflowPresenterPort`` abstract interface.
"""

from __future__ import annotations

from pathlib import Path

from hexaqual.domain.workflows import WorkflowAuditReport, WorkflowCheckStatus
from hexaqual.ports.workflows import WorkflowAuditorPort, WorkflowPresenterPort


class _DummyAuditor:
    def discover_workflow_files(self, repo_root: Path) -> tuple[Path, ...]:
        return (repo_root / ".github" / "workflows" / "ci.yml",)

    def check_workflows(
        self,
        repo_root: Path,
        files: tuple[Path, ...] = (),
        strict: bool = False,
    ) -> WorkflowAuditReport:
        return WorkflowAuditReport(status=WorkflowCheckStatus.PASS)


class _DummyPresenter(WorkflowPresenterPort):
    def present_audit(self, report: WorkflowAuditReport) -> int:
        return 0 if report.passed else 1


def test_workflow_port_contracts(tmp_path: Path) -> None:
    """Verify runtime protocol conformance and presenter implementation."""
    auditor = _DummyAuditor()
    presenter = _DummyPresenter()
    report = auditor.check_workflows(tmp_path)
    code = presenter.present_audit(report)
    assert isinstance(auditor, WorkflowAuditorPort)
    assert code == 0
