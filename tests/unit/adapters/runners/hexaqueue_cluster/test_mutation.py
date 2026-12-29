"""Unit tests for Hexaqueue cluster mutation job builder mixin."""

from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from hexaqual.adapters.runners.hexaqueue_cluster.mutation import _MutationJobMixin


def test_mutation_job_mixin_exposes_methods() -> None:
    """Verify _MutationJobMixin exposes target collection and sharding methods."""
    assert hasattr(_MutationJobMixin, "_collect_mutation_targets")
    assert hasattr(_MutationJobMixin, "_build_mutation_job_specs")


def test_expand_group_shards_preserves_partition_property(tmp_path: Path) -> None:
    """Verify _expand_group_shards covers every file exactly once per operator shard."""
    mixin = _MutationJobMixin()

    @given(
        files=st.lists(
            st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=8).map(
                lambda name: f"{name}.py"
            ),
            min_size=1,
            max_size=8,
            unique=True,
        )
    )
    @settings(max_examples=40, deadline=None)
    def _check(files: list[str]) -> None:
        expanded = mixin._expand_group_shards(
            tmp_path,
            files,
            operators=["arith"],
            is_gremlins=True,
        )
        assert len(expanded) >= 1
        by_op: dict[tuple[str, ...] | None, list[str]] = {}
        for sub_group, op_shard in expanded:
            key = tuple(op_shard) if op_shard is not None else None
            by_op.setdefault(key, []).extend(sub_group)
        for grouped_files in by_op.values():
            assert sorted(grouped_files) == sorted(files)

    _check()
