"""In-process umbrella runner for Hexaqual pre-commit and pre-push hooks.

Notes/Architectural Intent:
    Executes multiple hook checks within a single ``hexaqual`` Python process
    so callers pay ``uv run hexaqual`` startup and import cost once instead of
    once per hook. Keeps all individual hooks in ``.pre-commit-hooks.yaml``
    intact while offering ``hexaqual-pre-commit-all`` and
    ``hexaqual-pre-push-all`` umbrella entrypoints.
"""

from __future__ import annotations

import inspect
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import click
import typer
from rich.console import Console
from rich.table import Table
from typer.models import ArgumentInfo, OptionInfo

__all__ = [
    "filter_checks_for_files",
    "get_stage_checks",
    "HookCheckResult",
    "HookCheckSpec",
    "run_stage_hooks",
]


@dataclass(frozen=True)
class HookCheckSpec:
    """Specification for a single in-process hook check.

    Args:
        name: Short identifier used for display and ``--skip``.
        stage: Lifecycle stage (``"pre-commit"`` or ``"pre-push"``).
        run: Callable accepting matched file paths (possibly empty).
        file_pattern: Optional regex matching repository-relative file paths.
            When ``None``, the check always runs for the stage.
        always_run: Run even when no file list is supplied.
    """

    name: str
    stage: str
    run: Callable[[list[str]], None]
    file_pattern: str | None = None
    always_run: bool = False


@dataclass(frozen=True)
class HookCheckResult:
    """Outcome record for a single executed or skipped hook check."""

    name: str
    status: str
    duration_s: float
    details: str = ""


def _invoke_typer_fn(fn: Callable[..., object], **kwargs: object) -> None:
    """Invoke a Typer command function in-process, unwrapping Option/Argument defaults."""
    resolved: dict[str, object] = {}
    for name, param in inspect.signature(fn).parameters.items():
        if name in kwargs:
            resolved[name] = kwargs[name]
        elif isinstance(param.default, (OptionInfo, ArgumentInfo)):
            resolved[name] = param.default.default
    try:
        fn(**resolved)
    except (typer.Exit, click.exceptions.Exit) as exc:
        code = getattr(exc, "exit_code", 0)
        if code not in (0, None):
            raise RuntimeError(f"exited with status {code}") from exc


def _run_sanity(_files: list[str]) -> None:
    from hexaqual.cli.check import _execute_sanity_pipeline

    _invoke_typer_fn(
        _execute_sanity_pipeline,
        packages=None,
        examples=None,
        all_targets=True,
        fix=False,
        skip=None,
        max_complexity=25,
        format_type="table",
        skip_steps={"pytest", "diagrams"},
        files=None,
    )


def _run_architecture(_files: list[str]) -> None:
    from hexaqual.cli.parity import parity_architecture

    _invoke_typer_fn(parity_architecture)


def _run_domain_any(files: list[str]) -> None:
    from hexaqual.cli.statements import statements_check_any

    _invoke_typer_fn(statements_check_any, files=files)


def _run_file_size(files: list[str]) -> None:
    from hexaqual.cli.statements import statements_check_file_size

    _invoke_typer_fn(statements_check_file_size, files=files)


def _run_extras(_files: list[str]) -> None:
    from hexaqual.cli.parity import parity_extras

    _invoke_typer_fn(parity_extras)


def _run_usage_docs(_files: list[str]) -> None:
    from hexaqual.cli.docs import docs_usage

    _invoke_typer_fn(docs_usage, check_only=True, fix=False)


def _run_agents(_files: list[str]) -> None:
    from hexaqual.cli.agents import agents_check

    _invoke_typer_fn(agents_check)


def _run_iac(_files: list[str]) -> None:
    from hexaqual.cli.iac import iac_check

    _invoke_typer_fn(iac_check)


def _run_workflows(files: list[str]) -> None:
    from hexaqual.cli.workflows import workflows_check

    _invoke_typer_fn(workflows_check, paths=[Path(f) for f in files])


def _run_affected_tests(_files: list[str]) -> None:
    from hexaqual.cli.test import test_run

    ctx = click.Context(click.Command("run"))
    ctx.args = []
    _invoke_typer_fn(test_run, ctx=ctx, affected=True, unit=True)


def _run_linter(files: list[str]) -> None:
    from hexaqual.cli.deps import deps_linter

    _invoke_typer_fn(deps_linter, files=files or None)


_PRE_COMMIT_CHECKS: tuple[HookCheckSpec, ...] = (
    HookCheckSpec(name="sanity", stage="pre-commit", run=_run_sanity, always_run=True),
    HookCheckSpec(
        name="architecture",
        stage="pre-commit",
        run=_run_architecture,
        always_run=True,
    ),
    HookCheckSpec(
        name="domain-any",
        stage="pre-commit",
        run=_run_domain_any,
        file_pattern=r"/(domain|ports)/.*\.py$",
    ),
    HookCheckSpec(
        name="file-size",
        stage="pre-commit",
        run=_run_file_size,
        file_pattern=r"src/.*\.py$",
    ),
    HookCheckSpec(
        name="extras",
        stage="pre-commit",
        run=_run_extras,
        file_pattern=r"^(packages/.*/pyproject\.toml|pyproject\.toml)$",
    ),
    HookCheckSpec(
        name="usage-docs",
        stage="pre-commit",
        run=_run_usage_docs,
        file_pattern=r"^packages/.*$",
    ),
    HookCheckSpec(
        name="agents",
        stage="pre-commit",
        run=_run_agents,
        file_pattern=r"^(\.agents/.*|pyproject\.toml|uv\.lock)$",
    ),
    HookCheckSpec(
        name="iac",
        stage="pre-commit",
        run=_run_iac,
        file_pattern=r"(\.tf|\.tfvars|\.hcl|Dockerfile.*|\.dockerfile|\.sh|\.bash|Chart\.yaml|values\.yaml)$",
    ),
    HookCheckSpec(
        name="workflows",
        stage="pre-commit",
        run=_run_workflows,
        file_pattern=r"^(\.github/workflows/.*\.ya?ml|\.github/actions/.*/action\.ya?ml|action\.ya?ml)$",
    ),
)

