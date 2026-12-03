"""CLI subcommands for GitHub Actions workflow linting and dry-run testing.

Notes/Architectural Intent:
    Driving adapter exposing ``hexaqual workflows check`` (``actionlint``) and
    ``hexaqual workflows test`` (4-tier local CI validation pyramid).
"""

from __future__ import annotations

from pathlib import Path

import typer

from hexaqual.cli.options import format_option, resolve_format

workflows_app = typer.Typer(
    name="workflows",
    help="Validate GitHub Actions workflows and composite actions.",
    no_args_is_help=True,
)


@workflows_app.command("check")
def workflows_check(
    paths: list[Path] | None = typer.Argument(
        None,
        help="Optional workflow or action YAML files to lint (defaults to all discovered).",
    ),
    strict: bool = typer.Option(
        False,
        "--strict",
        help="Fail instead of skipping if actionlint is not installed.",
    ),
    format_type: str = format_option(
        default="table",
        help_text="Output presentation format (table, rich, json, markdown, auto).",
    ),
) -> None:
    """Lint GitHub Actions workflows and composite actions using ``actionlint``.

    Args:
        paths: Optional explicit workflow file paths.
        strict: Fail instead of skipping when ``actionlint`` is missing.
        format_type: Output presentation format.

    Raises:
        typer.Exit: If workflow linting fails.

    Notes/Architectural Intent:
        Fast zero-Docker pre-commit and Stage 1 CI gate analogous to ``hexaqual iac check``.
    """
    from hexaqual.adapters.presenters.workflows import create_workflow_presenter
    from hexaqual.adapters.workspace import get_repo_root
    from hexaqual.domain.workflows import RunWorkflowAuditCommand
    from hexaqual.infra.bootstrap import create_governance_bus

    repo_root = get_repo_root()
    bus = create_governance_bus(repo_root=repo_root)
    resolved_files = tuple(p.resolve() for p in paths) if paths else ()
    report = bus.dispatch(
        RunWorkflowAuditCommand(
            repo_root=repo_root,
            files=resolved_files,
            strict=strict,
        )
    )
    presenter = create_workflow_presenter(format_type=resolve_format(format_type))
    exit_code = presenter.present_audit(report)
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@workflows_app.command("test")
def workflows_test(
    tier: list[str] | None = typer.Option(
        None,
        "--tier",
        help="Validation tier(s) to run: logic, lint, graph, deep, or all.",
    ),
    test_path: list[str] | None = typer.Option(
        None,
        "--test-path",
        help="Pytest directories containing workflow/action tests.",
    ),
) -> None:
    """Run the 4-tier local GitHub Actions validation pyramid.

    Args:
        tier: Tier selector(s) (defaults to ``logic,lint,graph``).
        test_path: Optional pytest paths (defaults to ``tests/ci`` and ``tests/github``).

    Raises:
        typer.Exit: If any requested tier fails.

    Notes/Architectural Intent:
        Generalizes ``hexaqueue#257`` into a reusable cross-repo workflow test runner.
    """
    from hexaqual.adapters.runners.workflows_runner import run_workflow_tiers
    from hexaqual.adapters.workspace import get_repo_root

    repo_root = get_repo_root()
    selected_tiers = tuple(tier) if tier else ("logic", "lint", "graph")
    selected_paths = tuple(test_path) if test_path else ("tests/ci", "tests/github")
    rc = run_workflow_tiers(
        repo_root=repo_root,
        tiers=selected_tiers,
        test_paths=selected_paths,
    )
    if rc != 0:
        raise typer.Exit(code=rc)


__all__ = [
    "workflows_app",
    "workflows_check",
    "workflows_test",
]
