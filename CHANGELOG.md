# CHANGELOG

## v0.23.0 (2027-01-01)

### Features
* **Async / Cluster Slice Result Reporting in `ci-duration` (`#160`)**:
  - Added repo- and engine-agnostic `--async-mode`, `--async-status`, `--async-summary`, and `--async-results-json` flags to `hexaqual gh ci-duration` (`src/hexaqual/cli/gh.py`, `src/hexaqual/adapters/github/ci_duration.py`).
  - Labels dispatched `Mutation Testing` jobs as `⏳ Submitted (Async)` during Part 1 before finalization, renders a `#### 🛰️ Async / Cluster Execution Results` table (`Slice | Duration | Status | Error`) in `$GITHUB_STEP_SUMMARY` and sticky PR comments, and flips the top header to failed on terminal failure/cancellation.
* **Concurrent `hexaflow` DAG Docs Audit (`#159`, `#151`)**:
  - Added concurrent `hexaflow` DAG execution for `hexaqual docs` audits (`src/hexaqual/cli/docs.py`, `USAGE.md`).

## v0.22.1 (2026-12-30)

### Fixes
* **Auto-skip `agents` in Umbrella Hooks on Fresh CI Checkouts**:
  - Updated `filter_checks_for_files()` in `src/hexaqual/cli/hooks_runner.py` to skip the `agents` check when `CI=true`/`1` (since `hexaqual`-managed `.agents/*` assets are intentionally gitignored downstream and synced locally via `post-merge`/`post-checkout`). Keeps `agents` 100% active locally across all repos.

## v0.22.0 (2026-12-30)

### Features
* **Single-Process Umbrella Hooks & `prek` Dogfooding (`#149`, `#150`)**:
  - Added opt-in `hexaqual-pre-commit-all` and `hexaqual-pre-push-all` umbrella hooks in `.pre-commit-hooks.yaml` backed by `hexaqual hooks run --stage pre-commit|pre-push [--skip ...] [FILES...]` (all existing individual hook IDs remain unchanged).
  - Unwrapped Typer `OptionInfo`/`ArgumentInfo` defaults via `inspect.signature()`, moved runner to `src/hexaqual/cli/hooks_runner.py` for clean hexagonal boundaries, added `require_serial: true` on `hexaqual-pre-commit-all`, and adopted `uvx prek run --all-files` in `ci.yml` and `release.yml`.
* **`hexaflow` DAG Umbrella Runner & `$GITHUB_STEP_SUMMARY` (`#153`, closes `#148`; `#156`)**:
  - Promoted `hooks_runner.py` to a native `hexaflow.Workflow` DAG (`build_stage_workflow()` with `InMemoryStateStore()`, `TriggerRule.ALL_SUCCESS_OR_SKIPPED`, and `pool=ExecutionPool.THREAD`).
  - Added `format_markdown_summary()`, `write_step_summary()`, and `--summary/--no-summary` + `--summary-file` flags on `hexaqual hooks run` (auto-appends to `$GITHUB_STEP_SUMMARY` when set).
  - Kept `test_hooks_runner.py` hermetic from `$GITHUB_STEP_SUMMARY` (`#156`).
* **Canonical Sanity Pipeline DAG Spec (`#154`, closes `#152`)**:
  - Extracted `src/hexaqual/domain/sanity_dag.py` (`SANITY_PIPELINE_STEPS`) shared between `cli/check.py` (`WorkflowCliBinder`) and `infra/handlers/governance/sanity.py`, and set `state_store=InMemoryStateStore()` on `sanity_template` to eliminate SQLite WAL lock errors under `pytest-xdist`.
* **Concurrent `hexaflow` DAG for IaC Audits (`#155`, refs `#151`)**:
  - Converted `RunIacAuditHandler` in `src/hexaqual/infra/handlers/iac.py` to run independent IaC tools concurrently via `StageExecutionMode.CONCURRENT_ALL` + `ExecutionPool.THREAD` (`SEQUENTIAL` when `fix=True`).
* **Cross-Repo Docs Ecosystem Audit (`#144`)**:
  - Added scheduled cross-repo docs ecosystem audit action and workflow (`#143`).

### Fixes
* **Auditor Test-Gap & ADR Drift Fixes (`#146`)**:
  - Addressed weekly test-gap and ADR drift findings (`#141`, `#142`).

## v0.21.0 (2026-12-27)

### Features
* **Weekly Diff-Scoped Gemini Test-Gap Audit (`#136`)**:
  - Added pure-stdlib `src/hexaqual/utils/test_gap_audit.py` (`trim_diff()`, `build_test_gap_prompt()`, `audit_diff_test_gaps()`, `main()`) reporting Atheris, Hypothesis, and edge-case/concurrency gaps for bounded Python source diffs.
  - Added `.github/actions/test-gap-audit` (`entrypoint.py` + `action.yml`) and `.github/workflows/test-gap-audit.yml` (Mondays 06:30 UTC + `workflow_dispatch`) with fast-exit when `GEMINI_API_KEY` is unset, `HEAD` matches the last successful audit run, or no non-test Python source files changed. Posts to a single rolling open issue (`Automated Weekly Test-Gap Audit`).
* **Weekly ADR & Docstring Drift Audit (`#137`)**:
  - Added pure-stdlib `src/hexaqual/utils/adr_drift_audit.py`, `.github/actions/adr-drift-audit`, and `.github/workflows/adr-drift-audit.yml` (Mondays 07:00 UTC + `workflow_dispatch`) with previous-run `headSha` and empty-diff fast-exit, posting to a single rolling open issue (`Automated Weekly ADR & Docstring Drift Audit`).
* **Reusable Failure Triage Workflow (`#137`, closes `#127`)**:
  - Added `.github/workflows/reusable-failure-triage.yml` (`on: workflow_call`, default `gemini-3.8-flash`, explicit `hexaqual-ref` input, bare-Python without `setup-uv`) and aligned `.github/workflows/scheduled-triage.yml` to delegate directly to it.
* **Model-Agnostic Action Descriptions (`#136`)**:
  - Replaced hardcoded Gemini version strings in `.github/actions/failure-triage/action.yml` and `.github/actions/test-gap-audit/action.yml` descriptions with references to the `model` input.

## v0.20.2 (2026-12-27)

### Fixes
* **Reusable Workflow `--summary` Flag (`#134`)**:
  - Replaced invalid `--step-summary` with `--summary` in `.github/workflows/prowler_posture.yml` and `.github/workflows/mutation_scheduled.yml` (root cause surfaced by Gemini 3.8 Flash triage on `hexaqueue#453`).
* **Gemini Triage Log Excerpting (`#134`)**:
  - Fixed `extract_log_tail()` so `[key failure lines]` remain intact and only `[log tail]` is trimmed to fit `max_chars` when trailing coverage tables exceed 12K characters.

## v0.20.1 (2026-12-27)

