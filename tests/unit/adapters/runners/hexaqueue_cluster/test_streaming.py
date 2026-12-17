"""Unit tests for Hexaqueue cluster SSE streaming mixin."""

from hexaqual.adapters.runners.hexaqueue_cluster.streaming import _ClusterStreamingMixin


def test_streaming_mixin_outcome_mapping() -> None:
    """Verify _ClusterStreamingMixin maps cluster outcomes to exit codes."""
    assert _ClusterStreamingMixin._outcome_to_exit_code("completed") == 0
    assert _ClusterStreamingMixin._outcome_to_exit_code("failed") == 1
