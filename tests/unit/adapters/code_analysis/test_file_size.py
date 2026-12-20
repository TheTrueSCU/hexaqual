"""Unit tests for the deterministic file-size gate and override conflict checks."""

from pathlib import Path

from hexaqual.adapters.code_analysis.file_size import (
    DEFAULT_MAX_LINES,
    ModularityConfig,
    check_file_size,
    is_checked_source_file,
    load_modularity_config,
    parse_file_max_lines_pragma,
)


def _write_lines(path: Path, count: int, header: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [header] if header else []
    remaining = max(0, count - len(lines))
    lines.extend(f"x_{i} = {i}" for i in range(remaining))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_is_checked_source_file_filters_tests_and_migrations(tmp_path: Path) -> None:
    assert is_checked_source_file(tmp_path / "src" / "pkg" / "mod.py") is True
    assert is_checked_source_file(tmp_path / "tests" / "test_mod.py") is False
    assert is_checked_source_file(tmp_path / "src" / "pkg" / "migrations" / "001.py") is False
    assert is_checked_source_file(tmp_path / "src" / "pkg" / "notes.md") is False


def test_default_limit_passes_and_fails(tmp_path: Path) -> None:
    ok_file = _write_lines(tmp_path / "src" / "pkg" / "ok.py", DEFAULT_MAX_LINES)
    big_file = _write_lines(tmp_path / "src" / "pkg" / "big.py", DEFAULT_MAX_LINES + 1)

    ok_errors = check_file_size(ok_file, repo_root=tmp_path)
    big_errors = check_file_size(big_file, repo_root=tmp_path)

    assert ok_errors == []
    assert len(big_errors) == 1
    assert "801 lines" in big_errors[0]
    assert "limit of 800" in big_errors[0]


def test_in_file_pragma_overrides_default(tmp_path: Path) -> None:
    file_path = _write_lines(
        tmp_path / "src" / "pkg" / "state_machine.py",
        850,
        header="# hexaqual: max-lines=900  # cohesive state machine",
    )
    errors = check_file_size(file_path, repo_root=tmp_path)
    assert errors == []

    too_big = _write_lines(
        tmp_path / "src" / "pkg" / "too_big.py",
        901,
        header="# hexaqual: max-lines=900",
    )
    big_errors = check_file_size(too_big, repo_root=tmp_path)
    assert len(big_errors) == 1
    assert "limit of 900" in big_errors[0]


def test_pyproject_override_applies_without_pragma(tmp_path: Path) -> None:
    pyproj = tmp_path / "pyproject.toml"
    pyproj.write_text(
        '[tool.hexaqual.modularity]\nmax-lines = 800\n[tool.hexaqual.modularity.overrides]\n"src/pkg/gen.py" = 1000\n',
        encoding="utf-8",
    )
    cfg, cfg_errors = load_modularity_config(tmp_path)
    assert cfg_errors == []
    assert cfg.overrides == {"src/pkg/gen.py": 1000}

    gen_file = _write_lines(tmp_path / "src" / "pkg" / "gen.py", 950)
    errors = check_file_size(gen_file, config=cfg, repo_root=tmp_path)
    assert errors == []


def test_conflicting_pragma_and_pyproject_override_fails_loudly(tmp_path: Path) -> None:
    cfg = ModularityConfig(max_lines=800, overrides={"src/pkg/both.py": 1000})
    file_path = _write_lines(
        tmp_path / "src" / "pkg" / "both.py",
        850,
        header="# hexaqual: max-lines=900",
    )
    errors = check_file_size(file_path, config=cfg, repo_root=tmp_path)
    assert len(errors) == 1
    assert "Conflicting max-lines overrides" in errors[0]


def test_invalid_pragma_and_config_values_are_rejected(tmp_path: Path) -> None:
    limit, err = parse_file_max_lines_pragma("# hexaqual: max-lines=abc\n")
    assert limit is None
    assert err is not None

    limit_zero, err_zero = parse_file_max_lines_pragma("# hexaqual: max-lines=0\n")
    assert limit_zero is None
    assert err_zero is not None

    limit_dup, err_dup = parse_file_max_lines_pragma(
        "# hexaqual: max-lines=900\n# hexaqual: max-lines=1000\n"
    )
    assert limit_dup is None
    assert err_dup is not None

    pyproj = tmp_path / "pyproject.toml"
    pyproj.write_text(
        '[tool.hexaqual.modularity]\nmax-lines = -5\n[tool.hexaqual.modularity.overrides]\n"src/a.py" = true\n',
        encoding="utf-8",
    )
    _, cfg_errors = load_modularity_config(tmp_path)
    assert len(cfg_errors) == 2
