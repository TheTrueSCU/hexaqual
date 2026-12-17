"""Unit tests for Hexaqueue cluster mutation job builder mixin."""

from hexaqual.adapters.runners.hexaqueue_cluster.mutation import _MutationJobMixin


def test_mutation_job_mixin_exposes_methods() -> None:
    """Verify _MutationJobMixin exposes target collection and sharding methods."""
    assert hasattr(_MutationJobMixin, "_collect_mutation_targets")
    assert hasattr(_MutationJobMixin, "_build_mutation_job_specs")
