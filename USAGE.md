# Hexaqual Quality Suite & CLI Catalog (`hexaqual`)

> Canonical developer command reference and CLI catalog automatically generated from the complete command hierarchy.

---

## 🏛️ Dogfooding Hexagonal Architecture

`hexaqual` is built strictly according to Hexagonal Architecture design principles:
- **`domain/`**: Pure data contracts (`PrSummary`, `CheckRunFinding`, `ReviewThread`, `OutputFormat`).
- **`ports/`**: Clean interface contracts (`GitHubApiPort`, `GovernancePresenterPort`, `ToolRunnerPort`, `PyPiClientPort`).
- **`adapters/`**: Pluggable presenters (`rich`, `json`, `plain`), subcommands, and runners.
- **`cli/`**: Unified Typer CLI driving adapter (`hexaqual`).
- **`infra/`**: Command dispatchers, handlers, and execution orchestration.
- **`utils/`**: Workspace discovery, AST parsing, and package graph resolvers.

---

## ⚙️ Output Presentation Formats

All inspection commands support `--format / -f`:
- **`auto` (default)**: Automatically outputs interactive ANSI tables/panels when attached to a terminal TTY, and switches to clean, tab-delimited plain text (`TSV`) when standard output is piped into Unix filters (`grep`, `awk`, `cut`, `xargs`, etc.).
- **`rich`**: Interactive Rich tables and color-coded status badges.
- **`json`**: Structured JSON for automation, CI scripts, and AI agents.
- **`plain`**: Machine-readable TSV stream.

---

## 🚀 Unified Root Entrypoint (`hexaqual`)

```text
Usage: hexaqual [OPTIONS] COMMAND [ARGS]...

 Hexaqual - Universal Python Quality, Governance, and Release Engineering
 Suite.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --install-completion        <bool>  Install completion for the current       │
│                                     shell.                                   │
│ --show-completion           <bool>  Show completion for the current shell,   │
│                                     to copy it or customize the              │
│                                     installation.                            │
│ --help                      <bool>  Show this message and exit.              │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ check       Execute the sanity check pipeline.                               │
│ sanity      Execute the sanity check pipeline (alias for 'check').           │
│ complexity  Audit cognitive complexity using complexipy.                     │
│ version     Display the current Hexaqual version.                            │
│ agents      Manage, synchronize, and verify universal .agents guardrails.    │
│ statements  Audit and format __all__ statements.                             │
│ parity      Audit test symmetry and optional extras parity.                  │
│ test        Test execution, coverage audits, and architecture verification.  │
│ deps        Audit dependencies, generate import diagrams, and check          │
│             architectural boundaries.                                        │
│ mutate      Mutation testing execution and surviving mutant inspection.      │
│ openssf     OpenSSF Best Practices badge auditing and proposal generation.   │
│ release     Distribution package building, validation, and PyPI publishing.  │
│ gh          GitHub repository, PR, and security examination.                 │
│ docs        Documentation generation and verification.                       │
│ refactor    AST symbol alphabetization and Python code refactoring.          │
│ hooks       Manage, install, and verify Git lifecycle hooks and commit       │
│             message standards.                                               │
│ iac         Auto-detecting IaC linting, formatting, and misconfiguration     │
│             scanning.                                                        │
│ workflows   Validate GitHub Actions workflows and composite actions.         │
╰──────────────────────────────────────────────────────────────────────────────╯
```

---

## 🛠️ Complete Subcommand Tree Reference

### `hexaqual agents`

```text
Usage: hexaqual agents [OPTIONS] COMMAND [ARGS]...

 Manage, synchronize, and verify universal .agents guardrails.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ sync   Synchronize universal rules, workflows, and skills to target          │
│        repository.                                                           │
│ check  Check whether managed .agents assets in target repository match       │
│        hexaqual.                                                             │
│ list   List all universal agent rules, workflows, and skills bundled in      │
│        hexaqual.                                                             │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual agents check`

```text
Usage: hexaqual agents check [OPTIONS]

 Check whether managed .agents assets in target repository match hexaqual.

 Args:
     target: Optional path to the repository root or .agents directory.
     format_type: Output presentation format.

 Raises:
     typer.Exit: If drift or missing assets are detected (exit code 1).

 Notes/Architectural Intent:
     Deterministic pre-commit and CI verification gate.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --target       -t                      <path>  Target repository root or     │
│                                                .agents directory.            │
│ --format       -f                      <str>   Output format (table, json,   │
│                                                markdown).                    │
│                                                [default: table]              │
│ --sync-labels      --no-sync-labels    <bool>  Also provision standard ci:*  │
│                                                GitHub labels when online and │
│                                                authenticated.                │
│                                                [default: sync-labels]        │
│ --help                                 <bool>  Show this message and exit.   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual agents list`

```text
Usage: hexaqual agents list [OPTIONS]

 List all universal agent rules, workflows, and skills bundled in hexaqual.

 Args:
     format_type: Output presentation format.

 Raises:
     typer.Exit: If catalog rendering fails.

 Notes/Architectural Intent:
     Informational inspection command for developers and AI agents.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format       -f                      <str>   Output format (table, json,   │
│                                                markdown).                    │
│                                                [default: table]              │
│ --sync-labels      --no-sync-labels    <bool>  Also provision standard ci:*  │
│                                                GitHub labels when online and │
│                                                authenticated.                │
│                                                [default: sync-labels]        │
│ --help                                 <bool>  Show this message and exit.   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual agents sync`

```text
Usage: hexaqual agents sync [OPTIONS]

 Synchronize universal rules, workflows, and skills to target repository.

 Args:
     target: Optional path to the repository root or .agents directory.
     dry_run: Whether to simulate changes without writing to disk.
     format_type: Output presentation format.

 Raises:
     typer.Exit: If synchronization fails.

 Notes/Architectural Intent:
     Overwrites managed assets (prefixed with hexaqual-) while strictly
 preserving
     unmanaged local repository rules and workflows (e.g. hexaqueue-*,
 hexaflow-*).

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --target       -t                      <path>  Target repository root or     │
│                                                .agents directory.            │
│ --dry-run                              <bool>  Simulate synchronization      │
│                                                without writing files to      │
│                                                disk.                         │
│ --format       -f                      <str>   Output format (table, json,   │
│                                                markdown).                    │
│                                                [default: table]              │
│ --sync-labels      --no-sync-labels    <bool>  Also provision standard ci:*  │
│                                                GitHub labels when online and │
│                                                authenticated.                │
│                                                [default: sync-labels]        │
│ --help                                 <bool>  Show this message and exit.   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual architectural`

```text
Usage: hexaqual [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'architectural'.                                             │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual check`

```text
Usage: hexaqual check [OPTIONS] [files]...

 Execute the sanity check pipeline.

 Args:
     packages: Optional sequence of package names to audit.
     examples: Optional sequence of example project names to audit.
     all_targets: Whether to audit all packages unconditionally.
     fix: Whether to auto-apply formatting and lint fixes.
     skip: Optional list of explicit step names to skip.
     numprocesses: Concurrency width ('auto' for cores - 2, or 1..num_cores).
     sequential: Whether to execute checks sequentially (equivalent to -n 1).
     max_complexity: Cognitive complexity ceiling.
     audit_gates: Whether to audit repository quality gates inventory.
     include_iac: Whether to include auto-detecting IaC linting and
 misconfiguration scanning.
     format_type: Output presentation format.
     skip_steps: Step names dynamically skipped via CLI flags.
     files: Optional explicit file or directory targets.

 Raises:
     typer.Exit: If any sanity checks fail.

 Notes/Architectural Intent:
     Primary entrypoint for local pre-commit verification and CI pipelines.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Specific files or directories to verify.        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package                   -p       <list[str]>  Target package(s).         │
│ --example                   -e       <list[str]>  Target example(s).         │
│ --all                       -a       <bool>       Run across all packages.   │
│ --fix                                <bool>       Automatically apply        │
│                                                   autofixes.                 │
│ --skip                               <list[str]>  Specific pipeline step(s)  │
│                                                   to skip (repeatable).      │
│ --numprocesses,--parallel…  -n       <str>        Concurrency width ('auto'  │
│                                                   for cores - 2, or          │
│                                                   1..num_cores).             │
│                                                   [default: auto]            │
│ --sequential                         <bool>       Execute checks             │
│                                                   sequentially (equivalent   │
│                                                   to -n 1).                  │
│ --max-complexity            -mx      <int>        Cognitive complexity       │
│                                                   ceiling.                   │
│                                                   [default: 25]              │
│ --audit-gates                        <bool>       Audit repository quality   │
│                                                   gates inventory.           │
│ --iac                                <bool>       Include auto-detecting IaC │
│                                                   linting and                │
│                                                   misconfiguration scanning. │
│ --format                    -f       <str>        Output format (table,      │
│                                                   json, markdown).           │
│                                                   [default: table]           │
│ --skip-lint,--skip-ruff              <bool>       Skip execution of the      │
│                                                   'lint' workflow step.      │
│ --skip-all-statements,--s…           <bool>       Skip execution of the      │
│                                                   'all_statements' workflow  │
│                                                   step.                      │
│ --skip-test-parity,--skip…           <bool>       Skip execution of the      │
│                                                   'test_parity' workflow     │
│                                                   step.                      │
│ --skip-diagrams                      <bool>       Skip execution of the      │
│                                                   'diagrams' workflow step.  │
│ --skip-typecheck,--skip-ty           <bool>       Skip execution of the      │
│                                                   'typecheck' workflow step. │
│ --skip-complexity                    <bool>       Skip execution of the      │
│                                                   'complexity' workflow      │
│                                                   step.                      │
│ --skip-deptry                        <bool>       Skip execution of the      │
│                                                   'deptry' workflow step.    │
│ --skip-pytest,--skip-tests           <bool>       Skip execution of the      │
│                                                   'pytest' workflow step.    │
│ --help                               <bool>       Show this message and      │
│                                                   exit.                      │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual complexity`

```text
Usage: hexaqual complexity [OPTIONS] [files]...

 Audit cognitive complexity using complexipy.

 Args:
     max_complexity: Maximum allowed cognitive complexity score.
     packages: Target packages to check.
     files: Target files or directories.

 Raises:
     typer.Exit: If complexity violations are detected.

 Notes/Architectural Intent:
     Driving adapter invoking ToolRunnerPort.run_complexipy across targets.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Target file(s) or directories.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --max-complexity  -mx      <int>        Maximum cognitive complexity         │
│                                         ceiling.                             │
│                                         [default: 25]                        │
│ --package         -p       <list[str]>  Target package(s).                   │
│ --help                     <bool>       Show this message and exit.          │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual deps`

```text
Usage: hexaqual deps [OPTIONS] COMMAND [ARGS]...

 Audit dependencies, generate import diagrams, and check architectural
 boundaries.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ audit            Execute unified audit across dependencies, optional extras, │
│                  and tools.                                                  │
│ pydeps           Generate or verify architecture dependency diagrams using   │
│                  pydeps.                                                     │
│ linter           Evaluate hexagonal architecture contract boundaries using   │
│                  import-linter.                                              │
│ linter-generate  Generate default hexagonal  contracts in pyproject.toml     │
│                  files.                                                      │
│ deptry           Run deptry dependency analysis across workspace packages.   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual deps and`

