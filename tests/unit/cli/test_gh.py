"""Unit tests for Hexaqual GitHub inspection CLI commands."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from hexaqual.cli.gh import gh_app

runner = CliRunner()


def test_gh_help() -> None:
    """Test gh help output."""
    res = runner.invoke(gh_app, ["--help"])
    assert res.exit_code == 0
    assert "GitHub repository, PR, and security" in res.stdout


def test_gh_pr() -> None:
    """Test gh pr command."""
    mock_bus = MagicMock()
    mock_rep = MagicMock()
    mock_bus.dispatch.return_value = mock_rep
    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch("hexaqual.adapters.presenters.github.create_github_presenter") as mock_create_pres,
    ):
        mock_pres = MagicMock()
        mock_pres.present_pr_summary.return_value = 0
        mock_create_pres.return_value = mock_pres

        res = runner.invoke(gh_app, ["pr", "42"])
        assert res.exit_code == 0
        assert mock_pres.present_pr_summary.called


def test_gh_checks() -> None:
    """Test gh checks command."""
    mock_bus = MagicMock()
    mock_rep = MagicMock()
    mock_bus.dispatch.return_value = mock_rep
    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch("hexaqual.adapters.presenters.github.create_github_presenter") as mock_create_pres,
    ):
        mock_pres = MagicMock()
        mock_pres.present_checks.return_value = 0
        mock_create_pres.return_value = mock_pres

        res = runner.invoke(gh_app, ["checks", "main"])
        assert res.exit_code == 0
        assert mock_pres.present_checks.called


def test_gh_repo() -> None:
    """Test gh repo command."""
    mock_bus = MagicMock()
    mock_rep = MagicMock()
    mock_bus.dispatch.return_value = mock_rep
    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch("hexaqual.adapters.presenters.github.create_github_presenter") as mock_create_pres,
    ):
        mock_pres = MagicMock()
        mock_pres.present_repo_status.return_value = 0
        mock_create_pres.return_value = mock_pres

        res = runner.invoke(gh_app, ["repo", "owner/repo"])
        assert res.exit_code == 0
        assert mock_pres.present_repo_status.called


def test_gh_security() -> None:
    """Test gh security command."""
    mock_bus = MagicMock()
    mock_rep = MagicMock()
    mock_bus.dispatch.return_value = mock_rep
    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch("hexaqual.adapters.presenters.github.create_github_presenter") as mock_create_pres,
    ):
        mock_pres = MagicMock()
        mock_pres.present_security_comments.return_value = 0
        mock_create_pres.return_value = mock_pres

        res = runner.invoke(gh_app, ["security", "42"])
        assert res.exit_code == 0
        assert mock_pres.present_security_comments.called


def test_gh_pr_watch_breaks_on_completed() -> None:
    """Test gh pr --watch terminates when checks complete."""
    mock_bus = MagicMock()
    mock_rep = MagicMock()
    mock_check = MagicMock()
    mock_check.status = "completed"
    mock_rep.summary.check_runs = [mock_check]
    mock_rep.summary.state = "open"
    mock_bus.dispatch.return_value = mock_rep
    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch("hexaqual.adapters.presenters.github.create_github_presenter") as mock_create_pres,
        patch("hexaqual.cli.options.is_interactive_terminal", return_value=True),
    ):
        mock_pres = MagicMock()
        mock_pres.present_pr_summary.return_value = 0
        mock_create_pres.return_value = mock_pres

        res = runner.invoke(gh_app, ["pr", "42", "--watch"])
        assert res.exit_code == 0
        assert mock_pres.present_pr_summary.called


def test_gh_pr_watch_breaks_on_closed() -> None:
    """Test gh pr --watch terminates when PR state is closed."""
    mock_bus = MagicMock()
    mock_rep = MagicMock()
    mock_rep.summary.check_runs = []
    mock_rep.summary.state = "closed"
    mock_bus.dispatch.return_value = mock_rep
    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch("hexaqual.adapters.presenters.github.create_github_presenter") as mock_create_pres,
        patch("hexaqual.cli.options.is_interactive_terminal", return_value=True),
    ):
        mock_pres = MagicMock()
        mock_pres.present_pr_summary.return_value = 0
        mock_create_pres.return_value = mock_pres

        res = runner.invoke(gh_app, ["pr", "42", "--watch"])
        assert res.exit_code == 0
        assert mock_pres.present_pr_summary.called


def test_gh_code_scanning() -> None:
    """Test gh code-scanning command."""
    mock_bus = MagicMock()
    mock_rep = MagicMock()
    mock_bus.dispatch.return_value = mock_rep
    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch("hexaqual.adapters.presenters.github.create_github_presenter") as mock_create_pres,
    ):
        mock_pres = MagicMock()
        mock_pres.present_code_scanning.return_value = 0
        mock_create_pres.return_value = mock_pres

        res = runner.invoke(gh_app, ["code-scanning"])
        assert res.exit_code == 0
        assert mock_pres.present_code_scanning.called


def test_gh_codeql_success() -> None:
    """Test gh codeql command dispatches ScanCodeQlCommand across governance bus."""
    mock_bus = MagicMock()
    mock_report = MagicMock()
    mock_bus.dispatch.return_value = mock_report
    mock_pres = MagicMock()
    mock_pres.present_codeql.return_value = 0

    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch(
            "hexaqual.adapters.presenters.analysis.create_analysis_presenter",
            return_value=mock_pres,
        ),
    ):
        res = runner.invoke(
            gh_app,
            [
                "codeql",
                "-s",
                "custom-suite",
                "-o",
                "report.sarif",
                "-t",
                "4",
                "-f",
                "json",
            ],
        )
        assert res.exit_code == 0
        assert mock_bus.dispatch.called
        cmd = mock_bus.dispatch.call_args[0][0]
        assert cmd.query_suite == "custom-suite"
        assert str(cmd.output_sarif) == "report.sarif"
        assert cmd.threads == 4
        assert mock_pres.present_codeql.called


def test_gh_codeql_failure() -> None:
    """Test gh codeql command handles failure exit code."""
    mock_bus = MagicMock()
    mock_pres = MagicMock()
    mock_pres.present_codeql.return_value = 1

    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch(
            "hexaqual.adapters.presenters.analysis.create_analysis_presenter",
            return_value=mock_pres,
        ),
    ):
        res = runner.invoke(gh_app, ["codeql"])
        assert res.exit_code == 1


def test_gh_pr_watch_headless_guard() -> None:
    """Test gh pr --watch aborts with code 1 in non-interactive environment."""
    with patch("hexaqual.cli.options.is_interactive_terminal", return_value=False):
        res = runner.invoke(gh_app, ["pr", "42", "-w"])
        assert res.exit_code == 1
        assert (
            "requires an interactive terminal" in res.stderr
            or "requires an interactive terminal" in res.stdout
        )


def test_gh_resolve() -> None:
    """Test gh resolve command programmatically resolves bot discussion threads."""
    mock_thread_bot = MagicMock()
    mock_thread_bot.id = "THREAD_1"
    mock_thread_bot.is_resolved = False
    mock_comment_bot = MagicMock()
    mock_comment_bot.author = "coderabbitai"
    mock_thread_bot.comments = [mock_comment_bot]

    mock_client = MagicMock()
    mock_client.get_review_threads.return_value = [mock_thread_bot]
    mock_client.resolve_review_thread.return_value = True

    with patch("hexaqual.adapters.github.client.GitHubHttpAdapter") as mock_adapter_cls:
        mock_adapter_cls.return_value.__enter__.return_value = mock_client

        res = runner.invoke(gh_app, ["resolve", "64", "--bot-only"])
        assert res.exit_code == 0
        assert mock_client.resolve_review_thread.called
        assert "Resolved 1/1" in res.stdout


def test_gh_ci_duration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test gh ci-duration CLI subcommand and step summary export."""
    summary_file = tmp_path / "step_summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))

    with (
        patch("hexaqual.adapters.github.ci_duration.fetch_current_run_jobs") as mock_curr,
        patch("hexaqual.adapters.github.ci_duration.fetch_ci_history") as mock_hist,
    ):
        mock_curr.return_value = {
            "createdAt": "2026-10-26T12:00:00Z",
            "updatedAt": "2026-10-26T12:02:00Z",
            "jobs": [{"name": "Test Job", "status": "completed", "conclusion": "success"}],
        }
        mock_hist.return_value = []

        res = runner.invoke(gh_app, ["ci-duration", "--summary"])
        assert res.exit_code == 0
        assert "CI Pipeline Execution & Duration Breakdown" in res.stdout
        assert summary_file.exists()
        content = summary_file.read_text(encoding="utf-8")
        assert "CI Pipeline Execution & Duration Breakdown" in content

        with patch(
            "hexaqual.adapters.github.ci_duration.post_or_update_pr_comment", return_value=True
        ) as mock_pr:
            res_pr = runner.invoke(gh_app, ["ci-duration", "--pr", "123"])
            assert res_pr.exit_code == 0
            assert mock_pr.called
            assert "PR status dashboard comment updated on PR #123" in res_pr.stdout


