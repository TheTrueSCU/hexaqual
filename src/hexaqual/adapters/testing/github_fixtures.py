"""Reusable hermetic GitHub pytest fixtures for Hexa ecosystem test suites.

Notes/Architectural Intent:
    Exposed via the ``pytest11`` entry point ``hexaqual`` so ``hexaqual`` and
    downstream repositories (``hexaqueue``, ``hexaflow``, ``hexastack``) can
    use ``github_api`` and ``github_event`` without network calls or tokens.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from hexaqual.domain.github import (
    CheckRunFinding,
    LabelSpec,
    PrSummary,
    RepoStatus,
    ReviewThread,
    SecurityAlert,
)
from hexaqual.ports.github import GitHubApiPort


class FakeGitHubApiClient(GitHubApiPort):
    """In-memory ``GitHubApiPort`` double for hermetic unit and integration tests.

    Args:
        owner: Default repository owner.
        repo: Default repository name.
    """

    def __init__(self, owner: str = "TheTrueSCU", repo: str = "demo") -> None:
        self.owner = owner
        self.repo = repo
        self.labels: dict[str, LabelSpec] = {}
        self.check_runs: list[CheckRunFinding] = []
        self.workflow_runs: list[dict[str, Any]] = []
        self.review_threads: list[ReviewThread] = []
        self.alerts: list[SecurityAlert] = []
        self.resolved_threads: list[str] = []

    def get_repo_status(
        self,
        owner: str | None = None,
        repo: str | None = None,
    ) -> RepoStatus:
        """Return synthetic repository governance status."""
        return RepoStatus(
            owner=owner or self.owner,
            name=repo or self.repo,
            visibility="public",
            private=False,
            default_branch="main",
            allow_auto_merge=True,
            allow_squash_merge=True,
            has_pages=False,
            actions_enabled=True,
            allowed_actions="all",
            default_workflow_permissions="read",
            can_approve_pull_request_reviews=False,
        )

    def get_pr_summary(self, pr_number: int) -> PrSummary:
        """Return synthetic Pull Request summary."""
        return PrSummary(
            number=pr_number,
            title=f"Test PR #{pr_number}",
            author="octocat",
            state="open",
            mergeable="mergeable",
            is_draft=False,
            head_ref="feat/test",
            base_ref="main",
            html_url=f"https://github.com/{self.owner}/{self.repo}/pull/{pr_number}",
            check_runs=tuple(self.check_runs),
            review_threads=tuple(self.review_threads),
        )

    def get_check_runs(self, ref: str) -> list[CheckRunFinding]:
        """Return configured synthetic check runs."""
        return list(self.check_runs)

    def get_review_threads(self, pr_number: int) -> list[ReviewThread]:
        """Return configured synthetic review threads."""
        return list(self.review_threads)

    def resolve_review_thread(self, thread_id: str) -> bool:
        """Record thread resolution and return True."""
        self.resolved_threads.append(thread_id)
        return True

    def get_code_scanning_alerts(
        self,
        ref: str | None = None,
        state: str = "open",
    ) -> list[SecurityAlert]:
        """Return configured synthetic CodeQL alerts."""
        return [a for a in self.alerts if state == "all" or a.state == state]

    def get_single_alert(self, alert_number: int) -> SecurityAlert:
        """Return alert matching ``alert_number`` or raise LookupError."""
        for alert in self.alerts:
            if alert.number == alert_number:
                return alert
        raise LookupError(f"Alert #{alert_number} not found")

    def get_failed_run_logs(self, run_id: int | str) -> str | None:
        """Return None (no remote logs in fake client)."""
        return None

    def get_workflow_runs(
        self,
        branch: str | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Return configured synthetic workflow runs."""
        return list(self.workflow_runs[:limit])

    def list_labels(
        self,
        owner: str | None = None,
        repo: str | None = None,
    ) -> list[LabelSpec]:
        """Return all labels stored in the fake repository."""
        return list(self.labels.values())

    def ensure_label(
        self,
        label: LabelSpec,
        owner: str | None = None,
        repo: str | None = None,
    ) -> str:
        """Create or update a label in-memory and return status."""
        existing = self.labels.get(label.name)
        if existing is None:
            self.labels[label.name] = label
            return "created"
        if existing.color == label.color and existing.description == label.description:
            return "unchanged"
        self.labels[label.name] = label
        return "updated"


@pytest.fixture
def github_api() -> FakeGitHubApiClient:
    """Provide a fresh hermetic ``FakeGitHubApiClient`` implementing ``GitHubApiPort``."""
    return FakeGitHubApiClient()


@pytest.fixture
def github_event(tmp_path: Path) -> Callable[..., Path]:
    """Provide a factory writing synthetic GitHub webhook event JSON files.

    Args:
        tmp_path: Pytest temporary directory fixture.

    Returns:
        Callable creating a JSON event file and returning its ``Path``.
    """
    counter = 0

    def _make_event(
        event_name: str = "pull_request",
        *,
        labels: Sequence[str] = (),
        pr_number: int = 1,
        ref: str = "refs/heads/main",
        payload: dict[str, Any] | None = None,
    ) -> Path:
        nonlocal counter
        counter += 1
        if payload is not None:
            data = payload
        elif event_name == "pull_request":
            data = {
                "pull_request": {
                    "number": pr_number,
                    "head": {"sha": "a" * 40, "ref": "feat/test"},
                    "labels": [{"name": label} for label in labels],
                }
            }
        elif event_name == "push":
            data = {"ref": ref, "after": "c" * 40}
        else:
            data = {"action": event_name}

        event_file = tmp_path / f"github_event_{event_name}_{counter}.json"
        event_file.write_text(json.dumps(data), encoding="utf-8")
        return event_file

    return _make_event


class GitHubActionsEnv:
    """Helper returned by ``github_actions_env`` for inspecting outputs and summaries."""

    def __init__(self, output_file: Path, summary_file: Path, event_file: Path) -> None:
        self.output_file = output_file
        self.summary_file = summary_file
        self.event_file = event_file

    def read_outputs(self) -> dict[str, str]:
        """Parse ``key=value`` lines written to ``$GITHUB_OUTPUT``."""
        if not self.output_file.exists():
            return {}
        parsed: dict[str, str] = {}
        for line in self.output_file.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, val = line.split("=", 1)
                parsed[key.strip()] = val.strip()
        return parsed

    def read_summary(self) -> str:
        """Return Markdown content written to ``$GITHUB_STEP_SUMMARY``."""
        if not self.summary_file.exists():
            return ""
        return self.summary_file.read_text(encoding="utf-8")


@pytest.fixture
def github_actions_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHubActionsEnv:
    """Wire ``GITHUB_OUTPUT``, ``GITHUB_STEP_SUMMARY``, and ``GITHUB_EVENT_PATH`` to ``tmp_path``."""
    output_file = tmp_path / "github_output.txt"
    summary_file = tmp_path / "github_step_summary.md"
    event_file = tmp_path / "github_event.json"
    event_file.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))
    return GitHubActionsEnv(
        output_file=output_file,
        summary_file=summary_file,
        event_file=event_file,
    )


__all__ = [
    "FakeGitHubApiClient",
    "github_actions_env",
    "github_api",
    "github_event",
    "GitHubActionsEnv",
]
