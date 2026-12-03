"""Command handler for GitHub Actions workflow auditing.

Notes/Architectural Intent:
    Decouples ``RunWorkflowAuditCommand`` from concrete ``WorkflowAuditorPort``
    subprocess execution.
"""

from __future__ import annotations

from hexaqual.domain.workflows import RunWorkflowAuditCommand, WorkflowAuditReport
from hexaqual.ports.workflows import WorkflowAuditorPort


class RunWorkflowAuditHandler:
    """Handler executing static GitHub Actions workflow validation."""

    def __init__(self, auditor: WorkflowAuditorPort) -> None:
        """Initialize handler with a ``WorkflowAuditorPort`` adapter.

        Args:
            auditor: WorkflowAuditorPort implementation.
        """
        self._auditor = auditor

    def handle(self, command: RunWorkflowAuditCommand) -> WorkflowAuditReport:
        """Handle ``RunWorkflowAuditCommand``.

        Args:
            command: Command specifying repo root, optional files, and strictness.

        Returns:
            WorkflowAuditReport summarizing validation findings.
        """
        return self._auditor.check_workflows(
            repo_root=command.repo_root,
            files=command.files,
            strict=command.strict,
        )


__all__ = [
    "RunWorkflowAuditHandler",
]
