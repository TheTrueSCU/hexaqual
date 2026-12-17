"""Documentation cross-link, blog index, and README registry synchronization."""

from __future__ import annotations

import re
from pathlib import Path

from rich.console import Console

from hexaqual.adapters.publishers.devto.frontmatter import (
    FrontMatter,
    _parse_article,
    _resolve_article_path,
    _write_front_matter,
)

console = Console()
_DOCS_DEVTO_LINK_RE = re.compile(r"\(devto://([a-z0-9\-]+)\)")


def _update_docs_links(repo_root: Path, slug_map: dict[str, str]) -> int:
    """Replace ``devto://slug`` placeholders in all docs/ markdown files with real URLs.

    Args:
        repo_root: Root of the repository.
        slug_map: Mapping of article slug to final DEV.to URL.

    Returns:
        Number of files updated.

    Notes/Architectural Intent:
        Scans every .md file under docs/ (except docs/medium/ staging area) and
        resolves ``devto://slug`` URIs to the live DEV.to URL once available.
        This is the same resolution mechanism used in article cross-links, applied
        to the Zensical documentation pages' "In Depth" callouts.
    """
    docs_dir = repo_root / "docs"
    updated = 0
    for md_file in sorted(docs_dir.rglob("*.md")):
        if "medium" in md_file.parts:
            continue
        text = md_file.read_text(encoding="utf-8")
        new_text = _DOCS_DEVTO_LINK_RE.sub(
            lambda m: f"({slug_map[m.group(1)]})" if m.group(1) in slug_map else m.group(0),
            text,
        )
        if new_text != text:
            md_file.write_text(new_text, encoding="utf-8")
            updated += 1
            console.print(f"  [dim]Updated links in {md_file.relative_to(repo_root)}[/]")
    return updated


# Publication order for the blog index (topological sort from publishing strategy)
_BLOG_PUBLICATION_ORDER: list[tuple[str, str, str, str]] = [
    (
        "10",
        "ai-guardrails-manifesto",
        "What 20 Years of Python Infrastructure Taught Me About Building in the Age of AI Coding Assistants",
        "Manifesto",
    ),
    (
        "5",
        "uv-monorepo",
        "Managing 17 Python Packages Without Losing Your Mind: The `uv` Workspace Monorepo Pattern",
        "Tooling",
    ),
    ("0", "what-is-hexastack", "What Is Hexastack?", "Overview"),
    (
        "6",
        "ai-native-backend-mcp",
        "Your FastAPI Service, Now AI-Native: LLM Agents + MCP",
        "AI / MCP",
    ),
    (
        "15",
        "ast-knowledge-graphs-ai-agents",
        "Why Context Dumps Break AI Coding Agents: Navigating Codebases with AST Knowledge Graphs",
        "AI Tooling",
    ),
    (
        "1",
        "hexagonal-fastapi-cqrs",
        "Stop Writing Spaghetti FastAPI: Hexagonal Architecture + CQRS",
        "Architecture",
    ),
    (
        "12",
        "hexaflow-in-process-workflows",
        "You Probably Don't Need Temporal: Lightweight In-Process Workflows in Python",
        "Workflows",
    ),
    (
        "3",
        "mutation-testing-openssf",
        "90%+ Coverage Isn't Enough: Mutation Testing + OpenSSF Gold",
        "Quality",
    ),
    (
        "2",
        "transactional-outbox-nats",
        "The Dual-Write Trap: Transactional Outbox with NATS JetStream",
        "Events",
    ),
    (
        "7",
        "feature-flags-openfeature",
        "Beyond `if os.getenv`: Feature Flags with OpenFeature",
        "Flags",
    ),
    (
        "8",
        "observability-ports",
        "Logging and Tracing That Don't Fight Your Architecture",
        "Observability",
    ),
    (
        "13",
        "hexaqual-architecture-linting",
        "Stop Reviewing Architecture in PRs: Automating Hexagonal Boundaries and Test Parity",
        "Governance",
    ),
    (
        "11",
        "hipaa-fedramp-compliance",
        "Building for HIPAA and FedRAMP: Architecture as Compliance",
        "Compliance",
    ),
    (
        "9",
        "grpc-fastapi-dual-protocol",
        "gRPC and REST from the Same Service, Without Spaghetti",
        "gRPC",
    ),
    (
        "14",
        "hexaqueue-distributed-batch",
        "Reimagining Slurm for Modern Python: Distributed Batch Scheduling with Heartbeats and DAGs",
        "Distributed Batch",
    ),
    ("4", "nicegui-reactive-devtools", "Reactive DevTools in Python with NiceGUI", "DevTools"),
    (
        "16",
        "four-pillars-hexa-ecosystem",
        "From In-Process DAGs to Distributed Clusters: Designing a Four-Pillar Python Ecosystem",
        "Ecosystem Capstone",
    ),
]


