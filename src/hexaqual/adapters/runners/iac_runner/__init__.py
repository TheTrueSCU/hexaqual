"""Subprocess and filesystem runner adapter implementing IacAuditorPort."""

from __future__ import annotations

from hexaqual.adapters.runners.iac_runner.adapter import SubprocessIacAuditorAdapter
from hexaqual.adapters.runners.iac_runner.discovery import (
    IGNORED_IAC_DIRS,
    _deduplicate_ancestor_dirs,
    _execute_subprocess,
    _format_rel_path,
    _is_dockerfile,
    _is_k8s_manifest,
    _resolve_scan_roots,
    _resolve_tool_binary,
)
from hexaqual.adapters.runners.iac_runner.parsers import (
    _infer_category_from_path,
    _parse_checkov_json,
    _parse_hadolint_json,
    _parse_prowler_json,
    _parse_shellcheck_json,
    _parse_tflint_json,
    _parse_tofu_fmt_paths,
    _parse_tofu_validate_json,
    _parse_trivy_json,
)

__all__ = [
    "_deduplicate_ancestor_dirs",
    "_execute_subprocess",
    "_format_rel_path",
    "_infer_category_from_path",
    "_is_dockerfile",
    "_is_k8s_manifest",
    "_parse_checkov_json",
    "_parse_hadolint_json",
    "_parse_prowler_json",
    "_parse_shellcheck_json",
    "_parse_tflint_json",
    "_parse_tofu_fmt_paths",
    "_parse_tofu_validate_json",
    "_parse_trivy_json",
    "_resolve_scan_roots",
    "_resolve_tool_binary",
    "IGNORED_IAC_DIRS",
    "SubprocessIacAuditorAdapter",
]
