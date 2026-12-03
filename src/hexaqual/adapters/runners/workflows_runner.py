"""Subprocess runner adapter for GitHub Actions workflow linting and dry-run testing.

Notes/Architectural Intent:
    Implements ``WorkflowAuditorPort`` using ``actionlint`` (never ``shell=True``)
    and exports reusable helpers (``find_workflow_tool``, ``run_actionlint``,
    ``run_wrkflw_validate``, ``run_act_list``, ``evaluate_workflow_cases``,
    ``extract_path_filter_regexes``, ``run_workflow_tiers``) for downstream
    ``tests/ci/test_workflows.py`` suites.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from hexaqual.domain.workflows import (
    WorkflowAuditReport,
    WorkflowCheckStatus,
    WorkflowFinding,
    WorkflowTestCase,
)
from hexaqual.ports.workflows import WorkflowAuditorPort

TIER_ORDER: tuple[str, ...] = ("logic", "lint", "graph", "deep")


def find_workflow_tool(name: str) -> str | None:
    """Resolve an external workflow CLI binary from ``PATH`` or mise shims.

    Args:
        name: Executable name (e.g. ``actionlint``, ``wrkflw``, ``act``).

    Returns:
        Absolute executable path if found, otherwise ``None``.
    """
    found = shutil.which(name)
    if found:
        return found
    shim = Path.home() / ".local" / "share" / "mise" / "shims" / name
    return str(shim) if shim.is_file() else None


def _rel_path(path: Path, repo_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(repo_root.resolve()))
    except ValueError:
        return str(path)


def _discover_action_files(repo_root: Path) -> list[Path]:
    files: list[Path] = []
    workflows_dir = repo_root / ".github" / "workflows"
    if workflows_dir.is_dir():
        for ext in ("*.yml", "*.yaml"):
            files.extend(workflows_dir.glob(ext))

    for root_action in ("action.yml", "action.yaml"):
        candidate = repo_root / root_action
        if candidate.is_file():
            files.append(candidate)

    actions_dir = repo_root / ".github" / "actions"
    if actions_dir.is_dir():
        for ext in ("action.yml", "action.yaml"):
            files.extend(actions_dir.rglob(ext))

    return sorted({p.resolve() for p in files if p.is_file()})


def _parse_actionlint_json(stdout: str, repo_root: Path) -> tuple[WorkflowFinding, ...]:
    """Parse ``actionlint -format '{{json .}}'`` JSON output into WorkflowFinding tuples."""
    raw = stdout.strip()
    if not raw:
        return ()
    try:
        entries = json.loads(raw)
    except json.JSONDecodeError:
        return (
            WorkflowFinding(
                tool="actionlint",
                file_path=".github/workflows",
                kind="parse-error",
                message=raw,
            ),
        )
    if not isinstance(entries, list):
        return ()
    findings: list[WorkflowFinding] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        filepath = str(entry.get("filepath") or ".github/workflows")
        findings.append(
            WorkflowFinding(
                tool="actionlint",
                file_path=_rel_path(repo_root / filepath, repo_root),
                line=entry.get("line"),
                column=entry.get("column"),
                kind=str(entry.get("kind") or "error"),
                message=str(entry.get("message") or ""),
            )
        )
    return tuple(findings)


def run_actionlint(
    repo_root: Path,
    files: Sequence[Path] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute ``actionlint`` on workflow files under ``repo_root``.

    Args:
        repo_root: Repository root directory.
        files: Optional explicit workflow file paths.

    Returns:
        CompletedProcess containing return code, stdout, and stderr.

    Raises:
        FileNotFoundError: If ``actionlint`` is not installed.
    """
    actionlint_bin = find_workflow_tool("actionlint")
    if actionlint_bin is None:
        raise FileNotFoundError("actionlint binary not found on PATH or mise shims")
    cmd = [actionlint_bin]
    if files:
        cmd.extend(str(f) for f in files)
    return subprocess.run(cmd, cwd=repo_root, capture_output=True, text=True, check=False)


