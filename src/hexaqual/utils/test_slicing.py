"""LPT-balanced test-file slicing for GitHub Actions matrix fan-out.

Notes/Architectural Intent:
    Reuses ``hexaqual.utils.lpt.partition_targets_lpt`` so local runs, cluster
    workers, and GitHub Actions matrix jobs share the exact same Longest
    Processing Time (LPT) bin-packing algorithm without duplicating logic.
    Supports optional historical duration files (JSON ``{path: seconds}`` or
    pytest JUnit XML) with AST test-count fallback for unknown/new files.
"""

from __future__ import annotations

import ast
import json
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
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


def _normalize_duration_key(raw: str) -> str:
    """Normalize a duration entry key to a forward-slash relative path."""
    cleaned = raw.replace("\\", "/").strip()
    if cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def load_test_durations(path: Path) -> dict[str, float]:
    """Load per-file pytest durations (seconds) from JSON or JUnit XML.

    Args:
        path: Path to either a JSON mapping ``{file_path: seconds}`` or a
            pytest JUnit XML report (``--junitxml``).

    Returns:
        Mapping of normalized POSIX file paths to cumulative seconds. Returns
        an empty dict when ``path`` does not exist or cannot be parsed.
    """
    if not path.is_file():
        return {}
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError:
        return {}

    if path.suffix.lower() == ".json":
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError:
            return {}
        if not isinstance(data, dict):
            return {}
        result: dict[str, float] = {}
        for k, v in data.items():
            if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool):
                result[_normalize_duration_key(k)] = max(0.0, float(v))
        return result

    try:
        root = ET.fromstring(raw_text)  # noqa: S314
    except ET.ParseError:
        return {}

    totals: dict[str, float] = {}
    for case in root.iter("testcase"):
        file_attr = case.attrib.get("file", "")
        if not file_attr:
            classname = case.attrib.get("classname", "")
            file_attr = classname.split("::")[0].replace(".", "/") + ".py" if classname else ""
        if not file_attr:
            continue
        try:
            duration = max(0.0, float(case.attrib.get("time", "0") or "0"))
        except ValueError:
            duration = 0.0
        key = _normalize_duration_key(file_attr)
        totals[key] = totals.get(key, 0.0) + duration
    return totals


def resolve_duration_weight(
    path: Path,
    durations: Mapping[str, float] | None,
    *,
    fallback: int,
) -> int:
    """Resolve an integer LPT weight from measured durations or a fallback estimate.

    Args:
        path: File path whose weight is being resolved.
        durations: Optional mapping of normalized POSIX paths (or basenames) to
            measured wall-clock seconds.
        fallback: Fallback positive integer weight when no duration matches.

    Returns:
        Positive integer LPT weight (``max(1, round(seconds * 10))`` on a match,
        otherwise ``max(1, fallback)``).

    Notes/Architectural Intent:
        Shared by both ``test_slicing`` and ``mutation_slicing`` so exact,
        basename, and suffix matching behave identically across test and
        mutation matrix planners.
    """
    if durations:
        posix = _normalize_duration_key(path.as_posix())
        for candidate in (posix, path.name):
            if candidate in durations:
                return max(1, round(durations[candidate] * 10))
        for key, secs in durations.items():
            if posix.endswith(key) or key.endswith(posix):
                return max(1, round(secs * 10))
    return max(1, fallback)


def _resolve_file_weight(path: Path, durations: Mapping[str, float] | None) -> int:
    """Resolve integer LPT weight from measured durations or AST test count."""
    return resolve_duration_weight(path, durations, fallback=estimate_test_file_weight(path))


def merge_test_durations(
    output_path: Path,
    *,
    junit_dir: Path | None = None,
    inputs: Sequence[Path] | None = None,
    seed_path: Path | None = None,
    decimals: int = 2,
) -> dict[str, float]:
    """Merge per-file durations from JUnit XML or JSON reports into a JSON cache.

    Args:
        output_path: Destination JSON file path (also read first as the prior
            baseline when it already exists).
        junit_dir: Optional directory whose ``*.xml`` JUnit reports are merged.
        inputs: Optional explicit JSON or JUnit XML report paths to merge.
        seed_path: Optional fallback baseline JSON/XML file used when
            ``output_path`` does not exist yet.
        decimals: Number of decimal places to round merged durations to.

    Returns:
        Merged mapping sorted descending by duration (ties broken by path).

    Notes/Architectural Intent:
        Single pure-stdlib entrypoint backing ``hexaqual test durations merge``
        and the ``.github/actions/update-durations`` composite action so CI
        workflows never duplicate JUnit parsing or cache-merging snippets.
    """
    if output_path.is_file():
        merged = load_test_durations(output_path)
    elif seed_path is not None:
        merged = load_test_durations(seed_path)
    else:
        merged = {}

    sources: list[Path] = []
    if junit_dir is not None and junit_dir.is_dir():
        sources.extend(sorted(junit_dir.glob("*.xml")))
    if inputs:
        sources.extend(Path(p) for p in inputs)

    for src in sources:
        for key, seconds in load_test_durations(src).items():
            merged[key] = round(seconds, decimals)

    ordered = dict(sorted(merged.items(), key=lambda kv: (-kv[1], kv[0])))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(ordered, indent=2) + "\n", encoding="utf-8")
    return ordered


def plan_test_matrix(
    *,
    root: Path = Path("tests/e2e"),
    pattern: str = "test_*.py",
    paths: Sequence[Path] | None = None,
    num_slices: int = DEFAULT_TEST_SLICES,
    prefix: str = "e2e",
    separator: str = " ",
    durations: Mapping[str, float] | None = None,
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
        durations: Optional mapping of file paths (or basenames) to measured
            wall-clock seconds. Falls back to AST test counts for unseen files.

    Returns:
        Tuple of ``(matrix_dict, has_tests)`` where ``matrix_dict`` has the
        GitHub Actions shape ``{"include": [{"name": ..., "targets": ...}, ...]}``.

    Raises:
        ValueError: If ``num_slices < 1``.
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

    weighted = [(_resolve_file_weight(p, durations), p.as_posix()) for p in discovered]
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
    "load_test_durations",
    "merge_test_durations",
    "partition_targets_lpt",
    "plan_test_matrix",
    "resolve_duration_weight",
]
