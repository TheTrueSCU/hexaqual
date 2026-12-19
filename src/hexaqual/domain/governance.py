"""Domain models and CQRS commands for repository governance and sanity verification.

Notes/Architectural Intent:
    Pure domain models defining verification commands, results, and targets.
    Maintains zero external framework dependencies beyond hexastack_core primitives.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum, StrEnum
from pathlib import Path

from pydantic import Field

from hexaqual.domain.base import Command

__all__ = [
    "AuditComplexityCommand",
    "AuditGateInventoryCommand",
    "CheckAllStatementsCommand",
    "CheckDiagramsCommand",
    "CheckResult",
    "CheckStatus",
    "CheckTestParityCommand",
    "DiagramAuditTask",
    "GateInventoryItem",
    "GateInventoryReport",
    "resolve_default_parallelism",
    "resolve_parallelism",
    "RunDeptryCommand",
    "RunLinterCommand",
    "RunPytestCommand",
    "RunSanityCheckCommand",
    "RunTypecheckCommand",
    "SanityCheckReport",
    "SanityTarget",
    "UNSET",
]


class _UnsetType(Enum):
    """Sentinel type representing an unset argument or value."""

    UNSET = "<UNSET>"

    def __repr__(self) -> str:
        return "<UNSET>"

    def __bool__(self) -> bool:
        return False


UNSET: _UnsetType = _UnsetType.UNSET


class CheckStatus(StrEnum):
    """Execution status of a single governance check."""

    PASS = "PASS"  # noqa: S105
    FAIL = "FAIL"
    SKIP = "SKIP"


@dataclass(frozen=True)
class SanityTarget:
    """Target component scoped for governance checks."""

    name: str
    kind: str  # "package", "example", "file"
    path: Path
    src_paths: tuple[Path, ...]
    test_paths: tuple[Path, ...]


@dataclass(frozen=True)
class DiagramAuditTask:
    """Specification for auditing or generating a package diagram."""

    target: SanityTarget
    repo_root: Path
    fix: bool = False


@dataclass(frozen=True)
class CheckResult:
    """Outcome and diagnostics for a single verification step."""

    check_name: str
    target_name: str
    status: CheckStatus
    duration: float
    details: str = ""
    error_output: str = ""


@dataclass(frozen=True)
class GateInventoryItem:
    """Individual quality gate status and metadata.

    Attributes:
        name: Name of the quality gate.
        category: Category of gate (e.g. 'static', 'analysis', 'verification', 'lifecycle', 'ai-guardrails').
        status: Status string ('ACTIVE', 'WARNING', 'MISSING').
        details: Diagnostic details or configuration location.
        remediation: Guidance for resolving missing or warning status.

    Notes/Architectural Intent:
        Represents an inspected gate in the repository quality gate inventory matrix.
    """

    name: str
    category: str
    status: str
    details: str
    remediation: str = ""


@dataclass(frozen=True)
class GateInventoryReport:
    """Aggregated inventory report auditing active repository quality gates.

    Attributes:
        items: Tuple of audited gate items.
        exit_code: Exit status code (0 if all required gates active, 1 if any missing).

    Notes/Architectural Intent:
        Aggregates quality gate inspection results across all governance layers.
    """

    items: tuple[GateInventoryItem, ...]
    exit_code: int


class AuditGateInventoryCommand(Command):
    """Command requesting quality gate inventory audit.

    Attributes:
        repo_root: Root directory of the repository to inspect.

    Notes/Architectural Intent:
        CQRS command auditing the active inventory of quality gates across the repo.
    """

    repo_root: Path


@dataclass(frozen=True)
class SanityCheckReport:
    """Aggregated report across all executed sanity checks."""

    results: tuple[CheckResult, ...]
    total_duration: float
    exit_code: int


class RunLinterCommand(Command):
    """Command requesting linting and code formatting check."""

    paths: tuple[Path, ...]
    target_name: str
    fix: bool = False


class RunTypecheckCommand(Command):
    """Command requesting static type checking."""

    paths: tuple[Path, ...]
    target_name: str


class AuditComplexityCommand(Command):
    """Command requesting cognitive complexity audit."""

    paths: tuple[Path, ...]
    target_name: str
    max_complexity: int = 25


class CheckAllStatementsCommand(Command):
    """Command requesting __all__ export integrity verification."""

    paths: tuple[Path, ...]
    target_name: str
    fix: bool = False


class CheckTestParityCommand(Command):
    """Command requesting 1:1 unit test symmetry check."""

    target: SanityTarget
    repo_root: Path


class RunDeptryCommand(Command):
    """Command requesting deptry dependency audit."""

    target: SanityTarget
    skip: bool = False


class RunPytestCommand(Command):
    """Command requesting test suite execution."""

    target: SanityTarget
    repo_root: Path
    skip: bool = False


class CheckDiagramsCommand(Command):
    """CQRS Command to verify or fix architecture dependency diagrams for a target.

    Attributes:
        target: Target component to audit.
        repo_root: Repository root path.
        fix: Whether to automatically regenerate stale diagrams.
        skip: Whether to skip running diagram checks.

    Notes/Architectural Intent:
        Dispatched during sanity check battery to verify or update SVG architecture diagrams.
    """

    target: SanityTarget
    repo_root: Path
    fix: bool = False
    skip: bool = False
    precomputed_result: CheckResult | _UnsetType | None = UNSET


def resolve_default_parallelism() -> int:
    """Calculate default worker concurrency width (num_cores - 2, minimum 1).

    Returns:
        Default concurrency width integer.

    Notes/Architectural Intent:
        Mirrors pytest-xdist 'auto' allocation, reserving two CPU cores for OS,
        editor, and terminal responsiveness while maximizing pipeline throughput.
    """
    cores = os.cpu_count() or 1
    return max(1, cores - 2)


class RunSanityCheckCommand(Command):
    """Composite command orchestrating full sanity check battery across targets."""

    targets: tuple[SanityTarget, ...]
    repo_root: Path
    fix: bool = False
    skip_tests: bool = False
    skip_deptry: bool = False
    skip_typecheck: bool = False
    skip_complexity: bool = False
    skip_parity: bool = False
    skip_all_statements: bool = False
    skip_diagrams: bool = False
    include_iac: bool = False
    skip_steps: tuple[str, ...] = ()
    max_complexity: int = 25
    parallelism: int = Field(default_factory=resolve_default_parallelism)


def resolve_parallelism(value: str | int | None = None) -> int:
    """Resolve effective worker concurrency width matching pytest-xdist semantics.

    Args:
        value: Optional concurrency specification ('auto', an integer, or None).

    Returns:
        Effective concurrency integer (1 <= parallelism <= num_cores).

    Raises:
        ValueError: If value cannot be parsed or falls outside allowed bounds.

    Notes/Architectural Intent:
        Resolves dynamic 'auto' or explicit integer worker counts clamped between
        1 and the system's available logical CPU cores.
    """
    total_cores = os.cpu_count() or 1
    if value is None:
        return max(1, total_cores - 2)

    if isinstance(value, str):
        cleaned = value.strip().casefold()
        if cleaned in ("auto", ""):
            return max(1, total_cores - 2)
        try:
            val = int(cleaned)
        except ValueError as err:
            raise ValueError(
                f"Invalid worker count '{value}'. Expected 'auto' or an integer between 1 and {total_cores}."
            ) from err
    else:
        val = int(value)

    if val < 1 or val > total_cores:
        raise ValueError(
            f"Worker count {val} out of bounds. Expected a value between 1 and {total_cores}."
        )
    return val
