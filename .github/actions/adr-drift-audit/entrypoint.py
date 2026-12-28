#!/usr/bin/env python3
"""Bare-Python shim for the adr-drift-audit composite GitHub Action.

Notes/Architectural Intent:
    Loads ``src/hexaqual/utils/adr_drift_audit.py`` directly by file path so
    zero third-party dependencies are imported, ``hexaqual.adapters.workspace``
    is never initialized at import time, and zero audit logic is duplicated.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Load ``adr_drift_audit.py`` by file path and execute its stdlib CLI."""
    audit_path = (
        Path(__file__).resolve().parents[3] / "src" / "hexaqual" / "utils" / "adr_drift_audit.py"
    )
    spec = importlib.util.spec_from_file_location("adr_drift_audit", audit_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {audit_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return int(mod.main(argv))


if __name__ == "__main__":
    raise SystemExit(main())
