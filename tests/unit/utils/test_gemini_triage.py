"""Hermetic unit tests for hexaqual.utils.gemini_triage and CLI integration."""

from __future__ import annotations

import json
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from hexaqual.cli.workflows import workflows_app
from hexaqual.utils.gemini_triage import (
    build_triage_prompt,
    extract_log_tail,
    triage_ci_failure,
)

runner = CliRunner()


def test_extract_log_tail_caps_lines_and_chars() -> None:
    """Verify log tailing bounds both line count and character count."""
    text = "\n".join(f"line-{i}" for i in range(20))
    tailed = extract_log_tail(text, max_lines=5, max_chars=100)
    assert tailed == "line-15\nline-16\nline-17\nline-18\nline-19"

    char_capped = extract_log_tail(text, max_lines=20, max_chars=12)
    assert len(char_capped) == 12
    assert char_capped.endswith("line-19")


def test_extract_log_tail_preserves_earlier_failure_lines() -> None:
    """Verify FAILED/ERROR lines above a trailing coverage table are preserved."""
    lines = [
        "FAILED tests/unit/test_auth.py::test_token - AssertionError",
        "ERROR collecting tests/unit/test_bad.py",
        *[f"pkg/mod_{i}.py  100  20  80%" for i in range(50)],
        "2 failed, 10 passed",
    ]
    excerpt = extract_log_tail("\n".join(lines), max_lines=10, max_chars=12_000)
    assert "FAILED tests/unit/test_auth.py::test_token" in excerpt
    assert "ERROR collecting tests/unit/test_bad.py" in excerpt
    assert "2 failed, 10 passed" in excerpt

    # Even when the trailing lines alone exceed max_chars, earlier failure lines stay intact.
    huge_tail = ["FAILED pkg/test_a.py::test_boom", *("x" * 200 for _ in range(20))]
    capped = extract_log_tail("\n".join(huge_tail), max_lines=15, max_chars=500)
    assert "FAILED pkg/test_a.py::test_boom" in capped
    assert len(capped) <= 500


def test_build_triage_prompt_includes_metadata() -> None:
    """Verify triage prompt embeds workflow name, run URL, and log tail."""
    prompt = build_triage_prompt(
        workflow_name="Scheduled Fuzzing",
        log_tail="AssertionError: boom",
        run_url="https://github.com/org/repo/actions/runs/123",
    )
    assert "Scheduled Fuzzing" in prompt
    assert "https://github.com/org/repo/actions/runs/123" in prompt
    assert "AssertionError: boom" in prompt


def test_triage_ci_failure_skips_when_key_missing_or_empty_log(
    monkeypatch,
) -> None:
    """Verify missing API key and empty logs fail open cleanly."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    msg, ok = triage_ci_failure("some error", api_key="")
    assert ok is False
    assert "GEMINI_API_KEY" in msg

    empty_msg, empty_ok = triage_ci_failure(
        "   \n  ", api_key="test-key"
    )  # pragma: allowlist secret
    assert empty_ok is False
    assert "empty" in empty_msg


def test_triage_ci_failure_parses_response_and_handles_errors() -> None:
    """Verify successful Gemini API parsing and graceful HTTP error handling."""
    fake_resp = MagicMock()
    fake_resp.read.return_value = json.dumps(
        {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {"text": "### Root Cause\nMissing token.\n"},
                        ]
                    }
                }
            ]
        }
    ).encode("utf-8")
    fake_ctx = MagicMock()
    fake_ctx.__enter__.return_value = fake_resp
    fake_ctx.__exit__.return_value = False

    with patch("urllib.request.urlopen", return_value=fake_ctx) as mock_open:
        summary, ok = triage_ci_failure(
            "Error: 401 unauthorized",
            workflow_name="Prowler",
            api_key="test-key",  # pragma: allowlist secret
        )
        assert ok is True
        assert "Missing token." in summary
        req = mock_open.call_args.args[0]
        assert req.get_header("X-goog-api-key") == "test-key"

    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
        err_summary, err_ok = triage_ci_failure(
            "Error: boom",
            api_key="test-key",  # pragma: allowlist secret
        )
        assert err_ok is False
        assert "URLError" in err_summary

    from email.message import Message

    http_err = urllib.error.HTTPError(
        url="https://generativelanguage.googleapis.com/v1beta/models/x:generateContent",
        code=404,
        msg="Not Found",
        hdrs=Message(),
        fp=None,
    )
    with patch("urllib.request.urlopen", side_effect=http_err):
        http_summary, http_ok = triage_ci_failure(
            "Error: boom",
            api_key="test-key",  # pragma: allowlist secret
        )
        assert http_ok is False
        assert "HTTP 404: Not Found" in http_summary


def test_workflows_triage_cli_writes_output(tmp_path: Path, monkeypatch) -> None:
    """Verify hexaqual workflows triage writes Markdown output to --out."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    log_file = tmp_path / "fail.log"
    log_file.write_text("FAIL test_foo.py", encoding="utf-8")
    out_file = tmp_path / "triage.md"

    res = runner.invoke(
        workflows_app,
        [
            "triage",
            "--log-file",
            str(log_file),
            "--workflow-name",
            "Nightly Fuzz",
            "--out",
            str(out_file),
        ],
    )
    assert res.exit_code == 0
    assert out_file.is_file()
    content = out_file.read_text(encoding="utf-8")
    assert "GEMINI_API_KEY" in content


def test_gemini_triage_standalone_main(tmp_path: Path, monkeypatch) -> None:
    """Verify standalone stdlib main() works without hexaqual CLI imports."""
    from hexaqual.utils.gemini_triage import main as triage_main

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    log_file = tmp_path / "fail.log"
    log_file.write_text("ERROR boom", encoding="utf-8")
    out_file = tmp_path / "summary.md"

    rc = triage_main(
        [
            "--log-file",
            str(log_file),
            "--workflow-name",
            "Fuzz",
            "--out",
            str(out_file),
        ]
    )
    assert rc == 0
    assert out_file.is_file()
    assert "GEMINI_API_KEY" in out_file.read_text(encoding="utf-8")
