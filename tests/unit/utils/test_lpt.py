"""Unit tests for domain-agnostic LPT bin-packing helpers."""

from __future__ import annotations

from hexaqual.utils.lpt import pack_into_buckets, partition_targets_lpt


def test_pack_into_buckets_balances_heaviest_first() -> None:
    items = [(6, "a"), (5, "b"), (2, "c"), (1, "d")]
    buckets = pack_into_buckets(items, 2)
    assert len(buckets) == 2
    assert sum(w for w, _ in buckets) == 14
    assert sorted(p for _, grp in buckets for p in grp) == ["a", "b", "c", "d"]


def test_partition_targets_lpt_empty_and_solo_cap() -> None:
    assert partition_targets_lpt([]) == []
    slices = partition_targets_lpt(
        [(100, "heavy.py"), (10, "light1.py"), (10, "light2.py")],
        min_slices=1,
        max_slices=3,
        max_slice_weight=50,
    )
    assert slices[0] == (100, ["heavy.py"])
    assert slices[1] == (20, ["light1.py", "light2.py"])
