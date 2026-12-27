#!/usr/bin/env python3
"""Bare-Python shim for the failure-triage composite GitHub Action.

Notes/Architectural Intent:
    Loads ``src/hexaqual/utils/gemini_triage.py`` directly by file path so
    zero third-party dependencies are imported, ``hexaqual.adapters.workspace``
    is never initialized at import time, and zero triage logic is duplicated.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Load ``gemini_triage.py`` by file path and execute its stdlib CLI."""
    triage_path = (
        Path(__file__).resolve().parents[3] / "src" / "hexaqual" / "utils" / "gemini_triage.py"
    )
    spec = importlib.util.spec_from_file_location("gemini_triage", triage_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {triage_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return int(mod.main(argv))


if __name__ == "__main__":
    raise SystemExit(main())
