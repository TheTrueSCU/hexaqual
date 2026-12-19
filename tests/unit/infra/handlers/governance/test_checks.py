"""Unit tests for governance CQRS command handlers.

Notes/Architectural Intent:
    Verifies that leaf handlers invoke their respective ToolRunnerPort methods,
    and that RunSanityCheckHandler dispatches each sub-command through the bus.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

from hexaqual.domain.governance import (
    AuditComplexityCommand,
    CheckAllStatementsCommand,
    CheckDiagramsCommand,
    CheckResult,
    CheckStatus,
    CheckTestParityCommand,
    DiagramAuditTask,
    RunDeptryCommand,
    RunLinterCommand,
    RunPytestCommand,
    RunTypecheckCommand,
    SanityTarget,
)
from hexaqual.infra.handlers.governance import (
    AuditComplexityHandler,
    CheckAllStatementsHandler,
    CheckDiagramsHandler,
    CheckTestParityHandler,
    RunDeptryHandler,
    RunLinterHandler,
    RunPytestHandler,
    RunTypecheckHandler,
    _audit_diagram_worker,
)
from hexaqual.ports.governance import ToolRunnerPort


def test_leaf_governance_handlers():
    """Verify each leaf handler delegates to the matching ToolRunnerPort method."""
    mock_runner = MagicMock(spec=ToolRunnerPort)
    expected_res = CheckResult("Dummy", "pkg", CheckStatus.PASS, 0.05)
    mock_runner.run_ruff.return_value = expected_res
    mock_runner.run_ty.return_value = expected_res
    mock_runner.run_complexipy.return_value = expected_res
    mock_runner.run_all_statements.return_value = expected_res
    mock_runner.run_test_parity.return_value = expected_res
    mock_runner.run_diagrams.return_value = expected_res
    mock_runner.run_deptry.return_value = expected_res
    mock_runner.run_pytest.return_value = expected_res

    target = SanityTarget("cqrs", "package", Path("/tmp"), (Path("/tmp"),), ())

    h_lint = RunLinterHandler(mock_runner)
    assert (
        h_lint.handle(RunLinterCommand(paths=(Path(),), target_name="cqrs", fix=True))
        == expected_res
    )
    mock_runner.run_ruff.assert_called_once()

    h_ty = RunTypecheckHandler(mock_runner)
    assert h_ty.handle(RunTypecheckCommand(paths=(Path(),), target_name="cqrs")) == expected_res
    mock_runner.run_ty.assert_called_once()

    h_cpx = AuditComplexityHandler(mock_runner)
    assert (
        h_cpx.handle(AuditComplexityCommand(paths=(Path(),), target_name="cqrs", max_complexity=25))
        == expected_res
    )
    mock_runner.run_complexipy.assert_called_once()

    h_all = CheckAllStatementsHandler(mock_runner)
    assert (
        h_all.handle(CheckAllStatementsCommand(paths=(Path(),), target_name="cqrs")) == expected_res
    )
    mock_runner.run_all_statements.assert_called_once()

    h_parity = CheckTestParityHandler(mock_runner)
    assert (
        h_parity.handle(CheckTestParityCommand(target=target, repo_root=Path("/tmp")))
        == expected_res
    )
    mock_runner.run_test_parity.assert_called_once()

    h_diag = CheckDiagramsHandler(mock_runner)
    assert (
        h_diag.handle(CheckDiagramsCommand(target=target, repo_root=Path("/tmp"), fix=False))
        == expected_res
    )
    mock_runner.run_diagrams.assert_called_once()

    skip_diag_res = h_diag.handle(
        CheckDiagramsCommand(target=target, repo_root=Path("/tmp"), skip=True)
    )
    assert skip_diag_res is not None
    assert skip_diag_res.status == CheckStatus.SKIP

    # Precomputed result returns immediately without calling run_diagrams
    pre_res = CheckResult("Precomputed", "cqrs", CheckStatus.PASS, 0.01)
    diag_pre_res = h_diag.handle(
        CheckDiagramsCommand(target=target, repo_root=Path("/tmp"), precomputed_result=pre_res)
    )
    assert diag_pre_res == pre_res
    mock_runner.run_diagrams.assert_called_once()

    # Even if precomputed_result is explicitly None, it returns None without calling run_diagrams
    diag_none_res = h_diag.handle(
        CheckDiagramsCommand(target=target, repo_root=Path("/tmp"), precomputed_result=None)
    )
    assert diag_none_res is None
    mock_runner.run_diagrams.assert_called_once()

    h_deptry = RunDeptryHandler(mock_runner)
    assert h_deptry.handle(RunDeptryCommand(target=target, skip=False)) == expected_res
    mock_runner.run_deptry.assert_called_once()

    h_pytest = RunPytestHandler(mock_runner)
    assert (
        h_pytest.handle(RunPytestCommand(target=target, repo_root=Path("/tmp"), skip=True))
        == expected_res
    )
    mock_runner.run_pytest.assert_called_once()


def test_audit_diagram_worker():
    """Verify _audit_diagram_worker executes audit_single_target_diagram."""
    target = SanityTarget("pkg1", "package", Path("/tmp/pkg1"), (Path("/tmp/pkg1/src"),), ())
    task = DiagramAuditTask(target=target, repo_root=Path("/tmp"), fix=False)
    with patch(
        "hexaqual.infra.handlers.governance.checks.audit_single_target_diagram",
        return_value=CheckResult("Architecture Diagrams", "pkg1", CheckStatus.PASS, 0.05),
    ) as mock_audit:
        res = _audit_diagram_worker(task)
        assert res.status == CheckStatus.PASS
        assert res.target_name == "pkg1"
        mock_audit.assert_called_once_with(target, Path("/tmp"), fix=False)
