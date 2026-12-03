"""Port interfaces for GitHub Actions workflow validation and presentation.

Notes/Architectural Intent:
    Decouples CLI and test-runner consumers from concrete ``actionlint``,
    ``wrkflw``, and ``act`` subprocess execution and Rich/JSON formatting.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Protocol, runtime_checkable

from hexaqual.domain.workflows import WorkflowAuditReport


@runtime_checkable
class WorkflowAuditorPort(Protocol):
    """Port interface for auditing GitHub Actions workflows and composite actions."""

    def discover_workflow_files(self, repo_root: Path) -> tuple[Path, ...]:
        """Discover workflow and composite action YAML files under ``repo_root``.

        Args:
            repo_root: Repository root directory.

        Returns:
            Sorted tuple of discovered workflow and action YAML paths.
        """

    def check_workflows(
        self,
        repo_root: Path,
        files: tuple[Path, ...] = (),
        strict: bool = False,
    ) -> WorkflowAuditReport:
        """Run static workflow linting across discovered or specified files.

        Args:
            repo_root: Repository root directory.
            files: Optional explicit file paths to lint.
            strict: If True, fail when ``actionlint`` binary is not installed.

        Returns:
            WorkflowAuditReport summarizing status and diagnostics.
        """


class WorkflowPresenterPort(ABC):
    """Abstract port interface for presenting workflow audit results."""

    @abstractmethod
    def present_audit(self, report: WorkflowAuditReport) -> int:
        """Render workflow audit results and return process exit code.

        Args:
            report: WorkflowAuditReport domain model.

        Returns:
            Exit code (0 for pass/skip, 1 for fail).
        """


__all__ = [
    "WorkflowAuditorPort",
    "WorkflowPresenterPort",
]
