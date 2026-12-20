"""Deterministic file-size gate for ``src/`` Python modules.

Notes/Architectural Intent:
    Enforces the modularity ceiling (default 800 lines) with explicit,
    auditable per-file cap overrides via either an in-file pragma
    (``# hexaqual: max-lines=N``) or ``[tool.hexaqual.modularity].overrides``
    in ``pyproject.toml``. Fails loudly if both override sources target the
    same file so a single source of truth is preserved.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MAX_LINES = 800
_PRAGMA_SCAN_LINES = 30
_PRAGMA_RE = re.compile(r"^\s*#\s*hexaqual:\s*max-lines\s*=\s*(\S+)")

__all__ = [
    "check_file_size",
    "DEFAULT_MAX_LINES",
    "is_checked_source_file",
    "load_modularity_config",
    "ModularityConfig",
    "parse_file_max_lines_pragma",
]


@dataclass(frozen=True)
class ModularityConfig:
    """Resolved modularity configuration loaded from ``pyproject.toml``.

    Args:
        max_lines: Repository-wide default line ceiling for checked source files.
        overrides: Mapping of repo-relative POSIX paths to per-file line ceilings.

    Notes/Architectural Intent:
        Immutable value object parsed once per CLI invocation to avoid
        re-reading ``pyproject.toml`` for every inspected file.
    """

    max_lines: int = DEFAULT_MAX_LINES
    overrides: dict[str, int] = field(default_factory=dict)


def is_checked_source_file(py_file: Path) -> bool:
    """Return True if ``py_file`` is a non-test Python source file under ``src/``.

    Args:
        py_file: Candidate file path.

    Returns:
        True when ``py_file`` ends with ``.py``, lies under ``src/``, and is not
        within ``tests/`` or ``migrations/``.

    Notes/Architectural Intent:
        Excludes tests and generated database migrations where longer single
        files are common and lower-risk.
    """
    if py_file.suffix != ".py":
        return False
    parts = py_file.parts
    if "tests" in parts or "migrations" in parts:
        return False
    return "src" in parts


def load_modularity_config(repo_root: Path) -> tuple[ModularityConfig, list[str]]:
    """Load ``[tool.hexaqual.modularity]`` settings from ``pyproject.toml``.

    Args:
        repo_root: Repository root directory containing ``pyproject.toml``.

    Returns:
        Tuple of ``(ModularityConfig, validation_errors)``.

    Notes/Architectural Intent:
        Validates types and positivity up front so misconfigured ceilings fail
        loudly instead of silently disabling the gate.
    """
    pyproj = repo_root / "pyproject.toml"
    if not pyproj.is_file():
        return ModularityConfig(), []

    try:
        data = tomllib.loads(pyproj.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return ModularityConfig(), [f"{pyproj}: Failed to parse pyproject.toml: {exc}"]

    section = data.get("tool", {}).get("hexaqual", {}).get("modularity")
    if section is None:
        return ModularityConfig(), []
    if not isinstance(section, dict):
        return ModularityConfig(), [f"{pyproj}: [tool.hexaqual.modularity] must be a table"]

    errors: list[str] = []
    max_lines = DEFAULT_MAX_LINES
    if "max-lines" in section:
        raw_max = section["max-lines"]
        if isinstance(raw_max, bool) or not isinstance(raw_max, int) or raw_max <= 0:
            errors.append(
                f"{pyproj}: [tool.hexaqual.modularity].max-lines must be a positive integer, got {raw_max!r}"
            )
        else:
            max_lines = raw_max

    overrides: dict[str, int] = {}
    if "overrides" in section:
        raw_overrides = section["overrides"]
        if not isinstance(raw_overrides, dict):
            errors.append(f"{pyproj}: [tool.hexaqual.modularity].overrides must be a table")
        else:
            for key, val in raw_overrides.items():
                norm_key = Path(str(key)).as_posix().lstrip("./")
                if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
                    errors.append(
                        f"{pyproj}: [tool.hexaqual.modularity].overrides[{key!r}] must be a positive integer, got {val!r}"
                    )
                else:
                    overrides[norm_key] = val

    return ModularityConfig(max_lines=max_lines, overrides=overrides), errors


def parse_file_max_lines_pragma(source: str) -> tuple[int | None, str | None]:
    """Extract ``# hexaqual: max-lines=N`` from the header of a Python module.

    Args:
        source: Full Python file source text.

    Returns:
        Tuple of ``(override_limit_or_none, error_message_or_none)``.

    Notes/Architectural Intent:
        Restricts scanning to the first 30 lines so pragmas stay visible at the
        top of the file during code review.
    """
    header_lines = source.splitlines()[:_PRAGMA_SCAN_LINES]
    found: int | None = None
    for idx, line in enumerate(header_lines, start=1):
        match = _PRAGMA_RE.match(line)
        if not match:
            continue
        raw_val = match.group(1)
        try:
            parsed = int(raw_val)
        except ValueError:
            return (
                None,
                f"line {idx}: Invalid max-lines pragma value {raw_val!r} (must be a positive integer)",
            )
        if parsed <= 0:
            return None, f"line {idx}: Invalid max-lines pragma value {parsed!r} (must be > 0)"
        if found is not None:
            return None, f"line {idx}: Duplicate '# hexaqual: max-lines=...' pragma in header"
        found = parsed
    return found, None


def _relative_posix(py_file: Path, repo_root: Path | None) -> str:
    """Return normalized repo-relative POSIX path when possible."""
    if repo_root is not None:
        try:
            return py_file.resolve().relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            pass
    return py_file.as_posix().lstrip("./")


def check_file_size(
    py_file: Path,
    *,
    config: ModularityConfig | None = None,
    repo_root: Path | None = None,
) -> list[str]:
    """Validate that a Python source file obeys its effective line-count ceiling.

    Args:
        py_file: Path to the Python file to inspect.
        config: Optional pre-loaded ``ModularityConfig`` (defaults to 800 lines).
        repo_root: Optional repository root for resolving ``overrides`` keys.

    Returns:
        List of formatted ``path:line: message`` violation strings.

    Notes/Architectural Intent:
        Enforces conflict detection: when both an in-file pragma and a matching
        ``[tool.hexaqual.modularity].overrides`` entry exist for the same file,
        returns an explicit conflict error rather than silently choosing one.
    """
    if not is_checked_source_file(py_file) or not py_file.is_file():
        return []

    cfg = config or ModularityConfig()
    source = py_file.read_text(encoding="utf-8")
    pragma_limit, pragma_error = parse_file_max_lines_pragma(source)
    if pragma_error is not None:
        return [f"{py_file}:{pragma_error}"]

    rel_key = _relative_posix(py_file, repo_root)
    config_limit = cfg.overrides.get(rel_key)
    if pragma_limit is not None and config_limit is not None:
        return [
            f"{py_file}:1: Conflicting max-lines overrides: "
            f"in-file pragma sets {pragma_limit}, while pyproject.toml "
            f"[tool.hexaqual.modularity].overrides[{rel_key!r}] sets {config_limit}. "
            "Keep only one."
        ]

    effective_limit = (
        pragma_limit
        if pragma_limit is not None
        else (config_limit if config_limit is not None else cfg.max_lines)
    )
    line_count = len(source.splitlines())
    if line_count > effective_limit:
        return [
            f"{py_file}:1: File has {line_count} lines (exceeds limit of {effective_limit}). "
            "Split the module or add an explicit override via "
            "'# hexaqual: max-lines=N' or [tool.hexaqual.modularity].overrides."
        ]
    return []
