"""Unit tests for pure-stdlib Gemini diff-scoped semantic test-gap audits."""

from __future__ import annotations

import email.message
import io
import json
import urllib.error
from pathlib import Path
from unittest.mock import patch

import pytest

from hexaqual.utils.test_gap_audit import (
    DEFAULT_AUDIT_MODEL,
    audit_diff_test_gaps,
    build_test_gap_prompt,
    main,
    trim_diff,
)


def test_trim_diff_returns_unchanged_when_under_limit() -> None:
    diff = "diff --git a/foo.py b/foo.py\n+x = 1\n"
    result = trim_diff(diff, max_chars=200)
    assert result == diff


def test_trim_diff_preserves_changed_file_headers_when_truncated() -> None:
    diff = (
        "diff --git a/pkg/parser.py b/pkg/parser.py\n"
        + "+line\n" * 60
        + "diff --git a/pkg/auth.py b/pkg/auth.py\n"
        + "+other\n" * 60
    )
    result = trim_diff(diff, max_chars=200)
    assert "[changed files (diff truncated)]" in result
    assert "diff --git a/pkg/parser.py b/pkg/parser.py" in result
    assert "diff --git a/pkg/auth.py b/pkg/auth.py" in result
    assert len(result) <= 200


def test_trim_diff_truncates_plain_text_without_git_headers() -> None:
    text = "a" * 100
    result = trim_diff(text, max_chars=40)
    assert result == "a" * 40


def test_build_test_gap_prompt_requests_three_sections() -> None:
    prompt = build_test_gap_prompt(
        repo="TheTrueSCU/hexastack",
        diff_range="abc123..def456",
        diff_text="+def parse(x): return x",
    )
    assert "Repository: TheTrueSCU/hexastack" in prompt
    assert "Diff Range: abc123..def456" in prompt
    assert "### Atheris / Security Fuzzing Gaps" in prompt
    assert "### Hypothesis / Property-Test Gaps" in prompt
    assert "### Edge-Case / Boundary / Concurrency Gaps" in prompt


def test_audit_diff_test_gaps_skips_without_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    report, ok = audit_diff_test_gaps("diff --git a/a.py b/a.py\n+x = 1\n")
    assert ok is False
    assert "GEMINI_API_KEY" in report


def test_audit_diff_test_gaps_skips_empty_diff() -> None:
    report, ok = audit_diff_test_gaps("   \n", api_key="test-key")
    assert ok is False
    assert "no source changes" in report


def test_audit_diff_test_gaps_success_and_header_auth() -> None:
    payload = {
        "candidates": [
            {
                "content": {
                    "parts": [{"text": ("### Atheris / Security Fuzzing Gaps\nNone spotted.")}]
                }
            }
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

    with patch("hexaqual.utils.test_gap_audit.urllib.request.urlopen", _fake_urlopen):
        report, ok = audit_diff_test_gaps(
            "diff --git a/a.py b/a.py\n+def f(x): return x\n",
            repo="TheTrueSCU/hexaqual",
            diff_range="HEAD~1..HEAD",
            api_key="secret-key",
        )

    assert ok is True
    assert "### Atheris / Security Fuzzing Gaps" in report
    assert captured_url == [
        f"https://generativelanguage.googleapis.com/v1beta/models/{DEFAULT_AUDIT_MODEL}:generateContent"
    ]
    assert captured_headers.get("X-goog-api-key") == "secret-key"


def test_audit_diff_test_gaps_surfaces_http_error() -> None:
    http_err = urllib.error.HTTPError(
        url="https://example.com",
        code=404,
        msg="Not Found",
        hdrs=email.message.Message(),
        fp=io.BytesIO(b""),
    )
    with patch(
        "hexaqual.utils.test_gap_audit.urllib.request.urlopen",
        side_effect=http_err,
    ):
        report, ok = audit_diff_test_gaps(
            "diff --git a/a.py b/a.py\n+x = 1\n",
            api_key="secret-key",
        )
    assert ok is False
    assert "HTTP 404: Not Found" in report


def test_audit_diff_test_gaps_handles_empty_candidates() -> None:
    class _FakeResp:
        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps({"candidates": []}).encode("utf-8")

    with patch(
        "hexaqual.utils.test_gap_audit.urllib.request.urlopen",
        return_value=_FakeResp(),
    ):
        report, ok = audit_diff_test_gaps(
            "diff --git a/a.py b/a.py\n+x = 1\n",
            api_key="secret-key",
        )
    assert ok is False
    assert "empty response" in report


def test_main_writes_output_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    diff_file = tmp_path / "weekly.diff"
    diff_file.write_text("diff --git a/a.py b/a.py\n+x = 1\n", encoding="utf-8")
    out_file = tmp_path / "out" / "audit.md"

    code = main(
        [
            "--diff-file",
            str(diff_file),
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
