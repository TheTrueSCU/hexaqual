"""SubprocessIacAuditorAdapter implementing IacAuditorPort."""

from __future__ import annotations

import tempfile
from pathlib import Path

from hexaqual.adapters.runners.iac_runner.discovery import (
    _deduplicate_ancestor_dirs,
    _execute_subprocess,
    _format_rel_path,
    _is_dockerfile,
    _is_k8s_manifest,
    _iter_candidate_files,
    _missing_binary_result,
    _no_assets_result,
    _resolve_scan_roots,
    _resolve_tofu_binary,
    _resolve_tool_binary,
)
from hexaqual.adapters.runners.iac_runner.parsers import (
    _parse_checkov_json,
    _parse_hadolint_json,
    _parse_prowler_json,
    _parse_shellcheck_json,
    _parse_tflint_json,
    _parse_tofu_fmt_paths,
    _parse_tofu_validate_json,
    _parse_trivy_json,
)
from hexaqual.domain.iac import (
    IacAssetInventory,
    IacCategory,
    IacCheckStatus,
    IacFinding,
    IacSeverity,
    IacToolAvailability,
    IacToolName,
    IacToolResult,
)
from hexaqual.ports.iac import IacAuditorPort

__all__ = ["SubprocessIacAuditorAdapter"]


