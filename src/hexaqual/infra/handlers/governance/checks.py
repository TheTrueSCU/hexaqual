"""CQRS Command Handlers for repository governance and sanity verification.

Notes/Architectural Intent:
    Decouples verification business logic from execution mechanisms. Each check
    is a discrete CommandHandler, and RunSanityCheckHandler composites sub-checks
    by dispatching sub-commands directly across the CommandBusPort.
"""

from __future__ import annotations

from hexaqual.adapters.code_analysis.pydeps import audit_single_target_diagram
from hexaqual.domain.governance import (
    UNSET,
    AuditComplexityCommand,
    CheckAllStatementsCommand,
    CheckDiagramsCommand,
    CheckResult,
    CheckStatus,
    CheckTestParityCommand,
    DiagramAuditTask,
    RunDeptryCommand,
    RunLinterCommand,
    RunPytestCommand,
    RunTypecheckCommand,
)
from hexaqual.ports.governance import ToolRunnerPort

__all__ = [
    "AuditComplexityHandler",
    "CheckAllStatementsHandler",
    "CheckDiagramsHandler",
    "CheckTestParityHandler",
    "RunDeptryHandler",
    "RunLinterHandler",
    "RunPytestHandler",
    "RunTypecheckHandler",
]


def _audit_diagram_worker(task: DiagramAuditTask) -> CheckResult:
    """Top-level worker function executed across ProcessPoolExecutor workers.

    Args:
        task: DiagramAuditTask specifying target, repo root, and fix flag.

    Returns:
        CheckResult containing outcome and timing diagnostics.

    Notes/Architectural Intent:
        Must be a top-level module function to support Python multiprocessing spawn.
    """
    return audit_single_target_diagram(task.target, task.repo_root, fix=task.fix)


class RunLinterHandler:
    """Handler executing lint and formatting checks via ToolRunnerPort."""

    def __init__(self, runner: ToolRunnerPort) -> None:
        """Initialize with tool runner port.

        Args:
            runner: Concrete ToolRunnerPort implementation.
        """
        self._runner = runner

    def handle(self, command: RunLinterCommand) -> CheckResult:
        """Execute linter check.

        Args:
            command: RunLinterCommand specification.

        Returns:
            CheckResult outcome.
        """
        return self._runner.run_ruff(command.paths, command.target_name, fix=command.fix)


class RunTypecheckHandler:
    """Handler executing static typechecks via ToolRunnerPort."""

    def __init__(self, runner: ToolRunnerPort) -> None:
        """Initialize with tool runner port.

        Args:
            runner: Concrete ToolRunnerPort implementation.
        """
        self._runner = runner

    def handle(self, command: RunTypecheckCommand) -> CheckResult:
        """Execute typecheck.

        Args:
            command: RunTypecheckCommand specification.

        Returns:
            CheckResult outcome.
        """
        return self._runner.run_ty(command.paths, command.target_name)


class AuditComplexityHandler:
    """Handler auditing cognitive complexity via ToolRunnerPort."""

    def __init__(self, runner: ToolRunnerPort) -> None:
        """Initialize with tool runner port.

        Args:
            runner: Concrete ToolRunnerPort implementation.
        """
        self._runner = runner

    def handle(self, command: AuditComplexityCommand) -> CheckResult:
        """Execute complexity audit.

        Args:
            command: AuditComplexityCommand specification.

        Returns:
            CheckResult outcome.
        """
        return self._runner.run_complexipy(
            command.paths, command.target_name, max_complexity=command.max_complexity
        )


class CheckAllStatementsHandler:
    """Handler verifying __all__ integrity via ToolRunnerPort."""

    def __init__(self, runner: ToolRunnerPort) -> None:
        """Initialize with tool runner port.

        Args:
            runner: Concrete ToolRunnerPort implementation.
        """
        self._runner = runner

    def handle(self, command: CheckAllStatementsCommand) -> CheckResult:
        """Execute __all__ check.

        Args:
            command: CheckAllStatementsCommand specification.

        Returns:
            CheckResult outcome.
        """
        return self._runner.run_all_statements(command.paths, command.target_name, fix=command.fix)


class CheckTestParityHandler:
    """Handler validating unit test symmetry via ToolRunnerPort."""

    def __init__(self, runner: ToolRunnerPort) -> None:
        """Initialize with tool runner port.

        Args:
            runner: Concrete ToolRunnerPort implementation.
        """
        self._runner = runner

    def handle(self, command: CheckTestParityCommand) -> CheckResult:
        """Execute parity audit.

        Args:
            command: CheckTestParityCommand specification.

        Returns:
            CheckResult outcome.
        """
        return self._runner.run_test_parity(command.target, command.repo_root)


class CheckDiagramsHandler:
    """Handler validating or updating architecture diagrams via ToolRunnerPort."""

    def __init__(self, runner: ToolRunnerPort) -> None:
        """Initialize with tool runner port.

        Args:
            runner: Concrete ToolRunnerPort implementation.
        """
        self._runner = runner

    def handle(self, command: CheckDiagramsCommand) -> CheckResult | None:
        """Execute architecture diagram audit.

        Args:
            command: CheckDiagramsCommand specification.

        Returns:
            CheckResult outcome.
        """
        if command.skip:
            return CheckResult(
                "Architecture Diagrams",
                command.target.name,
                CheckStatus.SKIP,
                0.0,
                "Skipped via --skip-diagrams",
            )
        if command.precomputed_result is not UNSET:
            return command.precomputed_result
        return self._runner.run_diagrams(command.target, command.repo_root, fix=command.fix)


class RunDeptryHandler:
    """Handler executing deptry dependency audits via ToolRunnerPort."""

    def __init__(self, runner: ToolRunnerPort) -> None:
        """Initialize with tool runner port.

        Args:
            runner: Concrete ToolRunnerPort implementation.
        """
        self._runner = runner

    def handle(self, command: RunDeptryCommand) -> CheckResult:
        """Execute deptry audit.

        Args:
            command: RunDeptryCommand specification.

        Returns:
            CheckResult outcome.
        """
        return self._runner.run_deptry(command.target, skip=command.skip)


class RunPytestHandler:
    """Handler executing test suites via ToolRunnerPort."""

    def __init__(self, runner: ToolRunnerPort) -> None:
        """Initialize with tool runner port.

        Args:
            runner: Concrete ToolRunnerPort implementation.
        """
        self._runner = runner

    def handle(self, command: RunPytestCommand) -> CheckResult:
        """Execute test runner.

        Args:
            command: RunPytestCommand specification.

        Returns:
            CheckResult outcome.
        """
        return self._runner.run_pytest(command.target, command.repo_root, skip=command.skip)