def _regenerate_blog_index(repo_root: Path, medium_dir: Path) -> None:
    """Regenerate docs/blog/index.md from published article front matter.

    Args:
        repo_root: Root of the repository.
        medium_dir: Path to the docs/medium/ staging directory.

    Notes/Architectural Intent:
        Reads devto_url and medium_url from each article's front matter and
        rebuilds the blog index table in topological (publication) order.
        Articles not yet published show "—" in the URL columns.
        This function is called automatically after every ``--publish`` run so
        the Zensical docs site always reflects current publication state.
    """
    blog_index = repo_root / "docs" / "blog" / "index.md"
    if not blog_index.exists():
        return

    # Collect known URLs from front matter
    fm_map: dict[str, FrontMatter] = {}
    for md_file in medium_dir.glob("*.md"):
        if md_file.name == "README.md":
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
            p = _parse_article(text, md_file)
            fm_map[md_file.stem] = p.front_matter
        except SystemExit:
            continue

    rows: list[str] = []
    for num, slug, title, topic in _BLOG_PUBLICATION_ORDER:
        fm = fm_map.get(slug)
        devto = f"[Read →]({fm.devto_url})" if fm and fm.devto_url else "—"
        medium = f"[Read →]({fm.medium_url})" if fm and fm.medium_url else "—"
        rows.append(f"| {num} | {title} | {topic} | {devto} | {medium} |")

    table = (
        "| # | Title | Topic | DEV.to | Medium |\n"
        "|---|-------|-------|--------|--------|\n" + "\n".join(rows)
    )

    # Splice the table into the existing index, replacing the old one
    content = blog_index.read_text(encoding="utf-8")
    # Replace between the series header and the > URLs populate line
    new_content = re.sub(
        r"(\| # \| Title \|[^\n]*\n)(?:\|[^\n]*\n)*(\n>)",
        lambda m: f"{table}\n{m.group(2)}",
        content,
    )
    if new_content != content:
        blog_index.write_text(new_content, encoding="utf-8")
        console.print(f"  [dim]Regenerated {blog_index.relative_to(repo_root)}[/]")


# ---------------------------------------------------------------------------
# README URL registry
# ---------------------------------------------------------------------------

_README_REGISTRY_HEADER = "## URL Registry"
_README_REGISTRY_RE = re.compile(r"(## URL Registry\n)(.*?)(\n---|\Z)", re.DOTALL)


def _update_readme_registry(medium_dir: Path) -> None:
    """Rebuild the URL Registry section of docs/medium/README.md from front matter.

    Args:
        medium_dir: Path to the docs/medium/ directory.

    Notes/Architectural Intent:
        Reads all article front matter files and regenerates the registry table
        in-place.  The registry is the canonical human-readable view of
        publishing status; the front matter files are the source of truth.
        If no registry section exists, one is appended to the README.
    """
    readme_path = medium_dir / "README.md"
    if not readme_path.exists():
        return

    rows: list[tuple[str, str, str, str]] = []
    for md_file in sorted(medium_dir.glob("*.md")):
        if md_file.name == "README.md":
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
            p = _parse_article(text, md_file)
            fm = p.front_matter
            rows.append(
                (
                    md_file.stem,
                    fm.title[:50] + ("…" if len(fm.title) > 50 else ""),
                    fm.devto_url or "—",
                    fm.medium_url or "—",
                )
            )
        except SystemExit:
            continue

    table_lines = [
        "| Slug | Title | DEV.to | Medium |",
        "|------|-------|--------|--------|",
    ]
    for slug, title, devto, medium in rows:
        table_lines.append(f"| {slug} | {title} | {devto} | {medium} |")

    new_registry = _README_REGISTRY_HEADER + "\n" + "\n".join(table_lines) + "\n"

    readme = readme_path.read_text(encoding="utf-8")
    if _README_REGISTRY_HEADER in readme:
        readme = _README_REGISTRY_RE.sub(
            lambda m: new_registry + (m.group(3) if m.group(3).startswith("\n---") else ""),
            readme,
        )
    else:
        readme = readme.rstrip("\n") + "\n\n---\n\n" + new_registry

    readme_path.write_text(readme, encoding="utf-8")
    console.print(f"[dim]Updated URL registry in {readme_path.name}[/]")


# ---------------------------------------------------------------------------
# Status and syndication helpers for CQRS handler
# ---------------------------------------------------------------------------


def get_article_status_table(medium_dir: Path) -> list[tuple[str, str, str, str, str]]:
    """Return status tuple rows for all articles under docs/medium/.

    Args:
        medium_dir: Path to docs/medium/ staging directory.

    Returns:
        List of (slug, state, devto_id, devto_url, medium_url) tuples.
    """
    rows: list[tuple[str, str, str, str, str]] = []
    for md_file in sorted(medium_dir.glob("*.md")):
        if md_file.name == "README.md":
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
            p = _parse_article(text, md_file)
            fm = p.front_matter
        except SystemExit:
            rows.append((md_file.stem, "parse error", "—", "—", "—"))
            continue

        if fm.medium_url:
            state = "syndicated"
        elif fm.devto_url:
            state = "published"
        elif fm.devto_id:
            state = "draft"
        else:
            state = "local"

        rows.append(
            (
                md_file.stem,
                state,
                str(fm.devto_id) if fm.devto_id else "—",
                fm.devto_url or "—",
                fm.medium_url or "—",
            )
        )
    return rows


def record_medium_url(
    slug: str,
    medium_url: str,
    repo_root: Path,
    dry_run: bool = False,
    medium_dir: Path | None = None,
) -> tuple[str, str]:
    """Record Medium syndicated URL in front matter and update registry."""
    medium_dir = medium_dir or (repo_root / "docs" / "medium")
    article_path = _resolve_article_path(slug, medium_dir=medium_dir)
    payload = _parse_article(article_path.read_text("utf-8"), article_path)
    payload.front_matter.medium_url = medium_url
    if not dry_run:
        _write_front_matter(payload)
        _update_readme_registry(medium_dir)
        _regenerate_blog_index(repo_root, medium_dir)
    return payload.slug, f"Recorded Medium URL: {medium_url}"
