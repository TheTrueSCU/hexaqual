"""Unit tests for hexaqual.domain.sanity_dag."""

from hexaqual.cli.check import _build_sanity_template_workflow
from hexaqual.domain.sanity_dag import (
    SANITY_PIPELINE_STEPS,
    SANITY_STEP_ALIASES,
    SANITY_STEP_BY_NAME,
    SANITY_STEP_DISPLAY_NAMES,
    sanity_expected_step_order,
)


def test_sanity_pipeline_steps_are_unique_and_valid() -> None:
    """Verify every step name is unique and all dependencies exist."""
    names = [spec.name for spec in SANITY_PIPELINE_STEPS]
    assert len(names) == len(set(names))
    assert set(names) == set(SANITY_STEP_BY_NAME)
    assert set(names) == set(SANITY_STEP_DISPLAY_NAMES)
    for spec in SANITY_PIPELINE_STEPS:
        for dep in spec.depends_on:
            assert dep in SANITY_STEP_BY_NAME


def test_sanity_expected_step_order_respects_package_only() -> None:
    """Verify package targets include parity/diagrams/deptry and examples omit them."""
    pkg_order = sanity_expected_step_order("package")
    ex_order = sanity_expected_step_order("example")
    assert "test_parity" in pkg_order
    assert "diagrams" in pkg_order
    assert "deptry" in pkg_order
    assert "test_parity" not in ex_order
    assert "diagrams" not in ex_order
    assert "deptry" not in ex_order
    assert pkg_order[-1] == "pytest"
    assert ex_order[-1] == "pytest"


def test_cli_template_workflow_matches_canonical_spec() -> None:
    """Verify cli/check.py template DAG derives directly from SANITY_PIPELINE_STEPS."""
    wf_def = _build_sanity_template_workflow().to_definition()
    step_names = [s.name for stage in wf_def.stages for s in stage.steps]
    assert set(step_names) == set(SANITY_STEP_BY_NAME)
    assert "--skip-ruff" in SANITY_STEP_ALIASES["lint"]
    assert "--skip-tests" in SANITY_STEP_ALIASES["pytest"]
