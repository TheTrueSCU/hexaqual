"""CLI subcommands for test execution, coverage audits, and impact analysis.

Notes/Architectural Intent:
    Driving adapter exposing test execution with coverage contexts, branch boundary
    assertion audits, git impact test subset selection, and redundancy analysis.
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
    plan_test_matrix,
)

__all__ = [
    "test_app",
    "test_archon",
    "test_bench",
    "test_benchmark_report",
    "test_boundary",
    "test_fuzz",
    "test_impact",
    "test_plan",
    "test_redundancy",
    "test_run",
    "test_snapshot",
]

test_app = typer.Typer(
    name="test",
    help="Test execution, coverage audits, and architecture verification.",
    no_args_is_help=True,
)


def _append_cluster_args(
    argv: list[str],
    cluster: str,
    cluster_url: str,
    cluster_user: str,
    cluster_token: str | None,
    cluster_elevate: bool,
) -> None:
    """Validate and append cluster distribution arguments to argv."""
    cluster_norm = cluster.lower()
    if cluster_norm not in ("local", "hexaqueue"):
        raise typer.BadParameter(
            f"Invalid --cluster '{cluster}'. Supported values are 'local' or 'hexaqueue'."
        )
    if cluster_norm != "local":
        argv.extend(["--cluster", cluster_norm])
        argv.extend(["--cluster-url", cluster_url])
        argv.extend(["--cluster-user", cluster_user])
        if cluster_token:
            argv.extend(["--cluster-token", cluster_token])
        if cluster_elevate:
            argv.append("--cluster-elevate")


def _build_bench_argv(
    package: list[str] | None,
    example: list[str] | None,
    all_packages: bool,
    affected: bool,
    save: str | None,
    compare: bool,
    json_path: str | None,
    min_rounds: int | None,
    smoke: bool,
    allow_empty: bool,
) -> list[str]:
    """Construct benchmark argv flags for pytest runner adapter."""
    argv: list[str] = ["--bench"]
    if package:
        for p in package:
            argv.extend(["-p", p])
    if example:
        for e in example:
            argv.extend(["-e", e])
    if all_packages:
        argv.append("-a")
    if affected:
        argv.append("-A")
    if save:
        argv.extend(["--benchmark-save", save])
    if compare:
        argv.append("--benchmark-compare")
    if json_path:
        argv.extend(["--benchmark-json", json_path])
    if min_rounds:
        argv.extend(["--benchmark-min-rounds", str(min_rounds)])
    if smoke:
        argv.append("--smoke")
    if allow_empty:
        argv.append("--allow-empty")
    return argv


@test_app.command(
    "run",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def test_run(
    ctx: typer.Context,
    package: list[str] | None = typer.Option(None, "-p", "--package", help="Target package(s)."),
    example: list[str] | None = typer.Option(
        None, "-e", "--example", help="Target example project(s)."
    ),
    all_packages: bool = typer.Option(
        False, "-a", "--all", help="Run across all workspace packages."
    ),
    affected: bool = typer.Option(False, "-A", "--affected", help="Run only affected packages."),
    unit: bool = typer.Option(False, "-U", "--unit", help="Run only unit tests."),
    properties: bool = typer.Option(False, "-P", "--properties", help="Run only property tests."),
    with_context: bool = typer.Option(
        False, "--with-context", help="Capture test context in coverage."
    ),
    cluster: str = typer.Option(
        "local",
        "--cluster",
        help="Execution target cluster ('local' or 'hexaqueue').",
    ),
    cluster_url: str = typer.Option(
        "http://localhost:8000",
        "--cluster-url",
        envvar="HEXAQUEUE_URL",
        help="Hexaqueue cluster REST endpoint URL.",
    ),
    cluster_token: str | None = typer.Option(
        None,
        "--cluster-token",
        envvar="HEXAQUEUE_TOKEN",
        help="Authentication bearer token for Hexaqueue cluster.",
    ),
    cluster_user: str = typer.Option(
        "default",
        "--cluster-user",
        envvar="HEXAQUEUE_USER",
        help="Submitting user identity for Hexaqueue cluster.",
    ),
    cluster_elevate: bool = typer.Option(
        False,
        "--cluster-elevate",
        help="Assert administrative elevation on Hexaqueue cluster.",
    ),
    profile: str | None = typer.Option(
        None,
        "--profile",
        "--hq-profile",
        envvar="HEXAQUEUE_PROFILE",
        help="Named execution profile (reads [tool.hexaqueue] for defaults/fallback).",
    ),
    allow_empty: bool = typer.Option(
        False,
        "--allow-empty",
        help="Permit test runs with 0 collected tests (exercise gate override).",
    ),
) -> None:
    """Run pytest suite with dynamic worker allocation and coverage.

    Args:
        ctx: Command execution context capturing extra CLI options.
        package: Optional sequence of target package names.
        example: Optional sequence of target example project names.
        all_packages: Whether to run across all packages unconditionally.
        affected: Whether to run only packages affected by git diff.
        unit: Whether to restrict execution to unit tests.
        properties: Whether to restrict execution to property tests.
        with_context: Whether to capture test context in coverage.
        cluster: Execution target cluster ('local' or 'hexaqueue').
        cluster_url: Hexaqueue cluster REST endpoint URL.
        cluster_token: Authentication bearer token for Hexaqueue cluster.
        cluster_user: Submitting user identity for Hexaqueue cluster.
        cluster_elevate: Assert administrative elevation on Hexaqueue cluster.
        profile: Named execution profile (reads [tool.hexaqueue] for defaults/fallback).
        allow_empty: Whether to permit test runs with 0 collected tests.

    Raises:
        typer.Exit: If tests fail.

    Notes/Architectural Intent:
        Driving adapter delegating to pytest runner adapter and forwarding
        any additional unknown options or flags directly to pytest.
        Supports distributing test execution to a remote Hexaqueue cluster.
    """
    from hexaqual.adapters.code_analysis.pytest_runner import run_main

    argv: list[str] = []
    if package:
        for p in package:
            argv.extend(["-p", p])
    if example:
        for e in example:
            argv.extend(["-e", e])
    if all_packages:
        argv.append("-a")
    if affected:
        argv.append("-A")
    if unit:
        argv.append("-U")
    if properties:
        argv.append("-P")
    if with_context:
        argv.append("--with-context")
    if allow_empty:
        argv.append("--allow-empty")
    if profile:
        argv.extend(["--profile", profile])
    _append_cluster_args(
        argv=argv,
        cluster=cluster,
        cluster_url=cluster_url,
        cluster_user=cluster_user,
        cluster_token=cluster_token,
        cluster_elevate=cluster_elevate,
    )
    if ctx.args:
        argv.extend(ctx.args)
    exit_code = run_main(argv) or 0
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@test_app.command(
    "bench",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def test_bench(
    ctx: typer.Context,
    package: list[str] | None = typer.Option(None, "-p", "--package", help="Target package(s)."),
    example: list[str] | None = typer.Option(
        None, "-e", "--example", help="Target example project(s)."
    ),
    all_packages: bool = typer.Option(
        False, "-a", "--all", help="Run benchmarks across all workspace packages."
    ),
    affected: bool = typer.Option(
        False, "-A", "--affected", help="Run benchmarks only for affected packages."
    ),
    save: str | None = typer.Option(
        None, "--save", help="Save benchmark results with given name tag under .benchmarks/."
    ),
    compare: bool = typer.Option(
        False, "--compare", help="Compare against latest saved benchmark baseline."
    ),
    json_path: str | None = typer.Option(
        None, "--json", help="Export benchmark results to JSON file path."
    ),
    min_rounds: int | None = typer.Option(
        None, "--min-rounds", help="Minimum number of benchmark rounds per test."
    ),
    smoke: bool = typer.Option(
        False,
        "--smoke",
        help="Smoke mode: disable measurement cycles and run each benchmark once (for CI PR checks).",
    ),
    cluster: str = typer.Option(
        "local",
        "--cluster",
        help="Execution target cluster ('local' or 'hexaqueue').",
    ),
    cluster_url: str = typer.Option(
        "http://localhost:8000",
        "--cluster-url",
        envvar="HEXAQUEUE_URL",
        help="Hexaqueue cluster REST endpoint URL.",
    ),
    cluster_token: str | None = typer.Option(
        None,
        "--cluster-token",
        envvar="HEXAQUEUE_TOKEN",
        help="Authentication bearer token for Hexaqueue cluster.",
    ),
    cluster_user: str = typer.Option(
        "default",
        "--cluster-user",
        envvar="HEXAQUEUE_USER",
        help="Submitting user identity for Hexaqueue cluster.",
    ),
    cluster_elevate: bool = typer.Option(
        False,
        "--cluster-elevate",
        help="Assert administrative elevation on Hexaqueue cluster.",
    ),
    allow_empty: bool = typer.Option(
        False,
        "--allow-empty",
        help="Permit benchmark runs with 0 collected benchmarks (exercise gate override).",
    ),
) -> None:
    """Execute microbenchmarks via pytest-benchmark with zero coverage instrumentation overhead.

    Args:
        ctx: Command execution context capturing extra CLI options.
        package: Optional sequence of target package names.
        example: Optional sequence of target example project names.
        all_packages: Whether to run benchmarks across all packages unconditionally.
        affected: Whether to run only benchmarks in packages affected by git diff.
        save: Tag name under which to persist benchmark baseline.
        compare: Whether to compare benchmark timings against latest saved baseline.
        json_path: Optional JSON path to export benchmark results.
        min_rounds: Minimum number of benchmark iterations per test case.
        smoke: Whether to disable timing measurement cycles (running once as correctness check).
        cluster: Execution target cluster ('local' or 'hexaqueue').
        cluster_url: Hexaqueue cluster REST endpoint URL.
        cluster_token: Authentication bearer token for Hexaqueue cluster.
        cluster_user: Submitting user identity for Hexaqueue cluster.
        cluster_elevate: Assert administrative elevation on Hexaqueue cluster.
        allow_empty: Whether to permit benchmark runs with 0 collected benchmarks.

    Raises:
        typer.Exit: If benchmarks fail or regression thresholds are breached.

    Notes/Architectural Intent:
        Driving adapter dispatching to pytest runner with `--bench` and `--no-cov`.
        Ensures that coverage instrumentation overhead does not distort microsecond
        architectural latency benchmarks, and supports baseline diffing and CI smoke runs.
    """
    from hexaqual.adapters.code_analysis.pytest_runner import run_main

    argv = _build_bench_argv(
        package=package,
        example=example,
        all_packages=all_packages,
        affected=affected,
        save=save,
        compare=compare,
        json_path=json_path,
        min_rounds=min_rounds,
        smoke=smoke,
        allow_empty=allow_empty,
    )
    _append_cluster_args(
        argv=argv,
        cluster=cluster,
        cluster_url=cluster_url,
        cluster_user=cluster_user,
        cluster_token=cluster_token,
        cluster_elevate=cluster_elevate,
    )
    if ctx.args:
        argv.extend(ctx.args)
    exit_code = run_main(argv) or 0
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@test_app.command("boundary")
def test_boundary(
    format_type: str = typer.Option("table", "-f", "--format", help="Output presentation format."),
) -> None:
    """Audit test suites for branch boundary and edge-case assertions.

    Args:
        format_type: Output format.

    Raises:
        typer.Exit: If boundary audit detects defects.

    Notes/Architectural Intent:
        Audits branch coverage assertions across test suites.
    """
    from hexaqual.adapters.presenters.testing import create_testing_presenter
    from hexaqual.adapters.workspace import get_repo_root
    from hexaqual.domain.testing import AuditTestBoundariesCommand
    from hexaqual.infra.bootstrap import create_governance_bus

    root = get_repo_root()
    cov_file = root / ".coverage"
    bus = create_governance_bus(repo_root=root)
    report = bus.dispatch(AuditTestBoundariesCommand(coverage_file=cov_file))
    presenter = create_testing_presenter(format_type)
    exit_code = presenter.present_boundary_audit(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@test_app.command("impact")
def test_impact(
    format_type: str = typer.Option("table", "-f", "--format", help="Output presentation format."),
) -> None:
    """Selectively run tests impacted by current git diff changes.

    Args:
        format_type: Output format.

    Raises:
        typer.Exit: If impacted tests fail.

    Notes/Architectural Intent:
        Accelerates local feedback loops by running only affected test paths.
    """
    from hexaqual.adapters.presenters.testing import create_testing_presenter
    from hexaqual.adapters.workspace import get_repo_root
    from hexaqual.domain.testing import RunImpactedTestsCommand
    from hexaqual.infra.bootstrap import create_governance_bus

    root = get_repo_root()
    cov_file = root / ".coverage"
    bus = create_governance_bus(repo_root=root)
    report = bus.dispatch(RunImpactedTestsCommand(coverage_file=cov_file))
    presenter = create_testing_presenter(format_type)
    exit_code = presenter.present_impact_analysis(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@test_app.command("redundancy")
def test_redundancy(
    format_type: str = typer.Option("table", "-f", "--format", help="Output presentation format."),
) -> None:
    """Analyze test execution overlap and flag duplicate test paths.

    Args:
        format_type: Output format.

    Raises:
        typer.Exit: If redundancy exceeds configured thresholds.

    Notes/Architectural Intent:
        Identifies duplicate test execution paths to optimize CI test efficiency.
    """
    from hexaqual.adapters.presenters.testing import create_testing_presenter
    from hexaqual.adapters.workspace import get_repo_root
    from hexaqual.domain.testing import AuditTestRedundancyCommand
    from hexaqual.infra.bootstrap import create_governance_bus

    root = get_repo_root()
    cov_file = root / ".coverage"
    bus = create_governance_bus(repo_root=root)
    report = bus.dispatch(AuditTestRedundancyCommand(coverage_file=cov_file))
    presenter = create_testing_presenter(format_type)
    exit_code = presenter.present_redundancy_audit(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@test_app.command("fuzz")
def test_fuzz(
    target: str = typer.Option(
        "all", "-t", "--target", help="Target fuzz harness (all, sanitizer, proto, owasp)."
    ),
    runs: int = typer.Option(1000, "-n", "--runs", help="Number of fuzzed runs per harness."),
    engine: str = typer.Option(
        "auto", "-e", "--engine", help="Fuzzing engine (auto, atheris, standalone)."
    ),
    format_type: str = typer.Option(
        "table", "-f", "--format", help="Output presentation format (table, json, markdown)."
    ),
) -> None:
    """Run coverage-guided and adversarial security fuzz harnesses.

    Args:
        target: Target fuzz harness to execute.
        runs: Number of fuzzed runs per harness.
        engine: Fuzzing engine to use.
        format_type: Output presentation format.

    Raises:
        typer.Exit: If any fuzz harness fails.

    Notes/Architectural Intent:
        Driving adapter dispatching FuzzRunCommand across the governance bus.
    """
    from hexaqual.adapters.presenters.analysis import create_analysis_presenter
    from hexaqual.domain.analysis import FuzzRunCommand
    from hexaqual.infra.bootstrap import create_governance_bus

    bus = create_governance_bus()
    presenter = create_analysis_presenter(format_type)
    cmd = FuzzRunCommand(
        target=target,
        runs=runs,
        engine=engine,
    )
    report = bus.dispatch(cmd)
    exit_code = presenter.present_fuzz(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@test_app.command("snapshot")
def test_snapshot(
    mode: str = typer.Option(
        "fix", "-m", "--mode", help="inline-snapshot mode (create, fix, review)."
    ),
    packages: list[str] | None = typer.Option(None, "-p", "--package", help="Target package(s)."),
    format_type: str = typer.Option(
        "table", "-f", "--format", help="Output presentation format (table, json, markdown)."
    ),
    files: list[str] | None = typer.Argument(None, help="Target file paths."),
) -> None:
    """Update or review inline snapshots across test suites.

    Args:
        mode: Snapshot update mode.
        packages: Target package(s).
        format_type: Output presentation format.
        files: Target file paths.

    Raises:
        typer.Exit: If snapshot update command fails.

    Notes/Architectural Intent:
        Driving adapter dispatching UpdateInlineSnapshotsCommand across packages.
    """
    from hexaqual.adapters.presenters.analysis import create_analysis_presenter
    from hexaqual.adapters.workspace import (
        get_package_directories,
        get_package_directory,
        get_repo_root,
    )
    from hexaqual.domain.analysis import UpdateInlineSnapshotsCommand
    from hexaqual.infra.bootstrap import create_governance_bus

    root = get_repo_root()
    targets: list[Path] = []
    if files:
        targets.extend(Path(f) for f in files)
    elif packages:
        targets.extend(get_package_directory(p, root) for p in packages)
    else:
        targets.extend(get_package_directories(root))

    bus = create_governance_bus(repo_root=root)
    presenter = create_analysis_presenter(format_type)
    cmd = UpdateInlineSnapshotsCommand(mode=mode, targets=tuple(targets))
    report = bus.dispatch(cmd)
    exit_code = presenter.present_inline_snapshots(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@test_app.command("archon")
def test_archon(
    packages: list[str] | None = typer.Option(None, "-p", "--package", help="Target package(s)."),
    force: bool = typer.Option(False, "--force", help="Overwrite existing boundary test files."),
    format_type: str = typer.Option(
        "table", "-f", "--format", help="Output presentation format (table, json, markdown)."
    ),
) -> None:
    """Generate pytest-archon boundary tests for packages.

    Args:
        packages: Target package(s) for test generation.
        force: Overwrite existing test files.
        format_type: Output presentation format.

    Raises:
        typer.Exit: If generation fails.

    Notes/Architectural Intent:
        Driving adapter dispatching GenerateArchonTestsCommand across the governance bus.
    """
    from hexaqual.adapters.presenters.generators import create_generator_presenter
    from hexaqual.adapters.workspace import get_repo_root
    from hexaqual.domain.generators import GenerateArchonTestsCommand
    from hexaqual.infra.bootstrap import create_governance_bus

    root = get_repo_root()
    bus = create_governance_bus(repo_root=root)
    presenter = create_generator_presenter(format_type)
    cmd = GenerateArchonTestsCommand(
        packages=tuple(packages) if packages else (),
        force=force,
    )
    report = bus.dispatch(cmd)
    exit_code = presenter.present_archon(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@test_app.command("benchmark-report")
def test_benchmark_report(
    results_file: str = typer.Option(
        "benchmark_results.json",
        "-r",
        "--results",
        help="Path to pytest-benchmark JSON output.",
    ),
    history_file: str = typer.Option(
        ".benchmarks_history/history.json",
        "-H",
        "--history",
        help="Path to JSON history tracking file.",
    ),
    summary: bool = typer.Option(
        False, "-s", "--summary", help="Append report directly to $GITHUB_STEP_SUMMARY."
    ),
    max_history: int = typer.Option(
        10, "--max-history", help="Maximum historical benchmark runs to retain."
    ),
    commit_sha: str | None = typer.Option(None, "--commit", help="Explicit Git commit hash label."),
    run_id: str | None = typer.Option(None, "--run-id", help="Explicit CI run identifier."),
) -> None:
    """Transform pytest-benchmark JSON into Markdown summary and historical Mermaid line charts.

    Args:
        results_file: Path to pytest-benchmark JSON output file.
        history_file: Path to persistent history JSON file.
        summary: Whether to append markdown report to $GITHUB_STEP_SUMMARY.
        max_history: Maximum historical records to retain.
        commit_sha: Optional Git commit hash.
        run_id: Optional CI run identifier.

    Raises:
        typer.Exit: If results file cannot be read or parsed.

    Notes/Architectural Intent:
        Driving adapter evaluating benchmark shift against historical baselines,
        generating rich Markdown tables and Mermaid `xychart-beta` line charts for CI step summaries.
    """
    from rich.console import Console

    from hexaqual.adapters.code_analysis.benchmark_report import (
        generate_benchmark_markdown,
        load_benchmark_results,
        load_or_update_history,
    )

    console = Console()
    res_path = Path(results_file)
    if not res_path.exists():
        console.print(f"[bold red]❌ Benchmark results file not found:[/bold red] {results_file}")
        raise typer.Exit(code=1)

    try:
        metrics = load_benchmark_results(res_path)
    except Exception as exc:
        console.print(f"[bold red]❌ Failed to parse benchmark results:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    if not metrics:
        console.print("[yellow]⚠ No benchmark records found in results file.[/yellow]")
        return

    hist_path = Path(history_file)
    hist_data, comparisons = load_or_update_history(
        history_path=hist_path,
        current_metrics=metrics,
        commit_sha=commit_sha or os.environ.get("GITHUB_SHA"),
        run_id=run_id or os.environ.get("GITHUB_RUN_ID"),
        max_history=max_history,
    )

    markdown = generate_benchmark_markdown(
        comparisons=comparisons,
        history_runs=hist_data.get("runs", []),
    )
    console.print(markdown)

    if summary:
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_path:
            with open(summary_path, "a", encoding="utf-8") as f:
                f.write(f"\n{markdown}\n")
            console.print(f"[green]✓ Benchmark report appended to {summary_path}[/green]")


@test_app.command("plan")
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