```text
Usage: hexaqual deps [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual deps --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'and'.                                                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual deps audit`

```text
Usage: hexaqual deps audit [OPTIONS]

 Execute unified audit across dependencies, optional extras, and tools.

 Args:
     diagrams: Whether to regenerate Pydeps SVGs and Mermaid diagrams.
     deptry_only: Whether to restrict execution to deptry source import audits.
     extras_only: Whether to restrict execution to extras parity validation.
     format_type: Output presentation format.

 Raises:
     typer.Exit: If dependency or extras auditing detects violations.

 Notes/Architectural Intent:
     Dispatches RunUnifiedDepsAuditCommand across the governance bus.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --diagrams             <bool>  Regenerate all Pydeps SVG import graphs and   │
│                                Mermaid diagrams.                             │
│ --deptry-only          <bool>  Only run deptry source import audits.         │
│ --extras-only          <bool>  Only run optional extras parity checks.       │
│ --format       -f      <str>   Output representation format (table, json,    │
│                                markdown).                                    │
│                                [default: table]                              │
│ --help                 <bool>  Show this message and exit.                   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual deps deptry`

```text
Usage: hexaqual deps deptry [OPTIONS]

 Run deptry dependency analysis across workspace packages.

 Args:
     format_type: Output presentation format.

 Raises:
     typer.Exit: If unused or missing dependencies are detected.

 Notes/Architectural Intent:
     Driving adapter dispatching RunDeptryAuditCommand across all workspace
 packages.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output presentation format (table, json,           │
│                           markdown).                                         │
│                           [default: table]                                   │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual deps linter`

```text
Usage: hexaqual deps linter [OPTIONS] [files]...

 Evaluate hexagonal architecture contract boundaries using import-linter.

 Args:
     packages: Optional sequence of package names to check.
     all_packages: Whether to verify all workspace packages.
     format_type: Output presentation format.
     files: Optional sequence of file paths to determine affected packages.

 Raises:
     typer.Exit: If import boundary contracts are broken.

 Notes/Architectural Intent:
     Enforces clean hexagonal dependencies between domain, ports, adapters, and
 infra.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Optional changed files list.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <list[str]>  Target package(s).                           │
│ --all      -a      <bool>       Run across all packages unconditionally.     │
│ --format   -f      <str>        Output presentation format (table, json,     │
│                                 markdown).                                   │
│                                 [default: table]                             │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual deps linter-generate`

```text
Usage: hexaqual deps linter-generate [OPTIONS]

 Generate default hexagonal  contracts in pyproject.toml files.

 Args:
     packages: Optional sequence of packages for which to generate contracts.

 Notes/Architectural Intent:
     Generates standard forbidden-contract configurations forbidding adapters
 from
     importing infra, ports from importing adapters/infra, and domain from
 importing any layer.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <list[str]>  Target package(s).                           │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual deps pydeps`

```text
Usage: hexaqual deps pydeps [OPTIONS]

 Generate or verify architecture dependency diagrams using pydeps.

 Args:
     packages: Optional sequence of packages to graph.
     check_only: Whether to verify diagram freshness without modifying files.
     fix: Whether to regenerate architecture diagrams.
     format_type: Output presentation format.

 Raises:
     typer.Exit: If diagram generation or verification encounters errors.

 Notes/Architectural Intent:
     Ensures pydeps availability and dispatches GeneratePydepsCommand.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <list[str]>  Target package(s).                           │
│ --check            <bool>       Verify diagram freshness without modifying   │
│                                 files.                                       │
│ --fix              <bool>       Regenerate architecture diagrams.            │
│ --format   -f      <str>        Output presentation format (table, json,     │
│                                 markdown).                                   │
│                                 [default: table]                             │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual docs`

```text
Usage: hexaqual docs [OPTIONS] COMMAND [ARGS]...

 Documentation generation and verification.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ usage    Generate or verify USAGE.md documentation catalogs.                 │
│ links    Validate relative links and local anchors across documentation      │
│          trees.                                                              │
│ drift    Audit documentation prose for data drift against codebase schemas   │
│          and constants.                                                      │
│ publish  Syndicate or publish documentation articles to DEV.to / Medium.     │
│ audit    Run usage, links, and drift doc audits concurrently via a hexaflow  │
│          DAG.                                                                │
│ blog     Blog publishing and Medium syndication commands.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual docs and`

```text
Usage: hexaqual docs [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual docs --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'and'.                                                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual docs audit`

```text
Usage: hexaqual docs audit [OPTIONS]

 Run usage, links, and drift doc audits concurrently via a hexaflow DAG.

 Args:
     skip: Optional check names to exclude (``usage``, ``links``, ``drift``).
     root: Optional workspace root directory override.
     summary_file: Optional explicit path for Markdown step summary output.
     summary: Whether to emit Markdown summary when destination is configured.

 Raises:
     typer.Exit: With exit code 1 if any executed doc audit check fails.

 Notes/Architectural Intent:
     Fans out independent documentation audits concurrently in-process via
     ``hexaflow.Workflow`` (``StageExecutionMode.CONCURRENT_ALL`` +
     ``ExecutionPool.THREAD``) and reuses ``hooks_runner`` summary helpers
 (#151).

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --skip                            <list[str]>  Doc audit check(s) to skip:   │
│                                                usage, links, drift           │
│                                                (repeatable).                 │
│ --root                            <path>       Workspace root directory.     │
│ --summary-file                    <path>       Optional Markdown file path   │
│                                                to append results (defaults   │
│                                                to $GITHUB_STEP_SUMMARY).     │
│ --summary         --no-summary    <bool>       Append Markdown table to      │
│                                                --summary-file or             │
│                                                $GITHUB_STEP_SUMMARY when     │
│                                                set.                          │
│                                                [default: summary]            │
│ --help                            <bool>       Show this message and exit.   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual docs blog`

```text
Usage: hexaqual docs blog [OPTIONS] COMMAND [ARGS]...

 Blog publishing and Medium syndication commands.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ medium  Record canonical syndicated Medium URL for an article.               │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual docs drift`

```text
Usage: hexaqual docs drift [OPTIONS] [path]

 Audit documentation prose for data drift against codebase schemas and
 constants.

 Args:
     path: Path to markdown document or directory.
     fix: Whether to write repairs back to disk in-place.
     format_type: Output presentation format.
     root: Workspace root directory.

 Raises:
     typer.Exit: If un-remediated prose drift is detected.

 Notes/Architectural Intent:
     Driving adapter scanning documentation for version badge mismatches and
     monorepo package count drift ('The Lying Prose Linter').

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   path      <path>  Specific markdown document or directory to audit.        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --fix             <bool>  Automatically repair detected prose data drift.    │
│ --format  -f      <str>   Output presentation format (table, json, markdown, │
│                           auto).                                             │
│                           [default: table]                                   │
│ --root            <path>  Workspace root directory.                          │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual docs links`

```text
Usage: hexaqual docs links [OPTIONS]

 Validate relative links and local anchors across documentation trees.

 Args:
     path: Path to markdown document or directory.
     format_type: Output presentation format.
     root: Workspace root directory.

 Raises:
     typer.Exit: If broken links are detected.

 Notes/Architectural Intent:
     Driving adapter scanning markdown files for dead links and missing
 anchors.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --path    -p      <path>  Directory or markdown file to scan for broken      │
│                           links.                                             │
│ --format  -f      <str>   Output presentation format (table, json, markdown, │
│                           rich, auto).                                       │
│                           [default: table]                                   │
│ --root            <path>  Workspace root directory.                          │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual docs publish`

```text
Usage: hexaqual docs publish [OPTIONS] [slug]

 Syndicate or publish documentation articles to DEV.to / Medium.

 Args:
     slug: Article slug or path to process.
     manifest: Optional path to article markdown files.
     dry_run: Validate without network writes.
     publish: Publish live articles.
     all_drafts: Upload all unposted articles as drafts.
     status: Show status table.
     sync_links: Re-resolve cross-links across published articles.
     medium_url: Record syndicated Medium URL.
     api_key: DEV.to integration API key.
     format_type: Output presentation format.
     root: Workspace root directory.

 Raises:
     typer.Exit: If publication fails.

 Notes/Architectural Intent:
     Driving adapter dispatching PublishMediumArticlesCommand across the
 governance bus.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   slug      <str>  Article filename stem (e.g. 'ai-guardrails-manifesto') or │
│                    path.                                                     │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --manifest    -m      <path>  Path to articles manifest or directory.        │
│ --dry-run             <bool>  Validate without making live HTTP requests.    │
│ --publish             <bool>  Publish live articles (otherwise draft upload  │
│                               mode).                                         │
│ --all-drafts          <bool>  Upload all local articles without devto_id as  │
│                               drafts.                                        │
│ --status              <bool>  Show a status table of all articles and their  │
│                               publish state.                                 │
│ --sync-links          <bool>  Re-resolve and update cross-links on DEV.to    │
│                               across all published articles.                 │
│ --medium-url          <str>   Record the Medium URL for a slug after manual  │
│                               import.                                        │
│ --api-key             <str>   DEV.to API key (overrides DEVTO_API_KEY env    │
│                               var).                                          │
│ --format      -f      <str>   Output presentation format (table, json,       │
│                               markdown, auto).                               │
│                               [default: table]                               │
│ --root                <path>  Workspace root directory.                      │
│ --help                <bool>  Show this message and exit.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual docs usage`

```text
Usage: hexaqual docs usage [OPTIONS]

 Generate or verify USAGE.md documentation catalogs.

 Args:
     check_only: Check freshness without writing files.
     fix: Regenerate USAGE.md on disk.
     package: Target package name.
     root: Workspace root directory.

 Raises:
     typer.Exit: If documentation is stale in check mode.

 Notes/Architectural Intent:
     Driving adapter executing usage documentation generator.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --check            <bool>  Verify USAGE.md is up to date.                    │
│ --fix              <bool>  Regenerate USAGE.md.                              │
│ --package  -p      <str>   Target package.                                   │
│ --root             <path>  Workspace root directory.                         │
│ --help             <bool>  Show this message and exit.                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual gh`

```text
Usage: hexaqual gh [OPTIONS] COMMAND [ARGS]...

 GitHub repository, PR, and security examination.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ pr             Examine a Pull Request health dashboard.                      │
│ checks         Inspect CI status checks for a given PR number or Git ref.    │
│ repo           Inspect GitHub repository settings and permissions.           │
│ security       Summarize review discussions and security comments on a PR.   │
│ code-scanning  Query CodeQL alerts and scanning status.                      │
│ codeql         Run local CodeQL security and quality analysis with           │
│                auto-detection.                                               │
│ resolve        Resolve open review discussion threads on a Pull Request via  │
│                GitHub GraphQL.                                               │
│ ci-duration    Analyze CI pipeline execution durations and render historical │
│                Mermaid trend charts.                                         │
│ labels         Manage repository GitHub labels (e.g. ci:* override labels).  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh GitHub`

```text
Usage: hexaqual gh [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual gh --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'GitHub'.                                                    │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh Mermaid`

```text
Usage: hexaqual gh [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual gh --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'Mermaid'.                                                   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh checks`

