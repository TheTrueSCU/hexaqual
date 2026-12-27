"""Pure-stdlib Gemini API helper for concise CI failure triage summaries.

Notes/Architectural Intent:
    Zero external SDK dependencies (uses stdlib ``urllib.request`` and ``json``)
    so ``hexaqual`` stays lightweight across all consumer repos. Designed to run
    only on unattended scheduled/nightly workflow failures with tight log caps
    so per-failure cost stays under ~$0.01 on ``gemini-3.8-flash``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_MAX_LOG_LINES = 150
DEFAULT_MAX_LOG_CHARS = 12_000
_GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


_FAILURE_MARKERS = ("FAILED ", "ERROR ", "Traceback ", "##[error]")
_MAX_KEY_FAILURE_LINES = 40


def extract_log_tail(
    log_text: str,
    *,
    max_lines: int = DEFAULT_MAX_LOG_LINES,
    max_chars: int = DEFAULT_MAX_LOG_CHARS,
) -> str:
    """Extract key failure lines plus a bounded tail slice of CI failure logs.

    Args:
        log_text: Raw log text (e.g. from ``gh run view --log-failed``).
        max_lines: Maximum trailing lines to retain.
        max_chars: Maximum total characters to retain.

    Returns:
        Trimmed log excerpt containing earlier failure markers (if crowded out
        by coverage tables) followed by the trailing log lines.
    """
    lines = log_text.splitlines()
    tail_lines = lines[-max_lines:] if max_lines > 0 else []
    earlier_lines = lines[:-max_lines] if max_lines > 0 and len(lines) > max_lines else []
    key_failures = [
        line for line in earlier_lines if any(marker in line for marker in _FAILURE_MARKERS)
    ][-_MAX_KEY_FAILURE_LINES:]

    if key_failures:
        header = "\n".join(["[key failure lines]", *key_failures, "", "[log tail]", ""])
        tail_text = "\n".join(tail_lines)
        if max_chars > 0 and len(header) + len(tail_text) > max_chars:
            remaining = max(0, max_chars - len(header))
            if remaining == 0:
                return header[:max_chars]
            return header + tail_text[-remaining:]
        return header + tail_text

    tailed = "\n".join(tail_lines)
    if max_chars > 0 and len(tailed) > max_chars:
        return tailed[-max_chars:]
    return tailed


def build_triage_prompt(
    *,
    workflow_name: str,
    log_tail: str,
    run_url: str = "",
) -> str:
    """Build a concise root-cause triage prompt for Gemini.

    Args:
        workflow_name: Human-readable workflow name (e.g. ``Scheduled Fuzzing``).
        log_tail: Bounded tail of the failing log output.
        run_url: Optional URL to the failing GitHub Actions run.

    Returns:
        Structured prompt requesting root cause, affected files, and next step.
    """
    header = f"Workflow: {workflow_name}"
    if run_url:
        header += f"\nRun URL: {run_url}"
    return (
        "You are triaging an unattended GitHub Actions failure. "
        "Respond concisely in Markdown with exactly three short sections:\n"
        "### Root Cause\n"
        "### Likely Files / Tests\n"
        "### Suggested Next Step\n\n"
        "Keep the entire response under 180 words and ground every claim in the log.\n\n"
        f"{header}\n\n"
        f"```text\n{log_tail}\n```"
    )


def _extract_candidate_text(payload: dict[str, Any]) -> str:
    """Extract generated text from a Gemini generateContent JSON payload."""
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ""
    content = candidates[0].get("content", {})
    parts = content.get("parts", [])
    if not isinstance(parts, list):
        return ""
    chunks = [str(p.get("text", "")) for p in parts if isinstance(p, dict) and p.get("text")]
    return "".join(chunks).strip()


def triage_ci_failure(
    log_text: str,
    *,
    workflow_name: str = "Scheduled Workflow",
    run_url: str = "",
    model: str = DEFAULT_GEMINI_MODEL,
    api_key: str | None = None,
    max_lines: int = DEFAULT_MAX_LOG_LINES,
    max_chars: int = DEFAULT_MAX_LOG_CHARS,
    timeout_seconds: float = 30.0,
) -> tuple[str, bool]:
    """Summarize a failing CI log using the Gemini REST API.

    Args:
        log_text: Raw failing log output.
        workflow_name: Workflow display name for context.
        run_url: Optional URL to the failing Actions run.
        model: Gemini model identifier (default ``gemini-3.8-flash``).
        api_key: Optional explicit API key (defaults to ``GEMINI_API_KEY`` env var).
        max_lines: Maximum trailing log lines sent to Gemini.
        max_chars: Maximum trailing log characters sent to Gemini.
        timeout_seconds: HTTP request timeout in seconds.

    Returns:
        Tuple of ``(markdown_summary, succeeded)``. Fails open with a readable
        fallback note when the key is missing or the API call fails so triage
        never breaks CI.

    Notes/Architectural Intent:
        Uses the ``x-goog-api-key`` header rather than a URL query parameter so
        the key never appears in exception strings or HTTP proxy logs.
    """
    resolved_key = (
        api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
    ).strip()
    if not resolved_key:
        return (
            "_Gemini triage skipped: `GEMINI_API_KEY` is not set._",
            False,
        )

    tail = extract_log_tail(log_text, max_lines=max_lines, max_chars=max_chars)
    if not tail.strip():
        return (
            "_Gemini triage skipped: failed log output was empty._",
            False,
        )

    prompt = build_triage_prompt(
        workflow_name=workflow_name,
        log_tail=tail,
        run_url=run_url,
    )
    endpoint = f"{_GEMINI_API_BASE}/{model}:generateContent"
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048},
        }
    ).encode("utf-8")
    req = urllib.request.Request(  # noqa: S310
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": resolved_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:  # noqa: S310
            raw = resp.read().decode("utf-8")
        payload = json.loads(raw)
    except urllib.error.HTTPError as exc:
        return (
            f"_Gemini triage unavailable (HTTP {exc.code}: {exc.reason})._",
            False,
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return (
            f"_Gemini triage unavailable ({type(exc).__name__})._",
            False,
        )

    text = _extract_candidate_text(payload) if isinstance(payload, dict) else ""
    if not text:
        return (
            "_Gemini triage returned an empty response._",
            False,
        )
    return text, True


def main(argv: list[str] | None = None) -> int:
    """Run Gemini CI failure triage as a standalone pure-stdlib CLI.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code (always ``0`` so triage fails open).

    Notes/Architectural Intent:
        Allows ``.github/actions/failure-triage`` to execute directly with
        ``python3`` in under a second without installing ``hexaqual``'s full
        dependency tree or requiring a repository checkout.
    """
    parser = argparse.ArgumentParser(
        description="Summarize a failing GitHub Actions log with Gemini."
    )
    parser.add_argument("--log-file", required=True, type=Path)
    parser.add_argument("--workflow-name", default="Scheduled Workflow")
    parser.add_argument("--run-url", default="")
    parser.add_argument("--model", default=DEFAULT_GEMINI_MODEL)
    parser.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LOG_LINES)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    log_text = (
        args.log_file.read_text(encoding="utf-8", errors="replace")
        if args.log_file.is_file()
        else ""
    )
    summary, _ok = triage_ci_failure(
        log_text,
        workflow_name=args.workflow_name,
        run_url=args.run_url,
        model=args.model,
        max_lines=args.max_lines,
    )
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(summary + "\n", encoding="utf-8")
    else:
        sys.stdout.write(summary + "\n")
    return 0


__all__ = [
    "build_triage_prompt",
    "DEFAULT_GEMINI_MODEL",
    "DEFAULT_MAX_LOG_CHARS",
    "DEFAULT_MAX_LOG_LINES",
    "extract_log_tail",
    "main",
    "triage_ci_failure",
]

if __name__ == "__main__":
    raise SystemExit(main())
