"""Pure Longest Processing Time (LPT) bin-packing helpers.

Notes/Architectural Intent:
    Provides domain-agnostic, capacity-capped LPT partitioning shared by both
    mutation slicing (files & operators) and pytest matrix planning so neither
    module depends on the other.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

DEFAULT_MAX_SLICES = 32


def pack_into_buckets(
    items: list[tuple[int, str]],
    bucket_count: int,
) -> list[tuple[int, list[str]]]:
    """Pack sorted ``(weight, target)`` items into ``bucket_count`` LPT buckets.

    Args:
        items: Pre-sorted sequence of ``(weight, target)`` tuples.
        bucket_count: Number of target buckets (must be ``>= 1``).

    Returns:
        Non-empty list of ``(total_weight, sorted_targets)`` tuples.
    """
    buckets: list[tuple[int, list[str]]] = [(0, []) for _ in range(bucket_count)]
    for weight, target in items:
        min_idx = min(range(bucket_count), key=lambda idx: buckets[idx][0])
        cur_weight, cur_targets = buckets[min_idx]
        cur_targets.append(target)
        buckets[min_idx] = (cur_weight + weight, cur_targets)
    return [(w, sorted(targets)) for w, targets in buckets if targets]


def partition_targets_lpt(
    weighted_items: Sequence[tuple[int, str]],
    *,
    min_slices: int = 1,
    max_slices: int = DEFAULT_MAX_SLICES,
    max_slice_weight: int | None = None,
) -> list[tuple[int, list[str]]]:
    """Partition weighted targets into capacity-capped LPT slices.

    Args:
        weighted_items: Sequence of ``(weight, target_path)`` tuples.
        min_slices: Minimum number of slices to produce (bounded by item count).
        max_slices: Upper bound on total slices produced.
        max_slice_weight: Optional per-slice weight cap. When set, items with
            ``weight >= max_slice_weight`` are isolated into solo slices and
            remaining items expand dynamically to stay near the cap.

    Returns:
        List of ``(total_weight, sorted_target_paths)`` tuples ordered
        heaviest-first (LPT dispatch order).

    Notes/Architectural Intent:
        Isolating oversized items prevents extra work from piling onto heavy
        targets, while heaviest-first ordering dispatches the slowest slice first.
    """
    if not weighted_items:
        return []

    ordered = sorted(weighted_items, key=lambda item: (-item[0], item[1]))
    clamped_max = max(1, max_slices)
    clamped_min = min(max(1, min_slices), clamped_max, len(ordered))

    if max_slice_weight is None or max_slice_weight <= 0:
        packed = pack_into_buckets(ordered, clamped_min)
        packed.sort(key=lambda item: (-item[0], item[1][0]))
        return packed

    solo_limit = clamped_max - 1 if len(ordered) > clamped_max else clamped_max
    solo: list[tuple[int, str]] = []
    rest: list[tuple[int, str]] = []
    for item in ordered:
        if item[0] >= max_slice_weight and len(solo) < solo_limit:
            solo.append(item)
        else:
            rest.append(item)

    slices: list[tuple[int, list[str]]] = [(w, [p]) for w, p in solo]
    if rest:
        remaining_slots = max(1, clamped_max - len(solo))
        rest_total = sum(w for w, _ in rest)
        min_rest_buckets = max(1, clamped_min - len(solo))
        needed_buckets = max(min_rest_buckets, math.ceil(rest_total / max_slice_weight))
        bucket_count = min(len(rest), remaining_slots, needed_buckets)
        slices.extend(pack_into_buckets(rest, bucket_count))

    slices.sort(key=lambda item: (-item[0], item[1][0]))
    return slices


__all__ = [
    "DEFAULT_MAX_SLICES",
    "pack_into_buckets",
    "partition_targets_lpt",
]
