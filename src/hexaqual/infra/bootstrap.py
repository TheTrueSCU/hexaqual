"""Bootstrap wiring and dependency registration for Hexastack Tools.

Notes/Architectural Intent:
    Assembles the SynchronousCommandBus, binds domain Command types to their
    respective CommandHandler implementations, and injects the ToolRunnerPort adapter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hexaqual.adapters.github import GitHubHttpAdapter
from hexaqual.adapters.runners.dependency_runner import (
    SubprocessDependencyAuditorAdapter,
)
from hexaqual.adapters.runners.iac_runner import (
    SubprocessIacAuditorAdapter,
)
from hexaqual.adapters.runners.pypi_runner import (
    SubprocessPyPiRunnerAdapter,
)
from hexaqual.adapters.runners.subprocess_runner import (
    SubprocessToolRunnerAdapter,
)
from hexaqual.adapters.runners.testing_runner import (
    SubprocessTestingRunnerAdapter,
)
from hexaqual.adapters.runners.workflows_runner import (
    SubprocessWorkflowAuditorAdapter,
)
from hexaqual.domain.analysis import (
    FuzzRunCommand,
    ScanCodeQlCommand,
    UpdateInlineSnapshotsCommand,
)
from hexaqual.domain.dependencies import (
    AuditExtrasParityCommand,
    GenerateImportLinterConfigCommand,
    RunDeptryAuditCommand,
    RunImportLinterCommand,
    RunUnifiedDepsAuditCommand,
)
from hexaqual.domain.generators import (
    GenerateArchonTestsCommand,
    GeneratePydepsCommand,
    GenerateUsageDocsCommand,
)
from hexaqual.domain.github import (
    CheckRunFinding,
    ExaminePrCommand,
    InspectChecksCommand,
    InspectCodeScanningCommand,
    InspectRepoCommand,
    InspectSecurityCommentsCommand,
    LabelSpec,
    PrSummary,
    RepoStatus,
    ReviewThread,
    SecurityAlert,
    SyncLabelsCommand,
)
from hexaqual.domain.governance import (
    AuditComplexityCommand,
    CheckAllStatementsCommand,
    CheckDiagramsCommand,
    CheckTestParityCommand,
    RunDeptryCommand,
    RunLinterCommand,
    RunPytestCommand,
    RunSanityCheckCommand,
    RunTypecheckCommand,
)
from hexaqual.domain.iac import (
    DiscoverIacAssetsCommand,
    RunIacAuditCommand,
    RunProwlerAuditCommand,
)
from hexaqual.domain.pypi import (
    BuildPackagesCommand,
    CheckPyPiReleasesCommand,
    PublishPackagesCommand,
    VerifyReproducibleBuildCommand,
)
from hexaqual.domain.refactoring import (
    AlphabetizeCodeCommand,
    PublishMediumArticlesCommand,
)
from hexaqual.domain.testing import (
    AuditTestBoundariesCommand,
    AuditTestRedundancyCommand,
    InspectMutationCacheCommand,
    RunImpactedTestsCommand,
    RunMutationTestsCommand,
)
from hexaqual.domain.workflows import RunWorkflowAuditCommand
from hexaqual.infra.dispatcher import CommandDispatcher
from hexaqual.infra.handlers.analysis import (
    FuzzRunHandler,
    ScanCodeQlHandler,
    UpdateInlineSnapshotsHandler,
)
from hexaqual.infra.handlers.dependencies import (
    AuditExtrasParityHandler,
    GenerateImportLinterConfigHandler,
    RunDeptryAuditHandler,
    RunImportLinterHandler,
    RunUnifiedDepsAuditHandler,
)
from hexaqual.infra.handlers.generators import (
    GenerateArchonTestsHandler,
    GeneratePydepsHandler,
    GenerateUsageDocsHandler,
)
from hexaqual.infra.handlers.github import (
    ExaminePrHandler,
    InspectChecksHandler,
    InspectCodeScanningHandler,
    InspectRepoHandler,
    InspectSecurityCommentsHandler,
    SyncLabelsHandler,
)
from hexaqual.infra.handlers.governance import (
    AuditComplexityHandler,
    CheckAllStatementsHandler,
    CheckDiagramsHandler,
    CheckTestParityHandler,
    RunDeptryHandler,
    RunLinterHandler,
    RunPytestHandler,
    RunSanityCheckHandler,
    RunTypecheckHandler,
)
from hexaqual.infra.handlers.iac import (
    DiscoverIacAssetsHandler,
    RunIacAuditHandler,
    RunProwlerAuditHandler,
)
from hexaqual.infra.handlers.pypi import (
    BuildPackagesHandler,
    CheckPyPiReleasesHandler,
    PublishPackagesHandler,
    VerifyReproducibleBuildHandler,
)
from hexaqual.infra.handlers.refactoring import (
    AlphabetizeCodeHandler,
    PublishMediumArticlesHandler,
)
from hexaqual.infra.handlers.testing import (
    AuditTestBoundariesHandler,
    AuditTestRedundancyHandler,
    InspectMutationCacheHandler,
    RunImpactedTestsHandler,
    RunMutationTestsHandler,
)
from hexaqual.infra.handlers.workflows import RunWorkflowAuditHandler
from hexaqual.ports.dependencies import DependencyAuditorPort
from hexaqual.ports.github import GitHubApiPort
from hexaqual.ports.governance import ToolRunnerPort
from hexaqual.ports.iac import IacAuditorPort
from hexaqual.ports.pypi import PyPiClientPort
from hexaqual.ports.testing import TestingRunnerPort

__all__ = [
    "create_governance_bus",
]


class _LazyGitHubClient(GitHubApiPort):
    """Lazy proxy initializing GitHubHttpAdapter only upon first method invocation."""

    def __init__(self) -> None:
        self._client: GitHubApiPort | None = None

    def _get_client(self) -> GitHubApiPort:
        if self._client is None:
            self._client = GitHubHttpAdapter()
        return self._client

    def get_repo_status(self, owner: str | None = None, repo: str | None = None) -> RepoStatus:
        return self._get_client().get_repo_status(owner=owner, repo=repo)

    def get_pr_summary(self, pr_number: int) -> PrSummary:
        return self._get_client().get_pr_summary(pr_number)

    def get_check_runs(self, ref: str) -> list[CheckRunFinding]:
        return self._get_client().get_check_runs(ref)

    def get_review_threads(self, pr_number: int) -> list[ReviewThread]:
        return self._get_client().get_review_threads(pr_number)

    def resolve_review_thread(self, thread_id: str) -> bool:
        return self._get_client().resolve_review_thread(thread_id)

    def get_code_scanning_alerts(
        self, ref: str | None = None, state: str = "open"
    ) -> list[SecurityAlert]:
        return self._get_client().get_code_scanning_alerts(ref=ref, state=state)

    def get_single_alert(self, alert_number: int) -> SecurityAlert:
        return self._get_client().get_single_alert(alert_number)

    def get_failed_run_logs(self, run_id: int | str) -> str | None:
        return self._get_client().get_failed_run_logs(run_id)

    def get_workflow_runs(self, branch: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
        return self._get_client().get_workflow_runs(branch=branch, limit=limit)

    def list_labels(self, owner: str | None = None, repo: str | None = None) -> list[LabelSpec]:
        return self._get_client().list_labels(owner=owner, repo=repo)

    def ensure_label(
        self,
        label: LabelSpec,
        owner: str | None = None,
        repo: str | None = None,
    ) -> str:
        return self._get_client().ensure_label(label, owner=owner, repo=repo)


def create_governance_bus(
    runner: ToolRunnerPort | None = None,
    dependency_auditor: DependencyAuditorPort | None = None,
    testing_runner: TestingRunnerPort | None = None,
    github_client: GitHubApiPort | None = None,
    pypi_client: PyPiClientPort | None = None,
    repo_root: Path | None = None,
    iac_auditor: IacAuditorPort | None = None,
) -> CommandDispatcher:
    """Construct and configure CommandBus with all governance handlers registered.

    Args:
        runner: Optional ToolRunnerPort adapter. Defaults to SubprocessToolRunnerAdapter.
        dependency_auditor: Optional DependencyAuditorPort adapter. Defaults to
            SubprocessDependencyAuditorAdapter.
        testing_runner: Optional TestingRunnerPort adapter. Defaults to
            SubprocessTestingRunnerAdapter.
        github_client: Optional GitHubApiPort adapter. Defaults to GitHubHttpAdapter.
        pypi_client: Optional PyPiClientPort adapter. Defaults to SubprocessPyPiRunnerAdapter.
        repo_root: Optional Path to repository root. Defaults to auto-detection.
        iac_auditor: Optional IacAuditorPort adapter. Defaults to SubprocessIacAuditorAdapter.

    Returns:
        Configured SynchronousCommandBus instance.

    Notes/Architectural Intent:
        Creates a circular binding where the composite RunSanityCheckHandler receives
        the bus itself to dispatch individual check commands, and registers
        governance, dependency audit, testing/mutation, GitHub, PyPI, and IaC handlers.
    """
    actual_runner = runner or SubprocessToolRunnerAdapter()
    actual_dep_auditor = dependency_auditor or SubprocessDependencyAuditorAdapter()
    actual_testing_runner = testing_runner or SubprocessTestingRunnerAdapter()
    actual_github_client = github_client or _LazyGitHubClient()
    actual_pypi_client = pypi_client or SubprocessPyPiRunnerAdapter()
    actual_iac_auditor = iac_auditor or SubprocessIacAuditorAdapter()
    bus = CommandDispatcher()
    registry = bus

    # 1. Register leaf check handlers
    linter_handler = RunLinterHandler(actual_runner)
    registry.register(RunLinterCommand, linter_handler.handle)

    typecheck_handler = RunTypecheckHandler(actual_runner)
    registry.register(RunTypecheckCommand, typecheck_handler.handle)

    complexity_handler = AuditComplexityHandler(actual_runner)
    registry.register(AuditComplexityCommand, complexity_handler.handle)

    all_statements_handler = CheckAllStatementsHandler(actual_runner)
    registry.register(CheckAllStatementsCommand, all_statements_handler.handle)

    parity_handler = CheckTestParityHandler(actual_runner)
    registry.register(CheckTestParityCommand, parity_handler.handle)

    diagrams_handler = CheckDiagramsHandler(actual_runner)
    registry.register(CheckDiagramsCommand, diagrams_handler.handle)

    deptry_runner_handler = RunDeptryHandler(actual_runner)
    registry.register(RunDeptryCommand, deptry_runner_handler.handle)

    pytest_handler = RunPytestHandler(actual_runner)
    registry.register(RunPytestCommand, pytest_handler.handle)

    # 2. Register composite sanity check handler
    sanity_handler = RunSanityCheckHandler(bus)
    registry.register(RunSanityCheckCommand, sanity_handler.handle)

    # 3. Register dependency and boundary handlers
    extras_handler = AuditExtrasParityHandler(actual_dep_auditor)
    registry.register(AuditExtrasParityCommand, extras_handler.handle)

    deptry_handler = RunDeptryAuditHandler(actual_dep_auditor)
    registry.register(RunDeptryAuditCommand, deptry_handler.handle)

    import_linter_handler = RunImportLinterHandler(actual_dep_auditor)
    registry.register(RunImportLinterCommand, import_linter_handler.handle)

    generate_linter_handler = GenerateImportLinterConfigHandler(actual_dep_auditor)
    registry.register(GenerateImportLinterConfigCommand, generate_linter_handler.handle)

    unified_deps_handler = RunUnifiedDepsAuditHandler(actual_dep_auditor)
    registry.register(RunUnifiedDepsAuditCommand, unified_deps_handler.handle)

    # 4. Register testing and mutation handlers
    run_mutation_handler = RunMutationTestsHandler(actual_testing_runner)
    registry.register(RunMutationTestsCommand, run_mutation_handler.handle)

    inspect_mutation_handler = InspectMutationCacheHandler(actual_testing_runner)
    registry.register(InspectMutationCacheCommand, inspect_mutation_handler.handle)

    boundary_handler = AuditTestBoundariesHandler(actual_testing_runner)
    registry.register(AuditTestBoundariesCommand, boundary_handler.handle)

    redundancy_handler = AuditTestRedundancyHandler(actual_testing_runner)
    registry.register(AuditTestRedundancyCommand, redundancy_handler.handle)

    impact_handler = RunImpactedTestsHandler(actual_testing_runner)
    registry.register(RunImpactedTestsCommand, impact_handler.handle)

    # 5. Register GitHub inspection handlers
    examine_pr_handler = ExaminePrHandler(actual_github_client)
    registry.register(ExaminePrCommand, examine_pr_handler.handle)

    inspect_checks_handler = InspectChecksHandler(actual_github_client)
    registry.register(InspectChecksCommand, inspect_checks_handler.handle)

    inspect_code_scanning_handler = InspectCodeScanningHandler(actual_github_client)
    registry.register(InspectCodeScanningCommand, inspect_code_scanning_handler.handle)

    inspect_repo_handler = InspectRepoHandler(actual_github_client)
    registry.register(InspectRepoCommand, inspect_repo_handler.handle)

    inspect_security_comments_handler = InspectSecurityCommentsHandler(actual_github_client)
    registry.register(InspectSecurityCommentsCommand, inspect_security_comments_handler.handle)

    sync_labels_handler = SyncLabelsHandler(actual_github_client)
    registry.register(SyncLabelsCommand, sync_labels_handler.handle)

    # 6. Register PyPI release handlers
    check_pypi_handler = CheckPyPiReleasesHandler(actual_pypi_client)
    registry.register(CheckPyPiReleasesCommand, check_pypi_handler.handle)

    build_pypi_handler = BuildPackagesHandler(actual_pypi_client)
    registry.register(BuildPackagesCommand, build_pypi_handler.handle)

    publish_pypi_handler = PublishPackagesHandler(actual_pypi_client)
    registry.register(PublishPackagesCommand, publish_pypi_handler.handle)

    verify_repro_handler = VerifyReproducibleBuildHandler(actual_pypi_client)
    registry.register(VerifyReproducibleBuildCommand, verify_repro_handler.handle)

    # 7. Register generator and documentation handlers
    pydeps_handler = GeneratePydepsHandler(root=repo_root)
    registry.register(GeneratePydepsCommand, pydeps_handler.handle)

    usage_docs_handler = GenerateUsageDocsHandler(root=repo_root)
    registry.register(GenerateUsageDocsCommand, usage_docs_handler.handle)

    archon_handler = GenerateArchonTestsHandler(root=repo_root)
    registry.register(GenerateArchonTestsCommand, archon_handler.handle)

    # 8. Register analysis and fuzzing handlers
    codeql_handler = ScanCodeQlHandler(root=repo_root)
    registry.register(ScanCodeQlCommand, codeql_handler.handle)

    fuzz_handler = FuzzRunHandler(root=repo_root)
    registry.register(FuzzRunCommand, fuzz_handler.handle)

    snapshots_handler = UpdateInlineSnapshotsHandler(root=repo_root)
    registry.register(UpdateInlineSnapshotsCommand, snapshots_handler.handle)

    # 9. Register refactoring and publishing handlers
    alpha_handler = AlphabetizeCodeHandler(root=repo_root)
    registry.register(AlphabetizeCodeCommand, alpha_handler.handle)

    medium_handler = PublishMediumArticlesHandler(root=repo_root)
    registry.register(PublishMediumArticlesCommand, medium_handler.handle)

    # 10. Register IaC discovery and audit handlers
    discover_iac_handler = DiscoverIacAssetsHandler(actual_iac_auditor)
    registry.register(DiscoverIacAssetsCommand, discover_iac_handler.handle)

    run_iac_handler = RunIacAuditHandler(actual_iac_auditor)
    registry.register(RunIacAuditCommand, run_iac_handler.handle)

    run_prowler_handler = RunProwlerAuditHandler(actual_iac_auditor)
    registry.register(RunProwlerAuditCommand, run_prowler_handler.handle)

    # 11. Register GitHub Actions workflow auditing handler
    workflow_auditor = SubprocessWorkflowAuditorAdapter()
    run_workflow_handler = RunWorkflowAuditHandler(workflow_auditor)
    registry.register(RunWorkflowAuditCommand, run_workflow_handler.handle)

    return bus
