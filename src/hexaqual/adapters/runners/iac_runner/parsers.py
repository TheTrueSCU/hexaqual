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


def _parse_prowler_records(stdout: str) -> list[dict[str, object]]:
    """Decode Prowler JSON array or NDJSON lines into raw finding dictionaries."""
    stripped = stdout.strip()
    if not stripped:
        return []
    try:
        payload = json.loads(stripped)
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        if isinstance(payload, dict):
            return [payload]
    except json.JSONDecodeError:
        pass

    records: list[dict[str, object]] = []
    for line in stripped.splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            records.append(obj)
    return records


def _extract_prowler_ocsf_finding(item: dict[str, object]) -> IacFinding | None:
    """Extract an ``IacFinding`` from an OCSF JSON finding dict if status is FAIL."""
    status_code = str(item.get("status_code") or "").upper()
    if status_code != "FAIL":
        return None

    finding_info = item.get("finding_info")
    info_dict = finding_info if isinstance(finding_info, dict) else {}
    metadata = item.get("metadata")
    meta_dict = metadata if isinstance(metadata, dict) else {}
    resources = item.get("resources")
    first_res = (
        resources[0]
        if isinstance(resources, list) and resources and isinstance(resources[0], dict)
        else {}
    )
    remediation = item.get("remediation")
    rem_dict = remediation if isinstance(remediation, dict) else {}

    rule_id = str(info_dict.get("uid") or meta_dict.get("event_code") or "prowler")
    resource_id = str(
        first_res.get("uid") or first_res.get("name") or item.get("provider") or "posture"
    )
    message = str(
        item.get("status_detail")
        or info_dict.get("title")
        or item.get("message")
        or "Prowler posture check failed"
    )
    rem_desc = rem_dict.get("desc")
    return IacFinding(
        tool=IacToolName.PROWLER,
        category=IacCategory.POSTURE,
        file_path=resource_id,
        rule_id=rule_id,
        severity=normalize_severity(str(item.get("severity") or "medium")),
        message=message,
        remediation=str(rem_desc) if rem_desc else "",
    )


def _extract_prowler_classic_finding(item: dict[str, object]) -> IacFinding | None:
    """Extract an ``IacFinding`` from a classic Prowler JSON finding dict if Status is FAIL."""
    status = str(item.get("Status") or "").upper()
    if status != "FAIL":
        return None

    rem_obj = item.get("Remediation")
    rem_text: str = ""
    if isinstance(rem_obj, dict):
        rec = rem_obj.get("Recommendation")
        if isinstance(rec, dict) and rec.get("Text"):
            rem_text = str(rec["Text"])
    return IacFinding(
        tool=IacToolName.PROWLER,
        category=IacCategory.POSTURE,
        file_path=str(item.get("ResourceId") or item.get("ServiceName") or "posture"),
        rule_id=str(item.get("CheckID") or "prowler"),
        severity=normalize_severity(str(item.get("Severity") or "medium")),
        message=str(item.get("StatusExtended") or item.get("CheckTitle") or "Prowler check failed"),
        remediation=rem_text,
    )


def _parse_prowler_json(stdout: str, repo_root: Path) -> list[IacFinding]:
    """Parse Prowler OCSF JSON (array/NDJSON) or classic JSON into ``IacFinding`` objects."""
    _ = repo_root
    findings: list[IacFinding] = []
    for item in _parse_prowler_records(stdout):
        finding = (
            _extract_prowler_ocsf_finding(item)
            if "status_code" in item or "finding_info" in item
            else _extract_prowler_classic_finding(item)
        )
        if finding is not None:
            findings.append(finding)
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


def _parse_prowler_records(stdout: str) -> list[dict[str, object]]:
    """Decode Prowler JSON array or NDJSON lines into raw finding dictionaries."""
    stripped = stdout.strip()
    if not stripped:
        return []
    try:
        payload = json.loads(stripped)
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        if isinstance(payload, dict):
            return [payload]
    except json.JSONDecodeError:
        pass

    records: list[dict[str, object]] = []
    for line in stripped.splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            records.append(obj)
    return records


def _extract_prowler_ocsf_finding(item: dict[str, object]) -> IacFinding | None:
    """Extract an ``IacFinding`` from an OCSF JSON finding dict if status is FAIL."""
    status_code = str(item.get("status_code") or "").upper()
    if status_code != "FAIL":
        return None

    finding_info = item.get("finding_info")
    info_dict = finding_info if isinstance(finding_info, dict) else {}
    metadata = item.get("metadata")
    meta_dict = metadata if isinstance(metadata, dict) else {}
    resources = item.get("resources")
    first_res = (
        resources[0]
        if isinstance(resources, list) and resources and isinstance(resources[0], dict)
        else {}
    )
    remediation = item.get("remediation")
    rem_dict = remediation if isinstance(remediation, dict) else {}

    rule_id = str(info_dict.get("uid") or meta_dict.get("event_code") or "prowler")
    resource_id = str(
        first_res.get("uid") or first_res.get("name") or item.get("provider") or "posture"
    )
    message = str(
        item.get("status_detail")
        or info_dict.get("title")
        or item.get("message")
        or "Prowler posture check failed"
    )
    rem_desc = rem_dict.get("desc")
    return IacFinding(
        tool=IacToolName.PROWLER,
        category=IacCategory.POSTURE,
        file_path=resource_id,
        rule_id=rule_id,
        severity=normalize_severity(str(item.get("severity") or "medium")),
        message=message,
        remediation=str(rem_desc) if rem_desc else "",
    )


def _extract_prowler_classic_finding(item: dict[str, object]) -> IacFinding | None:
    """Extract an ``IacFinding`` from a classic Prowler JSON finding dict if Status is FAIL."""
    status = str(item.get("Status") or "").upper()
    if status != "FAIL":
        return None

    rem_obj = item.get("Remediation")
    rem_text: str = ""
    if isinstance(rem_obj, dict):
        rec = rem_obj.get("Recommendation")
        if isinstance(rec, dict) and rec.get("Text"):
            rem_text = str(rec["Text"])
    return IacFinding(
        tool=IacToolName.PROWLER,
        category=IacCategory.POSTURE,
        file_path=str(item.get("ResourceId") or item.get("ServiceName") or "posture"),
        rule_id=str(item.get("CheckID") or "prowler"),
        severity=normalize_severity(str(item.get("Severity") or "medium")),
        message=str(item.get("StatusExtended") or item.get("CheckTitle") or "Prowler check failed"),
        remediation=rem_text,
    )


def _parse_prowler_json(stdout: str, repo_root: Path) -> list[IacFinding]:
    """Parse Prowler OCSF JSON (array/NDJSON) or classic JSON into ``IacFinding`` objects."""
    _ = repo_root
    findings: list[IacFinding] = []
    for item in _parse_prowler_records(stdout):
        finding = (
            _extract_prowler_ocsf_finding(item)
            if "status_code" in item or "finding_info" in item
            else _extract_prowler_classic_finding(item)
        )
        if finding is not None:
            findings.append(finding)
    return findings
