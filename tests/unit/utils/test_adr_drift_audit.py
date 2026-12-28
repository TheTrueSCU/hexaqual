"""Unit tests for pure-stdlib Gemini ADR and docstring drift audits."""

from __future__ import annotations

import email.message
import io
import json
import urllib.error
from pathlib import Path
from unittest.mock import patch

import pytest

from hexaqual.utils.adr_drift_audit import (
    DEFAULT_AUDIT_MODEL,
    audit_adr_docstring_drift,
    build_adr_drift_prompt,
    main,
    trim_diff,
)


def test_trim_diff_preserves_changed_file_headers_when_truncated() -> None:
    diff = (
        "diff --git a/pkg/domain.py b/pkg/domain.py\n"
        + "+line\n" * 60
        + "diff --git a/docs/decisions.md b/docs/decisions.md\n"
        + "+adr\n" * 60
    )
    result = trim_diff(diff, max_chars=200)
    assert "[changed files (diff truncated)]" in result
    assert "diff --git a/pkg/domain.py b/pkg/domain.py" in result
    assert "diff --git a/docs/decisions.md b/docs/decisions.md" in result
    assert len(result) <= 200


def test_build_adr_drift_prompt_includes_adr_and_sections() -> None:
    prompt = build_adr_drift_prompt(
        repo="TheTrueSCU/hexaqueue",
        diff_range="abc123..def456",
        diff_text="+class Foo: pass",
        adr_text="## ADR-001: Keep domain pure",
    )
    assert "Repository: TheTrueSCU/hexaqueue" in prompt
    assert "## ADR-001: Keep domain pure" in prompt
    assert "### ADR Drift / Missing Decisions" in prompt
    assert "### Missing `Notes/Architectural Intent:` Docstrings" in prompt
    assert "### Suggested Domain Invariants / Hypothesis Ideas" in prompt


def test_audit_adr_docstring_drift_skips_without_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    report, ok = audit_adr_docstring_drift("diff --git a/a.py b/a.py\n+x = 1\n")
    assert ok is False
    assert "GEMINI_API_KEY" in report


def test_audit_adr_docstring_drift_skips_empty_diff() -> None:
    report, ok = audit_adr_docstring_drift("   \n", api_key="test-key")
    assert ok is False
    assert "no source or ADR changes" in report


def test_audit_adr_docstring_drift_success_and_header_auth() -> None:
    payload = {
        "candidates": [
            {"content": {"parts": [{"text": "### ADR Drift / Missing Decisions\nNone spotted."}]}}
        ]
    }
    captured_headers: dict[str, str] = {}
    captured_url: list[str] = []

    class _FakeResp:
        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps(payload).encode("utf-8")

    def _fake_urlopen(req: object, timeout: float = 0.0) -> _FakeResp:
        captured_url.append(getattr(req, "full_url", ""))
        captured_headers.update(getattr(req, "headers", {}))
        return _FakeResp()

    with patch("hexaqual.utils.adr_drift_audit.urllib.request.urlopen", _fake_urlopen):
        report, ok = audit_adr_docstring_drift(
            "diff --git a/a.py b/a.py\n+def f(x): return x\n",
            adr_text="## ADR-001",
            repo="TheTrueSCU/hexaqual",
            diff_range="HEAD~1..HEAD",
            api_key="secret-key",
        )

    assert ok is True
    assert "### ADR Drift / Missing Decisions" in report
    assert captured_url == [
        f"https://generativelanguage.googleapis.com/v1beta/models/{DEFAULT_AUDIT_MODEL}:generateContent"
    ]
    assert captured_headers.get("X-goog-api-key") == "secret-key"


def test_audit_adr_docstring_drift_surfaces_http_error() -> None:
    http_err = urllib.error.HTTPError(
        url="https://example.com",
        code=503,
        msg="Service Unavailable",
        hdrs=email.message.Message(),
        fp=io.BytesIO(b""),
    )
    with patch(
        "hexaqual.utils.adr_drift_audit.urllib.request.urlopen",
        side_effect=http_err,
    ):
        report, ok = audit_adr_docstring_drift(
            "diff --git a/a.py b/a.py\n+x = 1\n",
            api_key="secret-key",
        )
    assert ok is False
    assert "HTTP 503: Service Unavailable" in report


def test_main_writes_output_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    diff_file = tmp_path / "weekly.diff"
    diff_file.write_text("diff --git a/a.py b/a.py\n+x = 1\n", encoding="utf-8")
    adr_file = tmp_path / "decisions.md"
    adr_file.write_text("## ADR-001\n", encoding="utf-8")
    out_file = tmp_path / "out" / "adr-audit.md"

    code = main(
        [
            "--diff-file",
            str(diff_file),
            "--adr-file",
            str(adr_file),
            "--repo",
            "TheTrueSCU/hexaqual",
            "--diff-range",
            "HEAD~5..HEAD",
            "--out",
            str(out_file),
        ]
    )
    content = out_file.read_text(encoding="utf-8")
    assert code == 0
    assert "GEMINI_API_KEY" in content
