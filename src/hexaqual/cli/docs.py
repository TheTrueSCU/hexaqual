"""CLI subcommands for USAGE.md documentation generation and freshness verification.

Notes/Architectural Intent:
    Driving adapter exposing documentation generation and validation subcommands,
    unrolling the complete command hierarchy into standardized Markdown catalogs.
"""

from __future__ import annotations

from pathlib import Path

import typer

from hexaqual.cli.options import format_option, resolve_format

__all__ = [
    "blog_app",
    "docs_app",
    "docs_audit",
    "docs_blog_medium",
    "docs_drift",
    "docs_links",
    "docs_publish",
    "docs_usage",
]

docs_app = typer.Typer(
    name="docs",
    help="Documentation generation and verification.",
    no_args_is_help=True,
)

blog_app = typer.Typer(
    name="blog",
    help="Blog publishing and Medium syndication commands.",
    no_args_is_help=True,
)


@blog_app.command("medium")
def docs_blog_medium(
    slug: str = typer.Argument(
        ..., help="Article filename stem (e.g. 'ai-guardrails-manifesto') or path."
    ),
    url: str = typer.Argument(..., help="Syndicated Medium post URL."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate without writing files."),
    root: Path | None = typer.Option(None, "--root", help="Workspace root directory."),
) -> None:
    """Record canonical syndicated Medium URL for an article.

    Args:
        slug: Article slug identifier.
        url: Canonical syndicated Medium post URL.
        dry_run: Validate without disk modifications.
        root: Workspace root directory.

    Notes/Architectural Intent:
        Driving adapter updating article front matter with medium_url and
        regenerating the syndication registry table in docs/medium/README.md.
    """
    from hexaqual.adapters.publishers.devto import record_medium_url
    from hexaqual.infra.workspace import get_repo_root

    repo_root = root or get_repo_root()
    record_medium_url(slug, url, repo_root=repo_root, dry_run=dry_run)
    typer.secho(f"✓ Recorded Medium URL for {slug}: {url}", fg=typer.colors.GREEN)


docs_app.add_typer(blog_app)


@docs_app.command("usage")
def docs_usage(
    check_only: bool = typer.Option(False, "--check", help="Verify USAGE.md is up to date."),
    fix: bool = typer.Option(False, "--fix", help="Regenerate USAGE.md."),
    package: str | None = typer.Option(None, "-p", "--package", help="Target package."),
    root: Path | None = typer.Option(None, "--root", help="Workspace root directory."),
) -> None:
    """Generate or verify USAGE.md documentation catalogs.

    Args:
        check_only: Check freshness without writing files.
        fix: Regenerate USAGE.md on disk.
        package: Target package name.
        root: Workspace root directory.

    Raises:
        typer.Exit: If documentation is stale in check mode.

    Notes/Architectural Intent:
        Driving adapter executing usage documentation generator.
    """
    from hexaqual.adapters.presenters.generators import create_generator_presenter
    from hexaqual.domain.generators import GenerateUsageDocsCommand
    from hexaqual.infra.bootstrap import create_governance_bus
    from hexaqual.infra.workspace import get_repo_root

    repo_root = root or get_repo_root()
    bus = create_governance_bus(repo_root=repo_root)
    cmd = GenerateUsageDocsCommand(
        package=package,
        affected_only=False,
        check_only=check_only,
        fix=fix or (not check_only),
    )
    rep = bus.dispatch(cmd)
    presenter = create_generator_presenter("table")
    exit_code = presenter.present_usage_docs(rep) or 0
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@docs_app.command("links")
def docs_links(
    path: Path | None = typer.Option(
        None, "-p", "--path", help="Directory or markdown file to scan for broken links."
    ),
    format_type: str = format_option(
        default="table",
        help_text="Output presentation format (table, json, markdown, rich, auto).",
    ),
    root: Path | None = typer.Option(None, "--root", help="Workspace root directory."),
) -> None:
    """Validate relative links and local anchors across documentation trees.

    Args:
        path: Path to markdown document or directory.
        format_type: Output presentation format.
        root: Workspace root directory.

    Raises:
        typer.Exit: If broken links are detected.

    Notes/Architectural Intent:
        Driving adapter scanning markdown files for dead links and missing anchors.
    """
    from hexaqual.adapters.code_analysis.doc_links import scan_doc_links
    from hexaqual.adapters.presenters.generators import create_generator_presenter
    from hexaqual.infra.workspace import get_repo_root

    repo_root = root or get_repo_root()
    resolved_fmt = resolve_format(format_type, default_tty="table", default_pipe="json")
    presenter = create_generator_presenter(resolved_fmt)
    report = scan_doc_links(target_path=path, repo_root=repo_root)
    exit_code = presenter.present_doc_links(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@docs_app.command("drift")
def docs_drift(
    path: Path | None = typer.Argument(
        None, help="Specific markdown document or directory to audit."
    ),
    fix: bool = typer.Option(
        False, "--fix", help="Automatically repair detected prose data drift."
    ),
    format_type: str = format_option(
        default="table",
        help_text="Output presentation format (table, json, markdown, auto).",
    ),
    root: Path | None = typer.Option(None, "--root", help="Workspace root directory."),
) -> None:
    """Audit documentation prose for data drift against codebase schemas and constants.

    Args:
        path: Path to markdown document or directory.
        fix: Whether to write repairs back to disk in-place.
        format_type: Output presentation format.
        root: Workspace root directory.

    Raises:
        typer.Exit: If un-remediated prose drift is detected.

    Notes/Architectural Intent:
        Driving adapter scanning documentation for version badge mismatches and
        monorepo package count drift ('The Lying Prose Linter').
    """
    from hexaqual.adapters.code_analysis.docs_drift import scan_docs_drift
    from hexaqual.adapters.presenters.generators import create_generator_presenter
    from hexaqual.infra.workspace import get_repo_root

    repo_root = root or get_repo_root()
    resolved_fmt = resolve_format(format_type, default_tty="table", default_pipe="json")
    presenter = create_generator_presenter(resolved_fmt)
    report = scan_docs_drift(target_path=path, repo_root=repo_root, fix=fix)
    exit_code = presenter.present_doc_drift(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@docs_app.command("publish")
def docs_publish(
    slug: str | None = typer.Argument(
        None, help="Article filename stem (e.g. 'ai-guardrails-manifesto') or path."
    ),
    manifest: Path | None = typer.Option(
        None, "-m", "--manifest", help="Path to articles manifest or directory."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Validate without making live HTTP requests."
    ),
    publish: bool = typer.Option(
        False, "--publish", help="Publish live articles (otherwise draft upload mode)."
    ),
    all_drafts: bool = typer.Option(
        False, "--all-drafts", help="Upload all local articles without devto_id as drafts."
    ),
    status: bool = typer.Option(
        False, "--status", help="Show a status table of all articles and their publish state."
    ),
    sync_links: bool = typer.Option(
        False,
        "--sync-links",
        help="Re-resolve and update cross-links on DEV.to across all published articles.",
    ),
    medium_url: str | None = typer.Option(
        None, "--medium-url", help="Record the Medium URL for a slug after manual import."
    ),
    api_key: str | None = typer.Option(
        None, "--api-key", help="DEV.to API key (overrides DEVTO_API_KEY env var)."
    ),
    format_type: str = format_option(
        default="table",
        help_text="Output presentation format (table, json, markdown, auto).",
    ),
    root: Path | None = typer.Option(None, "--root", help="Workspace root directory."),
) -> None:
    """Syndicate or publish documentation articles to DEV.to / Medium.

    Args:
        slug: Article slug or path to process.
        manifest: Optional path to article markdown files.
        dry_run: Validate without network writes.
        publish: Publish live articles.
        all_drafts: Upload all unposted articles as drafts.
        status: Show status table.
        sync_links: Re-resolve cross-links across published articles.
        medium_url: Record syndicated Medium URL.
        api_key: DEV.to integration API key.
        format_type: Output presentation format.
        root: Workspace root directory.

    Raises:
        typer.Exit: If publication fails.

    Notes/Architectural Intent:
        Driving adapter dispatching PublishMediumArticlesCommand across the governance bus.
    """
    from hexaqual.adapters.presenters.refactoring import create_refactoring_presenter
    from hexaqual.domain.refactoring import PublishMediumArticlesCommand
    from hexaqual.infra.bootstrap import create_governance_bus
    from hexaqual.infra.workspace import get_repo_root

    repo_root = root or get_repo_root()
    bus = create_governance_bus(repo_root=repo_root)
    resolved_fmt = resolve_format(format_type, default_tty="table", default_pipe="json")
    presenter = create_refactoring_presenter(resolved_fmt)
    cmd = PublishMediumArticlesCommand(
        slug=slug,
        manifest_path=manifest,
        dry_run=dry_run,
        publish=publish,
        all_drafts=all_drafts,
        status=status,
        sync_links=sync_links,
        medium_url=medium_url,
        api_key=api_key,
    )
    report = bus.dispatch(cmd)
    exit_code = presenter.present_medium_publish(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@docs_app.command("audit")
def docs_audit(
    skip: list[str] | None = typer.Option(
        None,
        "--skip",
        help="Doc audit check(s) to skip: usage, links, drift (repeatable).",
    ),
    root: Path | None = typer.Option(None, "--root", help="Workspace root directory."),
    summary_file: Path | None = typer.Option(
        None,
        "--summary-file",
        help="Optional Markdown file path to append results (defaults to $GITHUB_STEP_SUMMARY).",
    ),
    summary: bool = typer.Option(
        True,
        "--summary/--no-summary",
        help="Append Markdown table to --summary-file or $GITHUB_STEP_SUMMARY when set.",
    ),
) -> None:
    """Run usage, links, and drift doc audits concurrently via a hexaflow DAG.

    Args:
        skip: Optional check names to exclude (``usage``, ``links``, ``drift``).
        root: Optional workspace root directory override.
        summary_file: Optional explicit path for Markdown step summary output.
        summary: Whether to emit Markdown summary when destination is configured.

    Raises:
        typer.Exit: With exit code 1 if any executed doc audit check fails.

    Notes/Architectural Intent:
        Fans out independent documentation audits concurrently in-process via
        ``hexaflow.Workflow`` (``StageExecutionMode.CONCURRENT_ALL`` +
        ``ExecutionPool.THREAD``) and reuses ``hooks_runner`` summary helpers (#151).
    """
    import time
    from collections.abc import Callable

    from hexaflow import (
        ExecutionPool,
        InMemoryStateStore,
        StageExecutionMode,
        StepContext,
        TriggerRule,
        Workflow,
    )
    from rich.console import Console
    from rich.table import Table

    from hexaqual.cli.hooks_runner import (
        HookCheckResult,
        format_markdown_summary,
        write_step_summary,
    )

    skip_set = {s.strip().lower() for s in (skip or [])}
    checks: tuple[tuple[str, Callable[[], None]], ...] = (
        ("usage", lambda: docs_usage(check_only=True, fix=False, package=None, root=root)),
        ("links", lambda: docs_links(path=None, format_type="table", root=root)),
        ("drift", lambda: docs_drift(path=None, fix=False, format_type="table", root=root)),
    )
    collected: dict[str, HookCheckResult] = {}

    with Workflow("hexaqual-docs-audit", state_store=InMemoryStateStore()) as wf:
        wf.stage("docs_checks", execution_mode=StageExecutionMode.CONCURRENT_ALL)
        for name, runner in checks:

            def _make_step(
                _name: str,
                _runner: Callable[[], None],
            ) -> Callable[[StepContext], HookCheckResult]:
                def _step(ctx: StepContext) -> HookCheckResult:
                    _ = ctx
                    if _name in skip_set:
                        res = HookCheckResult(_name, "SKIP", 0.0, "Skipped via --skip")
                        collected[_name] = res
                        return res
                    start = time.monotonic()
                    try:
                        _runner()
                    except (typer.Exit, Exception) as exc:
                        code = getattr(exc, "exit_code", None)
                        if code in (0, None) and isinstance(exc, typer.Exit):
                            res = HookCheckResult(_name, "PASS", time.monotonic() - start)
                        else:
                            detail = f"exited with status {code}" if code is not None else str(exc)
                            res = HookCheckResult(_name, "FAIL", time.monotonic() - start, detail)
                    else:
                        res = HookCheckResult(_name, "PASS", time.monotonic() - start)
                    collected[_name] = res
                    return res

                return _step

            wf.step(
                name=name,
                stage="docs_checks",
                pool=ExecutionPool.THREAD,
                trigger_rule=TriggerRule.ALL_SUCCESS_OR_SKIPPED,
            )(_make_step(name, runner))

        wf.run()

    ordered = [collected[name] for name, _ in checks if name in collected]
    console = Console()
    table = Table(title="Hexaqual Docs Audit")
    table.add_column("Check", style="cyan")
    table.add_column("Status")
    table.add_column("Duration", justify="right")
    table.add_column("Details")
    for res in ordered:
        table.add_row(res.name, res.status, f"{res.duration_s:.2f}s", res.details)
    console.print(table)
    if summary:
        write_step_summary(format_markdown_summary(ordered, "docs-audit"), path=summary_file)
    if any(res.status == "FAIL" for res in ordered):
        raise typer.Exit(code=1)