def run_wrkflw_validate(repo_root: Path) -> subprocess.CompletedProcess[str]:
    """Execute ``wrkflw validate`` on ``repo_root/.github/workflows``.

    Args:
        repo_root: Repository root directory.

    Returns:
        CompletedProcess containing return code, stdout, and stderr.

    Raises:
        FileNotFoundError: If ``wrkflw`` is not installed.
    """
    wrkflw_bin = find_workflow_tool("wrkflw")
    if wrkflw_bin is None:
        raise FileNotFoundError("wrkflw binary not found on PATH or mise shims")
    return subprocess.run(
        [wrkflw_bin, "validate"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )


def run_act_list(
    repo_root: Path,
    workflow_file: str,
    event_name: str,
    event_payload: dict[str, Any],
    tmp_dir: Path,
) -> set[str]:
    """Execute ``act -l`` with ``DOCKER_HOST=""`` and return scheduled job IDs.

    Args:
        repo_root: Repository root directory.
        workflow_file: Workflow filename under ``.github/workflows/``.
        event_name: Triggering GitHub event name.
        event_payload: Synthetic GitHub webhook payload dict.
        tmp_dir: Temporary directory for writing the event payload JSON.

    Returns:
        Set of job IDs scheduled by ``act -l``.

    Raises:
        FileNotFoundError: If ``act`` is not installed.
        RuntimeError: If ``act -l`` exits non-zero.
    """
    act_bin = find_workflow_tool("act")
    if act_bin is None:
        raise FileNotFoundError("act binary not found on PATH or mise shims")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    event_file = tmp_dir / f"{workflow_file}.{event_name}.json"
    event_file.write_text(json.dumps(event_payload), encoding="utf-8")

    res = subprocess.run(
        [
            act_bin,
            "-l",
            "-W",
            f".github/workflows/{workflow_file}",
            "-e",
            str(event_file),
            event_name,
        ],
        cwd=repo_root,
        env={**os.environ, "DOCKER_HOST": ""},
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"act -l failed:\n{res.stdout}\n{res.stderr}")

    scheduled: set[str] = set()
    for line in res.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].isdigit():
            scheduled.add(parts[1])
    return scheduled


def evaluate_workflow_cases(
    repo_root: Path,
    cases: Sequence[WorkflowTestCase],
    tmp_dir: Path,
) -> list[str]:
    """Evaluate a sequence of ``WorkflowTestCase`` scenarios via ``act -l``.

    Args:
        repo_root: Repository root directory.
        cases: Declarative workflow test cases.
        tmp_dir: Scratch directory for synthetic event payloads.

    Returns:
        List of failure messages (empty list if all cases pass).
    """
    failures: list[str] = []
    for case in cases:
        scheduled = run_act_list(
            repo_root=repo_root,
            workflow_file=case.workflow_file,
            event_name=case.event_name,
            event_payload=case.build_event_payload(),
            tmp_dir=tmp_dir,
        )
        for job_id in case.expected_jobs_run:
            if job_id not in scheduled:
                failures.append(
                    f"[{case.name}] expected job {job_id!r} to run, got {sorted(scheduled)}"
                )
        for job_id in case.expected_jobs_skipped:
            if job_id in scheduled:
                failures.append(
                    f"[{case.name}] expected job {job_id!r} to be skipped, but it was scheduled"
                )
    return failures


def extract_path_filter_regexes(
    ci_data: dict[str, Any],
    job_id: str = "changes",
    step_id: str = "filter",
) -> dict[str, re.Pattern[str]]:
    """Extract grep-based path-filter regexes from a workflow's ``changes`` job.

    Args:
        ci_data: Parsed YAML dictionary of a GitHub Actions workflow.
        job_id: Job containing the path-filter step.
        step_id: Step ID containing ``grep -qE '<pattern>'`` assignments.

    Returns:
        Mapping of output variable name to compiled regular expression.
    """
    changes_steps = ci_data["jobs"][job_id]["steps"]
    filter_step = next(s for s in changes_steps if s.get("id") == step_id)
    script = str(filter_step["run"])
    matches = re.findall(r"grep -qE '([^']+)'\s*;\s*then\s*\n\s*(\w+)=\"true\"", script)
    return {name: re.compile(pattern) for pattern, name in matches}


def _expand_tiers(raw_tiers: Sequence[str] | None) -> list[str]:
    if not raw_tiers:
        return ["logic", "lint", "graph"]
    requested: set[str] = set()
    for item in raw_tiers:
        for part in item.split(","):
            name = part.strip().lower()
            if name == "all":
                requested.update(TIER_ORDER)
            elif name in TIER_ORDER:
                requested.add(name)
            else:
                msg = f"Unknown tier {name!r}; choose from {', '.join((*TIER_ORDER, 'all'))}."
                raise ValueError(msg)
    return [t for t in TIER_ORDER if t in requested]


def _run_pytest_subset(repo_root: Path, paths: Sequence[str], expr: str) -> int:
    existing = [p for p in paths if (repo_root / p).exists()]
    if not existing:
        return 0
    cmd = [sys.executable, "-m", "pytest", *existing, "-k", expr, "-n", "0", "-v"]
    return subprocess.run(cmd, cwd=repo_root, check=False).returncode


def _run_deep_tier(repo_root: Path) -> int:
    has_docker = Path("/var/run/docker.sock").exists() or bool(os.environ.get("DOCKER_HOST"))
    act_bin = find_workflow_tool("act")
    if has_docker and act_bin is not None:
        return subprocess.run([act_bin, "-n"], cwd=repo_root, check=False).returncode
    wrkflw_bin = find_workflow_tool("wrkflw")
    if wrkflw_bin is not None:
        return subprocess.run(
            [wrkflw_bin, "run", "--runtime", "emulation"],
            cwd=repo_root,
            check=False,
        ).returncode
    return 0


