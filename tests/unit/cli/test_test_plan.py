"""Unit tests for hexaqual.cli.test_plan."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from hexaqual.cli.test import test_app

runner = CliRunner()


def test_test_plan_cli_writes_matrix(tmp_path: Path) -> None:
    """Verify test plan outputs a valid matrix payload for discovered tests."""
    test_file = tmp_path / "test_sample.py"
    test_file.write_text("def test_one() -> None:\n    assert True\n", encoding="utf-8")

    res = runner.invoke(test_app, ["plan", "--root", str(tmp_path), "--slices", "2"])
    assert res.exit_code == 0
    assert "has_tests=true" in res.stdout


def test_test_durations_merge_subapp(tmp_path: Path) -> None:
    """Verify test_durations_app merge command writes sorted JSON durations."""
    junit_dir = tmp_path / "junit"
    junit_dir.mkdir()
    (junit_dir / "s1.xml").write_text(
        '<testsuite><testcase file="tests/e2e/test_one.py" time="12.345"/></testsuite>',
        encoding="utf-8",
    )
    out = tmp_path / "durations.json"
    res = runner.invoke(
        test_app,
        ["durations", "merge", "--junit-dir", str(junit_dir), "--out", str(out)],
    )
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload == {"tests/e2e/test_one.py": 12.35}
