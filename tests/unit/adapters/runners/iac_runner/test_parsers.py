"""Unit tests for IaC linter output parsers."""

from hexaqual.adapters.runners.iac_runner.parsers import _infer_category_from_path
from hexaqual.domain.iac import IacCategory


def test_infer_category_from_path_smoke() -> None:
    """Verify _infer_category_from_path maps extensions to categories."""
    assert _infer_category_from_path("infra/main.tf") == IacCategory.OPENTOFU
    assert _infer_category_from_path("Dockerfile") == IacCategory.DOCKER