### Fixes
* **Async Callback OIDC Token Refresh (`#129`)**:
  - Added `force_refresh` to `_fetch_github_oidc_token()` / `force_refresh_oidc` to `_get_headers()` so `_register_github_callback()` always requests a fresh GitHub Actions OIDC JWT and retries once on HTTP 401 instead of falling back to sync polling after a stale token expires.
* **Gemini Scheduled CI Failure Triage (`#126`, `#128`, `#130`, `#131`, `#132`)**:
  - Added pure-stdlib `hexaqual.utils.gemini_triage`, `hexaqual workflows triage`, `.github/actions/failure-triage` (`entrypoint.py` shim + early `GEMINI_API_KEY` skip guard), and `.github/workflows/scheduled-triage.yml`.
  - Default model updated to `gemini-3.8-flash` with `maxOutputTokens: 2048`, HTTP status/reason error reporting, and failure-line preservation (`FAILED `, `ERROR `, `Traceback `, `##[error]`) above trailing coverage tables.

## v0.20.0 (2026-12-26)

### Features
* **Duration Cache Merging & Reusable Action (`hexaqual test durations merge`, `.github/actions/update-durations`, `#123`/`#124`)**:
  - Extracted shared `resolve_duration_weight()` helper in `hexaqual.utils.test_slicing` and added `merge_test_durations()` to merge JUnit XML/JSON timing reports with existing caches or `--seed` baselines.
  - Added `hexaqual test durations merge` CLI subcommand (extracted with `test_plan` into `hexaqual.cli.test_plan` to keep `cli/test.py` under the 800-line ceiling).
  - Added `.github/actions/update-durations/action.yml` composite action wrapping SHA-pinned `download-artifact` → `cache/restore` → `hexaqual test durations merge` → `cache/save`.
* **Duration-Weighted Mutation Matrix Planning (`hexaqual mutate plan --durations`, `#124`)**:
  - Added optional `durations=` override to `build_file_slices()`, `build_changed_slices()`, and `plan_mutation_matrix()`.
  - Added `--durations` flag to `hexaqual mutate plan` and optional `durations` input to `.github/actions/mutate-plan/action.yml`.

## v0.19.1 (2026-12-26)