class SubprocessIacAuditorAdapter(IacAuditorPort):
    """Concrete ``IacAuditorPort`` adapter invoking external IaC tools safely."""

    def discover_assets(
        self,
        repo_root: Path,
        paths: tuple[Path, ...] = (),
    ) -> IacAssetInventory:
        """Discover OpenTofu/Terraform, Docker, Kubernetes/Helm, and shell assets.

        Args:
            repo_root: Repository root directory.
            paths: Optional explicit file or directory filters.

        Returns:
            Sorted ``IacAssetInventory`` of discovered artifacts.

        Notes/Architectural Intent:
            Excludes VCS, build, and virtual environment directories so discovery
            stays fast on large Python monorepos.
        """
        resolved_root = repo_root.resolve()
        scan_roots = _resolve_scan_roots(resolved_root, paths)
        candidates = _iter_candidate_files(scan_roots)

        tofu_dirs: set[Path] = set()
        tofu_files: list[Path] = []
        dockerfiles: list[Path] = []
        k8s_charts: set[Path] = set()
        k8s_files: list[Path] = []
        shell_scripts: list[Path] = []

        for file_path in candidates:
            name = file_path.name
            if name.endswith((".tf", ".tfvars", ".tf.json")):
                tofu_files.append(file_path)
                if name.endswith((".tf", ".tf.json")):
                    tofu_dirs.add(file_path.parent)
            elif _is_dockerfile(name):
                dockerfiles.append(file_path)
            elif name == "Chart.yaml":
                k8s_charts.add(file_path.parent)
            elif name.endswith((".yaml", ".yml")) and _is_k8s_manifest(file_path, resolved_root):
                k8s_files.append(file_path)
            elif name.endswith((".sh", ".bash")):
                shell_scripts.append(file_path)

        filtered_k8s_files = [
            f for f in k8s_files if not any(chart in f.parents for chart in k8s_charts)
        ]
        all_k8s = sorted([*k8s_charts, *filtered_k8s_files])

        return IacAssetInventory(
            tofu_dirs=tuple(sorted(tofu_dirs)),
            tofu_files=tuple(sorted(tofu_files)),
            dockerfiles=tuple(sorted(dockerfiles)),
            k8s_paths=tuple(all_k8s),
            shell_scripts=tuple(sorted(shell_scripts)),
        )

    def check_tool_availability(self) -> tuple[IacToolAvailability, ...]:
        """Inspect installation availability for all supported IaC tool binaries.

        Returns:
            Tuple of ``IacToolAvailability`` records across all 7 gate tools.
        """
        records: list[IacToolAvailability] = []
        for tool in (
            IacToolName.TOFU_FMT,
            IacToolName.TOFU_VALIDATE,
            IacToolName.TFLINT,
            IacToolName.TRIVY,
            IacToolName.CHECKOV,
            IacToolName.HADOLINT,
            IacToolName.SHELLCHECK,
        ):
            binary, resolved = _resolve_tool_binary(tool)
            records.append(
                IacToolAvailability(
                    tool=tool,
                    binary=binary,
                    installed=resolved is not None,
                    resolved_path=resolved or "",
                )
            )
        return tuple(records)

    def run_tofu_fmt(
        self,
        repo_root: Path,
        tofu_dirs: tuple[Path, ...],
        fix: bool = False,
        strict: bool = False,
    ) -> IacToolResult:
        """Check or apply OpenTofu/Terraform canonical HCL formatting.

        Args:
            repo_root: Repository root directory.
            tofu_dirs: Discovered OpenTofu/Terraform directories.
            fix: Whether to run ``fmt -recursive`` prior to verification.
            strict: Whether missing ``tofu``/``terraform`` binary fails instead of skip.

        Returns:
            ``IacToolResult`` detailing formatting compliance and any unformatted files.
        """
        if not tofu_dirs:
            return _no_assets_result(
                IacToolName.TOFU_FMT, IacCategory.OPENTOFU, "OpenTofu/Terraform files"
            )

        binary, resolved = _resolve_tofu_binary()
        if resolved is None:
            return _missing_binary_result(
                IacToolName.TOFU_FMT, IacCategory.OPENTOFU, binary, strict
            )

        scan_dirs = _deduplicate_ancestor_dirs(tofu_dirs)
        total_duration = 0.0
        findings: list[IacFinding] = []
        err_chunks: list[str] = []

        for scan_dir in scan_dirs:
            if fix:
                _, _, _, fix_dur = _execute_subprocess(
                    [resolved, "fmt", "-recursive", str(scan_dir)]
                )
                total_duration += fix_dur
            code, out, err, dur = _execute_subprocess(
                [resolved, "fmt", "-check", "-list=true", "-diff", "-recursive", str(scan_dir)]
            )
            total_duration += dur
            if code != 0:
                unformatted = _parse_tofu_fmt_paths(out, scan_dir, repo_root)
                if not unformatted:
                    unformatted = [_format_rel_path(scan_dir, repo_root)]
                for rel_file in unformatted:
                    findings.append(
                        IacFinding(
                            tool=IacToolName.TOFU_FMT,
                            category=IacCategory.OPENTOFU,
                            file_path=rel_file,
                            rule_id="tofu-fmt",
                            severity=IacSeverity.LOW,
                            message=f"File is not formatted according to `{binary} fmt`",
                            remediation=f"Run `{binary} fmt -recursive` or `hexaqual iac fmt --fix`",
                        )
                    )
                combined = (out + "\n" + err).strip()
                if combined:
                    err_chunks.append(combined)

        if findings:
            return IacToolResult(
                tool=IacToolName.TOFU_FMT,
                category=IacCategory.OPENTOFU,
                status=IacCheckStatus.FAIL,
                duration=total_duration,
                targets_checked=len(scan_dirs),
                findings=tuple(findings),
                details=f"{len(findings)} unformatted file(s)",
                error_output="\n\n".join(err_chunks),
            )
        return IacToolResult(
            tool=IacToolName.TOFU_FMT,
            category=IacCategory.OPENTOFU,
            status=IacCheckStatus.PASS,
            duration=total_duration,
            targets_checked=len(scan_dirs),
            details=f"Formatting clean ({len(scan_dirs)} root(s))",
        )

    @staticmethod
    def _validate_single_tofu_dir(
        resolved: str,
        binary: str,
        tf_dir: Path,
        repo_root: Path,
        init_tofu: bool,
    ) -> tuple[bool, bool, float, list[IacFinding], str]:
        """Validate one OpenTofu/Terraform module directory, optionally running offline init."""
        duration = 0.0
        if not (tf_dir / ".terraform").is_dir():
            if not init_tofu:
                return False, True, duration, [], ""
            init_code, init_out, init_err, init_dur = _execute_subprocess(
                [resolved, "init", "-backend=false", "-input=false", "-no-color"],
                cwd=tf_dir,
            )
            duration += init_dur
            if init_code != 0:
                msg = (init_err or init_out or f"{binary} init failed").strip()
                finding = IacFinding(
                    tool=IacToolName.TOFU_VALIDATE,
                    category=IacCategory.OPENTOFU,
                    file_path=_format_rel_path(tf_dir, repo_root),
                    rule_id="tofu-init",
                    severity=IacSeverity.HIGH,
                    message=msg,
                )
                return False, False, duration, [finding], msg

        code, out, err, dur = _execute_subprocess([resolved, "validate", "-json"], cwd=tf_dir)
        duration += dur
        parsed = _parse_tofu_validate_json(out, tf_dir, repo_root)
        if code != 0 and not parsed:
            msg = (err or out or f"{binary} validate failed").strip()
            parsed.append(
                IacFinding(
                    tool=IacToolName.TOFU_VALIDATE,
                    category=IacCategory.OPENTOFU,
                    file_path=_format_rel_path(tf_dir, repo_root),
                    rule_id="tofu-validate",
                    severity=IacSeverity.HIGH,
                    message=msg,
                )
            )
        err_text = err.strip() if (code != 0 or parsed) else ""
        return True, False, duration, (parsed if (code != 0 or parsed) else []), err_text

    def run_tofu_validate(
        self,
        repo_root: Path,
        tofu_dirs: tuple[Path, ...],
        init_tofu: bool = False,
        strict: bool = False,
    ) -> IacToolResult:
        """Validate OpenTofu/Terraform modules offline without accessing remote state.

        Args:
            repo_root: Repository root directory.
            tofu_dirs: Discovered OpenTofu/Terraform directories.
            init_tofu: Whether to run ``init -backend=false`` on uninitialized modules.
            strict: Whether missing binary or uninitialized modules fail instead of skip.

        Returns:
            ``IacToolResult`` with validation status and JSON diagnostic findings.
        """
        if not tofu_dirs:
            return _no_assets_result(
                IacToolName.TOFU_VALIDATE, IacCategory.OPENTOFU, "OpenTofu/Terraform modules"
            )

        binary, resolved = _resolve_tofu_binary()
        if resolved is None:
            return _missing_binary_result(
                IacToolName.TOFU_VALIDATE, IacCategory.OPENTOFU, binary, strict
            )

        unique_dirs = tuple(sorted({d.resolve() for d in tofu_dirs}))
        total_duration = 0.0
        findings: list[IacFinding] = []
        err_chunks: list[str] = []
        checked = 0
        uninitialized_count = 0

        for tf_dir in unique_dirs:
            was_checked, was_uninit, dur, dir_findings, err_txt = self._validate_single_tofu_dir(
                resolved, binary, tf_dir, repo_root, init_tofu
            )
            total_duration += dur
            if was_checked:
                checked += 1
            if was_uninit:
                uninitialized_count += 1
            findings.extend(dir_findings)
            if err_txt:
                err_chunks.append(err_txt)

        if findings:
            return IacToolResult(
                tool=IacToolName.TOFU_VALIDATE,
                category=IacCategory.OPENTOFU,
                status=IacCheckStatus.FAIL,
                duration=total_duration,
                targets_checked=checked,
                findings=tuple(findings),
                details=f"{len(findings)} validation diagnostic(s)",
                error_output="\n\n".join(err_chunks),
            )

        if checked == 0 and uninitialized_count > 0:
            msg = "Uninitialized OpenTofu module(s); run 'tofu init -backend=false' or pass --init"
            return IacToolResult(
                tool=IacToolName.TOFU_VALIDATE,
                category=IacCategory.OPENTOFU,
                status=IacCheckStatus.FAIL if strict else IacCheckStatus.SKIP,
                duration=total_duration,
                targets_checked=0,
                details=msg,
                error_output=msg if strict else "",
            )

        extra = f" ({uninitialized_count} uninitialized skipped)" if uninitialized_count else ""
        return IacToolResult(
            tool=IacToolName.TOFU_VALIDATE,
            category=IacCategory.OPENTOFU,
            status=IacCheckStatus.PASS,
            duration=total_duration,
            targets_checked=checked,
            details=f"Valid across {checked} module(s){extra}",
        )

    def run_tflint(
        self,
        repo_root: Path,
        tofu_dirs: tuple[Path, ...],
        strict: bool = False,
    ) -> IacToolResult:
        """Run TFLint across OpenTofu/Terraform module directories.

        Args:
            repo_root: Repository root directory.
            tofu_dirs: Discovered OpenTofu/Terraform directories.
            strict: Whether missing ``tflint`` binary fails instead of skip.

        Returns:
            ``IacToolResult`` containing TFLint findings.
        """
        if not tofu_dirs:
            return _no_assets_result(
                IacToolName.TFLINT, IacCategory.OPENTOFU, "OpenTofu/Terraform modules"
            )

        binary, resolved = _resolve_tool_binary(IacToolName.TFLINT)
        if resolved is None:
            return _missing_binary_result(IacToolName.TFLINT, IacCategory.OPENTOFU, binary, strict)

        unique_dirs = tuple(sorted({d.resolve() for d in tofu_dirs}))
        total_duration = 0.0
        findings: list[IacFinding] = []
        err_chunks: list[str] = []

        for tf_dir in unique_dirs:
            code, out, err, dur = _execute_subprocess([resolved, "--format", "json"], cwd=tf_dir)
            total_duration += dur
            parsed = _parse_tflint_json(out, tf_dir, repo_root)
            if code != 0 and not parsed:
                msg = (err or out or "tflint failed").strip()
                parsed.append(
                    IacFinding(
                        tool=IacToolName.TFLINT,
                        category=IacCategory.OPENTOFU,
                        file_path=_format_rel_path(tf_dir, repo_root),
                        rule_id="tflint",
                        severity=IacSeverity.MEDIUM,
                        message=msg,
                    )
                )
            findings.extend(parsed)
            if err.strip():
                err_chunks.append(err.strip())

        if findings:
            return IacToolResult(
                tool=IacToolName.TFLINT,
                category=IacCategory.OPENTOFU,
                status=IacCheckStatus.FAIL,
                duration=total_duration,
                targets_checked=len(unique_dirs),
                findings=tuple(findings),
                details=f"{len(findings)} TFLint issue(s)",
                error_output="\n\n".join(err_chunks),
            )
        return IacToolResult(
            tool=IacToolName.TFLINT,
            category=IacCategory.OPENTOFU,
            status=IacCheckStatus.PASS,
            duration=total_duration,
            targets_checked=len(unique_dirs),
            details=f"No TFLint issues ({len(unique_dirs)} module(s))",
        )

    def run_trivy(
        self,
        repo_root: Path,
        scan_paths: tuple[Path, ...],
        severity: str = "HIGH,CRITICAL",
        strict: bool = False,
    ) -> IacToolResult:
        """Execute Trivy misconfiguration scanning across discovered IaC paths.

        Args:
            repo_root: Repository root directory.
            scan_paths: Target files and directories to scan.
            severity: Comma-separated Trivy severity filter.
            strict: Whether missing ``trivy`` binary fails instead of skip.

        Returns:
            ``IacToolResult`` containing Trivy misconfiguration findings.
        """
        if not scan_paths:
            return _no_assets_result(IacToolName.TRIVY, IacCategory.OPENTOFU, "IaC config targets")

        binary, resolved = _resolve_tool_binary(IacToolName.TRIVY)
        if resolved is None:
            return _missing_binary_result(IacToolName.TRIVY, IacCategory.OPENTOFU, binary, strict)

        targets = _deduplicate_ancestor_dirs(scan_paths)
        total_duration = 0.0
        findings: list[IacFinding] = []
        err_chunks: list[str] = []
        failed = False

        for target in targets:
            code, out, err, dur = _execute_subprocess(
                [
                    resolved,
                    "config",
                    "--format",
                    "json",
                    "--severity",
                    severity,
                    "--exit-code",
                    "1",
                    str(target),
                ]
            )
            total_duration += dur
            parsed = _parse_trivy_json(out, target, repo_root)
            findings.extend(parsed)
            if code != 0:
                failed = True
                if not parsed and err.strip():
                    err_chunks.append(err.strip())

        if failed or findings:
            return IacToolResult(
                tool=IacToolName.TRIVY,
                category=IacCategory.OPENTOFU,
                status=IacCheckStatus.FAIL,
                duration=total_duration,
                targets_checked=len(targets),
                findings=tuple(findings),
                details=f"{len(findings)} misconfiguration(s) ({severity})",
                error_output="\n\n".join(err_chunks),
            )
        return IacToolResult(
            tool=IacToolName.TRIVY,
            category=IacCategory.OPENTOFU,
            status=IacCheckStatus.PASS,
            duration=total_duration,
            targets_checked=len(targets),
            details=f"No {severity} misconfigurations ({len(targets)} target(s))",
        )

    def run_checkov(
        self,
        repo_root: Path,
        scan_paths: tuple[Path, ...],
        strict: bool = False,
    ) -> IacToolResult:
        """Execute Checkov policy checks across discovered IaC paths.

        Args:
            repo_root: Repository root directory.
            scan_paths: Target files and directories to scan.
            strict: Whether missing ``checkov`` binary fails instead of skip.

        Returns:
            ``IacToolResult`` containing failed Checkov policy checks.
        """
        if not scan_paths:
            return _no_assets_result(
                IacToolName.CHECKOV, IacCategory.OPENTOFU, "IaC config targets"
            )

        binary, resolved = _resolve_tool_binary(IacToolName.CHECKOV)
        if resolved is None:
            return _missing_binary_result(IacToolName.CHECKOV, IacCategory.OPENTOFU, binary, strict)

        targets = _deduplicate_ancestor_dirs(scan_paths)
        total_duration = 0.0
        findings: list[IacFinding] = []
        err_chunks: list[str] = []
        failed = False

        for target in targets:
            flag = "-d" if target.is_dir() else "-f"
            code, out, err, dur = _execute_subprocess(
                [resolved, flag, str(target), "-o", "json", "--quiet", "--compact"]
            )
            total_duration += dur
            parsed = _parse_checkov_json(out, target, repo_root)
            findings.extend(parsed)
            if code != 0:
                failed = True
                if not parsed and err.strip():
                    err_chunks.append(err.strip())

        if failed or findings:
            return IacToolResult(
                tool=IacToolName.CHECKOV,
                category=IacCategory.OPENTOFU,
                status=IacCheckStatus.FAIL,
                duration=total_duration,
                targets_checked=len(targets),
                findings=tuple(findings),
                details=f"{len(findings)} Checkov policy failure(s)",
                error_output="\n\n".join(err_chunks),
            )
        return IacToolResult(
            tool=IacToolName.CHECKOV,
            category=IacCategory.OPENTOFU,
            status=IacCheckStatus.PASS,
            duration=total_duration,
            targets_checked=len(targets),
            details=f"Checkov policies clean ({len(targets)} target(s))",
        )

    def run_hadolint(
        self,
        repo_root: Path,
        dockerfiles: tuple[Path, ...],
        failure_threshold: str = "warning",
        strict: bool = False,
    ) -> IacToolResult:
        """Lint discovered Dockerfiles via ``hadolint --format json``.

        Args:
            repo_root: Repository root directory.
            dockerfiles: Discovered Dockerfile paths.
            failure_threshold: Hadolint ``--failure-threshold`` floor.
            strict: Whether missing ``hadolint`` binary fails instead of skip.

        Returns:
            ``IacToolResult`` containing Hadolint findings and pass/fail outcome.
        """
        if not dockerfiles:
            return _no_assets_result(IacToolName.HADOLINT, IacCategory.DOCKER, "Dockerfiles")

        binary, resolved = _resolve_tool_binary(IacToolName.HADOLINT)
        if resolved is None:
            return _missing_binary_result(IacToolName.HADOLINT, IacCategory.DOCKER, binary, strict)

        cmd = [
            resolved,
            "--format",
            "json",
            "--failure-threshold",
            failure_threshold,
            *(str(df) for df in dockerfiles),
        ]
        code, out, err, dur = _execute_subprocess(cmd, cwd=repo_root)
        findings = _parse_hadolint_json(out, repo_root)

        if code != 0:
            return IacToolResult(
                tool=IacToolName.HADOLINT,
                category=IacCategory.DOCKER,
                status=IacCheckStatus.FAIL,
                duration=dur,
                targets_checked=len(dockerfiles),
                findings=tuple(findings),
                details=f"{len(findings)} Dockerfile lint finding(s) (threshold: {failure_threshold})",
                error_output=err.strip() if not findings else "",
            )

        details = f"Dockerfiles clean ({len(dockerfiles)} file(s))"
        if findings:
            details += f" ({len(findings)} advisory notice(s) below {failure_threshold})"
        return IacToolResult(
            tool=IacToolName.HADOLINT,
            category=IacCategory.DOCKER,
            status=IacCheckStatus.PASS,
            duration=dur,
            targets_checked=len(dockerfiles),
            findings=tuple(findings),
            details=details,
        )

    def run_shellcheck(
        self,
        repo_root: Path,
        shell_scripts: tuple[Path, ...],
        severity: str = "warning",
        strict: bool = False,
    ) -> IacToolResult:
        """Lint discovered shell scripts via ``shellcheck -f json``.

        Args:
            repo_root: Repository root directory.
            shell_scripts: Discovered shell script paths.
            severity: Minimum ShellCheck severity threshold (``-S``).
            strict: Whether missing ``shellcheck`` binary fails instead of skip.

        Returns:
            ``IacToolResult`` containing ShellCheck diagnostics.
        """
        if not shell_scripts:
            return _no_assets_result(IacToolName.SHELLCHECK, IacCategory.SHELL, "shell scripts")

        binary, resolved = _resolve_tool_binary(IacToolName.SHELLCHECK)
        if resolved is None:
            return _missing_binary_result(IacToolName.SHELLCHECK, IacCategory.SHELL, binary, strict)

        cmd = [
            resolved,
            "-f",
            "json",
            "-S",
            severity,
            *(str(s) for s in shell_scripts),
        ]
        code, out, err, dur = _execute_subprocess(cmd, cwd=repo_root)
        findings = _parse_shellcheck_json(out, repo_root)

        if code != 0:
            return IacToolResult(
                tool=IacToolName.SHELLCHECK,
                category=IacCategory.SHELL,
                status=IacCheckStatus.FAIL,
                duration=dur,
                targets_checked=len(shell_scripts),
                findings=tuple(findings),
                details=f"{len(findings)} shell script issue(s) (severity >= {severity})",
                error_output=err.strip() if not findings else "",
            )

        return IacToolResult(
            tool=IacToolName.SHELLCHECK,
            category=IacCategory.SHELL,
            status=IacCheckStatus.PASS,
            duration=dur,
            targets_checked=len(shell_scripts),
            findings=tuple(findings),
            details=f"Shell scripts clean ({len(shell_scripts)} file(s))",
        )

    def run_prowler(
        self,
        provider: str = "github",
        target_args: tuple[str, ...] = (),
        severity: str | None = None,
        strict: bool = False,
        repo_root: Path | None = None,
    ) -> IacToolResult:
        """Run Prowler cloud or GitHub posture audit checks.

        Args:
            provider: Prowler provider subcommand (e.g. ``github``, ``aws``, ``gcp``).
            target_args: Optional extra CLI arguments forwarded to ``prowler <provider>``.
            severity: Optional comma-separated Prowler severity filter.
            strict: Whether missing ``prowler`` binary fails instead of skip.
            repo_root: Optional repository root for relative path normalization.

        Returns:
            ``IacToolResult`` containing parsed Prowler posture findings.
        """
        binary, resolved = _resolve_tool_binary(IacToolName.PROWLER)
        if resolved is None:
            return _missing_binary_result(IacToolName.PROWLER, IacCategory.POSTURE, binary, strict)

        effective_root = repo_root or Path.cwd()
        with tempfile.TemporaryDirectory(prefix="hexaqual-prowler-") as tmp_dir:
            cmd = [
                resolved,
                provider,
                "--output-formats",
                "json-ocsf",
                "--output-directory",
                tmp_dir,
                "--no-banner",
            ]
            if severity:
                cmd.extend(["--severity", severity])
            if target_args:
                cmd.extend(target_args)

            code, out, err, dur = _execute_subprocess(cmd, cwd=effective_root)
            json_files = sorted(Path(tmp_dir).glob("*.json"))
            raw_payload = (
                "\n".join(p.read_text(encoding="utf-8") for p in json_files) if json_files else out
            )
            findings = _parse_prowler_json(raw_payload, effective_root)

        if not findings and code not in (0, 3) and not strict:
            err_lower = err.lower()
            if any(
                marker in err_lower
                for marker in (
                    "credential",
                    "authentication",
                    "unauthorized",
                    "token",
                    "not configured",
                )
            ):
                return IacToolResult(
                    tool=IacToolName.PROWLER,
                    category=IacCategory.POSTURE,
                    status=IacCheckStatus.SKIP,
                    duration=dur,
                    targets_checked=1,
                    details=f"Prowler {provider} skipped (credentials unavailable)",
                )

        if findings or code not in (0, 3):
            return IacToolResult(
                tool=IacToolName.PROWLER,
                category=IacCategory.POSTURE,
                status=IacCheckStatus.FAIL,
                duration=dur,
                targets_checked=1,
                findings=tuple(findings),
                details=f"{len(findings)} Prowler {provider} posture failure(s)",
                error_output=err.strip() if not findings else "",
            )

        return IacToolResult(
            tool=IacToolName.PROWLER,
            category=IacCategory.POSTURE,
            status=IacCheckStatus.PASS,
            duration=dur,
            targets_checked=1,
            details=f"Prowler {provider} posture clean",
        )
