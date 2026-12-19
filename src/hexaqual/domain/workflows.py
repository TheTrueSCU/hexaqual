"""Domain models and CQRS commands for GitHub Actions workflow validation.

Notes/Architectural Intent:
    Provides pure domain models for ``actionlint`` static workflow linting,
    ``WorkflowTestCase`` declarative dry-run assertions (``act`` / ``wrkflw``),
    and ``BlastRadiusScenario`` path-filter simulation without external deps.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from hexaqual.domain.base import Command


class WorkflowCheckStatus(StrEnum):
    """Normalized execution status for a workflow validation check."""

    PASS = "pass"  # noqa: S105
    FAIL = "fail"
    SKIP = "skip"


@dataclass(frozen=True)
class WorkflowFinding:
    """Single diagnostic finding emitted by ``actionlint`` or ``wrkflw``.

    Args:
        tool: Tool that produced the diagnostic (e.g. ``actionlint``).
        file_path: Repository-relative workflow or action file path.
        line: 1-based line number, if available.
        column: 1-based column number, if available.
        kind: Diagnostic category or rule name.
        message: Human-readable diagnostic message.
    """

    tool: str
    file_path: str
    line: int | None = None
    column: int | None = None
    kind: str = "error"
    message: str = ""


@dataclass(frozen=True)
class WorkflowAuditReport:
    """Aggregated report for GitHub Actions workflow validation.

    Args:
        status: Overall check status.
        tool_bin: Resolved ``actionlint`` binary path, if available.
        files_checked: Repository-relative workflow/action paths inspected.
        findings: Structured diagnostics found during validation.
        duration_seconds: Wall-clock duration in seconds.
        message: Summary status message.
    """

    status: WorkflowCheckStatus
    tool_bin: str | None = None
    files_checked: tuple[str, ...] = ()
    findings: tuple[WorkflowFinding, ...] = ()
    duration_seconds: float = 0.0
    message: str = ""

    @property
    def passed(self) -> bool:
        """Return True if the workflow audit did not fail."""
        return self.status != WorkflowCheckStatus.FAIL


@dataclass(frozen=True)
class WorkflowTestCase:
    """Declarative event & job-graph test case for a GitHub Actions workflow.

    Args:
        name: Human-readable test case identifier.
        event_name: GitHub Actions event name (e.g. ``pull_request``, ``push``).
        modified_paths: Representative modified file paths for the scenario.
        labels: Active PR labels (e.g. ``ci:local-only``, ``ci:skip-mutation``).
        expected_jobs_run: Job IDs expected to be scheduled/run.
        expected_jobs_skipped: Job IDs expected to be skipped/absent.
        workflow_file: Workflow filename under ``.github/workflows/``.
        event_payload: Optional explicit webhook payload for ``act -l``.
    """

    name: str
    event_name: str = "pull_request"
    modified_paths: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    expected_jobs_run: tuple[str, ...] = ()
    expected_jobs_skipped: tuple[str, ...] = ()
    workflow_file: str = "ci.yml"
    event_payload: Mapping[str, object] | None = None

    def build_event_payload(self) -> dict[str, object]:
        """Build a synthetic GitHub webhook payload for ``act -l`` dry-runs.

        Returns:
            Dictionary suitable for serialization to ``act -e <payload.json>``.
        """
        if self.event_payload is not None:
            return dict(self.event_payload)
        if self.event_name == "pull_request":
            return {
                "pull_request": {
                    "number": 1,
                    "head": {"sha": "a" * 40, "ref": "feat/workflow-test"},
                    "labels": [{"name": label} for label in self.labels],
                }
            }
        if self.event_name == "push":
            return {"ref": "refs/heads/main", "after": "c" * 40}
        return {}


@dataclass(frozen=True)
class BlastRadiusScenario:
    """Declarative Tier-1 blast-radius scenario for path-filtered workflows.

    Args:
        name: Human-readable path type / scenario label.
        files_changed: Representative modified file paths.
        event_name: Triggering GitHub event (``pull_request`` or ``push``).
        labels: Active PR labels (e.g. ``ci:local-only``, ``ci:skip-mutation``).
        mutation_has_affected: Whether ``mutation-plan`` finds affected packages.
        async_ci: Whether ``vars.HEXAQUEUE_ASYNC_CI == 'true'``.
        expected_jobs: Exact set of ``ci.yml`` job IDs expected to run.
        expected_local_only: Whether ``cluster-probe`` forces ``local-only=true``.
        expected_ci_success_deferred: Whether ``ci-success`` defers status to ``ci-finalize.yml``.
    """

    name: str
    files_changed: tuple[str, ...]
    event_name: str = "pull_request"
    labels: tuple[str, ...] = ()
    mutation_has_affected: bool = False
    async_ci: bool = False
    expected_jobs: frozenset[str] = frozenset()
    expected_local_only: bool = False
    expected_ci_success_deferred: bool = False


class RunWorkflowAuditCommand(Command):
    """Command requesting ``actionlint`` validation of GitHub Actions files."""

    repo_root: Path
    files: tuple[Path, ...] = ()
    strict: bool = False


__all__ = [
    "BlastRadiusScenario",
    "RunWorkflowAuditCommand",
    "WorkflowAuditReport",
    "WorkflowCheckStatus",
    "WorkflowFinding",
    "WorkflowTestCase",
]