```text
Usage: hexaqual gh checks [OPTIONS] {ref_or_pr}

 Inspect CI status checks for a given PR number or Git ref.

 Args:
     ref_or_pr: PR number or branch/ref.
     format_type: Output format.

 Raises:
     typer.Exit: If status checks failed or query errors.

 Notes/Architectural Intent:
     Lists detailed GitHub Actions status checks and run conclusions.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│ *    ref_or_pr      <str>  Pull request number or commit ref/branch name.    │
│                            [required]                                        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output format. [default: auto]                     │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh ci-duration`

```text
Usage: hexaqual gh ci-duration [OPTIONS]

 Analyze CI pipeline execution durations and render historical Mermaid trend
 charts.

 Args:
     workflow: Target workflow name or filename.
     branch: Target Git branch.
     limit: Number of historical runs for trend charting.
     summary: Whether to append report to $GITHUB_STEP_SUMMARY.
     run_id: Optional explicit run databaseId.
     pr: Optional pull request number to post/update in-place status comment.
     async_mode: Whether dispatched mutation jobs are still running
 asynchronously.
     async_status: Optional terminal status from an async/cluster callback.
     async_summary: Optional summary string from an async/cluster callback.
     async_results_json: Optional inline JSON array or path to per-slice
 results.

 Raises:
     typer.Exit: If GitHub CLI invocation encounters critical errors.

 Notes/Architectural Intent:
     Driving adapter querying GitHub CLI for real-time and historical workflow
     performance metrics, formatting rich Markdown and Mermaid `xychart-beta`
 charts.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --workflow            -w      <str>   Workflow name or filename.             │
│                                       [default: CI]                          │
│ --branch              -b      <str>   Git branch name. [default: main]       │
│ --limit               -l      <int>   Number of historical runs to query.    │
│                                       [default: 10]                          │
│ --summary             -s      <bool>  Append report directly to              │
│                                       $GITHUB_STEP_SUMMARY.                  │
│ --run-id                      <str>   Explicit GitHub Actions run            │
│                                       databaseId.                            │
│ --pr                          <str>   Optional pull request number to        │
│                                       post/update in-place status comment.   │
│ --async-mode                  <bool>  Label dispatched mutation jobs as      │
│                                       Submitted (Async) until finalized.     │
│ --async-status                <str>   Optional terminal status from an       │
│                                       async/cluster callback (e.g.           │
│                                       COMPLETED, FAILED).                    │
│ --async-summary               <str>   Optional concise summary text from an  │
│                                       async/cluster callback.                │
│ --async-results-json          <str>   Optional inline JSON array or file     │
│                                       path of per-slice async/cluster        │
│                                       results.                               │
│ --help                        <bool>  Show this message and exit.            │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh code-scanning`

```text
Usage: hexaqual gh code-scanning [OPTIONS]

 Query CodeQL alerts and scanning status.

 Args:
     format_type: Output format.

 Raises:
     typer.Exit: If scanning alerts found or query fails.

 Notes/Architectural Intent:
     Queries GitHub CodeQL code scanning alerts.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output format. [default: auto]                     │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh codeql`

```text
Usage: hexaqual gh codeql [OPTIONS]

 Run local CodeQL security and quality analysis with auto-detection.

 Args:
     suite: CodeQL query suite or pack name.
     output: Optional destination path for SARIF report.
     threads: Number of analysis threads (0 for auto).
     format_type: Output presentation format.

 Raises:
     typer.Exit: If CodeQL analysis detects critical violations.

 Notes/Architectural Intent:
     Driving adapter dispatching ScanCodeQlCommand across the governance bus.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --suite    -s      <str>   CodeQL query suite or pack.                       │
│                            [default: codeql/python-queries]                  │
│ --output   -o      <path>  Optional destination path for generated SARIF     │
│                            report.                                           │
│ --threads  -t      <int>   Number of analysis threads (0 for auto).          │
│                            [default: 0]                                      │
│ --format   -f      <str>   Output presentation format (table, json,          │
│                            markdown).                                        │
│                            [default: table]                                  │
│ --help             <bool>  Show this message and exit.                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh labels`

```text
Usage: hexaqual gh labels [OPTIONS] COMMAND [ARGS]...

 Manage repository GitHub labels (e.g. ci:* override labels).

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ sync  Idempotently provision standard ``ci:*`` PR override labels on GitHub. │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh pr`

```text
Usage: hexaqual gh pr [OPTIONS] {pr_number}

 Examine a Pull Request health dashboard.

 Args:
     pr_number: Pull request number.
     details: Display full comments and review threads.
     watch: Poll until checks finish.
     format_type: Output format.

 Raises:
     typer.Exit: If examination fails.

 Notes/Architectural Intent:
     Single-step PR dashboard inspecting CI check runs and reviews.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│ *    pr_number      <str>  Pull request number to examine. [required]        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --details  -d      <bool>  Display full comment discussions.                 │
│ --watch    -w      <bool>  Continuously poll until checks finish.            │
│ --format   -f      <str>   Output format (auto, rich, json, plain).          │
│                            [default: auto]                                   │
│ --help             <bool>  Show this message and exit.                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh repo`

```text
Usage: hexaqual gh repo [OPTIONS] [repo_name]

 Inspect GitHub repository settings and permissions.

 Args:
     repo_name: Optional repo identifier.
     format_type: Output format.

 Raises:
     typer.Exit: If query fails.

 Notes/Architectural Intent:
     Inspects repository settings, Actions permissions, and environments.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   repo_name      <str>  Repository name (owner/repo).                        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output format. [default: auto]                     │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh resolve`

```text
Usage: hexaqual gh resolve [OPTIONS] {pr_number}

 Resolve open review discussion threads on a Pull Request via GitHub GraphQL.

 Args:
     pr_number: Pull request number.
     bot_only: If True, only auto-resolve comments authored by bot accounts.

 Raises:
     typer.Exit: If thread retrieval or resolution encounters critical errors.

 Notes/Architectural Intent:
     Unblocks branch protection policies enforcing
 'required_conversation_resolution'
     by programmatically resolving open review threads.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│ *    pr_number      <str>  Pull request number to resolve threads on.        │
│                            [required]                                        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --bot-only    --all    <bool>  Resolve only automated bot review threads     │
│                                (e.g. CodeRabbit, Dependabot).                │
│                                [default: bot-only]                           │
│ --help                 <bool>  Show this message and exit.                   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual gh security`

```text
Usage: hexaqual gh security [OPTIONS] {pr_number}

 Summarize review discussions and security comments on a PR.

 Args:
     pr_number: Pull request number.
     format_type: Output format.

 Raises:
     typer.Exit: If security comments check fails or query fails.

 Notes/Architectural Intent:
     Queries PR review discussions and security comment threads.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│ *    pr_number      <int>  Pull request number to inspect security review    │
│                            comments for.                                     │
│                            [required]                                        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output format. [default: auto]                     │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual hooks`

```text
Usage: hexaqual hooks [OPTIONS] COMMAND [ARGS]...

 Manage, install, and verify Git lifecycle hooks and commit message standards.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ install     Install Git lifecycle hooks (pre-commit, commit-msg, pre-push,   │
│             post-merge, post-checkout).                                      │
│ uninstall   Uninstall managed Git hooks from the repository.                 │
│ check       Check the installation and management status of all Git hook     │
│             stages.                                                          │
│ commit-msg  Validate a commit message against Conventional Commits and       │
│             OpenSSF DCO standards.                                           │
│ run         Run all applicable hooks for a stage in a single Python process. │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual hooks OpenSSF`

```text
Usage: hexaqual hooks [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual hooks --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'OpenSSF'.                                                   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual hooks check`

```text
Usage: hexaqual hooks check [OPTIONS]

 Check the installation and management status of all Git hook stages.

 Args:
     target: Optional path to repository root (defaults to CWD).

 Raises:
     typer.Exit: If any required hook is missing.

 Notes/Architectural Intent:
     Verifies all 5 stages and reports manager types in a terminal table.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --target  -t      <path>  Target repository root directory.                  │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual hooks commit-msg`

```text
Usage: hexaqual hooks commit-msg [OPTIONS] [commit_msg_file]

 Validate a commit message against Conventional Commits and OpenSSF DCO
 standards.

 Args:
     commit_msg_file: Path to commit message file (provided by Git during
 commit-msg).
     no_dco: Whether to bypass DCO Signed-off-by trailer check.
     no_conventional: Whether to bypass Conventional Commits syntax check.

 Raises:
     typer.Exit: If commit message fails verification.

 Notes/Architectural Intent:
     Enforces OpenSSF Scorecard Gold DCO compliance and structured semantic
 commits.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   commit_msg_file      <path>  Path to commit message file (e.g.             │
│                                .git/COMMIT_EDITMSG). Reads stdin if omitted. │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --no-dco                 <bool>  Disable Developer Certificate of Origin     │
│                                  (Signed-off-by) verification.               │
│ --no-conventional        <bool>  Disable Conventional Commits format         │
│                                  verification.                               │
│ --help                   <bool>  Show this message and exit.                 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual hooks install`

```text
Usage: hexaqual hooks install [OPTIONS]

 Install Git lifecycle hooks (pre-commit, commit-msg, pre-push, post-merge,
 post-checkout).

 Args:
     target: Optional path to repository root (defaults to CWD).
     mode: Installation mode ('auto', 'pre-commit', or 'native').

 Raises:
     typer.Exit: If hook installation fails.

 Notes/Architectural Intent:
     Ensures all 5 critical lifecycle stages are active to prevent broken
 builds,
     unsigned commits, and out-of-sync agent rules.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --target  -t      <path>  Target repository root directory.                  │
│ --mode    -m      <str>   Installation strategy: 'auto' (pre-commit if       │
│                           available, else native), 'pre-commit', or          │
│                           'native'.                                          │
│                           [default: auto]                                    │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual hooks run`

```text
Usage: hexaqual hooks run [OPTIONS] [files]...

 Run all applicable hooks for a stage in a single Python process.

 Args:
     stage: Lifecycle stage ('pre-commit' or 'pre-push').
     skip: Optional list of check names to skip.
     summary_file: Optional explicit path for Markdown step summary output.
     summary: Whether to emit Markdown summary when destination is configured.
     files: Optional changed file paths passed by pre-commit/prek.

 Raises:
     typer.Exit: With exit code 2 for invalid stage or 1 if any check fails.

 Notes/Architectural Intent:
     Umbrella entrypoint powered by a ``hexaflow.Workflow`` DAG (#148),
     avoiding repeated ``uv run hexaqual`` startup cost while leaving all
     individual hook IDs intact.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Optional changed file paths used to filter      │
│                              checks.                                         │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --stage         -s                  <str>        Hook lifecycle stage to run │
│                                                  ('pre-commit' or            │
│                                                  'pre-push').                │
│                                                  [default: pre-commit]       │
│ --skip                              <list[str]>  Check name(s) to skip       │
│                                                  (repeatable).               │
│ --summary-file                      <path>       Optional Markdown file path │
│                                                  to append results (defaults │
│                                                  to $GITHUB_STEP_SUMMARY).   │
│ --summary           --no-summary    <bool>       Append Markdown table to    │
│                                                  --summary-file or           │
│                                                  $GITHUB_STEP_SUMMARY when   │
│                                                  set.                        │
│                                                  [default: summary]          │
│ --help                              <bool>       Show this message and exit. │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual hooks uninstall`

