"""Multi-format presenters for GitHub Actions workflow validation reports.

Notes/Architectural Intent:
    Decouples ``hexaqual workflows check`` CLI output from Rich console tables,
    JSON serialization, and Markdown summaries.
"""

from __future__ import annotations

from dataclasses import asdict

from rich.console import Console
from rich.table import Table

from hexaqual.domain.workflows import WorkflowAuditReport, WorkflowCheckStatus
from hexaqual.ports.workflows import WorkflowPresenterPort


class RichWorkflowPresenterAdapter(WorkflowPresenterPort):
    """Rich console table presenter for workflow audit reports."""

    def __init__(self, console: Console | None = None) -> None:
        """Initialize presenter with optional Rich console.

        Args:
            console: Optional Rich Console instance.
        """
        self._console = console or Console()

    def present_audit(self, report: WorkflowAuditReport) -> int:
        """Render workflow audit results as a Rich summary and table."""
        if report.status == WorkflowCheckStatus.SKIP:
            self._console.print(f"[yellow]⏭️ {report.message}[/yellow]")
            return 0
        if report.status == WorkflowCheckStatus.PASS:
            self._console.print(
                f"[bold green]✅ {report.message} ({report.duration_seconds:.2f}s)[/bold green]"
            )
            return 0

        table = Table(
            title="[bold red]GitHub Actions Workflow Lint Findings[/bold red]",
            show_header=True,
            header_style="bold magenta",
        )
        table.add_column("File", style="cyan")
        table.add_column("Line", width=6)
        table.add_column("Kind", width=16)
        table.add_column("Message")
        for f in report.findings:
            loc = str(f.line) if f.line is not None else "-"
            table.add_row(f.file_path, loc, f.kind, f.message)
        if report.findings:
            self._console.print(table)
        else:
            self._console.print(f"[bold red]❌ {report.message}[/bold red]")
        return 1


class JsonWorkflowPresenterAdapter(WorkflowPresenterPort):
    """Machine-readable JSON presenter for workflow audit reports."""

    def __init__(self, console: Console | None = None) -> None:
        """Initialize presenter with optional Rich console.

        Args:
            console: Optional Rich Console instance.
        """
        self._console = console or Console()

    def present_audit(self, report: WorkflowAuditReport) -> int:
        """Render workflow audit report as JSON."""
        self._console.print_json(data=asdict(report))
        return 0 if report.passed else 1


class MarkdownWorkflowPresenterAdapter(WorkflowPresenterPort):
    """GitHub Flavored Markdown presenter for workflow audit reports."""

    def __init__(self, console: Console | None = None) -> None:
        """Initialize presenter with optional Rich console.

        Args:
            console: Optional Rich Console instance.
        """
        self._console = console or Console()

    def present_audit(self, report: WorkflowAuditReport) -> int:
        """Render workflow audit report as Markdown."""
        icon = (
            "✅"
            if report.status == WorkflowCheckStatus.PASS
            else ("⏭️" if report.status == WorkflowCheckStatus.SKIP else "❌")
        )
        lines = [
            f"### {icon} GitHub Actions Workflow Lint (`{report.status.value}`)",
            "",
            f"- **Files Checked**: {len(report.files_checked)}",
            f"- **Message**: {report.message}",
        ]
        if report.findings:
            lines.extend(
                [
                    "",
                    "| File | Line | Kind | Message |",
                    "| :--- | :--- | :--- | :--- |",
                ]
            )
            for f in report.findings:
                loc = str(f.line) if f.line is not None else "-"
                lines.append(f"| `{f.file_path}` | {loc} | `{f.kind}` | {f.message} |")
        self._console.print("\n".join(lines))
        return 0 if report.passed else 1


def create_workflow_presenter(
    format_type: str = "table",
    console: Console | None = None,
) -> WorkflowPresenterPort:
    """Create a ``WorkflowPresenterPort`` adapter for the requested format.

    Args:
        format_type: One of ``table``, ``rich``, ``json``, ``markdown``.
        console: Optional Rich Console instance.

    Returns:
        Configured WorkflowPresenterPort implementation.
    """
    fmt = format_type.lower().strip()
    if fmt == "json":
        return JsonWorkflowPresenterAdapter(console=console)
    if fmt in ("markdown", "md"):
        return MarkdownWorkflowPresenterAdapter(console=console)
    return RichWorkflowPresenterAdapter(console=console)


__all__ = [
    "create_workflow_presenter",
    "JsonWorkflowPresenterAdapter",
    "MarkdownWorkflowPresenterAdapter",
    "RichWorkflowPresenterAdapter",
]
