"""CLI subcommands for LPT test matrix planning and duration cache management.

Notes/Architectural Intent:
    Extracted from ``hexaqual.cli.test`` to keep CLI modules well under the
    800-line ceiling while preserving identical ``hexaqual test plan`` and
    ``hexaqual test durations merge`` command paths.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import typer

from hexaqual.utils.test_slicing import (
    DEFAULT_TEST_SLICES,
    load_test_durations,
    merge_test_durations,
    plan_test_matrix,
)

__all__ = [
    "test_durations_app",
    "test_durations_merge",
    "test_plan",
]

test_durations_app = typer.Typer(
    name="durations",
    help="Manage historical test and mutation duration caches.",
    no_args_is_help=True,
)


def test_plan(
    root: Path = typer.Option(
        Path("tests/e2e"),
        "--root",
        help="Directory to scan recursively for pytest files.",
    ),
    pattern: str = typer.Option(
        "test_*.py",
        "--pattern",
        help="Glob pattern matching test files under --root.",
    ),
    slices: int = typer.Option(
        DEFAULT_TEST_SLICES,
        "--slices",
        help="Maximum number of parallel matrix slices.",
    ),
    prefix: str = typer.Option(
        "e2e",
        "--prefix",
        help="Slice name prefix (e.g. 'e2e' produces 'e2e-01', 'e2e-02', ...).",
    ),
    separator: str = typer.Option(
        " ",
        "--separator",
        help="Separator joining file paths in each slice's 'targets' field.",
    ),
    durations: Path | None = typer.Option(
        None,
        "--durations",
        help="Optional JSON ({path: seconds}) or pytest JUnit XML file for duration-weighted LPT packing.",
    ),
    github_output: bool = typer.Option(
        False,
        "--github-output",
        help="Write 'matrix' and 'has_tests' to $GITHUB_OUTPUT when set.",
    ),
) -> None:
    """Plan a duration- or AST-weighted LPT pytest matrix for GitHub Actions fan-out.

    Args:
        root: Test directory to scan recursively.
        pattern: Glob pattern matching pytest modules.
        slices: Maximum number of parallel matrix shards.
        prefix: Name prefix for generated matrix entries.
        separator: Join separator for each slice's ``targets`` string.
        durations: Optional JSON or JUnit XML durations file.
        github_output: Whether to append outputs to ``$GITHUB_OUTPUT``.

    Raises:
        typer.BadParameter: If ``slices < 1``.

    Notes/Architectural Intent:
        Mirrors ``hexaqual mutate plan`` while directing LPT-balanced shards
        straight to a GitHub Actions ``strategy.matrix`` instead of a remote
        cluster, cutting sequential E2E/a11y runtime across parallel runners.
    """
    duration_map = load_test_durations(durations) if durations is not None else None
    try:
        matrix_obj, has_tests = plan_test_matrix(
            root=root,
            pattern=pattern,
            num_slices=slices,
            prefix=prefix,
            separator=separator,
            durations=duration_map,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--slices") from exc

    matrix_json = json.dumps(matrix_obj)
    has_flag = "true" if has_tests else "false"
    output_lines = [f"matrix={matrix_json}", f"has_tests={has_flag}"]

    output_path = os.environ.get("GITHUB_OUTPUT", "").strip() if github_output else ""
    if output_path:
        with Path(output_path).open("a", encoding="utf-8") as handle:
            handle.write("\n".join(output_lines) + "\n")
    else:
        sys.stdout.write("\n".join(output_lines) + "\n")


@test_durations_app.command("merge")
def test_durations_merge(
    out: Path = typer.Option(
        ...,
        "--out",
        help="Destination JSON duration cache file path (also loaded as baseline if present).",
    ),
    junit_dir: Path | None = typer.Option(
        None,
        "--junit-dir",
        help="Directory containing JUnit XML shard timing reports (*.xml).",
    ),
    inputs: list[Path] | None = typer.Option(
        None,
        "--input",
        help="Explicit JUnit XML or JSON duration file(s) to merge (repeatable).",
    ),
    seed: Path | None = typer.Option(
        None,
        "--seed",
        help="Fallback baseline JSON/XML file used when --out does not exist yet.",
    ),
    decimals: int = typer.Option(
        2,
        "--round",
        min=0,
        help="Number of decimal places to round merged durations to.",
    ),
) -> None:
    """Merge per-file JUnit XML or JSON durations into a sorted JSON cache.

    Args:
        out: Output JSON path (also read as prior baseline if it exists).
        junit_dir: Optional directory containing ``*.xml`` JUnit timing files.
        inputs: Optional explicit JSON/JUnit XML files to merge.
        seed: Optional fallback baseline file when ``out`` is absent.
        decimals: Decimal precision for rounded duration values.

    Notes/Architectural Intent:
        Replaces inline Python snippets in CI duration-update jobs with a
        single tested CLI entrypoint shared across ``test plan`` and
        ``mutate plan``.
    """
    ordered = merge_test_durations(
        out,
        junit_dir=junit_dir,
        inputs=inputs,
        seed_path=seed,
        decimals=decimals,
    )
    sys.stdout.write(json.dumps(ordered, indent=2) + "\n")