### Features
* **Duration-Weighted LPT Matrix Planning (`hexaqual test plan --durations`)**:
  - Added `load_test_durations()` supporting both JSON (`{path: seconds}`) and pytest JUnit XML (`--junitxml`) reports, with graceful fallback to AST test-count weighting for unseen/new files.
  - Added `--durations` flag to `hexaqual test plan` so slow E2E suites (e.g. `hexaqueue`'s `e2e-03`) are isolated into dedicated shards based on real wall-clock seconds instead of test count.

## v0.19.0 (2026-12-26)

### Features
* **LPT-Balanced Pytest Matrix Planning (`hexaqual test plan`, `#120`)**:
  - Extracted domain-agnostic `pack_into_buckets()` and `partition_targets_lpt()` into `hexaqual.utils.lpt` and re-exported `partition_targets_lpt` from both `mutation_slicing.py` and `test_slicing.py`.
  - Added `hexaqual.utils.test_slicing` (`estimate_test_file_weight()`, `plan_test_matrix()`) and CLI subcommand `hexaqual test plan` (`--root`, `--pattern`, `--slices`, `--prefix`, `--separator`, `--github-output`) to fan pytest suites (e.g. `tests/e2e`) across parallel GitHub Actions `strategy.matrix` runners.

## v0.18.0 (2026-12-26)

### Features
* **Pure-Stdlib PEP 562 Lazy Export Helpers (`hexaqual.utils.lazy_exports`, `#117`, `#118`)**:
  - Added `resolve_lazy_export()` and `get_lazy_dir()` with zero third-party/workspace dependencies so `pytest11` plugins and umbrella packages can defer heavy imports until first attribute access while preserving `dir(pkg)`.
  - Re-exported both helpers from `hexaqual.utils` and migrated `hexaqual.adapters.testing.__init__` to use them (adding `__dir__()`).
  - Documented the canonical PEP 562 pattern in `hexaqual-lazy-imports.md` (`## 4.`).
* **Ecosystem Diagram Sync (`#115`, `#116`)**:
  - Updated canonical `docs/ecosystem.md` with `hexaqueue-executors` and `hexaqueue-client`.

## v0.17.1 (2026-12-22)

### Fixes
* **Same-Origin `SplitViewNarrator` Wrapper (`#113`)**:
  - Updated `SplitViewNarrator.open()` to serve the split-view wrapper HTML on a same-origin virtual path (`{scheme}://{netloc}/__split_view__`) via `page.route()` + `page.goto()` for HTTP(S) targets so Chromium preserves `SameSite=Lax`/`Strict` session cookies inside the embedded iframe.
  - Falls back cleanly to `page.set_content()` for non-HTTP(S) URLs and lightweight page doubles without `route`/`goto`.
  - Added unit tests covering both the same-origin HTTP(S) routing path and the non-HTTP(S) fallback.

## v0.17.0 (2026-12-22)

### Features
* **Consolidated Narrator SDK (`hexaqual.adapters.testing`, `#111`)**:
  - Unified `CliNarrator`, `WebNarrator`, and `SplitViewNarrator` under `hexaqual.adapters.testing`, inheriting from a shared `BaseNarrator` monotonic timeline (`time.monotonic()`).
  - Added `hexaqual.adapters.testing.common` (`BaseNarrator`, `is_record_demo`, `atomic_write_text`, `format_vtt_time`, `write_vtt`, `run_typer_command`, `save_page_video`).
  - Added `hexaqual.adapters.testing.cursor` (`VIRTUAL_CURSOR_SCRIPT`, `CAPTION_BANNER_SCRIPT`, `resolve_locator`, `smart_click`) with no top-level `playwright` import.
  - Added `hexaqual.adapters.testing.web` (`WebNarrator`) with JSON-safe banner updates and uniform `finish() -> dict[str, Path]`.
  - Added selector-string support (`"#greet-btn"`, `"#refresh-btn"`) and `locator()` on both `WebNarrator` and `SplitViewNarrator` (plus `fill()` on `SplitViewNarrator`).
  - Added runnable `@pytest.mark.demo` examples (`tests/e2e/test_narrator_examples.py`), recorded `.webm`/`.vtt` artifacts, and live `pymdownx.snippets` embeds in `docs/demos.md`.

### Fixes & Governance
* Fixed 0-byte `.webm` recordings in `WebNarrator`/`SplitViewNarrator` via `save_page_video()` closing open pages before `video.save_as(...)`.
* Fixed duplicate `.vtt` cues in `WebNarrator.goto()` via `_render_banner()`.
* Added `if TYPE_CHECKING:` declarations for PEP 562 lazy exports in `hexaqual.adapters.testing.__init__` so CodeQL `py/undefined-export` stays clean with zero runtime import overhead.
* Codified the tests-first narrated demo freshness invariant in `hexaqual-documentation.md`.

## v0.16.0 (2026-12-22)

### Features
* **Synchronized Split-View Demo Narrator (`hexaqual.adapters.testing.SplitViewNarrator`, `#106`, `#109`)**:
  - Added `SplitViewNarrator`, `SplitOrientation`, and `build_split_view_html()` pairing a live target web UI `<iframe>` (`#hq-ui-frame`, `ui_frame` `FrameLocator`) with a live JS terminal pane and shared caption bar on a single `time.monotonic()` timeline.
  - Supports zero-delay CI mode (`RECORD_DEMO != 1`), `side-by-side`/`stacked` layouts, configurable `split_ratio` and `bin_name`, and synchronized `.vtt`/`.webm` export.

### Performance
* **Boolean Mutation Operator Sharding (`#107`, `#108`)**:
  - Lowered `DEFAULT_OPERATOR_SHARD_WEIGHT` (`250 -> 150`) and upweighted `boolean` AST nodes (`ast.Not`, `ast.BoolOp`, `ast.Constant(bool)`) in `mutation_slicing.py`.
  - Added `split_heavy_operator_group()` wired into `_MutationJobMixin._expand_group_shards()` to split oversized multi-file `boolean` shards across individual files, preventing 40-minute worker timeouts.

### Fixes & Docs
* **Lazy `pytest11` Testing Exports (`#109`)**:
  - Converted `hexaqual.adapters.testing.__init__` to PEP 562 lazy `__getattr__` (with top-level `import importlib`) so `pytest11` loading never eagerly imports `split_view`, `narrator`, or `terminal` before `pytest-cov` starts tracing.
  - Documented the `pytest11` lazy `__init__.py` guardrail in `hexaqual-lazy-imports.md`.
* Dependency updates (`#104`, `#105`).

## v0.15.2 (2026-12-19)

### Features
* **Deterministic File-Size Gate (`hexaqual statements check-file-size`)**:
  - Added `hexaqual.adapters.code_analysis.file_size`, `hexaqual statements check-file-size`, and the `hexaqual-file-size` pre-commit hook (`files: src/.*\.py$`).
  - Default ceiling is `800` lines for non-test, non-migration `.py` files under `src/`, with explicit per-file overrides via `# hexaqual: max-lines=N` (in-file header pragma) or `[tool.hexaqual.modularity].overrides` (`pyproject.toml`).
  - Fails loudly if both override sources target the same file or if any value is non-positive, non-integer, or duplicated.

## v0.15.1 (2026-12-19)

### Fixes
* **Documentation Link Checker (`hexaqual docs links`)**:
  - Ignores tool/cache directories (`.nox/`, `.tox/`, `.mypy_cache/`) so vendored third-party markdown is no longer scanned.
  - Treats any `scheme://` target (e.g. `devto://` draft cross-links, absolute `file://` agent pointers) as external rather than a broken repo-relative path.
  - Heading slugs now preserve underscores (e.g. `` `get_logger` `` -> `get_logger`), matching GitHub, Python-Markdown, and Zensical anchors.
* **Extras Parity Diagram (`hexaqual parity extras --diagram`)**:
  - Fixed `AttributeError: 'str' object has no attribute 'is_healthy'`; the Mermaid string is now rendered via the presenter's `diagram` argument.

### Documentation
* Updated `agents-guide.md`, `pre-commit-guide.md`, `ci-cd-integration.md`, and `cli-reference.md` for `v0.15.x`; added `ADR-008` (modularity ceiling & AST `domain`/`ports` `Any`-free gate) and `ADR-009` (Prowler cloud posture scanning).

## v0.15.0 (2026-12-19)

### Features & Security
* **Prowler Cloud & GitHub Posture Integration (`#95`, `#102`)**:
  - Added `IacCategory.POSTURE`, `IacToolName.PROWLER`, `RunProwlerAuditCommand` / `RunProwlerAuditHandler`, OCSF + classic JSON parser (`_parse_prowler_json`), `SubprocessIacAuditorAdapter.run_prowler` (graceful `SKIP` when binary or credentials are absent and `strict=False`), and `hexaqual iac posture` CLI.
  - Added reusable `.github/workflows/prowler_posture.yml` (`workflow_call` + `workflow_dispatch`) for `hexaflow`, `hexaqueue`, and `hexastack`.
* **AST `domain/` & `ports/` `Any` Gate (`#100`, `#101`)**:
  - Eliminated all bare `Any` annotations in `hexaqual.domain` and `hexaqual.ports` (`#100`).
  - Added `hexaqual.adapters.code_analysis.domain_any`, `hexaqual statements check-any`, and the `hexaqual-domain-any` pre-commit hook (`#101`).

## v0.14.5 (2026-12-17)

### Fixes & Security
* **Test Parity Directory Pruning (`#90`)**:
  - Skipped empty and `__pycache__`/`.pytest_cache`-only directories in `check_test_directories_inits` and added `hexaqual parity test --fix` (`clean_empty_test_directories`).
* **Mutation Timeout & Operator Sharding (`#96`)**:
  - Lowered default `--gremlin-mutant-timeout` from `120s` to `30s` (`DEFAULT_GREMLIN_MUTANT_TIMEOUT`) and enabled operator sharding for all multi-file cluster mutation slices.
* **Supply-Chain Hardening (`#94`)**:
  - Added `[tool.uv] exclude-newer = "7 days"` with internal `hexa*` exemptions, matching `.github/dependabot.yml` cooldown, `--locked` CI `uv sync`, `pip-audit`, and Ruff `S` rules.
  - Updated `hexaflow` (`0.5.5`) and `ruff` via `#98`, and refreshed `USAGE.md`.

## v0.14.4 (2026-12-16)

### Refactored & Guardrails
* **Modularity Rule & Subpackage Decomposition**:
  - Added `hexaqual-modularity.md` guardrail (`<= 800` lines per `src/` module, plus guidance on separating independent public classes while exempting cohesive helper/value classes).
  - Split `infra/handlers/governance.py`, `adapters/publishers/devto.py`, `adapters/runners/iac_runner.py`, and `adapters/runners/hexaqueue_cluster.py` into cohesive subpackages with 1:1 unit test parity.

## v0.14.3 (2026-12-15)

### Fixes
* **GitHub OIDC Submission Attribution in Cluster Runner**:
  - Updated `HexaqueueClusterRunnerAdapter._get_headers()` to fetch short-lived GitHub Actions OIDC JWTs from `ACTIONS_ID_TOKEN_REQUEST_URL` (`audience=hexaqueue`) and attach `X-Hexaqueue-GitHub-OIDC`, so CI mutation and test runs attribute to the triggering principal instead of `"default"`.

## v0.14.2 (2026-12-15)

### Fixes & Improvements
* **Disambiguate Cluster Mutation Job IDs by Target Files**:
  - Updated `HexaqueueClusterRunnerAdapter._build_single_mutation_job_spec` to include an 8-character SHA-256 digest of `sorted(target_files)` in the cluster Job ID (`job-<run_id>-<pkg>-<digest>-<idx>`), preventing `400 Job ID already registered` collisions when CI matrix splits multiple modified files in the same package under one `HEXAQUEUE_RUN_ID`.
* **Agent Guardrails Cleanup**:
  - Fixed stale `hexaqual imports check` command reference to `uv run hexaqual deps linter` in `hexaqual-boundaries.md` and trimmed redundant prose.
  - Added `graphify-out/` query guidance to `hexaqual-reanchoring.md`.
  - Removed already-enforced `UP007`/`UP045`/`UP046`/`UP047`/`RUF013` bullets from `hexaqual-typing.md`.

## v0.14.1 (2026-12-04)

### Features & Improvements
* **Unified `HEXAQUEUE_RUN_ID` & Pytest `group_path` (#78)**:
  - Updated `HexaqueueClusterRunnerAdapter.run_mutation_testing` and `execute_pytest` to honor `HEXAQUEUE_RUN_ID` when set, collecting CI matrix jobs under a single unified Hexaqueue run.
  - Scoped `execute_pytest` job IDs by package (`job-<run_id>-<pkg_name>-0`) and emitted `group_path: ["packages", pkg_name]` to prevent ID collisions across packages sharing one run.

## v0.14.0 (2026-12-03)

### Features & Improvements
* **GitHub Actions Workflow Linting & Dry-Run Test Harness (#79)**:
  - Added `hexaqual workflows check` (auto-detecting `actionlint` + `shellcheck` gate) and `hexaqual workflows test` (4-tier local CI validation pyramid: `logic`, `lint`, `graph`, `deep`).
  - Exported reusable `WorkflowTestCase`, `BlastRadiusScenario`, `evaluate_workflow_cases`, `extract_path_filter_regexes`, and `run_workflow_tiers` helpers for downstream `tests/ci/test_workflows.py` suites.
  - Added the `hexaqual-workflows` pre-commit hook to `.pre-commit-hooks.yaml` and fixed `actionlint`/`shellcheck` findings in `.github/workflows/release.yml`.
* **`ci:*` Label Provisioning & `mutate-plan` `ci:skip-mutation` Short-Circuit (#82)**:
  - Added idempotent `hexaqual gh labels sync` (and best-effort label sync during `hexaqual agents sync` when online & authenticated) to provision `ci:local-only`, `ci:skip-mutation`, `ci:sync`, and `ci:async`.
  - Updated `.github/actions/mutate-plan/action.yml` to detect `ci:skip-mutation` PR labels, emit a `> [!WARNING]` step summary callout, and output `has_affected=false` + `matrix={"include":[]}` immediately.
* **Reusable Hermetic GitHub Pytest Fixtures**:
  - Exposed `github_api` (`FakeGitHubApiClient`), `github_event`, and `github_actions_env` (`GitHubActionsEnv`) via `pytest11` (`hexaqual.adapters.testing.github_fixtures`).

## v0.13.2 (2026-12-03)

### Features & Improvements
* **Async Hexaqueue CI Submission (`HEXAQUEUE_ACTION_MODE=async`, #80)**:
  - Added `HEXAQUEUE_ACTION_MODE=async` support to `HexaqueueClusterRunnerAdapter._submit_and_stream`, registering GitHub correlation metadata (`HEXAQUEUE_GH_REPOSITORY`, `HEXAQUEUE_GH_HEAD_SHA`, `HEXAQUEUE_GH_RUN_ID`, `HEXAQUEUE_GH_PR_NUMBER`, `HEXAQUEUE_GH_CALLBACK_KIND`) via `POST /v1/runs/{run_id}/callbacks/github` and exiting `0` immediately without SSE polling.
  - Falls back cleanly to synchronous SSE polling if callback registration returns HTTP 404/error or encounters a transport failure.
* **Hierarchical `group_path` Emission for Cluster Mutation Jobs (#77)**:
  - Updated `HexaqueueClusterRunnerAdapter._build_mutation_job_specs` to emit `group_path` segments for single-package and operator-sharded mutation jobs.

## v0.13.1 (2026-11-26)

### Bug Fixes
* **Local Coverage Runs Without `pytest-hexaqueue` Interference (#73)**:
  - Automatically pass `-p no:hexaqueue` in `hexaqual test run` and `SubprocessToolRunnerAdapter.run_pytest` when executing locally without `--cluster hexaqueue`, `--profile`, or explicit `--hexaqueue` / `--hq-*` flags whenever `pytest_hexaqueue` is installed (probed via `importlib.util.find_spec` without importing the plugin).
  - Eliminates eager `pytest11` plugin pre-imports before `pytest-cov` starts coverage instrumentation while preserving remote cluster execution unchanged.

## v0.13.0 (2026-11-26)

### Highlights & Features
* **Auto-Detecting Polyglot IaC Quality & Misconfiguration Gates (#70, ADR-007)**:
  - Added `hexaqual iac` CLI command suite (`check`, `discover`, `fmt`), optional `hexaqual sanity --iac` repository-level check, and the `hexaqual-iac` pre-commit hook definition in `.pre-commit-hooks.yaml`.
  - Enforced pure zero-I/O domain models, commands, and severity normalization (`normalize_severity`) in `hexaqual.domain.iac` (ADR-001) and presenter ports in `hexaqual.ports.iac` with Rich, JSON, and Markdown adapters in `hexaqual.adapters.presenters.iac` (ADR-002).
  - Implemented `SubprocessIacAuditorAdapter` covering OpenTofu/Terraform (`tofu fmt`, offline-safe `tofu validate`, `tflint`), security/compliance policy scanning (`trivy config`, `checkov`), containers (`hadolint`), and shell scripts (`shellcheck`) using list-only subprocess calls and graceful `SKIP` semantics when assets or optional binaries are absent unless `--strict` is specified.
* **Consolidated Mutation Audit Summary Hardening (#58)**:
  - Pinned the `audit-success` job in `.github/workflows/mutation_scheduled.yml` to `ubuntu-24.04`, expanded scheduled mutation matrix slicing to `16` slices with a `40` minute per-slice timeout, removed silent `|| true` artifact download masking, added stdout and `$GITHUB_STEP_SUMMARY` byte-count verification, and uploaded `mutation-audit-summary`.
  - Hardened `.github/scripts/aggregate_mutation_summary.py` with graceful handling of missing artifact directories and corrupt JSON slice reports, explicit status/output/step-summary flags, and full integration test coverage.
* **Documentation Accuracy, Guardrails & CI Split (#69, #68, #67)**:
  - Aligned CLI reference, pre-commit guide, ADR anchors, and canonical `docs/ecosystem.md`; fixed the broken `hexaqual-lazy-imports.md` link; added mandatory pre-release documentation verification rules to `hexaqual-documentation.md` and `hexaqual-pre-release.md`.
  - Split GitHub Pages build and deploy jobs (#68) and updated pinned GitHub Actions via Dependabot (#67).

## v0.12.1 (2026-11-23)

### Bug Fixes & Cancellation Hardening
* **Cluster Run Cancellation, `HEXAQUEUE_RUN_ID_FILE`, & Bounded SSE Timeout (#66)**:
  - Hardened `HexaqueueClusterRunnerAdapter` to persist the active remote `run_id` via `run_id_file` / `HEXAQUEUE_RUN_ID_FILE` so external CI cleanup steps can cancel orphaned runs cleanly even on runner timeout.
  - Added `HEXAQUEUE_ADMIN_TOKEN` bearer-header forwarding on elevated cancellation requests, `_post_cancel_request`, and a single fresh-client retry on transport errors (without retrying HTTP 5xx responses).
  - Bounded SSE stream `read_timeout`, added `SIGHUP` signal trapping alongside `SIGINT`/`SIGTERM`, and extracted `_install_interrupt_handlers`, `_restore_signal_handlers`, and `_consume_sse_stream`.

## v0.12.0 (2026-11-23)

### Highlights & Performance
* **Clean `PRIVATE`-Mode `pytest-gremlins` Execution & Operator Sharding (#64)**:
  - Dropped redundant `--cov=src` and `--cov-fail-under=0` flags from `SubprocessTestingRunnerAdapter._run_gremlins` and `HexaqueueClusterRunnerAdapter._build_gremlins_args` so `pytest-gremlins` runs cleanly in `PRIVATE` coverage mode under `-n auto` without `cov_contexts=0` or sharded pre-scan timeouts.
  - Added `--operators`, `--mutant-timeout` (default `120`s), `--prescan-workers` (`min(4, CPUs)` / `4` on cluster), and `--coverage-timeout` (default `300`s) CLI options and forwarded them through `RunMutationTestsCommand`, `TestingRunnerPort`, and `RunMutationTestsHandler`.
  - Stopped emitting `--gremlin-batch`/`--gremlin-batch-size` when `batch_size <= 1`.
  - Added intra-file AST operator sub-sharding (`GREMLIN_OPERATORS`, `DEFAULT_OPERATOR_SHARD_WEIGHT = 250`, `DEFAULT_MAX_OPERATOR_SHARDS = 4`, `estimate_file_operator_weights`, `partition_operators_lpt`) in `hexaqual.utils.mutation_slicing` so heavy modules fan out across cluster workers (`-op0`..`-op3`).
* **Pre-Release Hardening & Dependency Updates (#65, #63)**:
  - Required `pytest-gremlins>=1.14.3` in `hexaqual[gremlins]` and `dev` dependencies for `--gremlin-prescan-workers` and the AST parent-link hang fix (#65).
  - Enabled operator sub-sharding for multi-file cluster slices containing any file with AST weight `>= 250`, and added an explicit stderr/logger warning when `pytest-hexaqueue` (`hexaqual[cluster]`) is missing during remote collateral staging (#65).
  - Updated workspace dependencies via Dependabot (#63).

## v0.11.0 (2026-11-19)

### Highlights & Features
* **AST-Weighted, Capacity-Capped LPT Mutation Slicing & `hexaqual mutate plan` CLI**:
  - Added shared pure-stdlib `hexaqual.utils.mutation_slicing` module implementing AST mutable-site weighting (ignoring docstrings/comments), heavy-file solo isolation, dynamic slice expansion under a configurable per-slice weight cap (`DEFAULT_MAX_SLICE_WEIGHT = 450`, up to `16` cluster slices), and heaviest-first LPT dispatch ordering.
  - Upgraded `HexaqueueClusterRunnerAdapter._partition_targets` and `_build_mutation_job_specs` from fixed 4-slice alphabetical round-robin to dynamic AST-weighted LPT bin packing.
  - Added `hexaqual mutate run --targets` (`-t`) to scope mutation runs to comma-separated relative file paths.
  - Added `hexaqual mutate plan` CLI command (`--mode affected|all|slices|changed-slices`, `--slices`, `--max-weight`, `--github-output`) and updated `.github/actions/mutate-plan` to invoke it (with a bare-Python `fallback.py` shim).
* **Cluster Cancellation & Dependency Updates**:
  - Cancelled remote Hexaqueue runs cleanly on `SIGINT`/`SIGTERM` (#61).
  - Required `pytest-gremlins>=1.13.2` for `--gremlin-mutant-timeout` (#59).
  - Updated workspace dependencies via Dependabot (#53) and set `src = ["src"]` in `[tool.ruff]` to prevent root artifacts from skewing import sorting.

## v0.10.7 (2026-11-18)

### Fixes & Improvements
* **Mutation Testing Scoping, Matrix Sharding & CI Guardrails**:
  - Excluded `demo`, `e2e`, and `integration` pytest markers (`-m "not demo and not e2e and not integration"`) from `SubprocessTestingRunnerAdapter._run_gremlins` and `HexaqueueClusterRunnerAdapter._build_pytest_args`.
  - Guarded `HexaqueueClusterRunnerAdapter._emit_step_summary` to skip writing to `$GITHUB_STEP_SUMMARY` when `PYTEST_CURRENT_TEST` is active so unit tests never pollute CI job summaries.
  - Added LPT greedy bin-packing matrix sharding (`.github/scripts/discover_mutation_slices.py`) and consolidated summary aggregation (`.github/scripts/aggregate_mutation_summary.py`) for `mutation_scheduled.yml`.
  - Fortified `tests/unit/domain/test_openssf.py` (`CRITERIA_CATALOG` `met_url_required` set and defaults), raising `domain/openssf.py` mutation score from 4.5% to 96%.

## v0.10.6 (2026-11-17)

### Fixes & Improvements
* **Hexaqueue Cluster Runner Observability**:
  - Timestamped (`UTC`) and 30s-throttled `[Hexaqueue ...]` SSE/poll status heartbeats in `HexaqueueClusterRunnerAdapter`.
  - Appended `hq status <run_id>`, `hq top`, and `hq logs <job_id>` inspection commands to `GITHUB_STEP_SUMMARY` upon remote run submission.
* **Mutation Testing Scoping & Guardrails**:
  - Scoped `pytest-gremlins` invocations in `SubprocessTestingRunnerAdapter._run_gremlins` and `HexaqueueClusterRunnerAdapter._build_pytest_args` to `tests/unit` when present, avoiding e2e, demo, integration, and benchmark suites during mutation sweeps.
  - Enabled `--gremlin-cache` and `--gremlin-mutant-timeout=30` to prevent runaway mutant loops.

## v0.10.5 (2026-11-10)

### Highlights & Features
* **Multi-Package Mutation Run DAG & Direct-Only Scoping**:
  - Upgraded `TestingRunnerPort.run_mutation_testing` and `TestingRunnerAdapter` to accept `Sequence[Path]` for unified multi-package testing.
  - Implemented single unified `RunSpec` DAG submission across all affected packages in `HexaqueueClusterRunnerAdapter`, staging CAS workspace collateral once and packing constituent package jobs concurrently into worker pools.
  - Added `--direct` / `--direct-only` flag to `hexaqual mutate run` and `direct_only: bool` in `WorkspaceAdapter.resolve_affected_packages` to restrict mutation testing impact strictly to directly changed packages, bypassing transitive package sweeps during PR CI workflows.
  - Fortified test suites and verified $\le 25$ cognitive complexity.

## v0.10.4 (2026-11-10)

### Highlights & Features
* **Hexaqueue Cluster Extra, Workspace Collateral Staging & Targeted Mutation Slicing**:
  - Added `cluster` optional extra (`pytest-hexaqueue>=0.9.1`) and bundled into `hexaqual[all]`.
  - Added `require_dependency` in `hexaqual.domain.imports` with actionable installation hints (`uv add 'hexaqual[cluster]'`).
  - Integrated `GitWorkspaceArchiver` from `pytest-hexaqueue` via optional dependency to eliminate duplicate workspace archiving logic.
  - Implemented automatic Content-Addressable Storage (CAS) workspace collateral staging via Hexaqueue's `/api/v1/collateral/checksum/{sha256}` and `/api/v1/collateral/stage` endpoints.
  - Implemented multi-slice mutation batch partitioning across cluster workers using `pytest-gremlins --gremlin-targets` attached to individual slice `JobSpec`s.

## v0.10.3 (2026-11-09)

### Highlights & Features
* **Standardized GitHub Step Summaries (`$GITHUB_STEP_SUMMARY`)**:
  - Implemented `append_step_summary` and `summary_option` in `hexaqual.cli.options` to append Markdown summaries directly to `$GITHUB_STEP_SUMMARY`.
  - Added `--step-summary` option to `hexaqual mutate inspect` to output triage tables and surviving mutant summaries directly to GitHub job summaries.
  - Decoupled terminal output from Markdown rendering with explicit `render_*_markdown` methods on `MarkdownGovernancePresenterAdapter` and `MarkdownTestingPresenterAdapter`.
* **Standard Library Lazy Import Elimination**:
  - Eliminated in-function stdlib lazy imports (`import os`) in `hexaqual.cli.gh` and `hexaqual.cli.test` in compliance with hexagonal import guardrails.

## v0.10.2 (2026-11-09)

### Highlights & Features
* **Configurable Cluster Workload Timeout (`HEXAQUEUE_TIMEOUT` & `--cluster-timeout`)**:
  - `HexaqueueClusterRunnerAdapter` now reads `HEXAQUEUE_TIMEOUT` from the environment with a 1800.0s (30m) default (replacing the hardcoded 300s limit).
  - Exposes `--cluster-timeout` across `hexaqual mutate run` and `hexaqual test run`.

## v0.10.1 (2026-11-09)

### Highlights & Features
* **Standardized Optional Dependency Verification (`hexaqual.domain.imports`)**:
  - Introduced `optional_dependency` module helper providing clean, progressive feature degradation without static package import dependencies.
  - Replaced ad-hoc `try ... except ImportError` blocks with standardized optional dependency inspection.
* **Cluster Runner Pytest-Hexaqueue Auto-Delegation (`hexaqual.adapters.runners.hexaqueue_cluster`)**:
  - `HexaqueueClusterRunnerAdapter.execute_pytest` now detects `optional_dependency("pytest_hexaqueue")` and delegates to `--hexaqueue --hq-server` transparently.
* **Graceful Target Scope Resolution (`hexaqual.adapters.code_analysis.pytest_runner`)**:
  - Resolves non-existent package test subdirectories cleanly (returning `None`) and skips execution with exit code 0 when targeted scopes (e.g. `-P` for property tests) have no matching test directory.

## v0.10.0 (2026-11-01)

### Highlights & Features
* **Profile-Driven Distributed Test Slicing (`hexaqual test run --profile <name>`)**:
  - Added single-option `--profile` (with `--hq-profile` alias) to `hexaqual test run` CLI and `pytest_runner` adapter.
  - Seamlessly integrates with `pytest-hexaqueue` and `pyproject.toml [tool.hexaqueue.profiles.<name>]`, delegating test partitioning, remote slice dispatch, and coverage aggregation across cloud-agnostic worker nodes or Multi-CSP Free-Tier meshes.
  - Adheres to Zero-Spend Default ($0.00 ceiling) guardrails unless explicitly overridden in named profile definitions.

## v0.9.10 (2026-10-26)

### Highlights & Features
* **In-Place PR Status Dashboard Comments (`--pr`)**:
  - Implemented single-comment PR status reporting in `hexaqual gh ci-duration --pr <number>`, updating via idempotent HTML marker `<!-- hexaqual-ci-dashboard -->`.
  - Dispatches `PATCH` (or initial `POST`) via GitHub CLI REST API, avoiding notification spam across review threads.
  - Supports dual-outcome failure reporting: updates PR status comments on both success and failure before final upstream failure exit.

## v0.9.9 (2026-10-26)

### Highlights & Features
* **Topological Executed Workflow Graph**:
  - Generates color-coded Mermaid flowcharts (`flowchart TD`) in `$GITHUB_STEP_SUMMARY` and PR comments depicting actual executed pipeline topology with `:::passed` (green), `:::failed` (red), `:::skipped` (gray), and `:::running` (yellow).
  - Annotates job nodes with real elapsed execution durations (e.g. `Pre-Commit Quality Gate<br/><b>31s</b>`).
  - Implemented dynamic duration calculation for running jobs (e.g. `ci-success` accurately calculates elapsed execution time instead of reporting 0s / Pending).
  - Normalized job names to cleanly split multi-version runtime matrices into distinct execution nodes.

## v0.9.8 (2026-10-26)

### Highlights & Features
* **CI Execution Duration Breakdown & Historical Trend Charts (`hexaqual gh ci-duration`)**:
  - Implemented `gh ci-duration` driving adapter querying GitHub Actions API for per-job runtimes and historical execution trends.
  - Generates rich Markdown tables and Mermaid line charts (`xychart-beta`) visualizing workflow runtime evolution across runs.
* **Benchmark Trend Reporting (`hexaqual test benchmark-report`)**:
  - Added CLI reporter transforming `pytest-benchmark` JSON outputs into historical performance line charts.
* **Scheduled Deep Governance Workflows**:
  - Configured weekly scheduled full-workspace mutation audits (`mutation_scheduled.yml`) via pytest-gremlins.
  - Configured weekly automated benchmark tracking (`benchmark_scheduled.yml`).
  - Added coverage-guided security fuzzing (`fuzz.yml`) with Atheris.
* **Shift-Left Pre-Commit Latency Optimization**:
  - Added `--skip-diagrams` option to `hexaqual-pre-push` git hook and relocated heavy network audits to pre-push.
  - Added multi-core parallel unit test gate (`hexaqual test run -A -U -n auto`).

## v0.9.7 (2026-10-23)

### Highlights & Features
* **Python 3.12+ Universal Support Matrix**:
  - Broadened `requires-python` from `>=3.13` to `>=3.12`, officially supporting Python 3.12, 3.13, 3.14, and 3.15.
  - Updated upstream DAG workflow engine dependency to `hexaflow>=0.5.2`.
* **Native CLI Testing & Demo Narration Engine (`hexaqual.adapters.testing`)**:
  - Migrated `CliNarrator`, `TerminalEvent`, and `render_cli_demo_video` directly into `hexaqual.adapters.testing`, eliminating all downstream dependencies on `hexastack-cli` across the toolchain.
  - Decoupled e2e narrative test recording and terminal video rendering into standalone adapter components.

## v0.9.6 (2026-10-22)

### Highlights & Features
* **Universal Lazy Import Guardrails & AST Auditor (`hexaqual-lazy-imports`)**:
  - Bundled universal agent rule `hexaqual-lazy-imports.md` defining strict directional hexagonal layer invariants (`domain` purity, `adapters ↛ infra`) and permissible criteria for lazy imports.
  - Bundled AST auditor skill `hexaqual_audit_lazy_imports.py` providing sub-second static inspection of function scopes for unauthorized standard library imports, domain purity leaks, and layer bypasses.
  - Added unit test suite `test_hexaqual_audit_lazy_imports.py` validating AST detection, exclusion rules, and CLI exit codes.
* **Abstract Port Test Introspection (`inspect.isabstract`)**:
  - Refactored port test suite generators and assertions to inspect `inspect.isabstract` across port verification suites for robust structural conformance.
* **Security & Vulnerability Remediation**:
  - Updated `certifi >= 2026.10.19` resolving the eMudhra / emSign CA security advisory (GHSA-6q48-6c7w-9gw2).

## v0.5.1 (2026-09-20)

### Fixes & Reliability
* **GitHub Action `skip-hooks` Input (`action.yml`)**: Added `skip-hooks` input (default: `hexaqual-agents`) to the reusable `TheTrueSCU/hexaqual` GitHub Action. The `SKIP` environment variable is now passed to `pre-commit run --all-files` in CI, preventing the `hexaqual-agents` hook from failing on clean checkouts where synced agent assets are absent from `.gitignore` by design. Consumers requiring no-skip behaviour can pass `skip-hooks: ""` explicitly.

## v0.5.0 (2026-09-19)

### Highlights & Features
* **Universal AI Guardrails & Agent Management (`hexaqual agents`)**: Introduced a first-class subsystem to bundle, synchronize, audit, and inspect shared `.agents/` rules, workflows, and skills across repositories (`sync`, `check`, `list`).
* **Bundled Universal Assets**: Packaged 9 universal rules (`hexaqual-boundaries`, `hexaqual-test-authoring`, `hexaqual-hermetic-testing`, `hexaqual-docstrings`, `hexaqual-workspace`, `hexaqual-typing`, `hexaqual-property-testing`, `hexaqual-security`, `hexaqual-sync`), 6 SDLC-aligned workflows (`hexaqual-pre-commit`, `hexaqual-pre-push`, `hexaqual-pre-release`, `hexaqual-scaffold-unit`, `hexaqual-mutation`, `hexaqual-sync`), and 3 agent skills (`hexaqual_audit_complexity.py`, `hexaqual_audit_docstrings.py`, `hexaqual_scaffold_test_parity.py`).
* **Repo-Specific Asset Preservation**: Strict preservation of local unmanaged rules (`hexa<X>-*.md`, `graphify.md`), ensuring individual family members can layer domain constraints without clobbering upstream standards.
* **Modular Pre-Commit Hook (`hexaqual-agents`)**: Added pre-commit gate verifying that managed assets in `.agents/` remain byte-for-byte identical to the installed `hexaqual` distribution.
* **Root `AGENTS.md` Index & Git Exclusion**: Automatically generates and refreshes an aggregated `AGENTS.md` index at repository root and registers it in `.git/info/exclude` to support single-file agent tools without git clutter.
* **SDLC-Aligned Gate Names**: Renamed pre-flight workflows to `hexaqual-pre-commit`, `hexaqual-pre-push`, and `hexaqual-pre-release` to create intuitive symmetry with git hook lifecycles.

### Fixes & Reliability
* **Fast Pre-Commit Sanity Execution**: Fixed CLI wrapper argument forwarding so `--skip-tests` dynamically bypasses pytest in `hexaqual sanity -a --skip-tests`, reducing pre-commit runtime from ~97s to <1s.
* **Documentation Link Checking in Code Spans**: Filtered out inline backtick code spans in `hexaqual docs links` to prevent false positive link parsing on Python generic syntax like `[T](item: T)`.

## v0.4.2 (2026-09-17)

### Fixes & Reliability
* **Graceful Graphviz Skip in Diagram Checks**: Gracefully skip diagram verification (`hexaqual deps pydeps --check`, `GeneratePydepsHandler`, `check_package_diagram`, `check_overview_diagram`, `check_all_diagrams`) with `SKIP` status and exit code 0 when Graphviz `dot` executable is absent from the host environment, preventing pre-commit and CI crashes on minimal containers.

## v0.4.1 (2026-09-17)

### Highlights & Features
* **Architecture Diagram Freshness Gate (`hexaqual-diagrams`)**: Introduced automated architecture diagram verification and synchronization via `hexaqual deps pydeps --check` / `--fix`, integrated into `hexaqual sanity` static checks and exposed as a modular pre-commit hook (`hexaqual-diagrams`).
* **Conditional Diagram Skip**: Automatically skips diagram verification cleanly (`CheckStatus.SKIP`) if Graphviz `dot` is absent or if no `docs/assets/pydeps/` directory exists.
* **Sanity Step Control (`--skip-diagrams`)**: Added dynamic `--skip-diagrams` workflow option to `hexaqual check` and `hexaqual sanity`.

## v0.4.0 (2026-09-16)

### Highlights & Features
* **Turnkey Composite GitHub Action (`action.yml`)**: Added turnkey composite GitHub Action supporting `pre-commit`, `sanity`, and `setup` execution modes with automated uv, Python, and pre-commit caching across CI pipelines.
* **Modular Pre-Commit Hooks Menu (`.pre-commit-hooks.yaml`)**: Exposed standalone, reusable pre-commit hooks including `hexaqual-sanity`, `hexaqual-architecture`, `hexaqual-test-parity`, `hexaqual-statements`, `hexaqual-linter`, `hexaqual-extras`, `hexaqual-usage-docs`, and `hexaqual-docs-links`.
* **Documentation Link Integrity Scanner (`hexaqual docs links`)**: Added relative path, cross-file reference, and anchor integrity validation across Markdown documentation trees with table, JSON, and Markdown presentation adapters.
* **Standardized CLI Options & Pipe Detection (`hexaqual.cli.options`)**: Centralized `OutputFormat` enum, `format_option()` factory, and `resolve_format()` with automatic terminal TTY vs pipeline redirection detection across CLI diagnostic commands.
* **Hexaflow v0.3.0 Engine Upgrade**: Upgraded core workflow orchestrator dependency to `hexaflow>=0.3.0`.

## v0.3.0 (2026-09-14)

### Highlights & Features
* **Hexaflow v0.2.0 Integration & Dynamic CLI Binder Dogfooding**: Upgraded to `hexaflow>=0.2.0`, dogfooding `WorkflowCliBinder` to introspect workflow DAGs and dynamically bind CLI options (`--skip-ruff`, `--skip-ty`, `--skip-parity`, `--skip-statements`, `--skip-deptry`, `--skip-complexity`, `--skip-tests`) with `TriggerRule.ALL_SUCCESS_OR_SKIPPED` skip propagation across `hexaqual check` and `hexaqual sanity`.
* **Architecture Test Parity (`hexaqual parity architecture`)**: Introduced `check_architecture_test_parity` and the `hexaqual parity architecture` command to ensure that packages with internal hexagonal architectures maintain dedicated `test_hexagonal_boundaries.py` architectural test suites.
* **Colocated Dynamic Fuzz Harness Discovery**: Enhanced `hexaqual test fuzz` to dynamically discover and execute Atheris coverage-guided and OWASP security fuzz harnesses colocated within individual package test suites (`packages/*/tests/fuzz/test_fuzz_*.py`) alongside root harnesses.

## v0.2.2 (2026-09-14)

### Highlights & Features
* **Full Legacy Tool Subsumption**: Subsumed all 35 former `hexastack-tools` entrypoint scripts into first-class native `hexaqual` CLI commands across 8 sub-apps (`test`, `mutate`, `deps`, `imports`, `parity`, `statements`, `release`, `gh`, `docs`, `refactor`). All operations dispatch directly through the internal CQRS bus with zero legacy script dependencies.
* **Coverage-Guided & Adversarial Fuzzing (`hexaqual test fuzz`)**: Integrated Atheris coverage-guided and OWASP security fuzzing directly into the CLI via `FuzzRunCommand` with multi-format presentation (rich table, json, markdown).
* **Inline Snapshot Management (`hexaqual test snapshot`)**: Added native commands to review, create, and fix `inline-snapshot` assertions across single-process test runs via `UpdateInlineSnapshotsCommand`.
* **Architectural Boundary Testing (`hexaqual test archon`)**: Added automated `pytest-archon` test generation across packages via `GenerateArchonTestsCommand`.
* **Automated Refactoring & Alphabetization (`hexaqual refactor`)**: Introduced `refactor` sub-application powered by Rope (`rename`, `extract`, `move`, `run`) and native AST code symbol alphabetization (`hexaqual refactor alphabetize`).
* **CodeQL SAST Scanning (`hexaqual gh codeql`)**: Wired GitHub CodeQL static analysis scanning into the `gh` sub-application via `ScanCodeQlCommand`.
* **Medium Article Publishing (`hexaqual docs publish`)**: Added automated Markdown article publishing to Medium via `PublishMediumArticlesCommand`.
* **Cognitive Complexity Inspection (`hexaqual complexity`)**: Added direct command to audit functions and methods exceeding cognitive complexity limits ($\le 25$) via `complexipy`.
* **Documentation & Catalog Refresh**: Regenerated full unrolled CLI tree in `USAGE.md`, updated `README.md` Command Overview table, and refined architectural layout in `docs/ARCHITECTURE.md`.

## v0.2.1 (2026-09-13)

### Highlights & Features
* **Deptry Dependency Auditing Integration**: Integrated `deptry` as a first-class check in the `hexaqual sanity` DAG pipeline, verifying that all imports across production packages are cleanly declared in `pyproject.toml`.
* **Dependency Management Commands (`hexaqual deps`)**: Added dedicated `deps` sub-app with `hexaqual deps audit`, `hexaqual deps deptry`, and `hexaqual deps graph` (architecture dependency graphs via `pydeps`).
* **Granular Sanity Check Skipping**: Added CLI options to selectively skip specific checks during sanity verification (`--skip-tests`, `--skip-lint`, `--skip-types`, `--skip-complexity`, `--skip-statements`, `--skip-parity`, `--skip-deptry`).
* **CI Pipeline Gate Fortification**: Updated GitHub Actions release workflow to enforce pre-commit quality gate and unit test suite completion on tagged commits before triggering PyPI publishing.

## v0.2.0 (2026-09-13)

### Highlights & Features
* **Standalone Quality & Governance Engine**: Formal extraction of Hexastack's developer tooling into the standalone `hexaqual` package (`hexaqual[all]>=0.2.0`).
* **Modular Hexagonal Architecture & CQRS Bus**: Built around an in-process synchronous CQRS bus (`create_governance_bus`), domain models, and decoupled presentation/runner ports.
* **Unified Multi-Stage Sanity Check (`hexaqual check` / `sanity`)**: Declarative sanity pipeline orchestrating Ruff linting/formatting, Ty static typing, Complexipy cognitive complexity, AST-level `__all__` casefold sorting, and 1:1 unit test parity verification.
* **Automated Public API Surface Integrity (`hexaqual statements`)**: AST visitor and transformer that validates and automatically formats `__all__` exports with strict casefold ordering and deduplication.
* **1:1 Test Parity & Optional Extras Auditing (`hexaqual parity`)**: Instant verification of source-to-test file symmetry and audit of subpackage optional extras forwarding into umbrella distributions.
* **Mutation Testing Runner & Inspector (`hexaqual mutate`)**: Scoped package mutation testing with cache purging (`--reset`), summary triage, and test coverage correlation via `mutmut`.
* **Selective Impact-Driven Test Runner (`hexaqual test`)**: Workspace pytest runner supporting affected target resolution from git diffs (`-A`), property test targeting (`-P`), boundary assertion audits, and redundancy analysis.
* **GitHub PR & Repo Governance Diagnostics (`hexaqual gh`)**: Interactive pull request dashboard with live polling (`--watch`), check run triage, repository visibility auditing, and security advisories.
* **Smart PyPI Release Tooling (`hexaqual release`)**: Reproducible wheel build verification, metadata validation, and idempotent publishing with duplicate version skipping.
* **Automated CLI Documentation (`hexaqual docs usage`)**: Introspective command tree unrolling and automated `USAGE.md` catalog synchronization.
