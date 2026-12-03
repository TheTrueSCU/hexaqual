"""Unit tests for reusable GitHub pytest fixtures.

Notes/Architectural Intent:
    Verifies ``github_api`` (``FakeGitHubApiClient``) and ``github_event``
    plugin fixtures work hermetically without network access.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from hexaqual.adapters.testing.github_fixtures import (
    FakeGitHubApiClient,
    GitHubActionsEnv,
)
from hexaqual.domain.github import LabelSpec
from hexaqual.ports.github import GitHubApiPort


def test_github_api_fixture_label_lifecycle(github_api: FakeGitHubApiClient) -> None:
    """Verify github_api fixture implements GitHubApiPort and idempotent label sync."""
    assert isinstance(github_api, GitHubApiPort)
    spec = LabelSpec(name="ci:local-only", color="fbca04", description="Local only")
    created = github_api.ensure_label(spec)
    unchanged = github_api.ensure_label(spec)
    updated = github_api.ensure_label(
        LabelSpec(name="ci:local-only", color="000000", description="Updated")
    )
    labels = github_api.list_labels()

    assert created == "created"
    assert unchanged == "unchanged"
    assert updated == "updated"
    assert len(labels) == 1
    assert labels[0].color == "000000"


def test_github_event_fixture_writes_payload(github_event: Callable[..., Path]) -> None:
    """Verify github_event fixture writes valid pull_request and push JSON files."""
    pr_path = github_event("pull_request", labels=("ci:async", "ci:skip-mutation"), pr_number=42)
    push_path = github_event("push", ref="refs/heads/main")

    pr_data = json.loads(pr_path.read_text(encoding="utf-8"))
    push_data = json.loads(push_path.read_text(encoding="utf-8"))

    assert pr_data["pull_request"]["number"] == 42
    assert pr_data["pull_request"]["labels"] == [
        {"name": "ci:async"},
        {"name": "ci:skip-mutation"},
    ]
    assert push_data["ref"] == "refs/heads/main"


def test_github_actions_env_fixture(github_actions_env: GitHubActionsEnv) -> None:
    """Verify github_actions_env sets env vars and reads outputs and summary."""
    github_actions_env.output_file.write_text("has_affected=false\nmode=async\n", encoding="utf-8")
    github_actions_env.summary_file.write_text("> [!WARNING]\n> skipped\n", encoding="utf-8")

    outputs = github_actions_env.read_outputs()
    summary = github_actions_env.read_summary()

    assert outputs == {"has_affected": "false", "mode": "async"}
    assert "[!WARNING]" in summary
