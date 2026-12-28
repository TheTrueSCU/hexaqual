"""Pure-stdlib Gemini API helper for weekly ADR and docstring drift audits.

Notes/Architectural Intent:
    Zero external SDK dependencies (uses stdlib ``urllib.request`` and ``json``)
    so ``.github/actions/adr-drift-audit`` executes directly under bare
    ``python3`` across all consumer repositories. Keeps both diffs and
    ``docs/decisions.md`` excerpts bounded and fails open with readable
    Markdown so an audit outage never breaks scheduled automation.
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

DEFAULT_AUDIT_MODEL = "gemini-3.8-flash"
DEFAULT_MAX_DIFF_CHARS = 20_000
DEFAULT_MAX_ADR_CHARS = 12_000
_GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def trim_diff(
    diff_text: str,
    *,
    max_chars: int = DEFAULT_MAX_DIFF_CHARS,
) -> str:
    """Bound a unified git diff to ``max_chars`` while retaining changed file headers.

    Args:
        diff_text: Raw unified diff text (e.g. from ``git diff --unified=3``).
        max_chars: Maximum characters to retain in the returned excerpt.

    Returns:
        Original diff when within ``max_chars``, otherwise a summary header of
        changed ``diff --git`` paths followed by the leading slice of the diff.
    """
    if max_chars <= 0 or len(diff_text) <= max_chars:
        return diff_text

    changed_headers = [line for line in diff_text.splitlines() if line.startswith("diff --git ")]
    if changed_headers:
        header = "\n".join(
            [
                "[changed files (diff truncated)]",
                *changed_headers[:80],
                "",
                "[diff excerpt]",
                "",
            ]
        )
        if len(header) >= max_chars:
            return header[:max_chars]
        remaining = max_chars - len(header)
        return header + diff_text[:remaining]

    return diff_text[:max_chars]


def build_adr_drift_prompt(
    *,
    repo: str,
    diff_range: str,
    diff_text: str,
    adr_text: str = "",
) -> str:
    """Build a structured ADR and docstring drift audit prompt for Gemini.

    Args:
        repo: Repository slug (e.g. ``TheTrueSCU/hexastack``).
        diff_range: Human-readable commit range covered by the diff.
        diff_text: Bounded unified git diff text.
        adr_text: Bounded contents of ``docs/decisions.md`` (if present).

    Returns:
        Structured prompt asking for ADR drift, missing docstring intent, and
        candidate Hypothesis invariants for new domain modules.
    """
    header = f"Repository: {repo or 'unknown'}"
    if diff_range:
        header += f"\nDiff Range: {diff_range}"
    adr_section = (
        f"Current `docs/decisions.md` excerpt:\n```markdown\n{adr_text}\n```\n\n"
        if adr_text.strip()
        else "No `docs/decisions.md` excerpt was provided.\n\n"
    )
    return (
        "You are performing a weekly ADR and docstring drift audit for a Python "
        "hexagonal-architecture repository. Compare ONLY the recent code changes "
        "against the ADR excerpt below. Respond concisely in Markdown with "
        "exactly three sections:\n"
        "### ADR Drift / Missing Decisions\n"
        "### Missing `Notes/Architectural Intent:` Docstrings\n"
        "### Suggested Domain Invariants / Hypothesis Ideas\n\n"
        "If a section has no findings in this diff, write 'None spotted.' "
        "Keep the entire response under 300 words and cite exact file/symbol names.\n\n"
        f"{header}\n\n"
        f"{adr_section}"
        f"```diff\n{diff_text}\n```"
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
    chunks = [
        str(part.get("text", "")) for part in parts if isinstance(part, dict) and part.get("text")
    ]
    return "".join(chunks).strip()


def audit_adr_docstring_drift(
    diff_text: str,
    *,
    adr_text: str = "",
    repo: str = "",
    diff_range: str = "",
    model: str = DEFAULT_AUDIT_MODEL,
    api_key: str | None = None,
    max_diff_chars: int = DEFAULT_MAX_DIFF_CHARS,
    max_adr_chars: int = DEFAULT_MAX_ADR_CHARS,
    timeout_seconds: float = 45.0,
) -> tuple[str, bool]:
    """Audit a git diff against ``docs/decisions.md`` using the Gemini REST API.

    Args:
        diff_text: Unified git diff text to inspect.
        adr_text: Optional contents of ``docs/decisions.md``.
        repo: Optional repository slug for prompt context.
        diff_range: Optional commit range label for prompt context.
        model: Gemini model identifier (default ``gemini-3.8-flash``).
        api_key: Optional explicit API key (defaults to ``GEMINI_API_KEY`` env var).
        max_diff_chars: Maximum diff characters forwarded to Gemini.
        max_adr_chars: Maximum ADR markdown characters forwarded to Gemini.
        timeout_seconds: HTTP request timeout in seconds.

    Returns:
        Tuple of ``(markdown_report, succeeded)``. Fails open with a readable
        Markdown notice when the key is missing, the diff is empty, or the API
        call fails.

    Notes/Architectural Intent:
        Passes ``GEMINI_API_KEY`` via the ``x-goog-api-key`` header rather than
        a query parameter so secrets never leak into logs or exception strings.
    """
    resolved_key = (
        api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
    ).strip()
    if not resolved_key:
        return (
            "_ADR & docstring drift audit skipped: `GEMINI_API_KEY` is not set._",
            False,
        )

    trimmed_diff = trim_diff(diff_text, max_chars=max_diff_chars)
    if not trimmed_diff.strip():
        return (
            "_ADR & docstring drift audit skipped: no source or ADR changes in the diff range._",
            False,
        )

    trimmed_adr = adr_text[:max_adr_chars] if max_adr_chars > 0 else adr_text
    prompt = build_adr_drift_prompt(
        repo=repo,
        diff_range=diff_range,
        diff_text=trimmed_diff,
        adr_text=trimmed_adr,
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
            f"_ADR & docstring drift audit unavailable (HTTP {exc.code}: {exc.reason})._",
            False,
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return (
            f"_ADR & docstring drift audit unavailable ({type(exc).__name__})._",
            False,
        )

    text = _extract_candidate_text(payload) if isinstance(payload, dict) else ""
    if not text:
        return (
            "_ADR & docstring drift audit returned an empty response._",
            False,
        )
    return text, True


def main(argv: list[str] | None = None) -> int:
    """Run the weekly ADR & docstring drift audit as a standalone pure-stdlib CLI.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code (always ``0`` so scheduled audits fail open).
    """
    parser = argparse.ArgumentParser(
        description="Audit a unified git diff against docs/decisions.md with Gemini."
    )
    parser.add_argument("--diff-file", required=True, type=Path)
    parser.add_argument("--adr-file", type=Path, default=None)
    parser.add_argument("--repo", default="")
    parser.add_argument("--diff-range", default="")
    parser.add_argument("--model", default=DEFAULT_AUDIT_MODEL)
    parser.add_argument("--max-diff-chars", type=int, default=DEFAULT_MAX_DIFF_CHARS)
    parser.add_argument("--max-adr-chars", type=int, default=DEFAULT_MAX_ADR_CHARS)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    diff_text = (
        args.diff_file.read_text(encoding="utf-8", errors="replace")
        if args.diff_file.is_file()
        else ""
    )
    adr_text = (
        args.adr_file.read_text(encoding="utf-8", errors="replace")
        if args.adr_file is not None and args.adr_file.is_file()
        else ""
    )
    report, _ok = audit_adr_docstring_drift(
        diff_text,
        adr_text=adr_text,
        repo=args.repo,
        diff_range=args.diff_range,
        model=args.model,
        max_diff_chars=args.max_diff_chars,
        max_adr_chars=args.max_adr_chars,
    )
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report + "\n", encoding="utf-8")
    else:
        sys.stdout.write(report + "\n")
    return 0


__all__ = [
    "audit_adr_docstring_drift",
    "build_adr_drift_prompt",
    "DEFAULT_AUDIT_MODEL",
    "DEFAULT_MAX_ADR_CHARS",
    "DEFAULT_MAX_DIFF_CHARS",
    "main",
    "trim_diff",
]

if __name__ == "__main__":
    raise SystemExit(main())
