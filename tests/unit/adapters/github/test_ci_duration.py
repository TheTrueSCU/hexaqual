"""Unit tests for GitHub CI duration tracking and Mermaid line chart visualization.

Notes/Architectural Intent:
    Verifies GitHub Actions job wall-clock computation, historical trend extraction,
    and Mermaid `xychart-beta` syntax validation with side-effect free assertions.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from hexaqual.adapters.github.ci_duration import (
    CiRunMetric,
    fetch_ci_history,
    fetch_current_run_jobs,
    format_duration,
    generate_ci_duration_markdown,
)


def test_format_duration() -> None:
    """Verify conversion of seconds to human-readable time strings."""
    s1 = format_duration(45)
    assert s1 == "45s"

    s2 = format_duration(125)
    assert s2 == "2m 05s"

    s3 = format_duration(3600)
    assert s3 == "60m 00s"

    s4 = format_duration(0)
    assert s4 == "0s"


def test_generate_ci_duration_markdown() -> None:
    """Verify markdown breakdown and Mermaid chart generation."""
    current_data = {
        "createdAt": "2026-10-26T12:00:00Z",
        "updatedAt": "2026-10-26T12:05:30Z",
        "jobs": [
            {
                "name": "Pre-Commit Quality Gate",
                "status": "completed",
                "conclusion": "success",
                "startedAt": "2026-10-26T12:00:10Z",
                "completedAt": "2026-10-26T12:00:40Z",
            },
            {
                "name": "Unit & Integration Tests",
                "status": "completed",
                "conclusion": "success",
                "startedAt": "2026-10-26T12:00:45Z",
                "completedAt": "2026-10-26T12:04:15Z",
            },
        ],
    }

    history = [
        CiRunMetric(
            run_id="10001",
            label="#10001",
            duration_seconds=360,
            conclusion="success",
            created_at="2026-10-24T12:00:00Z",
        ),
        CiRunMetric(
            run_id="10002",
            label="#10002",
            duration_seconds=330,
            conclusion="success",
            created_at="2026-10-25T12:00:00Z",
        ),
    ]

    md = generate_ci_duration_markdown(current_data, history)
    assert "### ⏱️ CI Pipeline Execution & Duration Breakdown" in md
    assert "`Pre-Commit Quality Gate`" in md
    assert "`Unit & Integration Tests`" in md
    assert "**Total Pipeline Wall-Clock Duration:** `5m 30s`" in md
    assert "xychart-beta" in md
    assert 'title "CI Wall-Clock Duration Trend (Seconds)"' in md
    assert "line [360, 330]" in md


def test_fetch_current_run_jobs_mocked() -> None:
    """Verify querying current run details when gh CLI succeeds."""
    mock_payload = {
        "jobs": [{"name": "Test Job", "status": "completed"}],
        "createdAt": "2026-10-26T10:00:00Z",
        "updatedAt": "2026-10-26T10:02:00Z",
    }
    with patch("shutil.which", return_value="/usr/bin/gh"), patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(stdout=json.dumps(mock_payload))
        res = fetch_current_run_jobs(run_id="99999")
        assert res is not None
        assert "jobs" in res
        assert len(res["jobs"]) == 1


def test_fetch_ci_history_mocked() -> None:
    """Verify querying CI history and chronological ordering."""
    mock_payload = [
        {
            "databaseId": 20002,
            "createdAt": "2026-10-26T10:00:00Z",
            "updatedAt": "2026-10-26T10:05:00Z",
            "conclusion": "success",
        },
        {
            "databaseId": 20001,
            "createdAt": "2026-10-25T10:00:00Z",
            "updatedAt": "2026-10-25T10:06:00Z",
            "conclusion": "success",
        },
    ]
    with patch("shutil.which", return_value="/usr/bin/gh"), patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(stdout=json.dumps(mock_payload))
        runs = fetch_ci_history(workflow="CI", branch="main", limit=5)
        # Oldest should be first after chronological reverse
        assert len(runs) == 2
        assert runs[0].run_id == "20001"
        assert runs[0].duration_seconds == 360
        assert runs[1].run_id == "20002"
        assert runs[1].duration_seconds == 300


def test_gh_cli_unavailable() -> None:
    """Verify graceful fallback when gh CLI is missing from PATH."""
    with patch("shutil.which", return_value=None):
        run_res = fetch_current_run_jobs(run_id="12345")
        assert run_res is None

        hist_res = fetch_ci_history()
        assert hist_res == []


def test_in_progress_ci_success_resolution() -> None:
    """Verify in-progress CI Success job resolves to passed status with non-zero duration."""
    current_data = {
        "createdAt": "2026-10-26T12:00:00Z",
        "updatedAt": "2026-10-26T12:02:00Z",
        "status": "in_progress",
        "jobs": [
            {
                "name": "Pre-Commit Quality Gate",
                "status": "completed",
                "conclusion": "success",
                "startedAt": "2026-10-26T12:00:05Z",
                "completedAt": "2026-10-26T12:00:35Z",
            },
            {
                "name": "CI Success (All Required Checks)",
                "status": "in_progress",
                "conclusion": None,
                "startedAt": "2026-10-26T12:01:40Z",
                "completedAt": None,
            },
        ],
    }

    md = generate_ci_duration_markdown(current_data)
    assert "`CI Success (All Required Checks)`" in md
    assert "✅ Passed" in md
    assert "⏳ In_progress" not in md
    assert "#### 🗺️ Executed CI Workflow Graph" in md
    assert "ci_success__all_required_checks" in md
    assert ":::passed" in md


def test_failed_ci_resolution() -> None:
    """Verify failing upstream stages render failure header and failed CI Success status."""
    current_data = {
        "createdAt": "2026-10-26T12:00:00Z",
        "jobs": [
            {
                "name": "Pre-Commit Quality Gate",
                "status": "completed",
                "conclusion": "failure",
                "startedAt": "2026-10-26T12:00:05Z",
                "completedAt": "2026-10-26T12:00:35Z",
            },
            {
                "name": "CI Success (All Required Checks)",
                "status": "in_progress",
                "conclusion": None,
                "startedAt": "2026-10-26T12:00:40Z",
                "completedAt": None,
            },
        ],
    }

    md = generate_ci_duration_markdown(current_data)
    assert "### ❌ CI Pipeline Execution & Duration Breakdown (Failed)" in md
    assert "❌ Failed" in md
    assert ":::failed" in md


def test_post_or_update_pr_comment_create() -> None:
    """Verify creating a new PR comment when none exists with the dashboard marker."""
    from hexaqual.adapters.github.ci_duration import post_or_update_pr_comment

    with patch("shutil.which", return_value="/usr/bin/gh"), patch("subprocess.run") as mock_run:
        # First call (list comments) returns empty string (no matching comments)
        # Second call (create comment) succeeds
        mock_run.side_effect = [
            MagicMock(stdout=""),
            MagicMock(stdout="created"),
        ]
        res = post_or_update_pr_comment(
            pr_number="42", markdown_content="Test dashboard", repo="org/repo"
        )
        assert res is True
        assert mock_run.call_count == 2
        post_args = mock_run.call_args_list[1][0][0]
        assert "POST" in post_args
        assert "repos/org/repo/issues/42/comments" in post_args


def test_post_or_update_pr_comment_patch() -> None:
    """Verify updating existing PR comment in place when marker is found."""
    from hexaqual.adapters.github.ci_duration import post_or_update_pr_comment

    with patch("shutil.which", return_value="/usr/bin/gh"), patch("subprocess.run") as mock_run:
        # First call returns existing comment id 98765
        # Second call (patch comment) succeeds
        mock_run.side_effect = [
            MagicMock(stdout="98765\n"),
            MagicMock(stdout="patched"),
        ]
        res = post_or_update_pr_comment(
            pr_number="42", markdown_content="Updated dashboard", repo="org/repo"
        )
        assert res is True
        assert mock_run.call_count == 2
        patch_args = mock_run.call_args_list[1][0][0]
        assert "PATCH" in patch_args
        assert "repos/org/repo/issues/comments/98765" in patch_args


def test_generate_ci_duration_markdown_async_submitted_and_finalized() -> None:
    """Verify async-mode badges and finalized per-slice results rendering."""
    from hexaqual.adapters.github.ci_duration import parse_async_results

    current_data = {
        "createdAt": "2026-10-26T12:00:00Z",
        "updatedAt": "2026-10-26T12:03:00Z",
        "jobs": [
            {
                "name": "Mutation Testing (hexaqueue_core)",
                "status": "completed",
                "conclusion": "success",
                "startedAt": "2026-10-26T12:00:10Z",
                "completedAt": "2026-10-26T12:00:30Z",
            },
        ],
    }

    submitted_md = generate_ci_duration_markdown(current_data, [], async_mode=True)
    assert "⏳ Submitted (Async)" in submitted_md
    assert "✅ Passed" not in submitted_md

    raw_slices = json.dumps(
        [
            {"id": "slice-0", "status": "COMPLETED", "duration_seconds": 42},
            {
                "id": "slice-1",
                "status": "FAILED",
                "duration_seconds": 125,
                "error": "Timeout after 2400s",
            },
        ]
    )
    parsed = parse_async_results(raw_slices)
    assert len(parsed) == 2
    assert parse_async_results("not-json") == []

    final_md = generate_ci_duration_markdown(
        current_data,
        [],
        async_mode=True,
        async_status="FAILED",
        async_summary="1/2 slices failed",
        async_results=parsed,
    )
    assert "### ❌ CI Pipeline Execution & Duration Breakdown (Failed)" in final_md
    assert "#### 🛰️ Async / Cluster Execution Results" in final_md
    assert "`slice-0`" in final_md
    assert "`slice-1`" in final_md
    assert "`Timeout after 2400s`" in final_md
    assert "2m 05s" in final_md
    assert "⏳ Submitted (Async)" not in final_md


def test_format_job_duration_clamps_negative_clock_skew() -> None:
    """Completed jobs with backwards clock skew return 0s instead of elapsed wall clock."""
    from hexaqual.adapters.github.ci_duration import _format_job_duration

    assert _format_job_duration("2027-01-02T06:25:35Z", "2027-01-02T06:25:34Z") == "0s"
    assert _format_job_duration("2027-01-02T06:25:35Z", "2027-01-02T06:25:35Z") == "0s"
