"""JSON/text output parsers for IaC and container security linters."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hexaqual.adapters.runners.iac_runner.discovery import (
    _format_rel_path,
)
from hexaqual.domain.iac import (
    IacCategory,
    IacFinding,
    IacToolName,
    normalize_severity,
)


def _parse_tofu_fmt_paths(stdout: str, scan_dir: Path, repo_root: Path) -> list[str]:
    """Extract repo-relative unformatted file paths from ``tofu fmt`` output."""
    paths: list[str] = []
    seen: set[str] = set()
    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("---", "+++", "@@", "+", "-", "diff ", "\\")):
            continue
        if line.endswith((".tf", ".tfvars", ".tf.json")):
            candidate = Path(line) if Path(line).is_absolute() else (scan_dir / line)
            rel = _format_rel_path(candidate, repo_root)
            if rel not in seen:
                seen.add(rel)
                paths.append(rel)
    return paths


def _parse_tofu_validate_json(
    stdout: str,
    tf_dir: Path,
    repo_root: Path,
) -> list[IacFinding]:
    """Parse ``tofu validate -json`` diagnostics into normalized ``IacFinding`` objects."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, dict):
        return []

    findings: list[IacFinding] = []
    for diag in payload.get("diagnostics", []) or []:
        if not isinstance(diag, dict):
            continue
        rng = diag.get("range") or {}
        filename = rng.get("filename")
        start = rng.get("start") or {}
        line = start.get("line") if isinstance(start.get("line"), int) else None
        target = (tf_dir / str(filename)) if filename else tf_dir
        summary = str(diag.get("summary", "")).strip()
        detail = str(diag.get("detail", "")).strip()
        msg = f"{summary}: {detail}".strip(": ") if detail else summary
        findings.append(
            IacFinding(
                tool=IacToolName.TOFU_VALIDATE,
                category=IacCategory.OPENTOFU,
                file_path=_format_rel_path(target, repo_root),
                line=line,
                rule_id="tofu-validate",
                severity=normalize_severity(str(diag.get("severity", "error"))),
                message=msg or "OpenTofu validation diagnostic",
            )
        )
    return findings


def _parse_tflint_json(stdout: str, tf_dir: Path, repo_root: Path) -> list[IacFinding]:
    """Parse ``tflint --format json`` issues and errors into ``IacFinding`` objects."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, dict):
        return []

    findings: list[IacFinding] = []
    for issue in payload.get("issues", []) or []:
        if not isinstance(issue, dict):
            continue
        rule = issue.get("rule") or {}
        rng = issue.get("range") or {}
        start = rng.get("start") or {}
        filename = rng.get("filename")
        target = (tf_dir / str(filename)) if filename else tf_dir
        line = start.get("line") if isinstance(start.get("line"), int) else None
        findings.append(
            IacFinding(
                tool=IacToolName.TFLINT,
                category=IacCategory.OPENTOFU,
                file_path=_format_rel_path(target, repo_root),
                line=line,
                rule_id=str(rule.get("name", "tflint")),
                severity=normalize_severity(str(rule.get("severity", "warning"))),
                message=str(issue.get("message", "")),
            )
        )
    for err in payload.get("errors", []) or []:
        if not isinstance(err, dict):
            continue
        findings.append(
            IacFinding(
                tool=IacToolName.TFLINT,
                category=IacCategory.OPENTOFU,
                file_path=_format_rel_path(tf_dir, repo_root),
                rule_id="tflint-error",
                severity=normalize_severity(str(err.get("severity", "error"))),
                message=str(err.get("message", "TFLint execution error")),
            )
        )
    return findings


def _infer_category_from_path(file_path: str) -> IacCategory:
    """Infer ``IacCategory`` from a target path string."""
    lower = file_path.lower()
    if lower.endswith("dockerfile") or ".dockerfile" in lower or "dockerfile." in lower:
        return IacCategory.DOCKER
    if lower.endswith((".yaml", ".yml")):
        return IacCategory.KUBERNETES
    if lower.endswith((".sh", ".bash")):
        return IacCategory.SHELL
    return IacCategory.OPENTOFU


def _extract_trivy_result_findings(
    result: dict[str, Any],
    base_dir: Path,
    scan_target: Path,
    repo_root: Path,
) -> list[IacFinding]:
    """Extract normalized misconfiguration findings from a single Trivy Result entry."""
    raw_target = str(result.get("Target", "")).strip()
    resolved_target = (
        (base_dir / raw_target)
        if raw_target and not Path(raw_target).is_absolute()
        else Path(raw_target or scan_target)
    )
    rel_path = _format_rel_path(resolved_target, repo_root)
    category = _infer_category_from_path(rel_path)

    findings: list[IacFinding] = []
    for misconf in result.get("Misconfigurations", []) or []:
        if not isinstance(misconf, dict):
            continue
        status = str(misconf.get("Status", "FAIL")).upper()
        if status not in ("", "FAIL"):
            continue
        cause = misconf.get("CauseMetadata") or {}
        start_line = cause.get("StartLine")
        findings.append(
            IacFinding(
                tool=IacToolName.TRIVY,
                category=category,
                file_path=rel_path,
                line=start_line if isinstance(start_line, int) else None,
                rule_id=str(misconf.get("ID") or misconf.get("AVDID") or "trivy-misconfig"),
                severity=normalize_severity(str(misconf.get("Severity", "MEDIUM"))),
                message=str(misconf.get("Message") or misconf.get("Title") or ""),
                remediation=str(misconf.get("Resolution", "")),
            )
        )
    return findings


def _parse_trivy_json(stdout: str, scan_target: Path, repo_root: Path) -> list[IacFinding]:
    """Parse ``trivy config --format json`` misconfigurations into ``IacFinding`` objects."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, dict):
        return []

    findings: list[IacFinding] = []
    base_dir = scan_target if scan_target.is_dir() else scan_target.parent
    for result in payload.get("Results", []) or []:
        if isinstance(result, dict):
            findings.extend(
                _extract_trivy_result_findings(result, base_dir, scan_target, repo_root)
            )
    return findings


