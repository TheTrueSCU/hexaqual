# Feature Demos & User Journeys

> Visual, narrated walkthroughs recorded automatically via our test suites using `RECORD_DEMO=1`.

---

## 1. Zero-Drift Git Lifecycle Governance (`HQ-01`)

Watch `hexaqual` register native Git hooks across all five lifecycle stages (pre-commit, commit-msg, pre-push, post-merge, post-checkout), auto-sort out-of-order `__all__` export statements, and execute the fast scoped sanity gate in under 11 seconds.

<video controls autoplay loop muted playsinline width="100%" style="border-radius: 8px; box-shadow: 0 10px 30px rgba(0,0,0,0.4);">
  <source src="assets/demos/hexaqual-hooks-and-sanity.webm" type="video/webm">
  <track label="English" kind="subtitles" srclang="en" src="assets/demos/hexaqual-hooks-and-sanity.vtt" default>
</video>

---

## 2. Mutation Testing & Surviving Mutant Triage (`HQ-02`)

Inspect mutation testing execution with decoupled baseline test workers (`pytest-xdist`) and parallel gremlin crunchers. Triage surviving mutants by package and inspect actionable critical mutants correlated with `.coverage` execution contexts.

<video controls autoplay loop muted playsinline width="100%" style="border-radius: 8px; box-shadow: 0 10px 30px rgba(0,0,0,0.4);">
  <source src="assets/demos/hexaqual-mutation-triage.webm" type="video/webm">
  <track label="English" kind="subtitles" srclang="en" src="assets/demos/hexaqual-mutation-triage.vtt" default>
</video>

---

## 3. OpenSSF Best Practices Audit & Security Remediation (`HQ-03`)

Audit OpenSSF badge criteria compliance against Passing, Silver, and Gold criteria, review granular requirement checklists, inspect automated supply chain Security Scorecards, and scaffold standardized compliance policies.

<video controls autoplay loop muted playsinline width="100%" style="border-radius: 8px; box-shadow: 0 10px 30px rgba(0,0,0,0.4);">
  <source src="assets/demos/hexaqual-openssf-audit.webm" type="video/webm">
  <track label="English" kind="subtitles" srclang="en" src="assets/demos/hexaqual-openssf-audit.vtt" default>
</video>

---

## 4. Reproducible Multi-Package Release (`HQ-04`)

Validate package distribution versions against PyPI, build wheel and sdist archives, and verify byte-for-byte reproducible builds across isolated build environments with deterministic timestamp normalization (`SOURCE_DATE_EPOCH`).

<video controls autoplay loop muted playsinline width="100%" style="border-radius: 8px; box-shadow: 0 10px 30px rgba(0,0,0,0.4);">
  <source src="assets/demos/hexaqual-reproducible-release.webm" type="video/webm">
  <track label="English" kind="subtitles" srclang="en" src="assets/demos/hexaqual-reproducible-release.vtt" default>
</video>

---

## Narrator SDK Examples

Minimal, runnable reference tests showcasing all three narrators in `hexaqual.adapters.testing`. Each test asserts real CLI exit codes, store state, and DOM updates in CI with zero delay (using `record=False` for off-camera edge-case checks), and records `.webm` + `.vtt` artifacts when `RECORD_DEMO=1`:

```bash
RECORD_DEMO=1 uv run pytest tests/e2e/test_narrator_examples.py -m demo
```

### 5. Hello World CLI (`CliNarrator`)

Records a Typer CLI invocation into a themed terminal window with synchronized `.vtt` subtitles.

<video controls autoplay loop muted playsinline width="100%" style="border-radius: 8px; box-shadow: 0 10px 30px rgba(0,0,0,0.4);">
  <source src="assets/demos/example-cli-hello.webm" type="video/webm">
  <track label="English" kind="subtitles" srclang="en" src="assets/demos/example-cli-hello.vtt" default>
</video>

```python
from hexaqual.adapters.testing import CliNarrator

narrator = CliNarrator(app, output_name="example-cli-hello", bin_name="hello")
narrator.step("Run the default Hello World greeting")
res = narrator.run_command([])
assert "Hello, World!" in res.stdout
narrator.finish()
```

### 6. Captioned Hello World Webpage (`WebNarrator`)

Injects a virtual cursor and live subtitle banner, interpolates smooth mouse motion via `smart_click()`, and exports WebVTT captions alongside the Playwright `.webm` recording.

<video controls autoplay loop muted playsinline width="100%" style="border-radius: 8px; box-shadow: 0 10px 30px rgba(0,0,0,0.4);">
  <source src="assets/demos/example-web-hello.webm" type="video/webm">
  <track label="English" kind="subtitles" srclang="en" src="assets/demos/example-web-hello.vtt" default>
</video>

```python
from hexaqual.adapters.testing import WebNarrator

narrator = WebNarrator(page, output_name="example-web-hello")
narrator.goto(url, caption="Open the Hello World web app")
narrator.fill("#name-input", "Hexaqual", caption="Type a name")
narrator.click("#greet-btn", caption="Click Greet to update the page")
narrator.finish()
```

### 7. CRUD CLI + Live Dashboard (`SplitViewNarrator`)

Pairs a live browser UI `<iframe>` with a mirrored CLI terminal pane on a single `time.monotonic()` timeline and shared WebVTT caption bar.

<video controls autoplay loop muted playsinline width="100%" style="border-radius: 8px; box-shadow: 0 10px 30px rgba(0,0,0,0.4);">
  <source src="assets/demos/example-split-crud.webm" type="video/webm">
  <track label="English" kind="subtitles" srclang="en" src="assets/demos/example-split-crud.vtt" default>
</video>

```python
from hexaqual.adapters.testing import SplitViewNarrator

narrator = SplitViewNarrator(cli_app, url, page=page, output_name="example-split-crud", bin_name="items")
narrator.open()
narrator.step("Create two items from the CLI")
narrator.run_command(["add", "1", "alpha"])
narrator.click("#refresh-btn", caption="Refresh dashboard")
narrator.finish()
```
