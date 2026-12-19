"""Subprocess and filesystem runner adapter implementing IacAuditorPort.

Notes/Architectural Intent:
    Discovers OpenTofu/Terraform modules, Dockerfiles, Kubernetes/Helm manifests,
    and shell scripts while skipping build/VCS/virtualenv directories. Executes
    ``tofu``/``terraform``, ``tflint``, ``trivy``, ``checkov``, ``hadolint``, and
    ``shellcheck`` strictly via argument lists (never ``shell=True``) and normalizes
    JSON diagnostics into domain ``IacToolResult`` and ``IacFinding`` objects.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from hexaqual.domain.iac import (
    IacCategory,
    IacCheckStatus,
    IacToolName,
    IacToolResult,
)

__all__ = [
    "IGNORED_IAC_DIRS",
]

IGNORED_IAC_DIRS: frozenset[str] = frozenset(
    {
        ".benchmarks",
        ".cache",
        ".complexipy_cache",
        ".git",
        ".hexaflow",
        ".hg",
        ".hypothesis",
        ".import_linter_cache",
        ".mypy_cache",
        ".nox",
        ".pytest_cache",
        ".ruff_cache",
        ".svn",
        ".terraform",
        ".terragrunt-cache",
        ".tox",
        ".venv",
        "build",
        "coverage",
        "dist",
        "graphify-out",
        "node_modules",
        "site",
        "venv",
    }
)

_K8S_API_VERSION_RE = re.compile(r"^apiVersion:\s+\S+", re.MULTILINE)
_K8S_KIND_RE = re.compile(r"^kind:\s+\S+", re.MULTILINE)


def _format_rel_path(path: Path, repo_root: Path) -> str:
    """Format a path relative to ``repo_root`` when possible."""
    try:
        return str(path.resolve().relative_to(repo_root.resolve()))
    except ValueError:
        return str(path)


def _execute_subprocess(
    cmd: list[str],
    cwd: Path | None = None,
) -> tuple[int, str, str, float]:
    """Execute a subprocess safely without a shell and measure wall-clock duration.

    Args:
        cmd: Argument vector with binary at index 0.
        cwd: Optional working directory.

    Returns:
        Tuple of ``(returncode, stdout, stderr, duration_seconds)``.
    """
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr, time.perf_counter() - start
    except OSError as exc:
        return 1, "", str(exc), time.perf_counter() - start


def _resolve_tofu_binary() -> tuple[str, str | None]:
    """Resolve OpenTofu (``tofu``) or fallback Terraform (``terraform``) binary."""
    tofu_path = shutil.which("tofu")
    if tofu_path:
        return "tofu", tofu_path
    tf_path = shutil.which("terraform")
    if tf_path:
        return "terraform", tf_path
    return "tofu", None


def _resolve_tool_binary(tool: IacToolName) -> tuple[str, str | None]:
    """Resolve binary name and path for a given ``IacToolName``."""
    if tool in (IacToolName.TOFU_FMT, IacToolName.TOFU_VALIDATE):
        return _resolve_tofu_binary()
    if tool in (IacToolName.CHECKOV, IacToolName.PROWLER):
        binary = tool.value
        venv_bin = Path(sys.executable).parent / binary
        if venv_bin.is_file():
            return binary, str(venv_bin)
        return binary, shutil.which(binary)

    binary_map = {
        IacToolName.TFLINT: "tflint",
        IacToolName.TRIVY: "trivy",
        IacToolName.HADOLINT: "hadolint",
        IacToolName.SHELLCHECK: "shellcheck",
    }
    binary = binary_map[tool]
    return binary, shutil.which(binary)


def _missing_binary_result(
    tool: IacToolName,
    category: IacCategory,
    binary: str,
    strict: bool,
) -> IacToolResult:
    """Construct a SKIP or FAIL result when an external IaC tool binary is unavailable."""
    msg = f"'{binary}' binary not found on PATH"
    if strict:
        return IacToolResult(
            tool=tool,
            category=category,
            status=IacCheckStatus.FAIL,
            details=msg,
            error_output=f"{msg}; strict mode requires all active IaC tools to be installed.",
        )
    return IacToolResult(
        tool=tool,
        category=category,
        status=IacCheckStatus.SKIP,
        details=msg,
    )


def _no_assets_result(tool: IacToolName, category: IacCategory, label: str) -> IacToolResult:
    """Construct a SKIP result when no matching IaC artifacts were discovered."""
    return IacToolResult(
        tool=tool,
        category=category,
        status=IacCheckStatus.SKIP,
        details=f"No {label} discovered",
    )


def _deduplicate_ancestor_dirs(dirs: tuple[Path, ...]) -> tuple[Path, ...]:
    """Remove directories that are already nested under another directory in ``dirs``."""
    ordered = sorted({d.resolve() for d in dirs}, key=lambda p: (len(p.parts), str(p)))
    kept: list[Path] = []
    for candidate in ordered:
        if any(parent == candidate or parent in candidate.parents for parent in kept):
            continue
        kept.append(candidate)
    return tuple(sorted(kept))


def _resolve_scan_roots(repo_root: Path, paths: tuple[Path, ...]) -> list[Path]:
    """Resolve discovery roots relative to ``repo_root`` while preserving order."""
    if not paths:
        return [repo_root.resolve()]
    roots: list[Path] = []
    seen: set[Path] = set()
    for raw in paths:
        resolved = raw.resolve() if raw.is_absolute() else (repo_root / raw).resolve()
        if resolved.exists() and resolved not in seen:
            seen.add(resolved)
            roots.append(resolved)
    return roots


def _iter_candidate_files(scan_roots: list[Path]) -> list[Path]:
    """Collect candidate files across ``scan_roots`` skipping ``IGNORED_IAC_DIRS``."""
    collected: list[Path] = []
    seen: set[Path] = set()
    for root in scan_roots:
        if root.is_file():
            if not any(part in IGNORED_IAC_DIRS for part in root.parts) and root not in seen:
                seen.add(root)
                collected.append(root)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_IAC_DIRS)
            base = Path(dirpath)
            for fname in sorted(filenames):
                candidate = base / fname
                if candidate not in seen:
                    seen.add(candidate)
                    collected.append(candidate)
    return sorted(collected)


def _is_k8s_manifest(path: Path, repo_root: Path) -> bool:
    """Heuristically identify Kubernetes YAML manifests without scanning workflows."""
    try:
        rel_parts = path.resolve().relative_to(repo_root.resolve()).parts
    except ValueError:
        rel_parts = path.parts
    if ".github" in rel_parts or path.name.startswith(".pre-commit"):
        return False

    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            head_lines = [handle.readline() for _ in range(64)]
    except OSError:
        return False

    snippet = "".join(head_lines)
    return bool(_K8S_API_VERSION_RE.search(snippet) and _K8S_KIND_RE.search(snippet))


def _is_dockerfile(name: str) -> bool:
    """Return True when filename matches standard Dockerfile naming conventions."""
    return (
        name == "Dockerfile"
        or name.startswith("Dockerfile.")
        or name.lower().endswith(".dockerfile")
    )