def run_workflow_tiers(
    repo_root: Path,
    tiers: Sequence[str] = ("logic", "lint", "graph"),
    test_paths: Sequence[str] = ("tests/ci", "tests/github"),
) -> int:
    """Execute one or more local workflow validation tiers.

    Args:
        repo_root: Repository root directory.
        tiers: Tier names (``logic``, ``lint``, ``graph``, ``deep``, or ``all``).
        test_paths: Pytest directories containing workflow/action tests.

    Returns:
        Zero if all executed tiers pass, otherwise the first non-zero exit code.
    """
    for tier in _expand_tiers(tiers):
        if tier == "logic":
            rc = _run_pytest_subset(repo_root, test_paths, "blast_radius")
            if rc != 0:
                return rc
        elif tier == "lint":
            auditor = SubprocessWorkflowAuditorAdapter()
            report = auditor.check_workflows(repo_root=repo_root)
            if not report.passed:
                return 1
        elif tier == "graph":
            wrkflw_bin = find_workflow_tool("wrkflw")
            if wrkflw_bin is not None:
                rc = run_wrkflw_validate(repo_root).returncode
                if rc != 0:
                    return rc
            rc = _run_pytest_subset(repo_root, test_paths, "not blast_radius")
            if rc != 0:
                return rc
        elif tier == "deep":
            rc = _run_deep_tier(repo_root)
            if rc != 0:
                return rc
    return 0


class SubprocessWorkflowAuditorAdapter(WorkflowAuditorPort):
    """Concrete ``WorkflowAuditorPort`` invoking ``actionlint`` via subprocess."""

    def discover_workflow_files(self, repo_root: Path) -> tuple[Path, ...]:
        """Discover workflow and composite action YAML files under ``repo_root``."""
        return tuple(_discover_action_files(repo_root))

    def check_workflows(
        self,
        repo_root: Path,
        files: tuple[Path, ...] = (),
        strict: bool = False,
    ) -> WorkflowAuditReport:
        """Run ``actionlint`` against discovered or explicit workflow files."""
        start = time.monotonic()
        targets = sorted(p.resolve() for p in files) if files else _discover_action_files(repo_root)
        rel_targets = tuple(_rel_path(p, repo_root) for p in targets)
        if not targets:
            return WorkflowAuditReport(
                status=WorkflowCheckStatus.SKIP,
                files_checked=(),
                duration_seconds=time.monotonic() - start,
                message="No GitHub Actions workflow or action files discovered.",
            )

        actionlint_bin = find_workflow_tool("actionlint")
        if actionlint_bin is None:
            status = WorkflowCheckStatus.FAIL if strict else WorkflowCheckStatus.SKIP
            return WorkflowAuditReport(
                status=status,
                tool_bin=None,
                files_checked=rel_targets,
                duration_seconds=time.monotonic() - start,
                message="actionlint binary not installed (install via mise or GitHub Releases).",
            )

        # actionlint natively checks all .github/workflows/*.yml when invoked with no paths,
        # and accepts explicit file paths (e.g. from pre-commit) as positional arguments.
        workflow_only = [p for p in targets if ".github/workflows" in p.as_posix()]
        if not workflow_only:
            return WorkflowAuditReport(
                status=WorkflowCheckStatus.PASS,
                tool_bin=actionlint_bin,
                files_checked=rel_targets,
                duration_seconds=time.monotonic() - start,
                message="Composite action files discovered; no .github/workflows/*.yml to lint.",
            )

        res = subprocess.run(
            [actionlint_bin, "-format", "{{json .}}", *(str(p) for p in workflow_only)],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        duration = time.monotonic() - start
        findings = _parse_actionlint_json(res.stdout, repo_root)
        if res.returncode != 0 or findings:
            return WorkflowAuditReport(
                status=WorkflowCheckStatus.FAIL,
                tool_bin=actionlint_bin,
                files_checked=rel_targets,
                findings=findings,
                duration_seconds=duration,
                message=res.stderr.strip() or f"actionlint reported {len(findings)} issue(s).",
            )
        return WorkflowAuditReport(
            status=WorkflowCheckStatus.PASS,
            tool_bin=actionlint_bin,
            files_checked=rel_targets,
            duration_seconds=duration,
            message=f"Validated {len(workflow_only)} workflow file(s) cleanly.",
        )


__all__ = [
    "evaluate_workflow_cases",
    "extract_path_filter_regexes",
    "find_workflow_tool",
    "run_act_list",
    "run_actionlint",
    "run_workflow_tiers",
    "run_wrkflw_validate",
    "SubprocessWorkflowAuditorAdapter",
    "TIER_ORDER",
]