```text
Usage: hexaqual hooks uninstall [OPTIONS]

 Uninstall managed Git hooks from the repository.

 Args:
     target: Optional path to repository root (defaults to CWD).

 Raises:
     typer.Exit: If uninstallation encounters an error.

 Notes/Architectural Intent:
     Safely removes managed native scripts and pre-commit hook wrappers.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --target  -t      <path>  Target repository root directory.                  │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual iac`

```text
Usage: hexaqual iac [OPTIONS] COMMAND [ARGS]...

 Auto-detecting IaC linting, formatting, and misconfiguration scanning.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ check     Execute auto-detecting IaC formatting, linting, and                │
│           misconfiguration scanning gates.                                   │
│ discover  Discover IaC artifacts and inspect external analyzer binary        │
│           readiness.                                                         │
│ fmt       Check or apply canonical HCL formatting via ``tofu fmt``.          │
│ posture   Execute Prowler cloud or GitHub security posture checks.           │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual iac check`

```text
Usage: hexaqual iac check [OPTIONS] [paths]...

 Execute auto-detecting IaC formatting, linting, and misconfiguration scanning
 gates.

 Args:
     paths: Optional file or directory paths narrowing discovery scope.
     tools: Optional explicit subset of IaC tools to execute.
     skip: Optional IaC tools to exclude.
     fix: Whether to auto-format OpenTofu/Terraform files.
     init_tofu: Whether to initialize uninitialized OpenTofu modules offline.
     strict: Fail instead of skip when required binaries or initialization are
 missing.
     severity: Trivy severity filter string.
     shellcheck_severity: Minimum ShellCheck severity floor.
     hadolint_threshold: Hadolint failure threshold level.
     format_type: Presentation format (``table``, ``rich``, ``json``,
 ``markdown``, ``auto``).
     step_summary: Whether to append Markdown report to
 ``$GITHUB_STEP_SUMMARY``.
     root: Optional target repository root directory.

 Raises:
     typer.BadParameter: If an unknown tool name or unsupported format is
 provided.
     typer.Exit: If any IaC gate fails.

 Notes/Architectural Intent:
     Gracefully skips when no IaC assets are discovered so universal hooks and
     CI templates can enable IaC checks unconditionally on Python repositories.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   paths...      <list[Path]>  Optional IaC files or directories to scan      │
│                               (defaults to entire repository).               │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --tool                 -t      <list[str]>  Specific IaC tool(s) to execute  │
│                                             (repeatable or comma-separated). │
│ --skip                         <list[str]>  Specific IaC tool(s) to skip     │
│                                             (repeatable or comma-separated). │
│ --fix                          <bool>       Auto-format OpenTofu/Terraform   │
│                                             files before checking.           │
│ --init                         <bool>       Run 'tofu init -backend=false'   │
│                                             for uninitialized                │
│                                             OpenTofu/Terraform modules.      │
│ --strict                       <bool>       Fail instead of skipping when a  │
│                                             matching IaC tool binary is      │
│                                             missing or module is             │
│                                             uninitialized.                   │
│ --severity                     <str>        Comma-separated Trivy severity   │
│                                             threshold (e.g.                  │
│                                             'HIGH,CRITICAL').                │
│                                             [default: HIGH,CRITICAL]         │
│ --shellcheck-severity          <str>        Minimum ShellCheck severity      │
│                                             ('error', 'warning', 'info',     │
│                                             'style').                        │
│                                             [default: warning]               │
│ --hadolint-threshold           <str>        Hadolint --failure-threshold     │
│                                             level ('error', 'warning',       │
│                                             'info', 'style', 'ignore').      │
│                                             [default: warning]               │
│ --format               -f      <str>        Output presentation format       │
│                                             (table, rich, json, markdown,    │
│                                             auto).                           │
│                                             [default: table]                 │
│ --summary              -s      <bool>       Append Markdown IaC audit        │
│                                             summary to $GITHUB_STEP_SUMMARY. │
│ --root                         <path>       Target repository root directory │
│                                             (defaults to auto-detected repo  │
│                                             root).                           │
│ --help                         <bool>       Show this message and exit.      │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual iac discover`

```text
Usage: hexaqual iac discover [OPTIONS] [paths]...

 Discover IaC artifacts and inspect external analyzer binary readiness.

 Args:
     paths: Optional files or directories narrowing discovery scope.
     format_type: Presentation format (``table``, ``rich``, ``json``,
 ``markdown``, ``auto``).
     root: Optional target repository root directory.

 Raises:
     typer.BadParameter: If an unsupported output format is requested.

 Notes/Architectural Intent:
     Provides deterministic asset discovery and PATH visibility before running
     automated CI or pre-commit gates.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   paths...      <list[Path]>  Optional files or directories to scan          │
│                               (defaults to entire repository).               │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output presentation format (table, rich, json,     │
│                           markdown, auto).                                   │
│                           [default: table]                                   │
│ --root            <path>  Target repository root directory (defaults to      │
│                           auto-detected repo root).                          │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual iac fmt`

```text
Usage: hexaqual iac fmt [OPTIONS] [paths]...

 Check or apply canonical HCL formatting via ``tofu fmt``.

 Args:
     paths: Optional OpenTofu/Terraform paths to inspect or format.
     check: Explicitly enforce check-only mode without modifying files.
     fix: Automatically format OpenTofu/Terraform files in-place.
     strict: Fail instead of skipping when ``tofu``/``terraform`` is missing.
     format_type: Presentation format (``table``, ``rich``, ``json``,
 ``markdown``, ``auto``).
     root: Optional target repository root directory.

 Raises:
     typer.BadParameter: If mutually exclusive flags or an invalid format are
 passed.
     typer.Exit: If unformatted HCL files remain or strict check fails.

 Notes/Architectural Intent:
     Focused shorthand for OpenTofu/Terraform formatting parity in local
 workflows.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   paths...      <list[Path]>  Optional OpenTofu/Terraform files or           │
│                               directories to format.                         │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --check           <bool>  Check HCL formatting without modifying files       │
│                           (default behavior).                                │
│ --fix             <bool>  Automatically format OpenTofu/Terraform files      │
│                           in-place.                                          │
│ --strict          <bool>  Fail instead of skipping when 'tofu'/'terraform'   │
│                           is not installed.                                  │
│ --format  -f      <str>   Output presentation format (table, rich, json,     │
│                           markdown, auto).                                   │
│                           [default: table]                                   │
│ --root            <path>  Target repository root directory (defaults to      │
│                           auto-detected repo root).                          │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual iac misconfiguration`

```text
Usage: hexaqual iac [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual iac --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'misconfiguration'.                                          │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual iac posture`

```text
Usage: hexaqual iac posture [OPTIONS]

 Execute Prowler cloud or GitHub security posture checks.

 Args:
     provider: Prowler provider subcommand.
     severity: Optional comma-separated Prowler severity filter.
     arg: Optional repeatable extra CLI arguments for Prowler.
     strict: Fail instead of skip when ``prowler`` binary is missing.
     format_type: Presentation format (``table``, ``rich``, ``json``,
 ``markdown``, ``auto``).
     step_summary: Whether to append Markdown report to
 ``$GITHUB_STEP_SUMMARY``.
     root: Optional target repository root directory.

 Raises:
     typer.BadParameter: If an unsupported format is provided.
     typer.Exit: If any Prowler posture finding or strict check fails.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --provider          <str>        Prowler provider subcommand (e.g. 'github', │
│                                  'aws', 'gcp', 'kubernetes').                │
│                                  [default: github]                           │
│ --severity          <str>        Optional comma-separated Prowler severity   │
│                                  filter (e.g. 'critical,high').              │
│ --arg               <list[str]>  Extra argument forwarded to 'prowler        │
│                                  <provider>' (repeatable).                   │
│ --strict            <bool>       Fail instead of skip if 'prowler' binary is │
│                                  missing.                                    │
│ --format    -f      <str>        Output presentation format (table, rich,    │
│                                  json, markdown, auto).                      │
│                                  [default: table]                            │
│ --summary   -s      <bool>       Append Markdown posture summary to          │
│                                  $GITHUB_STEP_SUMMARY.                       │
│ --root              <path>       Target repository root directory (defaults  │
│                                  to auto-detected repo root).                │
│ --help              <bool>       Show this message and exit.                 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual message`

```text
Usage: hexaqual [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'message'.                                                   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual mutate`

```text
Usage: hexaqual mutate [OPTIONS] COMMAND [ARGS]...

 Mutation testing execution and surviving mutant inspection.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ run      Run mutation testing scoped to package or workspace.                │
│ inspect  Triage and inspect mutation testing results cache or report.        │
│ plan     Plan an AST- or duration-weighted, capacity-capped LPT mutation     │
│          matrix.                                                             │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual mutate inspect`

```text
Usage: hexaqual mutate inspect [OPTIONS]

 Triage and inspect mutation testing results cache or report.

 Args:
     package: Filter by package.
     all_mutants: Display all surviving mutants.
     actionable: Display actionable critical mutants.
     correlated: Correlate with .coverage test context.
     summary: Display triage summary.
     format_type: Output format.
     engine: Mutation engine inspected ('gremlins' or 'mutmut').
     report_file: Explicit report file path.

 Raises:
     typer.Exit: If inspect fails.

 Notes/Architectural Intent:
     Provides high-level triage and actionable surviving mutant analysis via
 CQRS bus.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package       -p        <str>   Filter by package.                         │
│ --all           -a        <bool>  Inspect all mutants.                       │
│ --actionable    -act      <bool>  Show actionable critical mutants.          │
│ --correlated    -c        <bool>  Correlate with .coverage.                  │
│ --summary       -s        <bool>  Triage summary.                            │
│ --format        -f        <str>   Output format. [default: rich]             │
│ --engine        -e        <str>   Mutation engine to inspect ('gremlins' or  │
│                                   'mutmut').                                 │
│                                   [default: gremlins]                        │
│ --report-file             <str>   Explicit path to gremlins JSON report      │
│                                   file.                                      │
│ --step-summary            <bool>  Append Markdown summary to                 │
│                                   $GITHUB_STEP_SUMMARY.                      │
│ --help                    <bool>  Show this message and exit.                │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual mutate plan`

