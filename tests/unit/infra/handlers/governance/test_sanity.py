"""Unit tests for governance CQRS command handlers.

Notes/Architectural Intent:
    Verifies that leaf handlers invoke their respective ToolRunnerPort methods,
    and that RunSanityCheckHandler dispatches each sub-command through the bus.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

from hexaqual.domain.governance import (
    CheckDiagramsCommand,
    CheckResult,
    CheckStatus,
    RunSanityCheckCommand,
    SanityTarget,
)
from hexaqual.domain.iac import (
    IacAssetInventory,
    IacAuditReport,
    IacCategory,
    IacCheckStatus,
    IacFinding,
    IacSeverity,
    IacToolName,
    IacToolResult,
    RunIacAuditCommand,
)
from hexaqual.infra.dispatcher import CommandDispatcher
from hexaqual.infra.handlers.governance import (
    RunSanityCheckHandler,
)


def test_run_sanity_check_handler_composite_dispatch():
    """Verify RunSanityCheckHandler dispatches sub-commands through CommandDispatcher."""
    mock_bus = MagicMock(spec=CommandDispatcher)
    pass_res = CheckResult("SubCheck", "target", CheckStatus.PASS, 0.01)
    mock_bus.dispatch.return_value = pass_res

    handler = RunSanityCheckHandler(mock_bus)
    pkg_target = SanityTarget(
        name="cqrs",
        kind="package",
        path=Path("/tmp/cqrs"),
        src_paths=(Path("/tmp/cqrs/src"),),
        test_paths=(Path("/tmp/cqrs/tests"),),
    )
    cmd = RunSanityCheckCommand(
        targets=(pkg_target,),
        repo_root=Path("/tmp"),
        fix=False,
        skip_tests=False,
        max_complexity=25,
    )

    report = handler.handle(cmd)
    assert report.exit_code == 0
    # Package target should dispatch: linter, ty, complexipy, all_statements, parity, diagrams, deptry, pytest = 8 calls
    assert mock_bus.dispatch.call_count == 8
    assert len(report.results) == 8


def test_run_sanity_check_handler_skip_flags():
    """Verify RunSanityCheckHandler honors individual and step skip flags."""
    mock_bus = MagicMock(spec=CommandDispatcher)
    pass_res = CheckResult("SubCheck", "target", CheckStatus.PASS, 0.01)
    mock_bus.dispatch.return_value = pass_res

    handler = RunSanityCheckHandler(mock_bus)
    pkg_target = SanityTarget(
        name="cqrs",
        kind="package",
        path=Path("/tmp/cqrs"),
        src_paths=(Path("/tmp/cqrs/src"),),
        test_paths=(Path("/tmp/cqrs/tests"),),
    )
    cmd = RunSanityCheckCommand(
        targets=(pkg_target,),
        repo_root=Path("/tmp"),
        skip_tests=True,
        skip_deptry=True,
        skip_typecheck=True,
        skip_complexity=True,
        skip_parity=True,
        skip_all_statements=True,
        skip_diagrams=True,
        skip_steps=("lint",),
    )
    report = handler.handle(cmd)
    assert report.exit_code == 0
    # 5 steps are skipped immediately; diagrams, deptry, and pytest are dispatched with skip=True
    assert mock_bus.dispatch.call_count == 3
    assert len(report.results) == 8


def test_run_sanity_check_handler_with_failures():
    """Verify RunSanityCheckHandler sets exit_code=1 on any check failure."""
    mock_bus = MagicMock(spec=CommandDispatcher)
    fail_res = CheckResult("Linter", "target", CheckStatus.FAIL, 0.05, "error")
    mock_bus.dispatch.return_value = fail_res

    handler = RunSanityCheckHandler(mock_bus)
    target = SanityTarget("file.py", "file", Path("file.py"), (Path("file.py"),), ())
    cmd = RunSanityCheckCommand(
        targets=(target,),
        repo_root=Path("/tmp"),
    )

    report = handler.handle(cmd)
    assert report.exit_code == 1
    assert any(r.status == CheckStatus.FAIL for r in report.results)


def test_run_sanity_check_handler_parallel_diagrams(tmp_path: Path):
    """Verify parallel diagram execution precomputes results for multiple packages."""
    pydeps_dir = tmp_path / "docs" / "assets" / "pydeps"
    pydeps_dir.mkdir(parents=True)

    t1 = SanityTarget("p1", "package", tmp_path / "p1", (tmp_path / "p1/src",), ())
    t2 = SanityTarget("p2", "package", tmp_path / "p2", (tmp_path / "p2/src",), ())

    mock_bus = MagicMock(spec=CommandDispatcher)
    pass_res = CheckResult("SubCheck", "target", CheckStatus.PASS, 0.01)
    mock_bus.dispatch.return_value = pass_res

    handler = RunSanityCheckHandler(mock_bus)
    cmd = RunSanityCheckCommand(
        targets=(t1, t2),
        repo_root=tmp_path,
        skip_tests=True,
        skip_deptry=True,
        skip_typecheck=True,
        skip_complexity=True,
        skip_parity=True,
        skip_all_statements=True,
        skip_steps=("lint",),
    )

    with (
        patch("shutil.which", return_value="/usr/bin/dot"),
        patch(
            "hexaqual.infra.handlers.governance.checks.audit_single_target_diagram",
            side_effect=[
                CheckResult("Architecture Diagrams", "p1", CheckStatus.PASS, 0.02),
                CheckResult("Architecture Diagrams", "p2", CheckStatus.PASS, 0.03),
            ],
        ),
    ):
        report = handler.handle(cmd)
        exit_code = report.exit_code
        assert exit_code == 0
        diagram_calls = [
            c
            for c in mock_bus.dispatch.call_args_list
            if isinstance(c.args[0], CheckDiagramsCommand)
        ]
        num_diagram_calls = len(diagram_calls)
        assert num_diagram_calls == 2
        target_names = {
            c.args[0].precomputed_result.target_name
            for c in diagram_calls
            if c.args[0].precomputed_result is not None
        }
        assert target_names == {"p1", "p2"}


def test_run_sanity_check_handler_sequential(tmp_path: Path):
    """Verify parallelism=1 executes targets sequentially without precomputing diagrams."""
    t1 = SanityTarget("p1", "package", tmp_path / "p1", (tmp_path / "p1/src",), ())
    t2 = SanityTarget("p2", "package", tmp_path / "p2", (tmp_path / "p2/src",), ())

    mock_bus = MagicMock(spec=CommandDispatcher)
    pass_res = CheckResult("SubCheck", "target", CheckStatus.PASS, 0.01)
    mock_bus.dispatch.return_value = pass_res

    handler = RunSanityCheckHandler(mock_bus)
    cmd = RunSanityCheckCommand(
        targets=(t1, t2),
        repo_root=tmp_path,
        skip_tests=True,
        skip_deptry=True,
        skip_typecheck=True,
        skip_complexity=True,
        skip_parity=True,
        skip_all_statements=True,
        skip_steps=("lint",),
        parallelism=1,
    )

    with (
        patch.object(
            handler, "_audit_all_diagrams_parallel", wraps=handler._audit_all_diagrams_parallel
        ) as mock_audit_parallel,
        patch.object(
            handler, "_run_targets_sequential", wraps=handler._run_targets_sequential
        ) as mock_seq,
    ):
        report = handler.handle(cmd)
        exit_code = report.exit_code
        assert exit_code == 0
        called_parallel = mock_audit_parallel.called
        assert called_parallel is False
        called_seq = mock_seq.called
        assert called_seq is True


def test_run_sanity_check_handler_include_iac(tmp_path: Path) -> None:
    """Verify RunSanityCheckHandler handles include_iac=True across pass, fail, and skip."""
    mock_bus = MagicMock(spec=CommandDispatcher)
    handler = RunSanityCheckHandler(mock_bus)
    target = SanityTarget("file.py", "file", tmp_path / "file.py", (tmp_path / "file.py",), ())

    def _make_cmd() -> RunSanityCheckCommand:
        return RunSanityCheckCommand(
            targets=(target,),
            repo_root=tmp_path,
            skip_tests=True,
            skip_all_statements=True,
            skip_typecheck=True,
            skip_complexity=True,
            skip_steps=("lint",),
            include_iac=True,
        )

    # 1. Skip when no IaC assets discovered
    skip_iac_report = IacAuditReport(
        repo_root=tmp_path,
        inventory=IacAssetInventory(),
        results=(IacToolResult(IacToolName.TOFU_FMT, IacCategory.OPENTOFU, IacCheckStatus.SKIP),),
        exit_code=0,
    )
    mock_bus.dispatch.side_effect = lambda c: (
        skip_iac_report
        if isinstance(c, RunIacAuditCommand)
        else CheckResult("Sub", "t", CheckStatus.PASS, 0.0)
    )
    rep_skip = handler.handle(_make_cmd())
    assert rep_skip.exit_code == 0
    assert rep_skip.results[-1].check_name == "IaC Lint & Security"
    assert rep_skip.results[-1].status == CheckStatus.SKIP

    # 2. Pass when IaC assets pass
    pass_iac_report = IacAuditReport(
        repo_root=tmp_path,
        inventory=IacAssetInventory(dockerfiles=(tmp_path / "Dockerfile",)),
        results=(
            IacToolResult(
                IacToolName.HADOLINT, IacCategory.DOCKER, IacCheckStatus.PASS, targets_checked=1
            ),
        ),
        exit_code=0,
    )
    mock_bus.dispatch.side_effect = lambda c: (
        pass_iac_report
        if isinstance(c, RunIacAuditCommand)
        else CheckResult("Sub", "t", CheckStatus.PASS, 0.0)
    )
    rep_pass = handler.handle(_make_cmd())
    assert rep_pass.exit_code == 0
    assert rep_pass.results[-1].status == CheckStatus.PASS

    # 3. Fail when IaC gate fails
    fail_iac_report = IacAuditReport(
        repo_root=tmp_path,
        inventory=IacAssetInventory(dockerfiles=(tmp_path / "Dockerfile",)),
        results=(
            IacToolResult(
                IacToolName.HADOLINT,
                IacCategory.DOCKER,
                IacCheckStatus.FAIL,
                targets_checked=1,
                findings=(
                    IacFinding(
                        tool=IacToolName.HADOLINT,
                        category=IacCategory.DOCKER,
                        file_path="Dockerfile",
                        line=2,
                        rule_id="DL3008",
                        severity=IacSeverity.MEDIUM,
                        message="Pin versions",
                    ),
                ),
            ),
        ),
        exit_code=1,
    )
    mock_bus.dispatch.side_effect = lambda c: (
        fail_iac_report
        if isinstance(c, RunIacAuditCommand)
        else CheckResult("Sub", "t", CheckStatus.PASS, 0.0)
    )
    rep_fail = handler.handle(_make_cmd())
    assert rep_fail.exit_code == 1
    assert rep_fail.results[-1].status == CheckStatus.FAIL
    assert "Pin versions" in rep_fail.results[-1].error_output
