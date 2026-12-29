"""Unit tests for the pure-stdlib cross-repo docs ecosystem audit helper (#143)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from hexaqual.utils.docs_ecosystem_audit import (
    build_docs_ecosystem_prompt,
    collect_repo_doc_snapshot,
    main,
)


def _seed_repos(root: Path) -> None:
    """Create minimal sibling repo checkouts for hermetic testing."""
    for repo, content in (
        ("hexaflow", "# Hexaflow\nSee https://github.com/TheTrueSCU/hexaqueue\n"),
        ("hexaqual", "# Hexaqual\nQuality gates.\n"),
    ):
        docs = root / repo / "docs"
        docs.mkdir(parents=True)
        (docs / "index.md").write_text(content, encoding="utf-8")
        (docs / "ecosystem.md").write_text("# Shared Ecosystem\n", encoding="utf-8")
    (root / "hexaflow" / "packages" / "hexaflow_core").mkdir(parents=True)


def test_collect_repo_doc_snapshot_matrix_and_determinism(tmp_path: Path) -> None:
    """Verify snapshot counts cross-repo links and produces stable SHA-256 hashes."""
    _seed_repos(tmp_path)
    snap1, hash1 = collect_repo_doc_snapshot(tmp_path, repos=("hexaflow", "hexaqual"))
    _snap2, hash2 = collect_repo_doc_snapshot(tmp_path, repos=("hexaflow", "hexaqual"))

    assert hash1 == hash2
    assert "### Cross-Repo Link Matrix" in snap1
    assert "hexaflow_core" in snap1
    assert "ecosystem=" in snap1
    assert "hexaqual=0" in snap1


def test_build_docs_ecosystem_prompt_includes_all_required_sections() -> None:
    """Verify prompt covers feature doc gaps and demo/example/tutorial ideas."""
    prompt = build_docs_ecosystem_prompt(snapshot="sample", repos=("hexaflow", "hexaqual"))
    assert "### Cross-Repo Linking Gaps" in prompt
    assert "### Conceptual Drift & Overlapping / Duplicated Docs" in prompt
    assert "### Stale References & Misplaced Docs" in prompt
    assert "### Documentation Gaps for Shipped Features" in prompt
    assert "### Demo, Example & Tutorial Opportunities" in prompt


def test_main_dry_run_writes_snapshot_and_hash(tmp_path: Path) -> None:
    """Verify --dry-run writes snapshot and fingerprint without calling Gemini."""
    _seed_repos(tmp_path)
    out = tmp_path / "out.md"
    hash_out = tmp_path / "hash.txt"
    rc = main(
        [
            "--repos-root",
            str(tmp_path),
            "--repos",
            "hexaflow,hexaqual",
            "--out",
            str(out),
            "--hash-out",
            str(hash_out),
            "--dry-run",
        ]
    )
    assert rc == 0
    assert "### Cross-Repo Link Matrix" in out.read_text(encoding="utf-8")
    assert len(hash_out.read_text(encoding="utf-8").strip()) == 64


def test_main_invokes_gemini_and_writes_report(tmp_path: Path, monkeypatch) -> None:
    """Verify main posts snapshot prompt to Gemini REST endpoint and writes report."""
    _seed_repos(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    fake_payload = json.dumps(
        {
            "candidates": [
                {"content": {"parts": [{"text": "### Cross-Repo Linking Gaps\nNone spotted."}]}}
            ]
        }
    ).encode("utf-8")
    fake_resp = MagicMock()
    fake_resp.__enter__.return_value = fake_resp
    fake_resp.__exit__.return_value = None
    fake_resp.read.return_value = fake_payload

    out = tmp_path / "report.md"
    with patch("urllib.request.urlopen", return_value=fake_resp):
        rc = main(
            [
                "--repos-root",
                str(tmp_path),
                "--repos",
                "hexaflow,hexaqual",
                "--out",
                str(out),
            ]
        )
    assert rc == 0
    assert "None spotted." in out.read_text(encoding="utf-8")
