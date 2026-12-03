"""Main CLI entrypoint for Hexaqual.

Notes/Architectural Intent:
    Unified driving adapter assembling modular Typer sub-applications
    and root commands for sanity checks, __all__ statements, test and extras
    parity, test execution, mutation testing, release engineering, GitHub operations,
    and documentation.
"""

from __future__ import annotations

import typer
from rich.console import Console

from hexaqual import __version__
from hexaqual.cli.agents import (
    agents_app,
    agents_check,
    agents_list,
    agents_sync,
)
from hexaqual.cli.check import check, complexity, register_check_commands, sanity
from hexaqual.cli.deps import (
    deps_app,
    deps_audit,
    deps_deptry,
    deps_linter,
    deps_linter_generate,
    deps_pydeps,
)
from hexaqual.cli.docs import docs_app, docs_publish, docs_usage
from hexaqual.cli.gh import (
    gh_app,
    gh_checks,
    gh_code_scanning,
    gh_codeql,
    gh_pr,
    gh_repo,
    gh_security,
)
from hexaqual.cli.hooks import (
    hooks_app,
    hooks_check,
    hooks_commit_msg,
    hooks_install,
    hooks_uninstall,
)
from hexaqual.cli.iac import (
    iac_app,
    iac_check,
    iac_discover,
    iac_fmt,
)
from hexaqual.cli.mutate import mutate_app, mutate_inspect, mutate_run
from hexaqual.cli.openssf import (
    openssf_app,
    openssf_audit,
    openssf_propose,
)
from hexaqual.cli.parity import parity_app, parity_extras, parity_test
from hexaqual.cli.refactor import (
    refactor_alphabetize,
    refactor_app,
    refactor_extract,
    refactor_move,
    refactor_rename,
    refactor_run,
)
from hexaqual.cli.release import (
    release_app,
    release_build,
    release_check,
    release_publish,
    release_reproducible,
)
from hexaqual.cli.statements import statements_app, statements_check, statements_fix
from hexaqual.cli.test import (
    test_app,
    test_archon,
    test_bench,
    test_boundary,
    test_fuzz,
    test_impact,
    test_redundancy,
    test_run,
    test_snapshot,
)
from hexaqual.cli.workflows import (
    workflows_app,
    workflows_check,
    workflows_test,
)

__all__ = [
    "agents_app",
    "agents_check",
    "agents_list",
    "agents_sync",
    "app",
    "check",
    "complexity",
    "deps_app",
    "deps_audit",
    "deps_deptry",
    "deps_linter",
    "deps_linter_generate",
    "deps_pydeps",
    "docs_app",
    "docs_publish",
    "docs_usage",
    "gh_app",
    "gh_checks",
    "gh_code_scanning",
    "gh_codeql",
    "gh_pr",
    "gh_repo",
    "gh_security",
    "hooks_app",
    "hooks_check",
    "hooks_commit_msg",
    "hooks_install",
    "hooks_uninstall",
    "iac_app",
    "iac_check",
    "iac_discover",
    "iac_fmt",
    "mutate_app",
    "mutate_inspect",
    "mutate_run",
    "openssf_app",
    "openssf_audit",
    "openssf_propose",
    "parity_app",
    "parity_extras",
    "parity_test",
    "refactor_alphabetize",
    "refactor_app",
    "refactor_extract",
    "refactor_move",
    "refactor_rename",
    "refactor_run",
    "release_app",
    "release_build",
    "release_check",
    "release_publish",
    "release_reproducible",
    "sanity",
    "statements_app",
    "statements_check",
    "statements_fix",
    "test_app",
    "test_archon",
    "test_bench",
    "test_boundary",
    "test_fuzz",
    "test_impact",
    "test_redundancy",
    "test_run",
    "test_snapshot",
    "version",
    "workflows_app",
    "workflows_check",
    "workflows_test",
]

app = typer.Typer(
    name="hexaqual",
    help="Hexaqual - Universal Python Quality, Governance, and Release Engineering Suite.",
    no_args_is_help=True,
)

console = Console()

# Register root check/sanity commands
register_check_commands(app)

# Mount modular sub-applications
app.add_typer(agents_app)
app.add_typer(statements_app)
app.add_typer(parity_app)
app.add_typer(test_app)
app.add_typer(deps_app)
app.add_typer(mutate_app)
app.add_typer(openssf_app)
app.add_typer(release_app)
app.add_typer(gh_app)
app.add_typer(docs_app)
app.add_typer(refactor_app)
app.add_typer(hooks_app)
app.add_typer(iac_app)
app.add_typer(workflows_app)


@app.command()
def version() -> None:
    """Display the current Hexaqual version.

    Notes/Architectural Intent:
        Quick diagnostic command to confirm package installation and version info.
    """
    console.print(f"[bold cyan]Hexaqual[/bold cyan] version [bold green]{__version__}[/bold green]")