_PRE_PUSH_CHECKS: tuple[HookCheckSpec, ...] = (
    HookCheckSpec(name="sanity", stage="pre-push", run=_run_sanity, always_run=True),
    HookCheckSpec(
        name="affected-tests",
        stage="pre-push",
        run=_run_affected_tests,
        always_run=True,
    ),
    HookCheckSpec(
        name="linter",
        stage="pre-push",
        run=_run_linter,
        file_pattern=r"^packages/.*(\.py|pyproject\.toml)$",
        always_run=True,
    ),
)


def get_stage_checks(stage: str) -> tuple[HookCheckSpec, ...]:
    """Return ordered hook check specifications for a lifecycle stage.

    Args:
        stage: Lifecycle stage (``"pre-commit"`` or ``"pre-push"``).

    Returns:
        Tuple of ``HookCheckSpec`` objects configured for ``stage``.

    Raises:
        ValueError: If ``stage`` is not ``"pre-commit"`` or ``"pre-push"``.
    """
    normalized = stage.strip().lower()
    if normalized == "pre-commit":
        return _PRE_COMMIT_CHECKS
    if normalized == "pre-push":
        return _PRE_PUSH_CHECKS
    raise ValueError(f"Unsupported hook stage '{stage}'. Choose 'pre-commit' or 'pre-push'.")


def filter_checks_for_files(
    checks: Sequence[HookCheckSpec],
    files: Sequence[str],
    *,
    skip: set[str] | None = None,
) -> list[tuple[HookCheckSpec, list[str] | None]]:
    """Match checks against changed files and explicit skip list.

    Args:
        checks: Stage check specifications to evaluate.
        files: Repository-relative paths passed by ``pre-commit`` or CLI.
        skip: Optional set of check names to exclude.

    Returns:
        List of ``(spec, matched_files_or_None)`` tuples where ``None`` means
        the check was skipped.
    """
    skipped = skip or set()
    normalized_files = [f.replace("\\", "/") for f in files]
    selected: list[tuple[HookCheckSpec, list[str] | None]] = []
    for spec in checks:
        if spec.name in skipped:
            selected.append((spec, None))
            continue
        if spec.file_pattern is None:
            selected.append((spec, normalized_files))
            continue
        if not normalized_files:
            selected.append((spec, [] if spec.always_run else None))
            continue
        regex = re.compile(spec.file_pattern)
        matched = [f for f in normalized_files if regex.search(f)]
        if matched or spec.always_run:
            selected.append((spec, matched))
        else:
            selected.append((spec, None))
    return selected


def _render_summary(results: Sequence[HookCheckResult], stage: str, console: Console) -> None:
    """Print a Rich summary table of umbrella hook results."""
    table = Table(title=f"Hexaqual Umbrella Hook ({stage})")
    table.add_column("Check", style="cyan")
    table.add_column("Status")
    table.add_column("Duration", justify="right")
    table.add_column("Details")
    for res in results:
        table.add_row(res.name, res.status, f"{res.duration_s:.2f}s", res.details)
    console.print(table)


def run_stage_hooks(
    stage: str,
    files: Sequence[str] = (),
    *,
    skip: Sequence[str] = (),
    checks: Sequence[HookCheckSpec] | None = None,
    console: Console | None = None,
) -> int:
    """Execute all applicable checks for ``stage`` within the current process.

    Args:
        stage: Lifecycle stage (``"pre-commit"`` or ``"pre-push"``).
        files: Optional changed file paths for regex filtering.
        skip: Optional check names to skip.
        checks: Optional override sequence of checks (used in unit tests).
        console: Optional Rich ``Console`` override.

    Returns:
        Exit code ``0`` when all executed checks pass, else ``1``.
    """
    stage_checks = tuple(checks) if checks is not None else get_stage_checks(stage)
    plan = filter_checks_for_files(stage_checks, files, skip=set(skip))
    results: list[HookCheckResult] = []
    failed = False

    for spec, matched in plan:
        if matched is None:
            results.append(HookCheckResult(spec.name, "SKIP", 0.0, "No matching files / skipped"))
            continue
        start = time.monotonic()
        try:
            spec.run(matched)
        except Exception as exc:
            failed = True
            results.append(HookCheckResult(spec.name, "FAIL", time.monotonic() - start, str(exc)))
        else:
            results.append(HookCheckResult(spec.name, "PASS", time.monotonic() - start))

    _render_summary(results, stage, console or Console())
    return 1 if failed else 0
