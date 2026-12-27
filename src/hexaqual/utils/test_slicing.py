"""LPT-balanced test-file slicing for GitHub Actions matrix fan-out.

Notes/Architectural Intent:
    Reuses ``hexaqual.utils.mutation_slicing.partition_targets_lpt`` so local
    runs, cluster workers, and GitHub Actions matrix jobs share the exact same
    Longest Processing Time (LPT) bin-packing algorithm without duplicating logic.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from pathlib import Path

from hexaqual.utils.lpt import partition_targets_lpt

DEFAULT_TEST_SLICES = 4


def estimate_test_file_weight(path: Path) -> int:
    """Estimate relative execution weight for a pytest file using AST test counts.

    Args:
        path: Path to a Python test module.

    Returns:
        Positive integer weight proportional to the number of ``test_*``
        functions and methods (falling back to ``max(1, line_count // 50)`` if
        parsing fails).

    Notes/Architectural Intent:
        Weighs by AST test-function count so large suites (e.g. cross-surface
        matrices or multi-page accessibility scans) are spread across distinct
        runners instead of piling onto one slow shard.
    """
    try:
        source = path.read_text(encoding="utf-8")
    except OSError:
        return 1

    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return max(1, len(source.splitlines()) // 50)

    count = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
            "test_"
        ):
            count += 1
    return max(1, count)


def plan_test_matrix(
    *,
    root: Path = Path("tests/e2e"),
    pattern: str = "test_*.py",
    paths: Sequence[Path] | None = None,
    num_slices: int = DEFAULT_TEST_SLICES,
    prefix: str = "e2e",
    separator: str = " ",
) -> tuple[dict[str, list[dict[str, str]]], bool]:
    """Partition pytest files into an LPT-balanced GitHub Actions matrix payload.

    Args:
        root: Directory to scan recursively for test files when ``paths`` is omitted.
        pattern: Glob pattern matching test files under ``root`` (default ``test_*.py``).
        paths: Optional explicit list of test file paths overriding discovery.
        num_slices: Maximum number of parallel matrix slices (default ``4``).
        prefix: Slice name prefix (e.g. ``"e2e"`` -> ``"e2e-01"``).
        separator: Separator joining file paths in each slice's ``targets`` field
            (default ``" "`` for direct ``pytest ${{ matrix.targets }}`` use).

    Returns:
        Tuple of ``(matrix_dict, has_tests)`` where ``matrix_dict`` has the
        GitHub Actions shape ``{"include": [{"name": ..., "targets": ...}, ...]}``.

    Raises:
        ValueError: If ``num_slices < 1``.

    Notes/Architectural Intent:
        Produces deterministic, balanced shards directly consumable by GitHub
        Actions ``strategy.matrix`` without requiring a remote cluster.
    """
    if num_slices < 1:
        msg = f"num_slices must be >= 1, got {num_slices}."
        raise ValueError(msg)

    if paths is not None:
        discovered = sorted(Path(p) for p in paths)
    elif root.is_dir():
        discovered = sorted(
            p for p in root.rglob(pattern) if p.is_file() and "__pycache__" not in p.parts
        )
    else:
        discovered = []

    if not discovered:
        return {"include": []}, False

    weighted = [(estimate_test_file_weight(p), p.as_posix()) for p in discovered]
    target_slices = min(num_slices, len(weighted))
    packed = partition_targets_lpt(
        weighted,
        min_slices=target_slices,
        max_slices=target_slices,
        max_slice_weight=None,
    )
    includes = [
        {"name": f"{prefix}-{idx + 1:02d}", "targets": separator.join(group)}
        for idx, (_weight, group) in enumerate(packed)
    ]
    return {"include": includes}, True


__all__ = [
    "DEFAULT_TEST_SLICES",
    "estimate_test_file_weight",
    "partition_targets_lpt",
    "plan_test_matrix",
]
