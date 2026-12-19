# Architectural Decision Records (ADRs) & Infrastructure Invariants

> **Scope**: Authoritative historical log of foundational architectural decisions, structural constraints, and quality invariants governing **Hexaqual** and its developer governance toolchain.
>
> This document captures **why** specific paradigms were chosen, **what was rejected**, and the **machine gates** that physically prevent architectural drift. It serves as persistent memory across release cycles and AI pair-programming sessions.

---

## Decision Index

| ADR ID | Title | Date / Milestone | Status | Key Invariant |
|---|---|---|---|---|
| [**ADR-001**](#adr-001-pure-hexagonal-layer-isolation-zero-io-domain-logic) | Pure Hexagonal Layer Isolation & Zero-I/O Domain Logic | 2026-08-25 (`v0.1.0`) | **Accepted** | `domain/` has 0 external dependencies and 0 disk I/O; enforced via `import-linter`. |
| [**ADR-002**](#adr-002-dynamic-multi-format-presenter-decoupling-rich-json-markdown) | Dynamic Multi-Format Presenter Decoupling (Rich, JSON, Markdown) | 2026-09-01 (`v0.2.0`) | **Accepted** | Core analyzers return pure domain reports; formatters decoupled into dedicated presenter ports. |
| [**ADR-003**](#adr-003-hexaflow-dag-orchestration-for-multi-stage-quality-pipelines) | Hexaflow DAG Orchestration for Multi-Stage Quality Pipelines | 2026-09-10 (`v0.2.5`) | **Accepted** | Complex multi-stage checks (`sanity`, `release`) orchestrated via acyclic dependency graphs. |
| [**ADR-004**](#adr-004-anti-fake-pass-exercise-gates-boundary-mutation-auditing) | Anti-Fake-Pass Exercise Gates & Boundary Mutation Auditing | 2026-10-18 (`v0.9.1`) | **Accepted** | Zero test collection is a fatal failure; mutation testing audits assertion efficacy. |
| [**ADR-005**](#adr-005-anti-drift-prose-linting-zero-token-knowledge-graph-guardrails) | Anti-Drift Prose Linting & Zero-Token Knowledge Graph Guardrails | 2026-10-19 (`v0.9.1`) | **Accepted** | Documentation metrics must match code truth via `hexaqual docs drift`; graphify tracks AST. |
| [**ADR-006**](#adr-006-microbenchmarking-framework-overhead-regression-governance) | Microbenchmarking & Framework Overhead Regression Governance | 2026-10-19 (`v0.9.4`) | **Accepted** | Microbenchmarks execute with zero coverage overhead; skipped during normal runs; smoke mode in PRs. |
| [**ADR-007**](#adr-007-auto-detecting-polyglot-iac-quality-misconfiguration-gates) | Auto-Detecting Polyglot IaC Quality & Misconfiguration Gates | 2026-11-26 (`v0.13.0`) | **Accepted** | Zero-I/O domain IaC models; graceful skip on missing assets/optional binaries unless `--strict`; offline `tofu validate`. |
| [**ADR-008**](#adr-008-modularity-ceiling-800-lines-ast-domainports-any-free-gate) | Modularity Ceiling (`<= 800` Lines) & AST `domain`/`ports` `Any`-Free Gate | 2026-12-18 (`v0.15.0`) | **Accepted** | `hexaqual-modularity.md` (`<= 800` lines) and `hexaqual statements check-any` / `hexaqual-domain-any` disallow bare `Any` in `domain/` and `ports/`. |
| [**ADR-009**](#adr-009-cloud-security-posture-scanning-via-prowler-ocsf) | Cloud Security Posture Scanning via Prowler & OCSF | 2026-12-18 (`v0.15.0`) | **Accepted** | `hexaqual iac posture` and reusable `prowler_posture.yml` parse OCSF JSON findings through hexagonal IaC ports. |

---

### ADR-001: Pure Hexagonal Layer Isolation & Zero-I/O Domain Logic

- **Date & Milestone**: 2026-08-25 (`v0.1.0`)
- **Status**: Accepted
- **Context & Problem Statement**:
  Quality assurance, linter runners, and AST-parsing tools frequently mix terminal output formatting, subprocess invocations, and filesystem traversal directly into core analysis logic. This results in brittle, untestable tools where testing an analysis check requires spinning up mock directories and inspecting stdout strings.
- **Decision**:
  Enforce strict 4-tier Hexagonal layer boundaries:
  - `domain/`: Pure business models, data objects, and logic with **0** external framework dependencies and **0** disk/subprocess I/O.
  - `ports/`: Pure abstract base interfaces (`abc.ABC`) defining analyzers, runners, publishers, and presenters.
  - `adapters/`: Concrete technological implementations (AST parsing, Git interactions, Rich formatting, PyPI HTTP client, pytest/ruff runners).
  - `infra/`: Dispatchers, bootstrap orchestration, and handler registries.
  - `cli/`: Typer command dispatchers that parse arguments and invoke application handlers.
- **The Invariant ("The Why")**:
  Domain models must remain completely decoupled from how code is parsed, how git commits are retrieved, and how results are styled in terminal emulators.
- **Alternatives Considered & Rejected**:
  - *Direct CLI-to-subprocess execution*: Putting `subprocess.run(["ruff", ...])` directly in Typer functions. Rejected because it precludes reusability, programmatic testing, and multi-format outputs.
- **Enforcement Mechanism**:
  - Enforced by `[tool.importlinter]` via `uv run hexaqual deps linter`.
  - Directional dependency checks verified by pre-commit hooks.

---

### ADR-002: Dynamic Multi-Format Presenter Decoupling (Rich, JSON, Markdown)

- **Date & Milestone**: 2026-09-01 (`v0.2.0`)
- **Status**: Accepted
- **Context & Problem Statement**:
  Developers working locally require interactive, beautifully formatted terminal tables with color and icons (via Rich), whereas CI runners and autonomous agents require structured JSON or Markdown summaries for pull request comments and automated triage. Hardcoding Rich tables in analysis routines prevents machine consumption.
- **Decision**:
  Decouple all presentation logic into dedicated Presenter ports (`GeneratorPresenterPort`, `GovernancePresenterPort`, etc.). Analysis commands return structured domain reports (`DocDriftReport`, `GateInventoryReport`, `SanityCheckReport`). Presenter adapters format these reports into Rich tables, JSON payloads, or Markdown tables based on user-supplied flags (`-f / --format`).
- **The Invariant ("The Why")**:
  Core analysis engines never emit ANSI escape codes or print directly; they return structured domain reports consumed by dedicated presenters.
- **Alternatives Considered & Rejected**:
  - *Regex scraping CLI stdout for JSON*: Rejected due to high fragility and terminal encoding corruption.
- **Enforcement Mechanism**:
  - 1:1 unit test parity for all presenters across Rich, JSON, and Markdown.

---

### ADR-003: Hexaflow DAG Orchestration for Multi-Stage Quality Pipelines

- **Date & Milestone**: 2026-09-10 (`v0.2.5`)
- **Status**: Accepted
- **Context & Problem Statement**:
  End-to-end quality checks (`hexaqual sanity`, pre-commit gates, and release verifications) require orchestrating multiple independent tools (Ruff, Ty, complexipy, statement sorter, test parity, and pytest). Sequential imperative scripts become unwieldy, difficult to time, and incapable of structured failure handling.
- **Decision**:
  Compose multi-stage pipelines as directed acyclic graphs (DAGs) using `hexaflow>=0.4.0`. Each check or task is a distinct step in the DAG with explicit input/output contracts.
- **The Invariant ("The Why")**:
  Complex quality workflows must be declaratively modeled, observable, and independently introspectable without procedural script spaghetti.
- **Alternatives Considered & Rejected**:
  - *Ad-hoc bash scripts or procedural Python functions*: Rejected due to lack of standard telemetry, dependency visualization, and structured compensation handling.
- **Enforcement Mechanism**:
  - `tests/integration/test_cli_sanity.py` and Hexaflow step validation suites.

---

### ADR-004: Anti-Fake-Pass Exercise Gates & Boundary Mutation Auditing

- **Date & Milestone**: 2026-10-18 (`v0.9.1`)
- **Status**: Accepted
- **Context & Problem Statement**:
  Test runners frequently succeed erroneously when a filter or path mistake causes pytest to collect zero tests, returning exit code 5. In CI pipelines, this results in a green checkmark despite zero tests executing. Furthermore, unit tests often achieve 100% line coverage while containing zero meaningful assertions ("fake pass").
- **Decision**:
  Enforce two strict exercise gates:
  1. `hexaqual test run` treats pytest exit code 5 (0 tests collected) as an immediate fatal error unless `--allow-empty` is explicitly passed.
  2. `hexaqual mutate run` executes mutation testing (via `pytest-gremlins` and `mutmut`) to audit whether test suites actively assert boundary conditions and reject mutants.
- **The Invariant ("The Why")**:
  A test suite that runs zero tests or fails to kill boundary mutants must not pass CI. Line coverage alone is insufficient; assertion efficacy is mandatory.
- **Alternatives Considered & Rejected**:
  - *Ignoring pytest exit code 5*: Rejected because silent test skips have repeatedly allowed critical regressions to slip into production.
- **Enforcement Mechanism**:
  - Pytest runner interceptor in `hexaqual.adapters.code_analysis.pytest_runner`.
  - Mutation test auditing via `hexaqual mutate inspect`.

---

### ADR-005: Anti-Drift Prose Linting & Zero-Token Knowledge Graph Guardrails

- **Date & Milestone**: 2026-10-19 (`v0.9.1`)
- **Status**: Accepted
- **Context & Problem Statement**:
  As repositories scale and undergo frequent refactorings, documentation inevitably lies. Version badges lag behind `pyproject.toml`, cited subpackage inventories become stale, and dead file links accumulate. In AI-assisted workflows, hallucinated documentation causes severe context amnesia and agent drift.
- **Decision**:
  Implement automated documentation verification and knowledge graph synchronization:
  1. `hexaqual docs drift`: Performs AST-level deterministic scanning across all repository markdown files to verify that version badges, package counts, and file references match source manifests.
  2. `graphify`: Maintains a persistent AST knowledge graph (`graphify-out/`) updated with 0 LLM token cost on each code change to preserve ground-truth topological call paths.
- **The Invariant ("The Why")**:
  Documentation is code. If documentation asserts a package count, version badge, or architecture invariant that contradicts the codebase, the build must fail.
- **Alternatives Considered & Rejected**:
  - *Manual markdown review*: Rejected as completely ineffective across fast-moving multi-package codebases.
- **Enforcement Mechanism**:
  - `uv run hexaqual docs drift` CLI verification gate and unit tests in `tests/`.
  - Pre-push hook verification and gate inventory audit.

---

### ADR-006: Microbenchmarking & Framework Overhead Regression Governance

- **Date & Milestone**: 2026-10-19 (`v0.9.4`)
- **Status**: Accepted
- **Context & Problem Statement**:
  Hexagonal frameworks and clean architectural layers introduce structural indirection (ports, adapters, dispatchers, command buses, middleware pipelines). Without rigorous, automated performance regression tracking, internal framework latency (e.g., bus dispatch, dependency injection resolution, caching adapters) can degrade silently over time. Conversely, running microbenchmarks under test coverage tools or on noisy shared CI virtualization instances yields skewed results and false alerts.
- **Decision**:
  Adopt `pytest-benchmark` as a first-class quality governance tier orchestrated via `hexaqual test bench`:
  1. **Zero Coverage Instrumentation Overhead**: Whenever benchmarks are executed via `hexaqual test bench` or `--bench`, coverage tracking is explicitly deactivated (`--no-cov`). Running benchmarks under coverage AST tracing introduces 2x–5x latency penalties that invalidate microsecond measurements.
  2. **Isolated Execution Tier**: Standard test runs (`hexaqual test run`) automatically supply `--benchmark-skip` when `pytest-benchmark` is present, ensuring microbenchmarks do not bloat unit test cycles.
  3. **Dual Execution Modes**:
     - *Local & Dedicated Perf Validation*: Full calibrated execution with `--save <baseline>` and `--compare` to verify performance improvements or regressions before release.
     - *PR Verification*: A fast `--smoke` mode (`--benchmark-disable`) that executes each benchmark harness exactly once to verify syntactic, typing, and functional validity without asserting wall-clock thresholds on noisy virtualization runners.
- **The Invariant ("The Why")**:
  Architectural indirection must not carry invisible latency penalties. Performance benchmarks must be reproducible, completely unburdened by coverage instrumentation, and immune to noisy-neighbor CI false alarms.
- **Alternatives Considered & Rejected**:
  - *Ad-hoc time.perf_counter() scripts*: Rejected because they lack statistical confidence intervals, outlier detection, and standard CLI reporting.
  - *Asserting strict wall-clock limits in standard GitHub Actions PR checks*: Rejected due to high virtualization jitter causing intermittent flakiness.
- **Enforcement Mechanism**:
  - `hexaqual test bench` CLI entrypoint with `--no-cov` enforcement.
  - Optional extras grouping `bench = ["pytest-benchmark>=5.1.0"]` and `hexaqual[all]`.

---

### ADR-007: Auto-Detecting Polyglot IaC Quality & Misconfiguration Gates

- **Date & Milestone**: 2026-11-26 (`v0.13.0`)
- **Status**: Accepted
- **Context & Problem Statement**:
  Ecosystem repositories (such as `hexaqueue` and `hexastack`) maintain production OpenTofu/Terraform modules, Dockerfiles, and shell bootstrap templates alongside Python packages. Structural linters (`tofu fmt`, `tofu validate`, `tflint`, `hadolint`, `shellcheck`) and security/compliance scanners (`trivy config`, `checkov`) detect orthogonal failure modes, yet pure Python repositories should not fail when no IaC assets exist or when optional Go/Haskell/Rust binaries are absent locally.
- **Decision**:
  Introduce `hexaqual iac` (`check`, `discover`, `fmt`), optional `hexaqual sanity --iac`, and the `hexaqual-iac` pre-commit hook behind strict hexagonal boundaries:
  1. **Zero-I/O Domain Models**: `hexaqual.domain.iac` defines pure immutable reports, commands, and severity normalization (`normalize_severity`) with zero filesystem or subprocess dependencies.
  2. **Auto-Detection with Graceful Skip**: Asset discovery skips build/VCS/venv directories; tools cleanly emit `SKIP` when matching assets or optional external binaries are absent unless `--strict` is requested.
  3. **Offline-Safe OpenTofu Validation**: `tofu validate -json` inspects pre-initialized `.terraform` directories without contacting remote state backends, requiring an explicit `--init` flag to run `tofu init -backend=false`.
  4. **Complementary Structural + Security Coverage**: Runs formatting/linting alongside misconfiguration scanning (`trivy config` and `checkov`) and surfaces normalized findings through Rich, JSON, and Markdown presenters per ADR-002.
- **The Invariant ("The Why")**:
  Infrastructure code receives the same automated formatting, validation, and policy rigor as Python code without imposing mandatory binary bloat or failing pure-Python repositories.
- **Alternatives Considered & Rejected**:
  - *Ad-hoc per-repo bash hooks*: Rejected due to inconsistent exclusion rules, missing JSON/Markdown reporting, and duplicated logic across `hexa-*` repos.
  - *Bundling external Go/Haskell binaries inside Python wheels*: Rejected due to cross-platform wheel bloat and licensing complexity; external tools are discovered dynamically on `PATH`.
- **Enforcement Mechanism**:
  - `uv run hexaqual iac check` / `hexaqual-iac` pre-commit hook and 1:1 mirrored unit/integration suites across `domain/iac.py`, `ports/iac.py`, `adapters/runners/iac_runner.py`, `adapters/presenters/iac.py`, `infra/handlers/iac.py`, and `cli/iac.py`.

---

### ADR-008: Modularity Ceiling (`<= 800` Lines) & AST `domain`/`ports` `Any`-Free Gate

- **Date & Milestone**: 2026-12-18 (`v0.14.4`–`v0.15.0`, PRs #93, #100, #101)
- **Status**: Accepted
- **Context & Problem Statement**:
  Oversized modules (>800 lines) degrade maintainability and bloat AI context windows, while bare `Any` annotations in `domain/` and `ports/` weaken static type safety at architectural boundaries.
- **Decision**:
  Codify a `<= 800`-line module ceiling in `hexaqual-modularity.md` and introduce a deterministic AST gate (`uv run hexaqual statements check-any` and the `hexaqual-domain-any` pre-commit hook) that rejects bare `Any` annotations in `domain/` and `ports/` modules.
- **The Invariant ("The Why")**:
  Core domain and port contracts must remain strictly typed without `Any` escape hatches, and production modules must stay modular and reviewable.
- **Alternatives Considered & Rejected**:
  - *Prose-only typing reminders*: Rejected because AI assistants and contributors introduce `Any` silently unless blocked by a deterministic AST gate.
- **Enforcement Mechanism**:
  - `uv run hexaqual statements check-any` and `hexaqual-domain-any` pre-commit hook.

---

### ADR-009: Cloud Security Posture Scanning via Prowler & OCSF

- **Date & Milestone**: 2026-12-18 (`v0.15.0`, PR #102)
- **Status**: Accepted
- **Context & Problem Statement**:
  Static IaC checks (`tofu validate`, `trivy`, `checkov`) inspect templates before deployment, but live cloud accounts (OCI/AWS/GCP) also require periodic posture auditing for IAM, network, and storage drift.
- **Decision**:
  Add `hexaqual iac posture` backed by a Prowler runner, OCSF JSON parser, and reusable `.github/workflows/prowler_posture.yml` workflow, following the zero-I/O domain model and graceful-skip conventions of ADR-007.
- **The Invariant ("The Why")**:
  Live cloud posture findings are normalized into the same hexagonal `domain.iac` / presenter pipeline as static IaC scans without coupling domain logic to Prowler's CLI or OCSF schema.
- **Alternatives Considered & Rejected**:
  - *Ad-hoc Prowler shell scripts per repository*: Rejected due to duplicated OCSF parsing and inconsistent severity normalization.
- **Enforcement Mechanism**:
  - `uv run hexaqual iac posture`, reusable `prowler_posture.yml`, and mirrored unit tests for the OCSF parser and Prowler runner.
