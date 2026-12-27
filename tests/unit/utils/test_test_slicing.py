"""Unit tests for hexaqual.utils.test_slicing and `hexaqual test plan`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hexaqual.cli.test import test_app
from hexaqual.utils.test_slicing import (
    estimate_test_file_weight,
    load_test_durations,
    plan_test_matrix,
)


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

    def test_cli_durations_json_and_junit(self, tmp_path: Path) -> None:
        slow = tmp_path / "test_slow.py"
        fast1 = tmp_path / "test_fast1.py"
        fast2 = tmp_path / "test_fast2.py"
        for f in (slow, fast1, fast2):
            f.write_text("def test_x(): pass\n", encoding="utf-8")

        json_file = tmp_path / "durations.json"
        json_file.write_text(
            json.dumps({"test_slow.py": 500.0, "test_fast1.py": 10.0, "test_fast2.py": 12.0}),
            encoding="utf-8",
        )
        loaded_json = load_test_durations(json_file)
        assert loaded_json["test_slow.py"] == 500.0
        matrix, has_tests = plan_test_matrix(root=tmp_path, num_slices=2, durations=loaded_json)
        assert has_tests is True
        # Heavy file must be isolated into its own shard
        assert matrix["include"][0]["targets"] == slow.as_posix()

        xml_file = tmp_path / "junit.xml"
        xml_file.write_text(
            '<testsuite><testcase file="test_slow.py" time="120.5"/>'
            '<testcase file="test_slow.py" time="79.5"/>'
            '<testcase file="test_fast1.py" time="5.0"/></testsuite>',
            encoding="utf-8",
        )
        loaded_xml = load_test_durations(xml_file)
        assert loaded_xml["test_slow.py"] == 200.0
        assert loaded_xml["test_fast1.py"] == 5.0

        assert load_test_durations(tmp_path / "missing.json") == {}

        runner = CliRunner()
        res = runner.invoke(
            test_app,
            ["plan", "--root", str(tmp_path), "--slices", "2", "--durations", str(json_file)],
        )
        assert res.exit_code == 0
        assert "has_tests=true" in res.stdout


def test_merge_test_durations_and_cli(tmp_path: Path) -> None:
    """Verify merge_test_durations merges seed/previous caches with JUnit XML reports."""
    import json

    from hexaqual.utils.test_slicing import merge_test_durations, resolve_duration_weight

    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"test_a.py": 10.0, "test_b.py": 20.0}), encoding="utf-8")

    junit_dir = tmp_path / "junit"
    junit_dir.mkdir()
    (junit_dir / "shard1.xml").write_text(
        '<testsuite><testcase file="test_a.py" time="42.126"/>'
        '<testcase file="test_c.py" time="5.5"/></testsuite>',
        encoding="utf-8",
    )
    out = tmp_path / "cache" / "durations.json"

    merged = merge_test_durations(out, junit_dir=junit_dir, seed_path=seed, decimals=2)
    keys = list(merged.keys())
    assert keys == ["test_a.py", "test_b.py", "test_c.py"]
    assert merged["test_a.py"] == 42.13
    assert merged["test_b.py"] == 20.0
    assert merged["test_c.py"] == 5.5
    assert out.is_file()

    # Subsequent merge reads existing output instead of seed
    extra_xml = tmp_path / "extra.xml"
    extra_xml.write_text(
        '<testsuite><testcase file="test_c.py" time="99.0"/></testsuite>',
        encoding="utf-8",
    )
    updated = merge_test_durations(out, inputs=[extra_xml], seed_path=seed, decimals=1)
    assert list(updated.keys()) == ["test_c.py", "test_a.py", "test_b.py"]
    assert updated["test_c.py"] == 99.0

    matched = resolve_duration_weight(Path("tests/e2e/test_c.py"), updated, fallback=1)
    assert matched == 990
    fallback = resolve_duration_weight(Path("tests/e2e/unknown.py"), updated, fallback=7)
    assert fallback == 7

    runner = CliRunner()
    res = runner.invoke(
        test_app,
        ["durations", "merge", "--out", str(out), "--junit-dir", str(junit_dir), "--round", "2"],
    )
    assert res.exit_code == 0
    parsed = json.loads(res.stdout)
    assert parsed["test_a.py"] == 42.13
