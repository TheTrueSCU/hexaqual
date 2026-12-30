"""CQRS command handlers for auto-detecting Infrastructure-as-Code audits.

Notes/Architectural Intent:
    Orchestrates IaC artifact discovery and tool execution across the IacAuditorPort
    boundary, producing immutable IacInventoryReport and IacAuditReport domain models.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from hexaflow import (
    ExecutionPool,
    InMemoryStateStore,
    StageExecutionMode,
    StepContext,
    TriggerRule,
    Workflow,
)

from hexaqual.domain.iac import (
    DiscoverIacAssetsCommand,
    IacAssetInventory,
    IacAuditReport,
    IacCheckStatus,
    IacInventoryReport,
    IacToolName,
    IacToolResult,
    RunIacAuditCommand,
    RunProwlerAuditCommand,
)
from hexaqual.ports.iac import IacAuditorPort

__all__ = [
    "DiscoverIacAssetsHandler",
    "RunIacAuditHandler",
    "RunProwlerAuditHandler",
]

_CANONICAL_TOOL_ORDER: tuple[IacToolName, ...] = (
    IacToolName.TOFU_FMT,
    IacToolName.TOFU_VALIDATE,
    IacToolName.TFLINT,
    IacToolName.TRIVY,
    IacToolName.CHECKOV,
    IacToolName.HADOLINT,
    IacToolName.SHELLCHECK,
)


def _compute_security_scan_paths(inventory: IacAssetInventory) -> tuple[Path, ...]:
    """Deduplicate discovery targets suitable for Trivy/Checkov config scanning."""
    seen: set[Path] = set()
    ordered: list[Path] = []
    for path in (*inventory.tofu_dirs, *inventory.dockerfiles, *inventory.k8s_paths):
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            ordered.append(resolved)
    return tuple(ordered)


class DiscoverIacAssetsHandler:
    """Handler discovering IaC assets and external tool readiness."""

    def __init__(self, auditor: IacAuditorPort) -> None:
        """Initialize handler with concrete ``IacAuditorPort`` adapter.

        Args:
            auditor: Concrete ``IacAuditorPort`` implementation.
        """
        self._auditor = auditor

    def handle(self, command: DiscoverIacAssetsCommand) -> IacInventoryReport:
        """Execute IaC asset discovery and binary availability inspection.

        Args:
            command: ``DiscoverIacAssetsCommand`` specifying repo root and optional paths.

        Returns:
            Populated ``IacInventoryReport`` domain aggregate.
        """
        inventory = self._auditor.discover_assets(command.repo_root, command.paths)
        tools = self._auditor.check_tool_availability()
        return IacInventoryReport(
            repo_root=command.repo_root,
            inventory=inventory,
            tools=tools,
        )


class RunIacAuditHandler:
    """Handler orchestrating selected IaC linters, validators, and security scanners."""

    def __init__(self, auditor: IacAuditorPort) -> None:
        """Initialize handler with concrete ``IacAuditorPort`` adapter.

        Args:
            auditor: Concrete ``IacAuditorPort`` implementation.
        """
        self._auditor = auditor

    @staticmethod
    def _select_tools(command: RunIacAuditCommand) -> tuple[IacToolName, ...]:
        """Determine ordered list of active IaC tools honoring explicit includes/skips."""
        base = command.tools if command.tools else _CANONICAL_TOOL_ORDER
        skip_set = set(command.skip_tools)
        selected: list[IacToolName] = []
        seen: set[IacToolName] = set()
        for tool in base:
            if tool in skip_set or tool in seen:
                continue
            seen.add(tool)
            selected.append(tool)
        return tuple(selected)

    def _build_dispatch_table(
        self,
        command: RunIacAuditCommand,
        inventory: IacAssetInventory,
        scan_paths: tuple[Path, ...],
    ) -> dict[IacToolName, Callable[[], IacToolResult]]:
        """Map each ``IacToolName`` to its bound ``IacAuditorPort`` invocation."""
        return {
            IacToolName.TOFU_FMT: lambda: self._auditor.run_tofu_fmt(
                command.repo_root,
                inventory.tofu_dirs,
                fix=command.fix,
                strict=command.strict,
            ),
            IacToolName.TOFU_VALIDATE: lambda: self._auditor.run_tofu_validate(
                command.repo_root,
                inventory.tofu_dirs,
                init_tofu=command.init_tofu,
                strict=command.strict,
            ),
            IacToolName.TFLINT: lambda: self._auditor.run_tflint(
                command.repo_root,
                inventory.tofu_dirs,
                strict=command.strict,
            ),
            IacToolName.TRIVY: lambda: self._auditor.run_trivy(
                command.repo_root,
                scan_paths,
                severity=command.severity,
                strict=command.strict,
            ),
            IacToolName.CHECKOV: lambda: self._auditor.run_checkov(
                command.repo_root,
                scan_paths,
                strict=command.strict,
            ),
            IacToolName.HADOLINT: lambda: self._auditor.run_hadolint(
                command.repo_root,
                inventory.dockerfiles,
                failure_threshold=command.hadolint_threshold,
                strict=command.strict,
            ),
            IacToolName.SHELLCHECK: lambda: self._auditor.run_shellcheck(
                command.repo_root,
                inventory.shell_scripts,
                severity=command.shellcheck_severity,
                strict=command.strict,
            ),
        }

    def _execute_tools_workflow(
        self,
        active_tools: tuple[IacToolName, ...],
        dispatch: dict[IacToolName, Callable[[], IacToolResult]],
        *,
        fix: bool,
    ) -> tuple[IacToolResult, ...]:
        """Execute active IaC tools via a ``hexaflow.Workflow`` DAG.

        Args:
            active_tools: Canonical ordered IaC tools to run.
            dispatch: Bound per-tool callables returning ``IacToolResult``.
            fix: When ``True``, executes sequentially so autofixes do not race.

        Returns:
            Tuple of ``IacToolResult`` ordered to match ``active_tools``.

        Notes/Architectural Intent:
            Uses ``StageExecutionMode.CONCURRENT_ALL`` with
            ``ExecutionPool.THREAD`` for read-only audits so independent tools
            (``tofu``, ``tflint``, ``trivy``, ``checkov``, ``hadolint``,
            ``shellcheck``) fan out in parallel (#151).
        """
        if not active_tools:
            return ()

        stage_mode = StageExecutionMode.SEQUENTIAL if fix else StageExecutionMode.CONCURRENT_ALL
        collected: dict[IacToolName, IacToolResult] = {}

        with Workflow("iac-audit", state_store=InMemoryStateStore()) as wf:
            wf.stage("iac_tools", execution_mode=stage_mode)
            for tool in active_tools:
                runner = dispatch[tool]

                def _make_step(
                    _tool: IacToolName,
                    _runner: Callable[[], IacToolResult],
                ) -> Callable[[StepContext], IacToolResult]:
                    def _step(ctx: StepContext) -> IacToolResult:
                        _ = ctx
                        result = _runner()
                        collected[_tool] = result
                        return result

                    return _step

                wf.step(
                    name=tool.value,
                    stage="iac_tools",
                    pool=ExecutionPool.THREAD,
                    trigger_rule=TriggerRule.ALL_SUCCESS_OR_SKIPPED,
                )(_make_step(tool, runner))

            wf.run()

        return tuple(collected[tool] for tool in active_tools if tool in collected)

    def handle(self, command: RunIacAuditCommand) -> IacAuditReport:
        """Execute auto-detecting IaC quality and misconfiguration gates.

        Args:
            command: ``RunIacAuditCommand`` specifying scope, tools, and policy flags.

        Returns:
            Aggregated ``IacAuditReport`` with per-tool outcomes and exit status.
        """
        start = time.perf_counter()
        inventory = self._auditor.discover_assets(command.repo_root, command.paths)
        scan_paths = _compute_security_scan_paths(inventory)
        dispatch = self._build_dispatch_table(command, inventory, scan_paths)
        active_tools = self._select_tools(command)

        results = self._execute_tools_workflow(
            active_tools,
            dispatch,
            fix=command.fix,
        )
        total_duration = time.perf_counter() - start
        exit_code = 1 if any(r.status == IacCheckStatus.FAIL for r in results) else 0

        return IacAuditReport(
            repo_root=command.repo_root,
            inventory=inventory,
            results=results,
            total_duration=total_duration,
            exit_code=exit_code,
        )


class RunProwlerAuditHandler:
    """CQRS handler executing Prowler cloud and GitHub posture audits."""

    def __init__(self, auditor: IacAuditorPort) -> None:
        """Initialize with an ``IacAuditorPort`` implementation.

        Args:
            auditor: Concrete ``IacAuditorPort`` runner.
        """
        self._auditor = auditor

    def handle(self, command: RunProwlerAuditCommand) -> IacAuditReport:
        """Execute Prowler posture audit via ``IacAuditorPort``.

        Args:
            command: ``RunProwlerAuditCommand`` specifying provider and policy flags.

        Returns:
            Aggregated ``IacAuditReport`` containing the Prowler ``IacToolResult``.
        """
        result = self._auditor.run_prowler(
            provider=command.provider,
            target_args=command.target_args,
            severity=command.severity,
            strict=command.strict,
            repo_root=command.repo_root,
        )
        exit_code = 1 if result.status == IacCheckStatus.FAIL else 0
        return IacAuditReport(
            repo_root=command.repo_root,
            inventory=IacAssetInventory(),
            results=(result,),
            total_duration=result.duration,
            exit_code=exit_code,
        )
