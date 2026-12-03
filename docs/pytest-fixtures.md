# Pytest Fixtures & Workflow Test Harness

Hexaqual exposes a lightweight `pytest11` plugin (`hexaqual.adapters.testing.github_fixtures`) so `hexaqual`, `hexaqueue`, `hexaflow`, and `hexastack` can write hermetic CI, GitHub API, and composite-action tests without network calls or `GITHUB_TOKEN`.

---

## Exposed `pytest11` Fixtures

### `github_api`

Returns a fresh in-memory `FakeGitHubApiClient` implementing `GitHubApiPort`:

- Pre-wired idempotent `list_labels()` and `ensure_label()` (`created` / `updated` / `unchanged`).
- Configurable `check_runs`, `workflow_runs`, `review_threads`, and `alerts` lists.
- Zero HTTP requests or token requirements.

```python
from hexaqual.adapters.testing.github_fixtures import FakeGitHubApiClient
from hexaqual.domain.github import LabelSpec


def test_label_sync(github_api: FakeGitHubApiClient) -> None:
    status = github_api.ensure_label(
        LabelSpec(name="ci:local-only", color="fbca04", description="Local CI only")
    )
    assert status == "created"
    assert len(github_api.list_labels()) == 1
```

### `github_event`

Factory fixture writing synthetic GitHub webhook JSON files into `tmp_path` (compatible with `act -e <payload.json>` and `GITHUB_EVENT_PATH`):

```python
from collections.abc import Callable
from pathlib import Path


def test_pr_labels_payload(github_event: Callable[..., Path]) -> None:
    event_file = github_event(
        "pull_request",
        labels=("ci:async", "ci:skip-mutation"),
        pr_number=42,
    )
    assert event_file.exists()
```

### `github_actions_env`

Sets `GITHUB_OUTPUT`, `GITHUB_STEP_SUMMARY`, and `GITHUB_EVENT_PATH` to temporary files in `tmp_path` via `monkeypatch`, returning a `GitHubActionsEnv` helper with `.read_outputs() -> dict[str, str]` and `.read_summary() -> str`:

```python
from hexaqual.adapters.testing.github_fixtures import GitHubActionsEnv


def test_action_outputs(github_actions_env: GitHubActionsEnv) -> None:
    github_actions_env.output_file.write_text("has_affected=false\n", encoding="utf-8")
    assert github_actions_env.read_outputs() == {"has_affected": "false"}
```

---

## Workflow Validation Helpers (`hexaqual#79`)

For testing `.github/workflows/*.yml` and `action.yml` across the 4-tier validation pyramid:

- **`hexaqual workflows check`**: Fast `actionlint` + `shellcheck` gate (and `hexaqual-workflows` pre-commit hook).
- **`hexaqual workflows test --tier logic,lint,graph`**: Runs Tier 1 (`blast_radius`), Tier 2 (`actionlint`), Tier 3 (`wrkflw validate` + `pytest tests/ci tests/github`), and optional Tier 4 (`act -n` / `wrkflw run --runtime emulation`).
- **Reusable Python API**: `WorkflowTestCase`, `BlastRadiusScenario`, `evaluate_workflow_cases()`, `extract_path_filter_regexes()`, and `run_workflow_tiers()` in `hexaqual.domain.workflows` and `hexaqual.adapters.runners.workflows_runner`.

> [!NOTE]
> `synthetic_workspace` and `runner` in `tests/integration/conftest.py` remain internal to Hexaqual's own integration suite to avoid fixture name collisions in downstream repositories.
