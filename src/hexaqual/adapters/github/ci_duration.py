"""GitHub Actions CI run duration analyzer and Mermaid trend visualizer.

Notes/Architectural Intent:
    Queries GitHub CLI (`gh`) for real-time workflow job durations and historical
    wall-clock run times on the primary branch. Generates Markdown summary tables
    and Mermaid `xychart-beta` line charts for CI step summaries and regression alerts.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

__all__ = [
    "CiJobMetric",
    "CiRunMetric",
    "DASHBOARD_MARKER",
    "fetch_ci_history",
    "fetch_current_run_jobs",
    "format_duration",
    "generate_ci_duration_markdown",
    "parse_async_results",
    "post_or_update_pr_comment",
]

DASHBOARD_MARKER = "<!-- hexaqual-ci-dashboard -->"


@dataclass(frozen=True)
class CiJobMetric:
    """Parsed GitHub Actions job execution record."""

    name: str
    duration_seconds: int
    status: str
    conclusion: str


@dataclass(frozen=True)
class CiRunMetric:
    """Historical CI workflow run execution record."""

    run_id: str
    label: str
    duration_seconds: int
    conclusion: str
    created_at: str


def format_duration(seconds: float) -> str:
    """Format duration in seconds into human-readable minutes and seconds.

    Args:
        seconds: Duration in seconds.

    Returns:
        Formatted duration string (e.g. '45s', '3m 12s').
    """
    total_secs = max(0, int(seconds))
    mins = total_secs // 60
    secs = total_secs % 60
    if mins > 0:
        return f"{mins}m {secs:02d}s"
    return f"{secs}s"


def _parse_iso(timestamp_str: str) -> datetime:
    """Parse ISO 8601 UTC timestamp string."""
    return datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))


def fetch_current_run_jobs(run_id: str | None = None) -> dict[str, Any] | None:
    """Query GitHub CLI for current workflow execution details.

    Args:
        run_id: Optional GitHub Actions run databaseId. Defaults to GITHUB_RUN_ID env var.

    Returns:
        Dictionary containing run status, createdAt, updatedAt, and job details, or None on failure.
    """
    if not shutil.which("gh"):
        return None

    target_id = run_id or os.environ.get("GITHUB_RUN_ID")
    if not target_id:
        return None

    cmd = [
        "gh",
        "run",
        "view",
        str(target_id),
        "--json",
        "jobs,createdAt,updatedAt,status,conclusion",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(res.stdout)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def fetch_ci_history(
    workflow: str = "CI",
    branch: str = "main",
    limit: int = 10,
) -> list[CiRunMetric]:
    """Query GitHub CLI for recent completed CI runs on target branch.

    Args:
        workflow: Workflow name or filename.
        branch: Git branch name.
        limit: Maximum number of recent runs to query.

    Returns:
        List of CiRunMetric instances ordered chronologically (oldest to newest).
    """
    if not shutil.which("gh"):
        return []

    cmd = [
        "gh",
        "run",
        "list",
        f"--workflow={workflow}",
        f"--branch={branch}",
        f"--limit={limit}",
        "--json",
        "databaseId,createdAt,updatedAt,conclusion",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        raw_runs = json.loads(res.stdout)
        if not isinstance(raw_runs, list):
            return []

        runs: list[CiRunMetric] = []
        for r in raw_runs:
            created = r.get("createdAt")
            updated = r.get("updatedAt")
            db_id = str(r.get("databaseId", ""))
            concl = r.get("conclusion") or "unknown"
            if created and updated and db_id:
                try:
                    c_dt = _parse_iso(created)
                    u_dt = _parse_iso(updated)
                    sec = max(0, int((u_dt - c_dt).total_seconds()))
                    runs.append(
                        CiRunMetric(
                            run_id=db_id,
                            label=f"#{db_id[-5:]}",
                            duration_seconds=sec,
                            conclusion=concl,
                            created_at=created,
                        )
                    )
                except (ValueError, TypeError) as exc:
                    logging.getLogger(__name__).debug(
                        "Skipping malformed CI run %s: %s", db_id, exc
                    )
                    continue

        # gh run list returns newest first; reverse for chronological order
        runs.reverse()
        return runs
    except Exception:
        return []


def _format_job_status_badge(conclusion: str, status: str) -> str:
    """Format job status badge icon and label."""
    if conclusion == "success":
        return "✅ Passed"
    if conclusion in ("failure", "timed_out"):
        return "❌ Failed"
    if conclusion == "skipped":
        return "⏭️ Skipped"
    if conclusion == "cancelled":
        return "🛑 Cancelled"
    return f"⏳ {status.capitalize()}"


def _format_async_status_badge(status: str) -> str:
    """Format status badge for an async/cluster run or slice."""
    norm = status.strip().upper()
    if norm in ("COMPLETED", "SUCCEEDED", "PASSED", "SUCCESS"):
        return "✅ Passed"
    if norm in ("FAILED", "FAILURE", "ERROR", "TIMED_OUT"):
        return "❌ Failed"
    if norm in ("CANCELLED", "CANCELED"):
        return "🛑 Cancelled"
    if norm == "SKIPPED":
        return "⏭️ Skipped"
    return f"⏳ {norm.capitalize() if norm else 'Pending'}"


def _is_async_failed_status(status: str | None) -> bool:
    """Return True when an async terminal status represents a failure or cancellation."""
    if not status:
        return False
    return status.strip().upper() in (
        "FAILED",
        "FAILURE",
        "ERROR",
        "TIMED_OUT",
        "CANCELLED",
        "CANCELED",
    )


def _is_async_submitted_job(job_name: str, conclusion: str) -> bool:
    """Return True for successful Part 1 jobs that only dispatched async cluster work."""
    return conclusion == "success" and "mutation testing" in job_name.lower()


def parse_async_results(raw: str | None) -> list[dict[str, Any]]:
    """Parse async/cluster slice results from an inline JSON string or file path.

    Args:
        raw: Optional inline JSON array string or path to a JSON file.

    Returns:
        List of slice result dictionaries, or an empty list if absent or invalid.

    Notes/Architectural Intent:
        Degrades gracefully on missing or malformed payloads so CI duration
        summaries never fail the reporting step.
    """
    if not raw or not raw.strip():
        return []
    text = raw.strip()
    try:
        if os.path.isfile(text):
            with open(text, encoding="utf-8") as f:
                text = f.read()
        data = json.loads(text)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict)]


def _render_async_results_section(
    async_status: str | None,
    async_summary: str | None,
    async_results: list[dict[str, Any]] | None,
) -> list[str]:
    """Generate Markdown section summarizing finalized async/cluster execution."""
    if not async_status and not async_summary and not async_results:
        return []
    lines: list[str] = ["#### 🛰️ Async / Cluster Execution Results", ""]
    if async_status:
        badge = _format_async_status_badge(async_status)
        lines.append(f"**Overall Status:** {badge} (`{async_status.strip().upper()}`)")
    if async_summary:
        lines.append(f"**Summary:** {async_summary.strip()}")
    if async_status or async_summary:
        lines.append("")

    if async_results:
        lines.extend(["| Slice | Duration | Status | Error |", "|---|---|---|---|"])
        for entry in async_results:
            slice_id = str(entry.get("id") or entry.get("slice_id") or "unknown")
            dur_raw = entry.get("duration_seconds")
            dur_str = (
                format_duration(float(dur_raw))
                if isinstance(dur_raw, int | float) and dur_raw >= 0
                else "—"
            )
            status_str = _format_async_status_badge(str(entry.get("status") or ""))
            raw_err = str(entry.get("error") or "").replace("\n", " ").replace("|", "\\|").strip()
            err_str = f"`{raw_err[:120]}`" if raw_err else "—"
            lines.append(f"| `{slice_id}` | {dur_str} | {status_str} | {err_str} |")
        lines.append("")
    return lines


def _format_job_duration(started_at: str | None, completed_at: str | None) -> str:
    """Calculate formatted duration string between two ISO timestamps.

    If completed_at is missing or identical to started_at for an in-progress job,
    computes elapsed duration against current UTC timestamp.
    """
    if not started_at:
        return "—"
    try:
        s_dt = _parse_iso(started_at)
        if completed_at:
            c_dt = _parse_iso(completed_at)
            sec = (c_dt - s_dt).total_seconds()
            if sec > 0:
                return format_duration(sec)
        now_dt = datetime.now(UTC)
        elapsed = max(1, int((now_dt - s_dt).total_seconds()))
        return format_duration(elapsed)
    except Exception:
        return "—"


def _calculate_wall_clock(current_run_data: dict[str, Any] | None) -> str | None:
    """Extract total pipeline wall-clock time from workflow run timestamps."""
    if not current_run_data:
        return None
    c_at = current_run_data.get("createdAt")
    u_at = current_run_data.get("updatedAt")
    if not c_at:
        return None
    try:
        status = current_run_data.get("status")
        if status == "in_progress" or not u_at:
            now_dt = datetime.now(UTC)
            sec = max(0, int((now_dt - _parse_iso(c_at)).total_seconds()))
            return format_duration(sec)
        sec = (_parse_iso(u_at) - _parse_iso(c_at)).total_seconds()
        return format_duration(sec)
    except Exception:
        return None


def _extract_workflow_jobs(workflow_path: str) -> dict[str, Any]:
    """Parse workflow YAML definition to retrieve job dependency specifications."""
    if not os.path.isfile(workflow_path):
        return {}
    try:
        import yaml

        with open(workflow_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if isinstance(data, dict):
            raw_jobs = data.get("jobs", {})
            return raw_jobs if isinstance(raw_jobs, dict) else {}
        return {}
    except Exception:
        return {}


def _resolve_job_node_class(conclusion: str, status: str) -> str:
    """Determine Mermaid style class based on job execution outcome."""
    if conclusion == "success":
        return "passed"
    if conclusion in ("failure", "timed_out"):
        return "failed"
    if conclusion == "skipped":
        return "skipped"
    if conclusion == "cancelled":
        return "cancelled"
    return "running"


def _normalize_name(name: str) -> str:
    """Normalize workflow job name for case and matrix key lookups."""
    return re.sub(r"\s+", " ", name.split("(")[0].strip().lower())


def _build_job_key_mapping(jobs_def: dict[str, Any]) -> dict[str, str]:
    """Map normalized job names and IDs to their workflow definition keys."""
    key_by_norm: dict[str, str] = {}
    for k, v in jobs_def.items():
        if isinstance(v, dict):
            key_by_norm[_normalize_name(v.get("name", k))] = k
            key_by_norm[k.lower()] = k
    return key_by_norm


def _render_graph_nodes(
    processed_jobs: list[dict[str, str]],
) -> tuple[list[str], dict[str, str]]:
    """Render Mermaid nodes and record node IDs by job name."""
    node_lines: list[str] = []
    job_node_ids: dict[str, str] = {}
    for j in processed_jobs:
        name = j["name"]
        nid = re.sub(r"[^a-zA-Z0-9_]", "_", name).strip("_").lower()
        job_node_ids[name] = nid
        cls_name = _resolve_job_node_class(j.get("conclusion", ""), j.get("status", ""))
        dur = j.get("duration", "—")
        node_lines.append(f'    {nid}["{name}<br/><b>{dur}</b>"]:::{cls_name}')
    return node_lines, job_node_ids


def _render_job_edges(
    child_job: dict[str, str],
    processed_jobs: list[dict[str, str]],
    jobs_def: dict[str, Any],
    key_by_norm: dict[str, str],
    job_node_ids: dict[str, str],
    rendered_edges: set[str],
) -> list[str]:
    """Render incoming dependency edges for a specific child job."""
    child_name = child_job["name"]
    child_id = job_node_ids.get(child_name)
    j_key = key_by_norm.get(_normalize_name(child_name))
    if not child_id or not j_key or j_key not in jobs_def:
        return []

    needs = jobs_def[j_key].get("needs", [])
    needs_list = [needs] if isinstance(needs, str) else (needs if isinstance(needs, list) else [])
    edge_lines: list[str] = []
    for p_key in needs_list:
        for pj in processed_jobs:
            if key_by_norm.get(_normalize_name(pj["name"])) == p_key:
                p_id = job_node_ids.get(pj["name"])
                edge_str = f"    {p_id} --> {child_id}"
                if edge_str not in rendered_edges:
                    rendered_edges.add(edge_str)
                    edge_lines.append(edge_str)
    return edge_lines


def _render_execution_graph(
    processed_jobs: list[dict[str, str]],
    workflow_path: str = ".github/workflows/ci.yml",
) -> list[str]:
    """Generate Mermaid flowchart visualizing actual execution outcomes and durations."""
    if not processed_jobs:
        return []

    jobs_def = _extract_workflow_jobs(workflow_path)
    key_by_norm = _build_job_key_mapping(jobs_def)
    node_lines, job_node_ids = _render_graph_nodes(processed_jobs)

    lines = [
        "#### 🗺️ Executed CI Workflow Graph",
        "",
        "```mermaid",
        "flowchart TD",
        *node_lines,
        "",
    ]

    rendered_edges: set[str] = set()
    for j in processed_jobs:
        edges = _render_job_edges(
            j, processed_jobs, jobs_def, key_by_norm, job_node_ids, rendered_edges
        )
        lines.extend(edges)

    lines.extend(
        [
            "",
            "    classDef passed fill:#d4edda,stroke:#28a745,stroke-width:2px,color:#155724;",
            "    classDef failed fill:#f8d7da,stroke:#dc3545,stroke-width:2px,color:#721c24;",
            "    classDef skipped fill:#e2e3e5,stroke:#6c757d,stroke-width:1px,color:#383d41;",
            "    classDef running fill:#fff3cd,stroke:#ffc107,stroke-width:2px,color:#856404;",
            "    classDef cancelled fill:#f8d7da,stroke:#6c757d,stroke-width:2px,color:#721c24;",
            "```",
            "",
        ]
    )
    return lines


def _render_duration_chart(history_runs: list[CiRunMetric] | None) -> list[str]:
    """Generate Mermaid line chart block for historical CI runs."""
    if not history_runs:
        return []
    successful_runs = [r for r in history_runs if r.conclusion == "success"]
    if len(successful_runs) < 2:
        return []

    x_labels = [r.label for r in successful_runs]
    y_durations = [r.duration_seconds for r in successful_runs]

    min_y = max(0, int(min(y_durations) * 0.8))
    max_y = int(max(y_durations) * 1.2) + 1

    return [
        "#### 📈 CI Duration Trend Over Time (Main Branch)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "CI Wall-Clock Duration Trend (Seconds)"',
        f"    x-axis {json.dumps(x_labels)}",
        f'    y-axis "Duration (seconds)" {min_y} --> {max_y}',
        f"    line {y_durations}",
        "```",
        "",
    ]


def _resolve_repo(repo: str | None = None) -> str | None:
    """Resolve GitHub owner/repo identifier."""
    if repo:
        return repo
    env_repo = os.environ.get("GITHUB_REPOSITORY")
    if env_repo:
        return env_repo
    try:
        res = subprocess.run(
            ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip() or None
    except Exception:
        return None


def post_or_update_pr_comment(
    pr_number: int | str,
    markdown_content: str,
    repo: str | None = None,
) -> bool:
    """Post or update an in-place PR status dashboard comment.

    Args:
        pr_number: Pull request number.
        markdown_content: Dashboard markdown body to publish.
        repo: Optional 'owner/repo' identifier. Defaults to GITHUB_REPOSITORY env var.

    Returns:
        True if comment was created or updated successfully, False otherwise.
    """
    if not shutil.which("gh"):
        return False

    target_repo = _resolve_repo(repo)
    if not target_repo:
        return False

    body = f"{DASHBOARD_MARKER}\n{markdown_content}"
    try:
        list_cmd = [
            "gh",
            "api",
            f"repos/{target_repo}/issues/{pr_number}/comments",
            "--jq",
            f'.[] | select(.body | contains("{DASHBOARD_MARKER}")) | .id',
        ]
        res = subprocess.run(list_cmd, capture_output=True, text=True, check=True)
        comment_ids = [cid.strip() for cid in res.stdout.strip().splitlines() if cid.strip()]
        if comment_ids:
            patch_cmd = [
                "gh",
                "api",
                "--method",
                "PATCH",
                f"repos/{target_repo}/issues/comments/{comment_ids[0]}",
                "-f",
                f"body={body}",
            ]
            subprocess.run(patch_cmd, capture_output=True, text=True, check=True)
        else:
            post_cmd = [
                "gh",
                "api",
                "--method",
                "POST",
                f"repos/{target_repo}/issues/{pr_number}/comments",
                "-f",
                f"body={body}",
            ]
            subprocess.run(post_cmd, capture_output=True, text=True, check=True)
        return True
    except Exception:
        return False


def _process_single_job(
    j: dict[str, Any],
    any_failed: bool,
    *,
    async_mode: bool = False,
    async_status: str | None = None,
) -> tuple[str, dict[str, str]]:
    """Format table row and processed metadata for a single workflow job."""
    j_name = j.get("name", "Unknown Job")
    j_status = j.get("status", "unknown")
    j_concl = j.get("conclusion") or j_status
    if j_status == "in_progress" and ("CI Success" in j_name or not j.get("conclusion")):
        j_concl = "failure" if any_failed else "success"
        j_status = "completed"
    dur_str = _format_job_duration(j.get("startedAt"), j.get("completedAt"))
    if async_mode and not async_status and _is_async_submitted_job(j_name, j_concl):
        icon = "⏳ Submitted (Async)"
    else:
        icon = _format_job_status_badge(j_concl, j_status)
    row = f"| `{j_name}` | {dur_str} | {icon} |"
    info = {
        "name": j_name,
        "duration": dur_str,
        "status": j_status,
        "conclusion": j_concl,
    }
    return row, info


def _render_jobs_table(
    jobs: list[dict[str, Any]],
    any_failed: bool,
    *,
    async_mode: bool = False,
    async_status: str | None = None,
) -> tuple[list[str], list[dict[str, str]]]:
    """Generate Markdown duration table rows and processed jobs list."""
    if not jobs:
        return [], []
    table_lines: list[str] = ["| Job / Stage | Duration | Status |", "|---|---|---|"]
    processed: list[dict[str, str]] = []
    for j in jobs:
        row, info = _process_single_job(
            j, any_failed, async_mode=async_mode, async_status=async_status
        )
        table_lines.append(row)
        processed.append(info)
    table_lines.append("")
    return table_lines, processed


def generate_ci_duration_markdown(
    current_run_data: dict[str, Any] | None,
    history_runs: list[CiRunMetric] | None = None,
    workflow_path: str = ".github/workflows/ci.yml",
    *,
    async_mode: bool = False,
    async_status: str | None = None,
    async_summary: str | None = None,
    async_results: list[dict[str, Any]] | None = None,
) -> str:
    """Generate GitHub Flavored Markdown summary report for CI durations.

    Args:
        current_run_data: Execution data for the current run.
        history_runs: List of historical CI runs for trend line charting.
        workflow_path: Optional path to the workflow YAML file.
        async_mode: When True and ``async_status`` is unset, label dispatched
            mutation jobs as ``Submitted (Async)`` instead of ``Passed``.
        async_status: Optional terminal status from an async/cluster callback.
        async_summary: Optional concise summary text from the async callback.
        async_results: Optional list of per-slice result dicts (``id``, ``status``,
            ``duration_seconds``, ``error``).

    Returns:
        Markdown string suitable for $GITHUB_STEP_SUMMARY and PR comments.
    """
    jobs = current_run_data.get("jobs", []) if current_run_data else []
    any_failed = any(
        j.get("conclusion") in ("failure", "timed_out", "cancelled") for j in jobs
    ) or _is_async_failed_status(async_status)
    header = (
        "### ❌ CI Pipeline Execution & Duration Breakdown (Failed)"
        if any_failed
        else "### ⏱️ CI Pipeline Execution & Duration Breakdown"
    )
    lines: list[str] = [header, ""]

    table_lines, processed_jobs = _render_jobs_table(
        jobs, any_failed, async_mode=async_mode, async_status=async_status
    )
    lines.extend(table_lines)

    async_lines = _render_async_results_section(async_status, async_summary, async_results)
    if async_lines:
        lines.extend(async_lines)

    total_wall_clock = _calculate_wall_clock(current_run_data)
    if total_wall_clock:
        lines.extend([f"**Total Pipeline Wall-Clock Duration:** `{total_wall_clock}`", ""])

    graph_lines = _render_execution_graph(processed_jobs, workflow_path=workflow_path)
    if graph_lines:
        lines.extend(graph_lines)

    chart_lines = _render_duration_chart(history_runs)
    if chart_lines:
        lines.extend(chart_lines)

    return "\n".join(lines)
