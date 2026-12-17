"""Medium/DEV.to article publisher for Hexastack docs/medium drafts.

Notes/Architectural Intent:
    Medium's public API is deprecated (no new tokens issued after 2025). The
    recommended two-pass workflow is:

    Pass 1 — Draft upload:
        POST each article to DEV.to as a draft.  The response ``id`` is stable
        regardless of draft/published state and is written back into the
        article's YAML front matter as ``devto_id``.  Draft URLs are *not*
        stored because DEV.to preview links may change on publish.

    Pass 2 — Publish + URL capture:
        PATCH each draft to published (in topological order, respecting
        cross-article dependencies).  The final stable URL is captured from the
        API response and written into ``devto_url`` in front matter and into
        the README URL registry table.

    After DEV.to publication, use Medium's "Import a Story" feature
    (https://medium.com/p/import) to syndicate.  Medium auto-sets the
    canonical URL pointing back to DEV.to, preserving SEO ownership.

Cross-linking convention:
    In article markdown bodies, use ``devto://slug`` as a placeholder URI for
    links to other articles in the series.  On publish, ``medium-publish``
    resolves known slugs to their final DEV.to URLs before POSTing.
    Example::

        [See also: uv Monorepo Pattern](devto://uv-monorepo)
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from rich.console import Console

from hexaqual.adapters.workspace import get_repo_root

console = Console()

DEVTO_API_BASE = "https://dev.to/api"
_FRONT_MATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_DEVTO_LINK_RE = re.compile(r"\(devto://([a-z0-9\-]+)\)")
_IMAGE_MD_RE = re.compile(r"!\[(.*?)\]\((.*?)\)")


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass
class FrontMatter:
    """Parsed YAML front matter extracted from a markdown draft.

    Notes/Architectural Intent:
        Parsed using PyYAML ``safe_load`` for correctness and simplicity.
        Unknown keys are preserved in ``extra`` so round-trip writes don't
        silently drop fields added in the future.

    Attributes:
        title: Article title.
        subtitle: Optional subtitle (used as DEV.to description).
        tags: List of tag slugs (max 4 for DEV.to, alphanumeric).
        canonical_url: Canonical URL set after first DEV.to publication.
        status: Draft status string (e.g. "draft", "published").
        devto_id: DEV.to article ID — set after draft upload, stable forever.
        devto_url: Final DEV.to URL — set after publication, stable forever.
        medium_url: Medium URL — set after Medium import.
        extra: All other front matter keys preserved for round-trip writes.
    """

    title: str = ""
    subtitle: str = ""
    tags: list[str] = field(default_factory=list)
    canonical_url: str = ""
    status: str = "draft"
    devto_id: int | None = None
    devto_url: str = ""
    medium_url: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ArticlePayload:
    """Resolved article ready to POST or PATCH to DEV.to.

    Attributes:
        front_matter: Parsed front matter.
        body_markdown: Full markdown body (front matter stripped).
        slug: Filename stem used as the article identifier.
        path: Absolute path to the source markdown file.
    """

    front_matter: FrontMatter
    body_markdown: str
    slug: str
    path: Path


# ---------------------------------------------------------------------------
# Front-matter parsing and writing
# ---------------------------------------------------------------------------


def _parse_article(text: str, path: Path) -> ArticlePayload:
    """Parse a full markdown file into an ArticlePayload.

    Args:
        text: Raw markdown file contents.
        path: Absolute path to the source file (for writeback).

    Returns:
        ArticlePayload with parsed FrontMatter and stripped body.

    Raises:
        SystemExit: If no front matter block is found or YAML is invalid.

    Notes/Architectural Intent:
        Uses PyYAML ``safe_load`` which handles nested structures, multi-line
        strings, and all standard YAML types without a custom parser.
    """
    match = _FRONT_MATTER_RE.match(text)
    if not match:
        console.print("[red]Error:[/] No YAML front matter found (expected --- block at top).")
        sys.exit(1)

    raw_yaml = match.group(1)
    body = text[match.end() :]

    try:
        data: dict[str, Any] = yaml.safe_load(raw_yaml) or {}
    except yaml.YAMLError as exc:
        console.print(f"[red]YAML parse error:[/] {exc}")
        sys.exit(1)

    tags: list[str] = data.pop("tags", []) or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]

    fm = FrontMatter(
        title=str(data.pop("title", "")),
        subtitle=str(data.pop("subtitle", "")),
        tags=tags,
        canonical_url=str(data.pop("canonical_url", "") or ""),
        status=str(data.pop("status", "draft")),
        devto_id=data.pop("devto_id", None),
        devto_url=str(data.pop("devto_url", "") or ""),
        medium_url=str(data.pop("medium_url", "") or ""),
        extra=data,
    )
    return ArticlePayload(front_matter=fm, body_markdown=body, slug=path.stem, path=path)


def _write_front_matter(payload: ArticlePayload) -> None:
    """Write updated front matter back to the source markdown file.

    Args:
        payload: ArticlePayload with updated FrontMatter fields.

    Raises:
        SystemExit: On I/O error.

    Notes/Architectural Intent:
        Reconstructs the YAML block from the FrontMatter dataclass, then
        splices it back ahead of the body.  All ``extra`` keys are preserved
        so unknown fields added in future are not lost on writeback.
    """
    fm = payload.front_matter
    data: dict[str, Any] = {
        "title": fm.title,
        "subtitle": fm.subtitle,
        "status": fm.status,
        "tags": fm.tags,
        **fm.extra,
    }
    # Only emit tracking fields if they have values, to keep drafts clean
    if fm.devto_id is not None:
        data["devto_id"] = fm.devto_id
    if fm.devto_url:
        data["devto_url"] = fm.devto_url
        data["canonical_url"] = fm.devto_url
    elif fm.canonical_url:
        data["canonical_url"] = fm.canonical_url
    if fm.medium_url:
        data["medium_url"] = fm.medium_url

    yaml_block = yaml.dump(data, default_flow_style=False, allow_unicode=True, sort_keys=False)
    new_content = f"---\n{yaml_block}---\n{payload.body_markdown}"
    payload.path.write_text(new_content, encoding="utf-8")


# ---------------------------------------------------------------------------
# Cross-link resolution
# ---------------------------------------------------------------------------


def _build_slug_url_map(medium_dir: Path) -> dict[str, str]:
    """Build a mapping of article slug → DEV.to URL from all local drafts.

    Args:
        medium_dir: Path to the docs/medium/ directory.

    Returns:
        Dict mapping slug (filename stem) to known devto_url.

    Notes/Architectural Intent:
        Only articles with a non-empty ``devto_url`` in front matter are
        included.  Unknown slugs are left as ``devto://slug`` in the posted
        body so they can be resolved in a later pass.
    """
    slug_map: dict[str, str] = {}
    for md_file in sorted(medium_dir.glob("*.md")):
        if md_file.name == "README.md":
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
            payload = _parse_article(text, md_file)
            if payload.front_matter.devto_url:
                slug_map[payload.slug] = payload.front_matter.devto_url
        except SystemExit:
            continue
    return slug_map


def _resolve_cross_links(body: str, slug_map: dict[str, str]) -> str:
    """Replace ``devto://slug`` placeholders with known DEV.to URLs.

    Args:
        body: Raw markdown body string.
        slug_map: Mapping of slug → devto_url for articles with known URLs.

    Returns:
        Body with resolvable placeholders substituted.

    Notes/Architectural Intent:
        Placeholders for articles not yet published are left intact so that
        a subsequent publish pass can resolve them without manual editing.
    """

    def _replace(m: re.Match) -> str:
        slug = m.group(1)
        url = slug_map.get(slug)
        return f"({url})" if url else m.group(0)

    return _DEVTO_LINK_RE.sub(_replace, body)


def _rewrite_relative_images_to_github(
    body: str,
    repo: str = "TheTrueSCU/hexastack",
    branch: str = "main",
) -> str:
    """Rewrite relative image paths in markdown to absolute raw GitHub URLs.

    Args:
        body: Raw markdown body.
        repo: GitHub repository slug in 'owner/repo' format.
        branch: Git branch name (default: 'main').

    Returns:
        Markdown body with relative image URLs rewritten to raw.githubusercontent.com.

    Notes/Architectural Intent:
        External blog platforms like DEV.to and Medium require absolute image
        URLs to render figures and diagrams correctly without broken asset links.
    """

    def _replace_image(m: re.Match) -> str:
        alt_text = m.group(1)
        src = m.group(2).strip()
        if src.startswith(("http://", "https://", "data:")):
            return m.group(0)

        norm_src = src.lstrip("/")
        if norm_src.startswith("./"):
            norm_src = norm_src[2:]
        while norm_src.startswith("../"):
            norm_src = norm_src[3:]

        raw_path = f"docs/{norm_src}" if not norm_src.startswith("docs/") else norm_src
        github_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{raw_path}"
        return f"![{alt_text}]({github_url})"

    return _IMAGE_MD_RE.sub(_replace_image, body)


def generate_medium_import_issue(
    slug: str,
    title: str,
    devto_url: str,
    repo: str = "TheTrueSCU/hexastack",
) -> tuple[str, str]:
    """Generate title and body for Medium Syndication tracking issue.

    Args:
        slug: Article slug identifier.
        title: Article display title.
        devto_url: Canonical DEV.to URL to import from.
        repo: GitHub repository slug.

    Returns:
        Tuple of (issue_title, issue_body).

    Notes/Architectural Intent:
        Medium's official API was deprecated, requiring manual Web GUI import
        via https://medium.com/p/import to preserve canonical SEO links.
        This helper generates a structured GitHub tracking issue checklist.
    """
    issue_title = f"Syndicate to Medium: {title}"
    issue_body = f"""## Medium Syndication Checklist for: {title}