```text
Usage: hexaqual mutate plan [OPTIONS]

 Plan an AST- or duration-weighted, capacity-capped LPT mutation matrix.

 Args:
     mode: Planning mode ('affected', 'all', 'slices', or 'changed-slices').
     base_ref: Git base branch for diff-based modes.
     packages_root: Workspace packages root directory.
     root: Source directory for single-package slice modes.
     slices: Maximum number of parallel slices.
     max_weight: Per-slice AST weight cap (0 disables dynamic capping).
     durations: Optional JSON or JUnit XML durations file.
     github_output: Whether to append outputs to ``$GITHUB_OUTPUT``.

 Raises:
     typer.BadParameter: If ``mode`` is unsupported.

 Notes/Architectural Intent:
     Single CLI entrypoint consumed both locally for debugging and by the
     ``.github/actions/mutate-plan`` composite action so CI and cluster
     runners share the exact same LPT slicer.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --mode                 <str>   Planning mode ('affected', 'all', 'slices',   │
│                                or 'changed-slices').                         │
│                                [default: affected]                           │
│ --base-ref             <str>   Git base branch for 'affected' and            │
│                                'changed-slices' modes.                       │
│                                [env var: GITHUB_BASE_REF]                    │
│                                [default: main]                               │
│ --packages-root        <path>  Workspace packages directory for monorepo     │
│                                layouts.                                      │
│                                [default: packages]                           │
│ --root                 <path>  Source directory to partition for             │
│                                single-package slice modes.                   │
│                                [default: src]                                │
│ --slices               <int>   Maximum number of parallel slices for         │
│                                slice-based modes.                            │
│                                [default: 12]                                 │
│ --max-weight           <int>   Per-slice AST mutation weight cap (0 disables │
│                                dynamic capping).                             │
│                                [default: 450]                                │
│ --durations            <path>  Optional JSON ({path: seconds}) or JUnit XML  │
│                                file for duration-weighted LPT packing.       │
│ --github-output        <bool>  Write 'matrix' and 'has_affected' to          │
│                                $GITHUB_OUTPUT when set.                      │
│ --help                 <bool>  Show this message and exit.                   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual mutate run`

```text
Usage: hexaqual mutate run [OPTIONS]

 Run mutation testing scoped to package or workspace.

 Args:
     package: Target package name.
     all_packages: Whether to run across all workspace packages.
     affected: Whether to run only packages affected by git diff.
     direct_only: Whether to restrict affected analysis to directly modified
 package directories.
     reset: Clear cache and re-run.
     engine: Runner engine ('gremlins' or 'mutmut').
     workers: Parallel workers during mutation phase.
     numprocesses: Pytest-xdist baseline process count.
     batch_size: Mutants per worker batch.
     targets: Optional comma-separated relative source file paths to mutate.
     operators: Optional comma-separated pytest-gremlins operators.
     mutant_timeout: Optional per-mutant timeout in seconds.
     prescan_workers: Optional sharded coverage pre-scan worker count.
     coverage_timeout: Optional coverage pre-scan timeout in seconds.
     cluster: Execution target cluster ('local' or 'hexaqueue').
     cluster_url: Hexaqueue cluster REST endpoint URL.
     cluster_token: Authentication bearer token for Hexaqueue cluster.
     cluster_user: Submitting user identity for Hexaqueue cluster.
     cluster_elevate: Assert administrative elevation on Hexaqueue cluster.
     cluster_timeout: Maximum execution timeout in seconds for remote Hexaqueue
 workload.

 Raises:
     typer.Exit: If mutation testing fails.

 Notes/Architectural Intent:
     Executes mutation runner across targeted components via CQRS bus.
     Decouples baseline suite parallelism (-n) from mutation worker crunching
 (-w).
     Supports distributing mutation workloads to a remote Hexaqueue cluster.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package               -p      <str>    Target package name (e.g. core).    │
│ --all                   -a      <bool>   Run across all workspace packages   │
│                                          sequentially.                       │
│ --affected              -A      <bool>   Run only on packages affected by    │
│                                          git diff.                           │
│ --direct,--direct-only          <bool>   Restrict affected analysis to       │
│                                          directly modified package           │
│                                          directories, skipping transitive    │
│                                          dependents and root infra changes.  │
│ --reset                 -r      <bool>   Clear cache and re-run.             │
│ --engine                -e      <str>    Mutation engine to use ('gremlins'  │
│                                          or 'mutmut').                       │
│                                          [default: gremlins]                 │
│ --workers               -w      <str>    Number of parallel mutation workers │
│                                          (defaults to 'auto' across          │
│                                          available cores).                   │
│ --numprocesses          -n      <str>    Pytest-xdist worker count for       │
│                                          baseline test execution (defaults   │
│                                          to 'auto' when xdist is installed). │
│ --batch-size                    <int>    Number of gremlins per worker batch │
│                                          (defaults to 10).                   │
│ --targets               -t      <str>    Comma-separated relative source     │
│                                          file paths to mutate.               │
│ --operators                     <str>    Comma-separated pytest-gremlins     │
│                                          mutation operators (e.g.            │
│                                          boolean,comparison).                │
│ --mutant-timeout                <int>    Per-mutant timeout in seconds for   │
│                                          pytest-gremlins (defaults to 120).  │
│ --prescan-workers               <int>    Sharded coverage pre-scan worker    │
│                                          count for pytest-gremlins (defaults │
│                                          to min(4, CPUs)).                   │
│ --coverage-timeout              <int>    Coverage pre-scan timeout in        │
│                                          seconds for pytest-gremlins         │
│                                          (defaults to 300).                  │
│ --cluster                       <str>    Execution target cluster ('local'   │
│                                          or 'hexaqueue').                    │
│                                          [default: local]                    │
│ --cluster-url                   <str>    Hexaqueue cluster REST endpoint     │
│                                          URL.                                │
│                                          [env var: HEXAQUEUE_URL]            │
│                                          [default: http://localhost:8000]    │
│ --cluster-token                 <str>    Authentication bearer token for     │
│                                          Hexaqueue cluster.                  │
│                                          [env var: HEXAQUEUE_TOKEN]          │
│ --cluster-user                  <str>    Submitting user identity for        │
│                                          Hexaqueue cluster.                  │
│                                          [env var: HEXAQUEUE_USER]           │
│                                          [default: default]                  │
│ --cluster-elevate               <bool>   Assert administrative elevation on  │
│                                          Hexaqueue cluster.                  │
│ --cluster-timeout               <float>  Maximum execution timeout in        │
│                                          seconds for remote Hexaqueue        │
│                                          workload (defaults to 1800.0s).     │
│                                          [env var: HEXAQUEUE_TIMEOUT]        │
│ --help                          <bool>   Show this message and exit.         │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual openssf`

```text
Usage: hexaqual openssf [OPTIONS] COMMAND [ARGS]...

 OpenSSF Best Practices badge auditing and proposal generation.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ audit      Audit OpenSSF Best Practices badge status and identify pending    │
│            criteria.                                                         │
│ propose    Generate 1-click automation proposal URLs for OpenSSF Best        │
│            Practices.                                                        │
│ checklist  Export or inspect the machine-readable OpenSSF Best Practices     │
│            checklist.                                                        │
│ scorecard  Audit OpenSSF Security Scorecard metrics and supply chain         │
│            posture.                                                          │
│ scaffold   Scaffold standard OpenSSF governance and security compliance      │
│            documents.                                                        │
│ check      Enforce OpenSSF badge status and criteria compliance as a         │
│            CI/quality gate.                                                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual openssf audit`

```text
Usage: hexaqual openssf audit [OPTIONS]

 Audit OpenSSF Best Practices badge status and identify pending criteria.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --tier        -t      <str>   Target badge tier: passing, silver, or gold.   │
│                               [default: passing]                             │
│ --project-id  -i      <int>   Explicit OpenSSF project numeric ID.           │
│ --format      -f      <str>   Output presentation format (table, json, rich, │
│                               auto).                                         │
│                               [default: table]                               │
│ --help                <bool>  Show this message and exit.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual openssf check`

```text
Usage: hexaqual openssf check [OPTIONS]

 Enforce OpenSSF badge status and criteria compliance as a CI/quality gate.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --tier                 -t      <str>   Target badge tier: passing, silver,   │
│                                        or gold.                              │
│                                        [default: passing]                    │
│ --project-id           -i      <int>   Explicit OpenSSF project numeric ID.  │
│ --min-score            -s      <int>   Minimum required score percentage.    │
│                                        [default: 100]                        │
│ --require-badge-level  -b      <str>   Explicit required badge level         │
│                                        (passing, silver, gold). Defaults to  │
│                                        --tier.                               │
│ --format               -f      <str>   Output presentation format (table,    │
│                                        json, rich, auto).                    │
│                                        [default: table]                      │
│ --help                         <bool>  Show this message and exit.           │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual openssf checklist`

```text
Usage: hexaqual openssf checklist [OPTIONS]

 Export or inspect the machine-readable OpenSSF Best Practices checklist.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --tier        -t      <str>   Target badge tier: passing, silver, or gold.   │
│                               [default: passing]                             │
│ --project-id  -i      <int>   Explicit OpenSSF project numeric ID.           │
│ --format      -f      <str>   Output presentation format (table, json,       │
│                               markdown, rich, auto).                         │
│                               [default: table]                               │
│ --unmet-only  -u      <bool>  Show only unmet or pending criteria.           │
│ --help                <bool>  Show this message and exit.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual openssf propose`

```text
Usage: hexaqual openssf propose [OPTIONS]

 Generate 1-click automation proposal URLs for OpenSSF Best Practices.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --tier        -t      <str>   Target badge tier: passing, silver, or gold.   │
│                               [default: passing]                             │
│ --project-id  -i      <int>   Explicit OpenSSF project numeric ID.           │
│ --open        -o      <bool>  Automatically launch pre-filled proposal URLs  │
│                               in default browser.                            │
│ --max-chunk   -m      <int>   Maximum criteria per URL chunk. [default: 12]  │
│ --help                <bool>  Show this message and exit.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual openssf scaffold`

```text
Usage: hexaqual openssf scaffold [OPTIONS] {document}

 Scaffold standard OpenSSF governance and security compliance documents.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│ *    document      <str>  Document to scaffold: security, governance,        │
│                           contributing, or codeql.                           │
│                           [required]                                         │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --force  -f      <bool>  Overwrite existing files.                           │
│ --help           <bool>  Show this message and exit.                         │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual openssf scorecard`

```text
Usage: hexaqual openssf scorecard [OPTIONS]

 Audit OpenSSF Security Scorecard metrics and supply chain posture.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --repo     -r      <str>   Target GitHub repository (e.g. owner/repo).       │
│ --details  -d      <bool>  Display granular check reasons and details.       │
│ --format   -f      <str>   Output presentation format (table, json, rich,    │
│                            auto).                                            │
│                            [default: table]                                  │
│ --help             <bool>  Show this message and exit.                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual parity`

```text
Usage: hexaqual parity [OPTIONS] COMMAND [ARGS]...

 Audit test symmetry and optional extras parity.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ test          Verify 1:1 symmetry between src modules and unit tests.        │
│ extras        Audit optional extras parity across workspace subpackages and  │
│               umbrella.                                                      │
│ architecture  Audit architecture tests and boundary test parity across       │
│               packages.                                                      │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual parity architecture`

```text
Usage: hexaqual parity architecture [OPTIONS]

 Audit architecture tests and boundary test parity across packages.

 Args:
     format_type: Output presentation format.

 Raises:
     typer.Exit: If architecture parity violations are found.

 Notes/Architectural Intent:
     Driving adapter verifying tests/architecture/test_hexagonal_boundaries.py
     and test directory inits exist across all workspace packages.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output format (table, json, markdown).             │
│                           [default: table]                                   │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual parity extras`