def _extract_checkov_block_findings(
    block: dict[str, Any],
    base_dir: Path,
    scan_target: Path,
    repo_root: Path,
) -> list[IacFinding]:
    """Extract normalized failed checks from a single Checkov result block."""
    results = block.get("results") or {}
    if not isinstance(results, dict):
        return []

    findings: list[IacFinding] = []
    for chk in results.get("failed_checks", []) or []:
        if not isinstance(chk, dict):
            continue
        raw_file = str(chk.get("repo_file_path") or chk.get("file_path") or "").lstrip("/")
        resolved_file = (base_dir / raw_file) if raw_file else scan_target
        rel_path = _format_rel_path(resolved_file, repo_root)
        line_range = chk.get("file_line_range") or []
        line = line_range[0] if line_range and isinstance(line_range[0], int) else None
        findings.append(
            IacFinding(
                tool=IacToolName.CHECKOV,
                category=_infer_category_from_path(rel_path),
                file_path=rel_path,
                line=line,
                rule_id=str(chk.get("check_id", "checkov")),
                severity=normalize_severity(str(chk.get("severity") or "MEDIUM")),
                message=str(chk.get("check_name", "")),
                remediation=str(chk.get("guideline") or ""),
            )
        )
    return findings


def _parse_checkov_json(stdout: str, scan_target: Path, repo_root: Path) -> list[IacFinding]:
    """Parse ``checkov -o json`` output supporting both single dict and list payloads."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return []

    if isinstance(payload, dict):
        blocks = [payload]
    elif isinstance(payload, list):
        blocks = [b for b in payload if isinstance(b, dict)]
    else:
        return []

    findings: list[IacFinding] = []
    base_dir = scan_target if scan_target.is_dir() else scan_target.parent
    for block in blocks:
        findings.extend(_extract_checkov_block_findings(block, base_dir, scan_target, repo_root))
    return findings


def _parse_hadolint_json(stdout: str, repo_root: Path) -> list[IacFinding]:
    """Parse ``hadolint --format json`` array items into ``IacFinding`` objects."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, list):
        return []

    findings: list[IacFinding] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        raw_file = str(item.get("file", "Dockerfile"))
        rel_path = _format_rel_path(
            Path(raw_file) if Path(raw_file).is_absolute() else (repo_root / raw_file), repo_root
        )
        line = item.get("line")
        findings.append(
            IacFinding(
                tool=IacToolName.HADOLINT,
                category=IacCategory.DOCKER,
                file_path=rel_path,
                line=line if isinstance(line, int) else None,
                rule_id=str(item.get("code", "")),
                severity=normalize_severity(str(item.get("level", "warning"))),
                message=str(item.get("message", "")),
            )
        )
    return findings


def _parse_shellcheck_json(stdout: str, repo_root: Path) -> list[IacFinding]:
    """Parse ``shellcheck -f json`` array items into ``IacFinding`` objects."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, list):
        return []

    findings: list[IacFinding] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        raw_file = str(item.get("file", ""))
        rel_path = _format_rel_path(
            Path(raw_file) if Path(raw_file).is_absolute() else (repo_root / raw_file), repo_root
        )
        line = item.get("line")
        code = item.get("code")
        rule_id = f"SC{code}" if code is not None else "shellcheck"
        findings.append(
            IacFinding(
                tool=IacToolName.SHELLCHECK,
                category=IacCategory.SHELL,
                file_path=rel_path,
                line=line if isinstance(line, int) else None,
                rule_id=rule_id,
                severity=normalize_severity(str(item.get("level", "warning"))),
                message=str(item.get("message", "")),
            )
        )
    return findings
