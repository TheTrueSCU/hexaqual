"""Pure-stdlib Gemini helper for scheduled cross-repo docs ecosystem audits (#143).

Notes/Architectural Intent:
    Zero external SDK dependencies (uses stdlib ``urllib.request`` and ``json``)
    so ``.github/actions/docs-ecosystem-audit`` runs directly under bare
    ``python3``. Scans sibling checkouts of ``hexaflow``, ``hexaqual``,
    ``hexastack``, and ``hexaqueue``, computes a deterministic cross-repo link
    matrix and doc inventory, and asks Gemini for prioritized, read-only
    recommendations covering cross-links, conceptual drift, duplicated prose,
    shipped-feature documentation gaps, and demo/example/tutorial opportunities.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_AUDIT_MODEL = "gemini-3.8-flash"
DEFAULT_MAX_CONTEXT_CHARS = 32_000
DEFAULT_REPOS: tuple[str, ...] = ("hexaflow", "hexaqual", "hexastack", "hexaqueue")
_GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def collect_repo_doc_snapshot(
    repos_root: Path,
    repos: tuple[str, ...] = DEFAULT_REPOS,
    *,
    max_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
) -> tuple[str, str]:
    """Collect a compact cross-repo docs snapshot and combined content hash.

    Args:
        repos_root: Parent directory containing sibling repo checkouts.
        repos: Ordered tuple of repository directory names to inspect.
        max_chars: Maximum character budget for the generated Markdown snapshot.

    Returns:
        Tuple of ``(snapshot_markdown, sha256_fingerprint)``.

    Notes/Architectural Intent:
        Produces a deterministic SHA-256 fingerprint across all inspected
        ``docs/**/*.md`` files so scheduled CI can fast-exit without invoking
        Gemini when no documentation changed.
    """
    hasher = hashlib.sha256()
    sections: list[str] = []
    link_lines = ["### Cross-Repo Link Matrix"]

    for repo in repos:
        repo_dir = repos_root / repo
        docs_dir = repo_dir / "docs"
        if not docs_dir.is_dir():
            sections.append(f"## {repo}\n_Missing `docs/` directory._")
            continue

        md_files = sorted(docs_dir.rglob("*.md"))
        link_counts: dict[str, int] = {other: 0 for other in repos if other != repo}
        file_list: list[str] = []
        index_excerpt = ""
        ecosystem_hash = "missing"

        for path in md_files:
            rel = path.relative_to(docs_dir).as_posix()
            file_list.append(rel)
            content = path.read_text(encoding="utf-8", errors="ignore")
            hasher.update(f"{repo}/{rel}\0".encode())
            hasher.update(content.encode("utf-8", errors="ignore"))
            for other in link_counts:
                link_counts[other] += len(re.findall(rf"TheTrueSCU/{re.escape(other)}\b", content))
            if rel == "index.md":
                index_excerpt = content[:1_200].strip()
            elif rel == "ecosystem.md":
                ecosystem_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]

        link_summary = ", ".join(f"{other}={count}" for other, count in link_counts.items())
        link_lines.append(
            f"- `{repo}` ({len(md_files)} docs, ecosystem={ecosystem_hash}): {link_summary}"
        )

        pkg_dirs = (
            sorted(
                p.name
                for p in (repo_dir / "packages").iterdir()
                if p.is_dir() and not p.name.startswith(".")
            )
            if (repo_dir / "packages").is_dir()
            else []
        )

        block = [
            f"## {repo}",
            f"Files ({len(md_files)}): " + ", ".join(file_list[:40]),
        ]
        if pkg_dirs:
            block.append("Packages: " + ", ".join(pkg_dirs))
        if index_excerpt:
            block.append(f"`docs/index.md` excerpt:\n```markdown\n{index_excerpt}\n```")
        sections.append("\n".join(block))

    full_snapshot = "\n\n".join(["\n".join(link_lines), *sections])
    if max_chars > 0 and len(full_snapshot) > max_chars:
        full_snapshot = full_snapshot[:max_chars] + "\n\n[snapshot truncated]"
    return full_snapshot, hasher.hexdigest()


def build_docs_ecosystem_prompt(*, snapshot: str, repos: tuple[str, ...] = DEFAULT_REPOS) -> str:
    """Build a structured cross-repo documentation audit prompt for Gemini.

    Args:
        snapshot: Compact Markdown inventory and cross-repo link matrix.
        repos: Ordered tuple of audited repository names.

    Returns:
        Prompt asking for non-mechanical, ecosystem-level doc improvements.
    """
    repo_list = ", ".join(f"`{r}`" for r in repos)
    return (
        f"You are performing a scheduled cross-repo documentation ecosystem audit across "
        f"{repo_list}. Skip mechanical checks already handled deterministically (broken "
        "relative links, formatting, typos, stale CLI tables). Respond concisely in Markdown "
        "with exactly these sections:\n"
        "### Cross-Repo Linking Gaps\n"
        "### Conceptual Drift & Overlapping / Duplicated Docs\n"
        "### Stale References & Misplaced Docs\n"
        "### Documentation Gaps for Shipped Features\n"
        "### Demo, Example & Tutorial Opportunities\n\n"
        "Cite exact repo names and file paths. If a section has no findings, write "
        "'None spotted.' Keep the full report under 500 words and prioritize high-impact edits.\n\n"
        f"{snapshot}"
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


def call_gemini(
    *,
    prompt: str,
    api_key: str,
    model: str = DEFAULT_AUDIT_MODEL,
    timeout: float = 45.0,
) -> str:
    """Invoke Gemini ``generateContent`` using stdlib ``urllib.request``.

    Args:
        prompt: Audit prompt text.
        api_key: Gemini API key.
        model: Gemini model identifier.
        timeout: HTTP timeout in seconds.

    Returns:
        Generated Markdown response text.

    Raises:
        RuntimeError: On HTTP errors or empty model responses.
    """
    url = f"{_GEMINI_API_BASE}/{model}:generateContent"
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2},
        }
    ).encode("utf-8")
    req = urllib.request.Request(  # noqa: S310
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:300]
        raise RuntimeError(f"Gemini HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"Gemini request failed: {exc}") from exc

    text = _extract_candidate_text(payload)
    if not text:
        raise RuntimeError("Gemini returned an empty response payload.")
    return text


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for the stdlib cross-repo docs ecosystem audit."""
    parser = argparse.ArgumentParser(description="Cross-repo docs ecosystem audit via Gemini.")
    parser.add_argument("--repos-root", type=Path, required=True)
    parser.add_argument("--repos", default=",".join(DEFAULT_REPOS))
    parser.add_argument("--model", default=DEFAULT_AUDIT_MODEL)
    parser.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CONTEXT_CHARS)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--hash-out", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    repos = tuple(r.strip() for r in args.repos.split(",") if r.strip())
    snapshot, fingerprint = collect_repo_doc_snapshot(
        args.repos_root, repos=repos, max_chars=args.max_chars
    )
    if args.hash_out is not None:
        args.hash_out.parent.mkdir(parents=True, exist_ok=True)
        args.hash_out.write_text(fingerprint, encoding="utf-8")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.dry_run:
        args.out.write_text(snapshot, encoding="utf-8")
        return 0

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        args.out.write_text(
            "_Cross-repo docs ecosystem audit skipped: `GEMINI_API_KEY` is not set._\n",
            encoding="utf-8",
        )
        return 0

    prompt = build_docs_ecosystem_prompt(snapshot=snapshot, repos=repos)
    try:
        report = call_gemini(prompt=prompt, api_key=api_key, model=args.model)
    except RuntimeError as exc:
        print(f"::warning::Docs ecosystem audit unavailable: {exc}", file=sys.stderr)
        report = f"_Docs ecosystem audit failed cleanly: {exc}_\n\n{snapshot}"

    args.out.write_text(report + "\n", encoding="utf-8")
    return 0


__all__ = [
    "build_docs_ecosystem_prompt",
    "call_gemini",
    "collect_repo_doc_snapshot",
    "DEFAULT_AUDIT_MODEL",
    "DEFAULT_MAX_CONTEXT_CHARS",
    "DEFAULT_REPOS",
    "main",
]


if __name__ == "__main__":
    raise SystemExit(main())
