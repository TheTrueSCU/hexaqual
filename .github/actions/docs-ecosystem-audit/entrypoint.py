#!/usr/bin/env python3
"""Bare-Python shim for the docs-ecosystem-audit composite GitHub Action.

Notes/Architectural Intent:
    Loads ``src/hexaqual/utils/docs_ecosystem_audit.py`` directly by file path
    so zero third-party dependencies are imported at runtime.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Load ``docs_ecosystem_audit.py`` by file path and execute its stdlib CLI."""
    audit_path = (
        Path(__file__).resolve().parents[3]
        / "src"
        / "hexaqual"
        / "utils"
        / "docs_ecosystem_audit.py"
    )
    spec = importlib.util.spec_from_file_location("docs_ecosystem_audit", audit_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {audit_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return int(mod.main(argv))


if __name__ == "__main__":
    raise SystemExit(main())