def test_gh_labels_sync_unauthenticated() -> None:
    """Verify gh labels sync skips gracefully when unauthenticated unless --strict."""
    with patch("hexaqual.adapters.github.client.get_github_token", return_value=None):
        res = runner.invoke(gh_app, ["labels", "sync"])
        res_strict = runner.invoke(gh_app, ["labels", "sync", "--strict"])
    assert res.exit_code == 0
    assert res_strict.exit_code == 1


def test_gh_labels_sync_authenticated() -> None:
    """Verify gh labels sync dispatches SyncLabelsCommand when authenticated."""
    mock_bus = MagicMock()
    mock_report = MagicMock()
    mock_report.skipped_reason = None
    mock_report.items = ()
    mock_bus.dispatch.return_value = mock_report
    with (
        patch("hexaqual.adapters.github.client.get_github_token", return_value="ghp_test"),
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch("hexaqual.adapters.presenters.github.create_github_presenter") as mock_create_pres,
    ):
        mock_pres = MagicMock()
        mock_pres.present_label_sync.return_value = 0
        mock_create_pres.return_value = mock_pres
        res = runner.invoke(gh_app, ["labels", "sync", "--owner", "TheTrueSCU", "--repo", "demo"])
    assert res.exit_code == 0
    mock_pres.present_label_sync.assert_called_once_with(mock_report)