### 1. Import Story to Medium
1. Navigate to [Medium Story Import](https://medium.com/p/import)
2. Enter the canonical DEV.to article URL:
   `{devto_url}`
3. Click **Import Story**.

### 2. Verify Canonical & Formatting
- [ ] Confirm canonical link points to: `{devto_url}`
- [ ] Verify code blocks and callouts rendered accurately
- [ ] Verify image rendering and alt tags
- [ ] Configure story tags (e.g. `python`, `architecture`, `software-engineering`)

### 3. Record Canonical Syndicated URL
Once published on Medium, record the canonical URL back into Hexaqual:
```bash
uv run hexaqual docs blog medium {slug} <medium-post-url>
```
"""
    return issue_title, issue_body


# ---------------------------------------------------------------------------
# File resolution
# ---------------------------------------------------------------------------


def _resolve_article_path(slug: str, medium_dir: Path | None = None) -> Path:
    """Resolve the absolute path to a docs/medium article by slug or path.

    Args:
        slug: File stem, filename, or path (e.g. "ai-guardrails-manifesto"
              or "docs/medium/ai-guardrails-manifesto.md").
        medium_dir: Optional path to the medium drafts directory.

    Returns:
        Resolved absolute Path to the markdown file.

    Raises:
        SystemExit: If the file cannot be located.

    Notes/Architectural Intent:
        Accepts both bare slugs and full paths so the command works whether
        the user tab-completes the filename or types the stem.
    """
    candidate = Path(slug)
    if candidate.exists():
        return candidate.resolve()
    if not candidate.suffix:
        candidate = candidate.with_suffix(".md")
    if candidate.exists():
        return candidate.resolve()

    if medium_dir is None:
        root = get_repo_root()
        medium_dir = root / "docs" / "medium"

    name = Path(slug).stem
    if (medium_dir / f"{name}.md").exists():
        return (medium_dir / f"{name}.md").resolve()
    for path in medium_dir.glob("*.md"):
        if path.stem == name or path.name == name:
            return path

    console.print(f"[red]Error:[/] Cannot find article [bold]{slug!r}[/] under {medium_dir}")
    raise SystemExit(1)


def _get_medium_dir() -> Path:
    """Return the docs/medium/ directory in the workspace root.

    Returns:
        Absolute Path to the docs/medium/ directory.

    Raises:
        SystemExit: If the directory does not exist.
    """
    medium_dir = get_repo_root() / "docs" / "medium"
    if not medium_dir.is_dir():
        console.print(f"[red]Error:[/] {medium_dir} does not exist.")
        sys.exit(1)
    return medium_dir


def _all_unposted_articles(medium_dir: Path) -> list[ArticlePayload]:
    """Return all articles in docs/medium/ that have not yet been uploaded.

    Args:
        medium_dir: Path to the docs/medium/ directory.

    Returns:
        List of ArticlePayload for articles without a ``devto_id``.

    Notes/Architectural Intent:
        Articles that already have a ``devto_id`` are skipped — they were
        already uploaded as drafts and do not need re-uploading.
    """
    unposted: list[ArticlePayload] = []
    for md_file in sorted(medium_dir.glob("*.md")):
        if md_file.name == "README.md":
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
            payload = _parse_article(text, md_file)
            if payload.front_matter.devto_id is None:
                unposted.append(payload)
        except SystemExit:
            continue
    return unposted


# ---------------------------------------------------------------------------
# DEV.to API
# ---------------------------------------------------------------------------