```text
Usage: hexaqual parity extras [OPTIONS]

 Audit optional extras parity across workspace subpackages and umbrella.

 Args:
     diagram: Whether to generate Mermaid extras graph.
     format_type: Output presentation format.

 Raises:
     typer.Exit: If extras parity violations are found.

 Notes/Architectural Intent:
     Driving adapter validating subpackage extras forwarding into umbrella
 packaging.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --diagram          <bool>  Generate Mermaid dependency diagram.              │
│ --format   -f      <str>   Output format (table, json, markdown).            │
│                            [default: table]                                  │
│ --help             <bool>  Show this message and exit.                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual parity test`

```text
Usage: hexaqual parity test [OPTIONS]

 Verify 1:1 symmetry between src modules and unit tests.

 Args:
     format_type: Output presentation format.
     fix: Remove empty or ``__pycache__``-only subdirectories under ``tests/``.

 Raises:
     typer.Exit: If parity violations are found.

 Notes/Architectural Intent:
     Driving adapter verifying src/ and tests/unit/ parity and __init__.py
 presence.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output format (table, json, markdown).             │
│                           [default: table]                                   │
│ --fix             <bool>  Remove empty or __pycache__-only test directories. │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual refactor`

```text
Usage: hexaqual refactor [OPTIONS] COMMAND [ARGS]...

 AST symbol alphabetization and Python code refactoring.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ alphabetize  Sort functions and class methods alphabetically using LibCST.   │
│ rename       Rename a symbol project-wide using Rope.                        │
│ extract      Extract code block into a new function or method using Rope.    │
│ move         Move a symbol or class to another module project-wide using     │
│              Rope.                                                           │
│ run          Run interactive or advanced Rope refactoring operations.        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual refactor alphabetize`

```text
Usage: hexaqual refactor alphabetize [OPTIONS] [files]...

 Sort functions and class methods alphabetically using LibCST.

 Args:
     packages: Optional sequence of target package names.
     all_packages: Whether to format all workspace packages.
     dry_run: Preview reordering without modifying disk.
     format_type: Output presentation format.
     files: Optional sequence of files or directories to format.

 Raises:
     typer.Exit: If alphabetization fails or detects errors.

 Notes/Architectural Intent:
     Dispatches AlphabetizeCodeCommand across the governance bus.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Specific files or directories to format.        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <list[str]>  Target package(s).                           │
│ --all      -a      <bool>       Format across all packages.                  │
│ --dry-run          <bool>       Preview reordering without modifying disk.   │
│ --format   -f      <str>        Output presentation format (table, json,     │
│                                 markdown).                                   │
│                                 [default: table]                             │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual refactor extract`

```text
Usage: hexaqual refactor extract [OPTIONS]

 Extract code block into a new function or method using Rope.

 Args:
     file: Target python file.
     start_line: 1-based start line.
     end_line: 1-based end line.
     extracted_name: Name for the extracted function/method.
     root: Optional root directory.
     dry_run: Preview only.

 Raises:
     typer.Exit: If extraction fails.

 Notes/Architectural Intent:
     Executes method extraction via Rope AST refactoring.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ *  --file        -f      <path>  Target python file. [required]              │
│ *  --start-line  -s      <int>   1-based start line. [required]              │
│ *  --end-line    -e      <int>   1-based end line. [required]                │
│ *  --name        -n      <str>   Name for the extracted function/method.     │
│                                  [required]                                  │
│    --root        -r      <path>  Project root directory.                     │
│    --dry-run             <bool>  Preview extraction without saving.          │
│    --help                <bool>  Show this message and exit.                 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual refactor move`

```text
Usage: hexaqual refactor move [OPTIONS]

 Move a symbol or class to another module project-wide using Rope.

 Args:
     source_file: Source python file.
     dest_file: Destination python file.
     line: 1-based line number.
     col: 1-based column offset.
     root: Optional root directory.
     dry_run: Preview only.

 Raises:
     typer.Exit: If move fails.

 Notes/Architectural Intent:
     Executes symbol relocation across module boundaries via Rope.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ *  --source-file  -s      <path>  Source python file. [required]             │
│ *  --dest-file    -d      <path>  Destination python file. [required]        │
│ *  --line         -l      <int>   1-based line number of symbol to move.     │
│                                   [required]                                 │
│ *  --col          -c      <int>   1-based column offset of symbol.           │
│                                   [required]                                 │
│    --root         -r      <path>  Project root directory.                    │
│    --dry-run              <bool>  Preview move without saving.               │
│    --help                 <bool>  Show this message and exit.                │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual refactor rename`

```text
Usage: hexaqual refactor rename [OPTIONS]

 Rename a symbol project-wide using Rope.

 Args:
     file: Target python file.
     line: 1-based line number.
     col: 1-based column offset.
     new_name: New symbol name.
     root: Optional root directory.
     dry_run: Preview only.

 Raises:
     typer.Exit: If refactoring fails.

 Notes/Architectural Intent:
     Executes AST symbol renaming via Rope project engine.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ *  --file      -f      <path>  Target python file containing the symbol.     │
│                                [required]                                    │
│ *  --line      -l      <int>   1-based line number of symbol. [required]     │
│ *  --col       -c      <int>   1-based column offset of symbol. [required]   │
│ *  --new-name  -n      <str>   New identifier name. [required]               │
│    --root      -r      <path>  Project root directory.                       │
│    --dry-run           <bool>  Preview rename without saving.                │
│    --help              <bool>  Show this message and exit.                   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual refactor run`

```text
Usage: hexaqual refactor run [OPTIONS]

 Run interactive or advanced Rope refactoring operations.

 Args:
     ctx: Typer context capturing extra positional and option arguments.

 Raises:
     typer.Exit: If refactoring fails.

 Notes/Architectural Intent:
     Passes CLI arguments directly to the Rope refactoring command dispatcher.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual release`

```text
Usage: hexaqual release [OPTIONS] COMMAND [ARGS]...

 Distribution package building, validation, and PyPI publishing.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ build         Build distribution packages (sdist and wheel).                 │
│ check         Validate package build distributions and PyPI release          │
│               versions.                                                      │
│ publish       Build and publish packages to PyPI, skipping existing          │
│               releases.                                                      │
│ reproducible  Verify bit-for-bit reproducible wheel package builds.          │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual release build`

```text
Usage: hexaqual release build [OPTIONS]

 Build distribution packages (sdist and wheel).

 Args:
     dist_dir: Destination directory.
     format_type: Output format.

 Raises:
     typer.Exit: If build fails.

 Notes/Architectural Intent:
     Builds reproducible distribution packages.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --dist-dir          <path>  Output directory (default: dist/).               │
│ --format    -f      <str>   Output format. [default: rich]                   │
│ --help              <bool>  Show this message and exit.                      │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual release check`

```text
Usage: hexaqual release check [OPTIONS]

 Validate package build distributions and PyPI release versions.

 Args:
     package: Optional specific package name to check.
     format_type: Output format.

 Raises:
     typer.Exit: If validation fails.

 Notes/Architectural Intent:
     Queries PyPI to verify current version status.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <str>   Target package name (default: all).               │
│ --format   -f      <str>   Output format. [default: rich]                    │
│ --help             <bool>  Show this message and exit.                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual release publish`

```text
Usage: hexaqual release publish [OPTIONS]

 Build and publish packages to PyPI, skipping existing releases.

 Args:
     dist_dir: Directory containing packages.
     build: Whether to build packages before upload.
     token: PyPI upload token.
     delay: Delay between package uploads.
     force: Force upload even if exists.
     format_type: Output format.

 Raises:
     typer.Exit: If publishing fails.

 Notes/Architectural Intent:
     Smart publisher skipping published versions and respecting rate limits.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --dist-dir                    <path>   Directory containing packages.        │
│ --build         --no-build    <bool>   Build before publishing.              │
│                                        [default: build]                      │
│ --token                       <str>    PyPI upload token.                    │
│ --delay                       <float>  Delay between uploads. [default: 2.0] │
│ --force                       <bool>   Force upload.                         │
│ --format    -f                <str>    Output format. [default: rich]        │
│ --help                        <bool>   Show this message and exit.           │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual release reproducible`

```text
Usage: hexaqual release reproducible [OPTIONS]

 Verify bit-for-bit reproducible wheel package builds.

 Args:
     format_type: Output format.

 Raises:
     typer.Exit: If reproducible build check fails.

 Notes/Architectural Intent:
     Builds twice in clean isolated environments and compares SHA256 hashes.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output format. [default: rich]                     │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual sanity`

```text
Usage: hexaqual sanity [OPTIONS] [files]...

 Execute the sanity check pipeline (alias for 'check').

 Args:
     packages: Optional sequence of package names to audit.
     examples: Optional sequence of example project names to audit.
     all_targets: Whether to audit all packages unconditionally.
     fix: Whether to auto-apply formatting and lint fixes.
     skip: Optional list of explicit step names to skip.
     numprocesses: Concurrency width ('auto' for cores - 2, or 1..num_cores).
     sequential: Whether to execute checks sequentially (equivalent to -n 1).
     max_complexity: Cognitive complexity ceiling.
     audit_gates: Whether to audit repository quality gates inventory.
     include_iac: Whether to include auto-detecting IaC linting and
 misconfiguration scanning.
     format_type: Output presentation format.
     skip_steps: Step names dynamically skipped via CLI flags.
     files: Optional explicit file or directory targets.

 Raises:
     typer.Exit: If any sanity checks fail.

 Notes/Architectural Intent:
     Convenience alias matching legacy sanity-check naming.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Specific files or directories to verify.        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package                   -p       <list[str]>  Target package(s).         │
│ --example                   -e       <list[str]>  Target example(s).         │
│ --all                       -a       <bool>       Run across all packages.   │
│ --fix                                <bool>       Automatically apply        │
│                                                   autofixes.                 │
│ --skip                               <list[str]>  Specific pipeline step(s)  │
│                                                   to skip (repeatable).      │
│ --numprocesses,--parallel…  -n       <str>        Concurrency width ('auto'  │
│                                                   for cores - 2, or          │
│                                                   1..num_cores).             │
│                                                   [default: auto]            │
│ --sequential                         <bool>       Execute checks             │
│                                                   sequentially (equivalent   │
│                                                   to -n 1).                  │
│ --max-complexity            -mx      <int>        Cognitive complexity       │
│                                                   ceiling.                   │
│                                                   [default: 25]              │
│ --audit-gates                        <bool>       Audit repository quality   │
│                                                   gates inventory.           │
│ --iac                                <bool>       Include auto-detecting IaC │
│                                                   linting and                │
│                                                   misconfiguration scanning. │
│ --format                    -f       <str>        Output format (table,      │
│                                                   json, markdown).           │
│                                                   [default: table]           │
│ --skip-lint,--skip-ruff              <bool>       Skip execution of the      │
│                                                   'lint' workflow step.      │
│ --skip-all-statements,--s…           <bool>       Skip execution of the      │
│                                                   'all_statements' workflow  │
│                                                   step.                      │
│ --skip-test-parity,--skip…           <bool>       Skip execution of the      │
│                                                   'test_parity' workflow     │
│                                                   step.                      │
│ --skip-diagrams                      <bool>       Skip execution of the      │
│                                                   'diagrams' workflow step.  │
│ --skip-typecheck,--skip-ty           <bool>       Skip execution of the      │
│                                                   'typecheck' workflow step. │
│ --skip-complexity                    <bool>       Skip execution of the      │
│                                                   'complexity' workflow      │
│                                                   step.                      │
│ --skip-deptry                        <bool>       Skip execution of the      │
│                                                   'deptry' workflow step.    │
│ --skip-pytest,--skip-tests           <bool>       Skip execution of the      │
│                                                   'pytest' workflow step.    │
│ --help                               <bool>       Show this message and      │
│                                                   exit.                      │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual statements`

