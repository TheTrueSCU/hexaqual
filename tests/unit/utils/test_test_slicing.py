"""Unit tests for hexaqual.utils.test_slicing and `hexaqual test plan`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hexaqual.cli.test import test_app
from hexaqual.utils.test_slicing import estimate_test_file_weight, plan_test_matrix


class TestTestSlicing:
    def test_estimate_weight_counts_test_functions(self, tmp_path: Path) -> None:
        mod = tmp_path / "test_sample.py"
        mod.write_text(
            "def helper(): pass\n"
            "def test_one(): pass\n"
            "async def test_two(): pass\n"
            "class TestSuite:\n"
            "    def test_three(self): pass\n",
            encoding="utf-8",
        )
        assert estimate_test_file_weight(mod) == 3

    def test_estimate_weight_handles_syntax_error_and_missing(self, tmp_path: Path) -> None:
        bad = tmp_path / "test_bad.py"
        bad.write_text("def test_broken(:\n", encoding="utf-8")
        assert estimate_test_file_weight(bad) == 1
        assert estimate_test_file_weight(tmp_path / "missing.py") == 1

    def test_plan_test_matrix_balances_files(self, tmp_path: Path) -> None:
        for name, count in [("test_a.py", 1), ("test_b.py", 6), ("test_c.py", 2), ("test_d.py", 5)]:
            body = "\n".join(f"def test_{i}(): pass" for i in range(count))
            (tmp_path / name).write_text(body, encoding="utf-8")

        matrix, has_tests = plan_test_matrix(root=tmp_path, num_slices=2, prefix="e2e")
        assert has_tests is True
        entries = matrix["include"]
        assert len(entries) == 2
        assert [e["name"] for e in entries] == ["e2e-01", "e2e-02"]
        assigned = [p for e in entries for p in e["targets"].split(" ")]
        assert len(assigned) == 4

    def test_plan_test_matrix_empty_and_invalid_slices(self, tmp_path: Path) -> None:
        matrix, has_tests = plan_test_matrix(root=tmp_path / "nope", num_slices=3)
        assert has_tests is False
        assert matrix == {"include": []}

        one = tmp_path / "test_explicit.py"
        one.write_text("def test_x(): pass\n", encoding="utf-8")
        explicit_matrix, has_explicit = plan_test_matrix(paths=[one], num_slices=2)
        assert has_explicit is True
        assert explicit_matrix == {"include": [{"name": "e2e-01", "targets": one.as_posix()}]}

        with pytest.raises(ValueError, match="num_slices"):
            plan_test_matrix(root=tmp_path, num_slices=0)


class TestTestPlanCli:
    def test_cli_writes_github_output(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "test_one.py").write_text("def test_a(): pass\n", encoding="utf-8")
        (tmp_path / "test_two.py").write_text("def test_b(): pass\n", encoding="utf-8")
        out_file = tmp_path / "github_output.txt"
        monkeypatch.setenv("GITHUB_OUTPUT", str(out_file))

        runner = CliRunner()
        result = runner.invoke(
            test_app,
            ["plan", "--root", str(tmp_path), "--slices", "2", "--github-output"],
        )
        assert result.exit_code == 0
        lines = dict(
            line.split("=", 1) for line in out_file.read_text(encoding="utf-8").strip().splitlines()
        )
        assert lines["has_tests"] == "true"
        payload = json.loads(lines["matrix"])
        assert len(payload["include"]) == 2

    def test_cli_stdout_and_invalid_slices(self, tmp_path: Path) -> None:
        (tmp_path / "test_one.py").write_text("def test_a(): pass\n", encoding="utf-8")
        runner = CliRunner()

        stdout_res = runner.invoke(test_app, ["plan", "--root", str(tmp_path), "--slices", "1"])
        assert stdout_res.exit_code == 0
        assert "has_tests=true" in stdout_res.stdout
        assert "matrix=" in stdout_res.stdout

        bad_res = runner.invoke(test_app, ["plan", "--root", str(tmp_path), "--slices", "0"])
        assert bad_res.exit_code != 0
