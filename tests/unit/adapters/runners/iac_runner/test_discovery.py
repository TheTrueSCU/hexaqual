"""Unit tests for IaC asset discovery helpers."""

from hexaqual.adapters.runners.iac_runner.discovery import _is_dockerfile


def test_is_dockerfile_variants() -> None:
    """Verify _is_dockerfile matches standard Dockerfile naming."""
    assert _is_dockerfile("Dockerfile") is True
    assert _is_dockerfile("Dockerfile.prod") is True
    assert _is_dockerfile("app.py") is False