```text
Usage: hexaqual statements [OPTIONS] COMMAND [ARGS]...

 Audit and format __all__ statements.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ check            Validate __all__ declarations across targeted files.        │
│ fix              Format __all__ declarations in target Python files.         │
│ check-any        Disallow bare ``Any`` annotations in ``domain/`` and        │
│                  ``ports/`` modules.                                         │
│ check-file-size  Enforce the ``src/`` Python module line ceiling with        │
│                  conflict-checked overrides.                                 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual statements check`

```text
Usage: hexaqual statements check [OPTIONS] [files]...

 Validate __all__ declarations across targeted files.

 Args:
     packages: Optional sequence of package names to inspect.
     format_type: Output presentation format.
     files: Optional explicit list of files or directories.

 Raises:
     typer.Exit: If validation errors are encountered.

 Notes/Architectural Intent:
     Driving adapter delegating to AST statement inspection and governance
 presenter.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Target files or directories.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <list[str]>  Target package(s).                           │
│ --format   -f      <str>        Output format (table, json, markdown).       │
│                                 [default: table]                             │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual statements check-any`

```text
Usage: hexaqual statements check-any [OPTIONS] [files]...

 Disallow bare ``Any`` annotations in ``domain/`` and ``ports/`` modules.

 Args:
     packages: Optional sequence of package names to inspect.
     format_type: Output presentation format.
     files: Optional explicit list of files or directories.

 Raises:
     typer.Exit: If bare ``Any`` violations are encountered.

 Notes/Architectural Intent:
     Driving adapter delegating to AST domain/ports ``Any`` inspection and
     governance presenter.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Target files or directories.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <list[str]>  Target package(s).                           │
│ --format   -f      <str>        Output format (table, json, markdown).       │
│                                 [default: table]                             │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual statements check-file-size`

```text
Usage: hexaqual statements check-file-size [OPTIONS] [files]...

 Enforce the ``src/`` Python module line ceiling with conflict-checked
 overrides.

 Args:
     packages: Optional sequence of package names to inspect.
     format_type: Output presentation format.
     files: Optional explicit list of files or directories.

 Raises:
     typer.Exit: If any file exceeds its limit or has conflicting overrides.

 Notes/Architectural Intent:
     Driving adapter delegating to file-size inspection with support for
     ``# hexaqual: max-lines=N`` pragmas and ````
     in ``pyproject.toml``.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Target files or directories.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <list[str]>  Target package(s).                           │
│ --format   -f      <str>        Output format (table, json, markdown).       │
│                                 [default: table]                             │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual statements conflict-checked`

```text
Usage: hexaqual statements [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual statements --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'conflict-checked'.                                          │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual statements fix`

```text
Usage: hexaqual statements fix [OPTIONS] [files]...

 Format __all__ declarations in target Python files.

 Args:
     packages: Optional sequence of package names to inspect.
     format_type: Output presentation format.
     files: Optional explicit list of files or directories.

 Notes/Architectural Intent:
     Driving adapter sorting, deduplicating, and formatting __all__ statements.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Target files or directories.                    │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <list[str]>  Target package(s).                           │
│ --format   -f      <str>        Output format (table, json, markdown).       │
│                                 [default: table]                             │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual test`

```text
Usage: hexaqual test [OPTIONS] COMMAND [ARGS]...

 Test execution, coverage audits, and architecture verification.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ plan              Plan a duration- or AST-weighted LPT pytest matrix for     │
│                   GitHub Actions fan-out.                                    │
│ run               Run pytest suite with dynamic worker allocation and        │
│                   coverage.                                                  │
│ bench             Execute microbenchmarks via pytest-benchmark with zero     │
│                   coverage instrumentation overhead.                         │
│ boundary          Audit test suites for branch boundary and edge-case        │
│                   assertions.                                                │
│ impact            Selectively run tests impacted by current git diff         │
│                   changes.                                                   │
│ redundancy        Analyze test execution overlap and flag duplicate test     │
│                   paths.                                                     │
│ fuzz              Run coverage-guided and adversarial security fuzz          │
│                   harnesses.                                                 │
│ snapshot          Update or review inline snapshots across test suites.      │
│ archon            Generate pytest-archon boundary tests for packages.        │
│ benchmark-report  Transform pytest-benchmark JSON into Markdown summary and  │
│                   historical Mermaid line charts.                            │
│ durations         Manage historical test and mutation duration caches.       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test GitHub`

```text
Usage: hexaqual test [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual test --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'GitHub'.                                                    │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test archon`

```text
Usage: hexaqual test archon [OPTIONS]

 Generate pytest-archon boundary tests for packages.

 Args:
     packages: Target package(s) for test generation.
     force: Overwrite existing test files.
     format_type: Output presentation format.

 Raises:
     typer.Exit: If generation fails.

 Notes/Architectural Intent:
     Driving adapter dispatching GenerateArchonTestsCommand across the
 governance bus.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package  -p      <list[str]>  Target package(s).                           │
│ --force            <bool>       Overwrite existing boundary test files.      │
│ --format   -f      <str>        Output presentation format (table, json,     │
│                                 markdown).                                   │
│                                 [default: table]                             │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test bench`

```text
Usage: hexaqual test bench [OPTIONS]

 Execute microbenchmarks via pytest-benchmark with zero coverage
 instrumentation overhead.

 Args:
     ctx: Command execution context capturing extra CLI options.
     package: Optional sequence of target package names.
     example: Optional sequence of target example project names.
     all_packages: Whether to run benchmarks across all packages
 unconditionally.
     affected: Whether to run only benchmarks in packages affected by git diff.
     save: Tag name under which to persist benchmark baseline.
     compare: Whether to compare benchmark timings against latest saved
 baseline.
     json_path: Optional JSON path to export benchmark results.
     min_rounds: Minimum number of benchmark iterations per test case.
     smoke: Whether to disable timing measurement cycles (running once as
 correctness check).
     cluster: Execution target cluster ('local' or 'hexaqueue').
     cluster_url: Hexaqueue cluster REST endpoint URL.
     cluster_token: Authentication bearer token for Hexaqueue cluster.
     cluster_user: Submitting user identity for Hexaqueue cluster.
     cluster_elevate: Assert administrative elevation on Hexaqueue cluster.
     allow_empty: Whether to permit benchmark runs with 0 collected benchmarks.

 Raises:
     typer.Exit: If benchmarks fail or regression thresholds are breached.

 Notes/Architectural Intent:
     Driving adapter dispatching to pytest runner with `--bench` and
 `--no-cov`.
     Ensures that coverage instrumentation overhead does not distort
 microsecond
     architectural latency benchmarks, and supports baseline diffing and CI
 smoke runs.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package          -p      <list[str]>  Target package(s).                   │
│ --example          -e      <list[str]>  Target example project(s).           │
│ --all              -a      <bool>       Run benchmarks across all workspace  │
│                                         packages.                            │
│ --affected         -A      <bool>       Run benchmarks only for affected     │
│                                         packages.                            │
│ --save                     <str>        Save benchmark results with given    │
│                                         name tag under .benchmarks/.         │
│ --compare                  <bool>       Compare against latest saved         │
│                                         benchmark baseline.                  │
│ --json                     <str>        Export benchmark results to JSON     │
│                                         file path.                           │
│ --min-rounds               <int>        Minimum number of benchmark rounds   │
│                                         per test.                            │
│ --smoke                    <bool>       Smoke mode: disable measurement      │
│                                         cycles and run each benchmark once   │
│                                         (for CI PR checks).                  │
│ --cluster                  <str>        Execution target cluster ('local' or │
│                                         'hexaqueue').                        │
│                                         [default: local]                     │
│ --cluster-url              <str>        Hexaqueue cluster REST endpoint URL. │
│                                         [env var: HEXAQUEUE_URL]             │
│                                         [default: http://localhost:8000]     │
│ --cluster-token            <str>        Authentication bearer token for      │
│                                         Hexaqueue cluster.                   │
│                                         [env var: HEXAQUEUE_TOKEN]           │
│ --cluster-user             <str>        Submitting user identity for         │
│                                         Hexaqueue cluster.                   │
│                                         [env var: HEXAQUEUE_USER]            │
│                                         [default: default]                   │
│ --cluster-elevate          <bool>       Assert administrative elevation on   │
│                                         Hexaqueue cluster.                   │
│ --allow-empty              <bool>       Permit benchmark runs with 0         │
│                                         collected benchmarks (exercise gate  │
│                                         override).                           │
│ --help                     <bool>       Show this message and exit.          │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test benchmark-report`

```text
Usage: hexaqual test benchmark-report [OPTIONS]

 Transform pytest-benchmark JSON into Markdown summary and historical Mermaid
 line charts.

 Args:
     results_file: Path to pytest-benchmark JSON output file.
     history_file: Path to persistent history JSON file.
     summary: Whether to append markdown report to $GITHUB_STEP_SUMMARY.
     max_history: Maximum historical records to retain.
     commit_sha: Optional Git commit hash.
     run_id: Optional CI run identifier.

 Raises:
     typer.Exit: If results file cannot be read or parsed.

 Notes/Architectural Intent:
     Driving adapter evaluating benchmark shift against historical baselines,
     generating rich Markdown tables and Mermaid `xychart-beta` line charts for
 CI step summaries.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --results      -r      <str>   Path to pytest-benchmark JSON output.         │
│                                [default: benchmark_results.json]             │
│ --history      -H      <str>   Path to JSON history tracking file.           │
│                                [default: .benchmarks_history/history.json]   │
│ --summary      -s      <bool>  Append report directly to                     │
│                                $GITHUB_STEP_SUMMARY.                         │
│ --max-history          <int>   Maximum historical benchmark runs to retain.  │
│                                [default: 10]                                 │
│ --commit               <str>   Explicit Git commit hash label.               │
│ --run-id               <str>   Explicit CI run identifier.                   │
│ --help                 <bool>  Show this message and exit.                   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test boundary`

```text
Usage: hexaqual test boundary [OPTIONS]

 Audit test suites for branch boundary and edge-case assertions.

 Args:
     format_type: Output format.

 Raises:
     typer.Exit: If boundary audit detects defects.

 Notes/Architectural Intent:
     Audits branch coverage assertions across test suites.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output presentation format. [default: table]       │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test coverage`

```text
Usage: hexaqual test [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual test --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'coverage'.                                                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test durations`

```text
Usage: hexaqual test durations [OPTIONS] COMMAND [ARGS]...

 Manage historical test and mutation duration caches.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ merge  Merge per-file JUnit XML or JSON durations into a sorted JSON cache.  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test fuzz`

