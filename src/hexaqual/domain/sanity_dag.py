"""Canonical DAG specification for the Hexaqual sanity-check pipeline.

Notes/Architectural Intent:
    Single source of truth shared between ``cli/check.py`` (``WorkflowCliBinder``
    CLI flags) and ``infra/handlers/governance/sanity.py`` (runtime ``hexaflow``
    DAG execution and result ordering), preventing step-name, stage, or
    dependency drift (#152).
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "sanity_expected_step_order",
    "SANITY_PIPELINE_STEPS",
    "SANITY_STEP_ALIASES",
    "SANITY_STEP_BY_NAME",
    "SANITY_STEP_DISPLAY_NAMES",
    "SanityStepSpec",
]


@dataclass(frozen=True)
class SanityStepSpec:
    """Pure declarative metadata for one step in the sanity-check DAG.

    Args:
        name: Canonical step identifier used by ``hexaflow`` and ``--skip``.
        stage: Pipeline stage name (``static_checks``, ``analysis``, ``verification``).
        display_name: Human-readable label shown in Rich summary dashboards.
        depends_on: Upstream step names that must finish before this step.
        package_only: When ``True``, step only runs for ``target.kind == "package"``.
        skip_aliases: Optional CLI flag aliases (e.g. ``("--skip-ruff",)``).
    """

    name: str
    stage: str
    display_name: str
    depends_on: tuple[str, ...] = ()
    package_only: bool = False
    skip_aliases: tuple[str, ...] = ()


SANITY_PIPELINE_STEPS: tuple[SanityStepSpec, ...] = (
    SanityStepSpec(
        name="lint",
        stage="static_checks",
        display_name="Ruff Lint/Format",
        skip_aliases=("--skip-ruff",),
    ),
    SanityStepSpec(
        name="all_statements",
        stage="static_checks",
        display_name="__all__ Integrity",
        skip_aliases=("--skip-statements",),
    ),
    SanityStepSpec(
        name="test_parity",
        stage="static_checks",
        display_name="Test Parity",
        package_only=True,
        skip_aliases=("--skip-parity",),
    ),
    SanityStepSpec(
        name="diagrams",
        stage="static_checks",
        display_name="Architecture Diagrams",
        package_only=True,
        skip_aliases=("--skip-diagrams",),
    ),
    SanityStepSpec(
        name="typecheck",
        stage="analysis",
        display_name="Ty Typecheck",
        depends_on=("lint",),
        skip_aliases=("--skip-ty",),
    ),
    SanityStepSpec(
        name="complexity",
        stage="analysis",
        display_name="Cognitive Complexity",
        depends_on=("lint",),
    ),
    SanityStepSpec(
        name="deptry",
        stage="analysis",
        display_name="Deptry Audit",
        depends_on=("lint",),
        package_only=True,
    ),
    SanityStepSpec(
        name="pytest",
        stage="verification",
        display_name="Pytest Suite",
        depends_on=("typecheck", "complexity"),
        skip_aliases=("--skip-tests",),
    ),
)

SANITY_STEP_BY_NAME: dict[str, SanityStepSpec] = {spec.name: spec for spec in SANITY_PIPELINE_STEPS}

SANITY_STEP_DISPLAY_NAMES: dict[str, str] = {
    spec.name: spec.display_name for spec in SANITY_PIPELINE_STEPS
}

SANITY_STEP_ALIASES: dict[str, list[str]] = {
    spec.name: list(spec.skip_aliases) for spec in SANITY_PIPELINE_STEPS if spec.skip_aliases
}

_RESULT_ORDER_HEAD: tuple[str, ...] = ("lint", "typecheck", "complexity", "all_statements")
_RESULT_ORDER_PACKAGE: tuple[str, ...] = ("test_parity", "diagrams", "deptry")
_RESULT_ORDER_TAIL: tuple[str, ...] = ("pytest",)


def sanity_expected_step_order(target_kind: str) -> list[str]:
    """Return ordered sanity step names expected in a target report.

    Args:
        target_kind: Target kind (e.g. ``"package"`` or ``"example"``).

    Returns:
        Ordered list of canonical step names for dashboard rendering.
    """
    order = list(_RESULT_ORDER_HEAD)
    if target_kind == "package":
        order.extend(_RESULT_ORDER_PACKAGE)
    order.extend(_RESULT_ORDER_TAIL)
    return order
