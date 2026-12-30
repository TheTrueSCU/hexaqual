"""Unit tests for Hexaqual docs CLI commands."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from hexaqual.cli.docs import docs_app
from hexaqual.cli.main import app

runner = CliRunner()


def test_docs_help() -> None:
    """Test docs help output."""
    res = runner.invoke(app, ["docs", "--help"])
    assert res.exit_code == 0
    assert "Documentation generation and verification" in res.stdout


def test_docs_usage() -> None:
    """Test docs usage subcommand."""
    from hexaqual.domain.generators import UsageDocsReport

    mock_bus = MagicMock()
    mock_bus.dispatch.return_value = UsageDocsReport(is_valid=True, up_to_date_files=("USAGE.md",))
    with patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus):
        res = runner.invoke(app, ["docs", "usage", "--check"])
        assert res.exit_code == 0


def test_docs_app_structure() -> None:
    """Verify docs_app Typer configuration."""
    assert docs_app.info.name == "docs"


def test_docs_publish_success() -> None:
    """Test docs publish dispatches PublishMediumArticlesCommand across governance bus."""
    mock_bus = MagicMock()
    mock_report = MagicMock()
    mock_bus.dispatch.return_value = mock_report
    mock_pres = MagicMock()
    mock_pres.present_medium_publish.return_value = 0

    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch(
            "hexaqual.adapters.presenters.refactoring.create_refactoring_presenter",
            return_value=mock_pres,
        ),
    ):
        res = runner.invoke(docs_app, ["publish", "--publish", "-f", "json"])
        assert res.exit_code == 0
        assert mock_bus.dispatch.called
        cmd = mock_bus.dispatch.call_args[0][0]
        assert cmd.publish is True
        assert mock_pres.present_medium_publish.called


def test_docs_publish_failure() -> None:
    """Test docs publish handles non-zero presenter exit code."""
    mock_bus = MagicMock()
    mock_pres = MagicMock()
    mock_pres.present_medium_publish.return_value = 1

    with (
        patch("hexaqual.infra.bootstrap.create_governance_bus", return_value=mock_bus),
        patch(
            "hexaqual.adapters.presenters.refactoring.create_refactoring_presenter",
            return_value=mock_pres,
        ),
    ):
        res = runner.invoke(docs_app, ["publish"])
        assert res.exit_code == 1


def test_docs_links_success() -> None:
    """Test docs links subcommand succeeds on valid links."""
    from hexaqual.domain.generators import DocLinksReport

    mock_report = DocLinksReport(is_successful=True, total_links_count=5)
    with (
        patch("hexaqual.adapters.code_analysis.doc_links.scan_doc_links", return_value=mock_report),
        patch(
            "hexaqual.adapters.presenters.generators.RichGeneratorPresenterAdapter.present_doc_links",
            return_value=0,
        ),
    ):
        res = runner.invoke(docs_app, ["links", "-f", "table"])
        assert res.exit_code == 0


def test_docs_links_failure() -> None:
    """Test docs links subcommand exits with 1 when broken links detected."""
    from hexaqual.domain.generators import BrokenDocLink, DocLinksReport

    mock_report = DocLinksReport(
        is_successful=False,
        broken_links=(BrokenDocLink("readme.md", 1, "bad.md", "does not exist"),),
    )
    with (
        patch("hexaqual.adapters.code_analysis.doc_links.scan_doc_links", return_value=mock_report),
        patch(
            "hexaqual.adapters.presenters.generators.RichGeneratorPresenterAdapter.present_doc_links",
            return_value=1,
        ),
    ):
        res = runner.invoke(docs_app, ["links"])
        assert res.exit_code == 1


def test_docs_blog_medium() -> None:
    """Test docs blog medium subcommand records syndicated Medium URL."""
    with patch("hexaqual.adapters.publishers.devto.record_medium_url") as mock_record:
        mock_record.return_value = ("ai-guardrails-manifesto", "Recorded Medium URL")
        res = runner.invoke(
            docs_app,
            [
                "blog",
                "medium",
                "ai-guardrails-manifesto",
                "https://medium.com/@user/ai-guardrails-manifesto",
                "--dry-run",
            ],
        )
        res_code = res.exit_code
        assert res_code == 0
        assert mock_record.called is True
        assert "Recorded Medium URL" in res.stdout


def test_docs_drift_success() -> None:
    """Test docs drift command passes when no drift detected."""
    from hexaqual.domain.docs_drift import DocDriftReport

    mock_report = DocDriftReport(findings=(), is_successful=True)
    with (
        patch(
            "hexaqual.adapters.code_analysis.docs_drift.scan_docs_drift", return_value=mock_report
        ),
        patch(
            "hexaqual.adapters.presenters.generators.RichGeneratorPresenterAdapter.present_doc_drift",
            return_value=0,
        ),
    ):
        res = runner.invoke(docs_app, ["drift"])
        assert res.exit_code == 0


def test_docs_drift_failure() -> None:
    """Test docs drift command exits non-zero when drift detected."""
    from hexaqual.domain.docs_drift import DocDriftFinding, DocDriftReport

    finding = DocDriftFinding(
        file_path="README.md",
        line_number=10,
        drift_type="version_mismatch",
        matched_text="v0.8.0",
        expected_text="v0.9.0",
        snippet="https://img.shields.io/badge/version-v0.8.0-blue.svg",
        fixable=True,
    )
    mock_report = DocDriftReport(findings=(finding,), is_successful=False)
    with (
        patch(
            "hexaqual.adapters.code_analysis.docs_drift.scan_docs_drift", return_value=mock_report
        ),
        patch(
            "hexaqual.adapters.presenters.generators.RichGeneratorPresenterAdapter.present_doc_drift",
            return_value=1,
        ),
    ):
        res = runner.invoke(docs_app, ["drift"])
        assert res.exit_code == 1


def test_docs_audit_runs_concurrent_dag_and_respects_skip() -> None:
    """Verify docs audit runs via hexaflow DAG, honors --skip, and fails on error."""
    with (
        patch("hexaqual.cli.docs.docs_usage") as mock_usage,
        patch("hexaqual.cli.docs.docs_links") as mock_links,
        patch("hexaqual.cli.docs.docs_drift") as mock_drift,
    ):
        res_ok = runner.invoke(docs_app, ["audit", "--skip", "drift", "--no-summary"])
        assert res_ok.exit_code == 0, res_ok.output
        mock_usage.assert_called_once()
        mock_links.assert_called_once()
        mock_drift.assert_not_called()

    with (
        patch("hexaqual.cli.docs.docs_usage"),
        patch("hexaqual.cli.docs.docs_links", side_effect=RuntimeError("broken link")),
        patch("hexaqual.cli.docs.docs_drift"),
    ):
        res_fail = runner.invoke(docs_app, ["audit", "--no-summary"])
        assert res_fail.exit_code == 1
        assert "FAIL" in res_fail.output