```text
Usage: hexaqual test fuzz [OPTIONS]

 Run coverage-guided and adversarial security fuzz harnesses.

 Args:
     target: Target fuzz harness to execute.
     runs: Number of fuzzed runs per harness.
     engine: Fuzzing engine to use.
     format_type: Output presentation format.

 Raises:
     typer.Exit: If any fuzz harness fails.

 Notes/Architectural Intent:
     Driving adapter dispatching FuzzRunCommand across the governance bus.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --target  -t      <str>   Target fuzz harness (all, sanitizer, proto,        │
│                           owasp).                                            │
│                           [default: all]                                     │
│ --runs    -n      <int>   Number of fuzzed runs per harness. [default: 1000] │
│ --engine  -e      <str>   Fuzzing engine (auto, atheris, standalone).        │
│                           [default: auto]                                    │
│ --format  -f      <str>   Output presentation format (table, json,           │
│                           markdown).                                         │
│                           [default: table]                                   │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test historical`

```text
Usage: hexaqual test [OPTIONS] COMMAND [ARGS]...
Try 'hexaqual test --help' for help.
╭─ Error ──────────────────────────────────────────────────────────────────────╮
│ No such command 'historical'.                                                │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test impact`

```text
Usage: hexaqual test impact [OPTIONS]

 Selectively run tests impacted by current git diff changes.

 Args:
     format_type: Output format.

 Raises:
     typer.Exit: If impacted tests fail.

 Notes/Architectural Intent:
     Accelerates local feedback loops by running only affected test paths.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output presentation format. [default: table]       │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test plan`

```text
Usage: hexaqual test plan [OPTIONS]

 Plan a duration- or AST-weighted LPT pytest matrix for GitHub Actions fan-out.

 Args:
     root: Test directory to scan recursively.
     pattern: Glob pattern matching pytest modules.
     slices: Maximum number of parallel matrix shards.
     prefix: Name prefix for generated matrix entries.
     separator: Join separator for each slice's ``targets`` string.
     durations: Optional JSON or JUnit XML durations file.
     github_output: Whether to append outputs to ``$GITHUB_OUTPUT``.

 Raises:
     typer.BadParameter: If ``slices < 1``.

 Notes/Architectural Intent:
     Mirrors ``hexaqual mutate plan`` while directing LPT-balanced shards
     straight to a GitHub Actions ``strategy.matrix`` instead of a remote
     cluster, cutting sequential E2E/a11y runtime across parallel runners.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --root                 <path>  Directory to scan recursively for pytest      │
│                                files.                                        │
│                                [default: tests/e2e]                          │
│ --pattern              <str>   Glob pattern matching test files under        │
│                                --root.                                       │
│                                [default: test_*.py]                          │
│ --slices               <int>   Maximum number of parallel matrix slices.     │
│                                [default: 4]                                  │
│ --prefix               <str>   Slice name prefix (e.g. 'e2e' produces        │
│                                'e2e-01', 'e2e-02', ...).                     │
│                                [default: e2e]                                │
│ --separator            <str>   Separator joining file paths in each slice's  │
│                                'targets' field.                              │
│                                [default:  ]                                  │
│ --durations            <path>  Optional JSON ({path: seconds}) or pytest     │
│                                JUnit XML file for duration-weighted LPT      │
│                                packing.                                      │
│ --github-output        <bool>  Write 'matrix' and 'has_tests' to             │
│                                $GITHUB_OUTPUT when set.                      │
│ --help                 <bool>  Show this message and exit.                   │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test redundancy`

```text
Usage: hexaqual test redundancy [OPTIONS]

 Analyze test execution overlap and flag duplicate test paths.

 Args:
     format_type: Output format.

 Raises:
     typer.Exit: If redundancy exceeds configured thresholds.

 Notes/Architectural Intent:
     Identifies duplicate test execution paths to optimize CI test efficiency.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --format  -f      <str>   Output presentation format. [default: table]       │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test run`

```text
Usage: hexaqual test run [OPTIONS]

 Run pytest suite with dynamic worker allocation and coverage.

 Args:
     ctx: Command execution context capturing extra CLI options.
     package: Optional sequence of target package names.
     example: Optional sequence of target example project names.
     all_packages: Whether to run across all packages unconditionally.
     affected: Whether to run only packages affected by git diff.
     unit: Whether to restrict execution to unit tests.
     properties: Whether to restrict execution to property tests.
     with_context: Whether to capture test context in coverage.
     cluster: Execution target cluster ('local' or 'hexaqueue').
     cluster_url: Hexaqueue cluster REST endpoint URL.
     cluster_token: Authentication bearer token for Hexaqueue cluster.
     cluster_user: Submitting user identity for Hexaqueue cluster.
     cluster_elevate: Assert administrative elevation on Hexaqueue cluster.
     profile: Named execution profile (reads  for defaults/fallback).
     allow_empty: Whether to permit test runs with 0 collected tests.

 Raises:
     typer.Exit: If tests fail.

 Notes/Architectural Intent:
     Driving adapter delegating to pytest runner adapter and forwarding
     any additional unknown options or flags directly to pytest.
     Supports distributing test execution to a remote Hexaqueue cluster.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --package               -p      <list[str]>  Target package(s).              │
│ --example               -e      <list[str]>  Target example project(s).      │
│ --all                   -a      <bool>       Run across all workspace        │
│                                              packages.                       │
│ --affected              -A      <bool>       Run only affected packages.     │
│ --unit                  -U      <bool>       Run only unit tests.            │
│ --properties            -P      <bool>       Run only property tests.        │
│ --with-context                  <bool>       Capture test context in         │
│                                              coverage.                       │
│ --cluster                       <str>        Execution target cluster        │
│                                              ('local' or 'hexaqueue').       │
│                                              [default: local]                │
│ --cluster-url                   <str>        Hexaqueue cluster REST endpoint │
│                                              URL.                            │
│                                              [env var: HEXAQUEUE_URL]        │
│                                              [default:                       │
│                                              http://localhost:8000]          │
│ --cluster-token                 <str>        Authentication bearer token for │
│                                              Hexaqueue cluster.              │
│                                              [env var: HEXAQUEUE_TOKEN]      │
│ --cluster-user                  <str>        Submitting user identity for    │
│                                              Hexaqueue cluster.              │
│                                              [env var: HEXAQUEUE_USER]       │
│                                              [default: default]              │
│ --cluster-elevate               <bool>       Assert administrative elevation │
│                                              on Hexaqueue cluster.           │
│ --profile,--hq-profile          <str>        Named execution profile (reads  │
│                                              for defaults/fallback).         │
│                                              [env var: HEXAQUEUE_PROFILE]    │
│ --allow-empty                   <bool>       Permit test runs with 0         │
│                                              collected tests (exercise gate  │
│                                              override).                      │
│ --help                          <bool>       Show this message and exit.     │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual test snapshot`

```text
Usage: hexaqual test snapshot [OPTIONS] [files]...

 Update or review inline snapshots across test suites.

 Args:
     mode: Snapshot update mode.
     packages: Target package(s).
     format_type: Output presentation format.
     files: Target file paths.

 Raises:
     typer.Exit: If snapshot update command fails.

 Notes/Architectural Intent:
     Driving adapter dispatching UpdateInlineSnapshotsCommand across packages.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   files...      <list[str]>  Target file paths.                              │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --mode     -m      <str>        inline-snapshot mode (create, fix, review).  │
│                                 [default: fix]                               │
│ --package  -p      <list[str]>  Target package(s).                           │
│ --format   -f      <str>        Output presentation format (table, json,     │
│                                 markdown).                                   │
│                                 [default: table]                             │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual version`

```text
Usage: hexaqual version [OPTIONS]

 Display the current Hexaqual version.

 Notes/Architectural Intent:
 Quick diagnostic command to confirm package installation and version info.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
```

### `hexaqual workflows`

```text
Usage: hexaqual workflows [OPTIONS] COMMAND [ARGS]...

 Validate GitHub Actions workflows and composite actions.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help        <bool>  Show this message and exit.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ check   Lint GitHub Actions workflows and composite actions using            │
│         ``actionlint``.                                                      │
│ test    Run the 4-tier local GitHub Actions validation pyramid.              │
│ triage  Generate a concise Gemini root-cause triage summary for a failed CI  │
│         log.                                                                 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual workflows check`

```text
Usage: hexaqual workflows check [OPTIONS] [paths]...

 Lint GitHub Actions workflows and composite actions using ``actionlint``.

 Args:
     paths: Optional explicit workflow file paths.
     strict: Fail instead of skipping when ``actionlint`` is missing.
     format_type: Output presentation format.

 Raises:
     typer.Exit: If workflow linting fails.

 Notes/Architectural Intent:
     Fast zero-Docker pre-commit and Stage 1 CI gate analogous to ``hexaqual
 iac check``.

╭─ Arguments ──────────────────────────────────────────────────────────────────╮
│   paths...      <list[Path]>  Optional workflow or action YAML files to lint │
│                               (defaults to all discovered).                  │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --strict          <bool>  Fail instead of skipping if actionlint is not      │
│                           installed.                                         │
│ --format  -f      <str>   Output presentation format (table, rich, json,     │
│                           markdown, auto).                                   │
│                           [default: table]                                   │
│ --help            <bool>  Show this message and exit.                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual workflows test`

```text
Usage: hexaqual workflows test [OPTIONS]

 Run the 4-tier local GitHub Actions validation pyramid.

 Args:
     tier: Tier selector(s) (defaults to ``logic,lint,graph``).
     test_path: Optional pytest paths (defaults to ``tests/ci`` and
 ``tests/github``).

 Raises:
     typer.Exit: If any requested tier fails.

 Notes/Architectural Intent:
     Generalizes ``hexaqueue#257`` into a reusable cross-repo workflow test
 runner.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --tier             <list[str]>  Validation tier(s) to run: logic, lint,      │
│                                 graph, deep, or all.                         │
│ --test-path        <list[str]>  Pytest directories containing                │
│                                 workflow/action tests.                       │
│ --help             <bool>       Show this message and exit.                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

#### `hexaqual workflows triage`

```text
Usage: hexaqual workflows triage [OPTIONS]

 Generate a concise Gemini root-cause triage summary for a failed CI log.

 Args:
     log_file: Path to the captured failed log output.
     workflow_name: Display name of the failing workflow.
     run_url: Optional URL linking to the failing workflow run.
     model: Gemini model identifier (default ``gemini-3.8-flash``).
     max_lines: Maximum trailing log lines sent to the API.
     out: Optional output Markdown path.

 Notes/Architectural Intent:
     Backs the ``.github/actions/failure-triage`` composite action and always
     fails open so triage issues never mask or alter the underlying CI status.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ *  --log-file             <path>              Path to the failed GitHub      │
│                                               Actions log text file.         │
│                                               [required]                     │
│    --workflow-name        <str>               Human-readable workflow name.  │
│                                               [default: Scheduled Workflow]  │
│    --run-url              <str>               Optional URL to the failing    │
│                                               GitHub Actions run.            │
│    --model                <str>               Gemini model identifier.       │
│                                               [default: gemini-3.8-flash]    │
│    --max-lines            <int range> [x>=1]  Maximum trailing log lines to  │
│                                               send.                          │
│                                               [default: 150]                 │
│    --out                  <path>              Optional Markdown output file  │
│                                               path (defaults to stdout).     │
│    --help                 <bool>              Show this message and exit.    │
╰──────────────────────────────────────────────────────────────────────────────╯
```
