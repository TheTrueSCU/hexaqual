"""DEV.to HTTP API client and ArticlePublisherPort adapter."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import httpx
from rich.console import Console

from hexaqual.adapters.publishers.devto.frontmatter import (
    ArticlePayload,
    _all_unposted_articles,
    _build_slug_url_map,
    _parse_article,
    _resolve_article_path,
    _resolve_cross_links,
    _rewrite_relative_images_to_github,
    _write_front_matter,
)
from hexaqual.adapters.publishers.devto.sync import (
    _regenerate_blog_index,
    _update_docs_links,
    _update_readme_registry,
    get_article_status_table,
)
from hexaqual.ports.publishers import ArticlePublisherPort

console = Console()
DEVTO_API_BASE = "https://dev.to/api"


def _devto_tags(tags: list[str]) -> list[str]:
    """Normalise tags for DEV.to: lowercase, alphanumeric only, max 4.

    Args:
        tags: Raw tag strings from front matter.

    Returns:
        List of at most 4 DEV.to-compatible tag slugs.

    Notes/Architectural Intent:
        DEV.to tags must be alphanumeric (underscores allowed). Hyphens are
        replaced with empty string to match their validation rules.
    """
    normalised: list[str] = []
    for tag in tags:
        clean = re.sub(r"[^a-z0-9]", "", tag.lower().replace("-", ""))
        if clean:
            normalised.append(clean)
    return normalised[:4]


def _devto_request(
    method: str,
    path: str,
    api_key: str,
    json: dict | None = None,
) -> dict:
    """Execute a DEV.to API request and return the parsed JSON response.

    Args:
        method: HTTP method ("POST" or "PATCH").
        path: API path relative to the base URL (e.g. "/articles").
        api_key: DEV.to integration API key.
        json: Optional JSON request body dict.

    Returns:
        Parsed JSON response as a dict.

    Raises:
        SystemExit: On network error or non-2xx HTTP response.

    Notes/Architectural Intent:
        Centralises auth headers and error handling for all DEV.to API calls.
    """
    url = f"{DEVTO_API_BASE}{path}"
    headers = {
        "api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "application/vnd.forem.api-v1+json",
    }
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.request(method, url, headers=headers, json=json)
    except httpx.RequestError as exc:
        console.print(f"[red]Network error:[/] {exc}")
        sys.exit(1)

    if resp.status_code not in (200, 201):
        console.print(f"[red]DEV.to API error {resp.status_code}:[/] {resp.text}")
        sys.exit(1)

    return resp.json()


def _upload_draft(payload: ArticlePayload, api_key: str, slug_map: dict[str, str]) -> dict:
    """POST a new draft article to DEV.to.

    Args:
        payload: Resolved article payload.
        api_key: DEV.to integration API key.
        slug_map: Known slug→URL map for cross-link resolution.

    Returns:
        Parsed DEV.to API response dict.

    Raises:
        SystemExit: If the article already has a devto_id.

    Notes/Architectural Intent:
        Draft URLs returned by the API are intentionally NOT stored because
        they are temporary preview links that may change on publication.
        Only ``devto_id`` is written back to front matter.
    """
    if payload.front_matter.devto_id is not None:
        console.print(
            f"[yellow]Skip:[/] {payload.slug} already has devto_id="
            f"{payload.front_matter.devto_id}. Use --publish to publish it."
        )
        sys.exit(0)

    fm = payload.front_matter
    body = _resolve_cross_links(payload.body_markdown, slug_map)
    body = _rewrite_relative_images_to_github(body)

    article: dict[str, Any] = {
        "title": fm.title,
        "body_markdown": body,
        "published": False,
        "tags": _devto_tags(fm.tags),
        "ai_disclosure": "ai_assisted",
    }
    if fm.subtitle:
        article["description"] = fm.subtitle
    if series := fm.extra.get("series"):
        article["series"] = str(series)

    return _devto_request("POST", "/articles", api_key, json={"article": article})


def _publish_draft(payload: ArticlePayload, api_key: str, slug_map: dict[str, str]) -> dict:
    """PATCH an existing draft to published state on DEV.to.

    Args:
        payload: Resolved article payload (must have devto_id).
        api_key: DEV.to integration API key.
        slug_map: Known slug→URL map for cross-link resolution in body update.

    Returns:
        Parsed DEV.to API response dict containing the final stable URL.

    Raises:
        SystemExit: If the article has no devto_id to publish.

    Notes/Architectural Intent:
        Uses PATCH /articles/{id} to transition draft→published and also
        sends an updated body with resolved cross-links now that more articles
        may have their final DEV.to URLs available.
    """
    if payload.front_matter.devto_id is None:
        console.print(
            f"[red]Error:[/] {payload.slug} has no devto_id. "
            "Upload as draft first with: medium-publish " + payload.slug
        )
        sys.exit(1)

    fm = payload.front_matter
    body = _resolve_cross_links(payload.body_markdown, slug_map)
    body = _rewrite_relative_images_to_github(body)

    article: dict[str, Any] = {
        "published": True,
        "body_markdown": body,
        "ai_disclosure": "ai_assisted",
    }
    if series := fm.extra.get("series"):
        article["series"] = str(series)
    if fm.canonical_url or fm.devto_url:
        article["canonical_url"] = fm.canonical_url or fm.devto_url

    return _devto_request(
        "PATCH",
        f"/articles/{fm.devto_id}",
        api_key,
        json={"article": article},
    )


# ---------------------------------------------------------------------------
# Docs cross-link updater + blog index
# ---------------------------------------------------------------------------

_DOCS_DEVTO_LINK_RE = re.compile(r"\(devto://([a-z0-9\-]+)\)")


def upload_all_drafts(
    medium_dir: Path,
    api_key: str,
    dry_run: bool = False,
) -> list[tuple[str, str]]:
    """Upload all unposted articles as drafts to DEV.to."""
    unposted = _all_unposted_articles(medium_dir)
    slug_map = _build_slug_url_map(medium_dir)
    details: list[tuple[str, str]] = []

    for payload in unposted:
        if dry_run:
            details.append((payload.slug, "[dry-run] would upload as draft"))
            continue
        result = _upload_draft(payload, api_key, slug_map)
        devto_id = result.get("id")
        payload.front_matter.devto_id = devto_id
        _write_front_matter(payload)
        details.append((payload.slug, f"Uploaded draft devto_id={devto_id}"))

    if not dry_run and unposted:
        _update_readme_registry(medium_dir)
    return details


def publish_or_upload_single(
    slug_or_path: str,
    publish: bool,
    api_key: str,
    repo_root: Path,
    dry_run: bool = False,
    medium_dir: Path | None = None,
) -> tuple[str, str]:
    """Upload single draft or publish article to DEV.to."""
    medium_dir = medium_dir or (repo_root / "docs" / "medium")
    article_path = _resolve_article_path(slug_or_path, medium_dir=medium_dir)
    payload = _parse_article(article_path.read_text("utf-8"), article_path)
    slug_map = _build_slug_url_map(medium_dir)

    if dry_run:
        action = "PUBLISH" if publish else "DRAFT UPLOAD"
        return payload.slug, f"[dry-run] would execute {action}"

    if publish:
        result = _publish_draft(payload, api_key, slug_map)
        devto_url = str(result.get("url", ""))
        devto_id = result.get("id", payload.front_matter.devto_id)
        payload.front_matter.devto_id = devto_id
        payload.front_matter.devto_url = devto_url
        _write_front_matter(payload)
        slug_map[payload.slug] = devto_url
        _update_readme_registry(medium_dir)
        _update_docs_links(repo_root, slug_map)
        _regenerate_blog_index(repo_root, medium_dir)
        return payload.slug, f"Published -> {devto_url}"

    result = _upload_draft(payload, api_key, slug_map)
    devto_id = result.get("id")
    payload.front_matter.devto_id = devto_id
    _write_front_matter(payload)
    _update_readme_registry(medium_dir)
    return payload.slug, f"Uploaded draft devto_id={devto_id}"


def sync_all_links(
    medium_dir: Path,
    api_key: str,
    repo_root: Path,
    dry_run: bool = False,
) -> list[tuple[str, str]]:
    """Re-resolve cross-links and update DEV.to for all published articles."""
    slug_map = _build_slug_url_map(medium_dir)
    results: list[tuple[str, str]] = []

    for md_file in sorted(medium_dir.glob("*.md")):
        if md_file.name == "README.md":
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
            payload = _parse_article(text, md_file)
            fm = payload.front_matter
            if fm.devto_id is None or not fm.devto_url:
                continue

            resolved_body = _resolve_cross_links(payload.body_markdown, slug_map)
            if not dry_run:
                article: dict[str, Any] = {
                    "published": True,
                    "body_markdown": resolved_body,
                    "ai_disclosure": "ai_assisted",
                }
                if series := fm.extra.get("series"):
                    article["series"] = str(series)
                if fm.canonical_url or fm.devto_url:
                    article["canonical_url"] = fm.canonical_url or fm.devto_url

                _devto_request(
                    "PATCH",
                    f"/articles/{fm.devto_id}",
                    api_key,
                    json={"article": article},
                )
                results.append((payload.slug, f"Synced links -> {fm.devto_url}"))
            else:
                results.append((payload.slug, f"[dry-run] would sync links -> {fm.devto_url}"))
        except Exception as exc:
            results.append((md_file.stem, f"Error: {exc}"))

    if not dry_run:
        _update_docs_links(repo_root, slug_map)
        _regenerate_blog_index(repo_root, medium_dir)
        _update_readme_registry(medium_dir)

    return results


class DevToPublisherAdapter(ArticlePublisherPort):
    """DEV.to REST API publishing adapter implementing ArticlePublisherPort."""

    def __init__(self, api_key: str = "", client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self._client = client

    def list_articles(self) -> list[dict[str, Any]]:
        """List articles published or drafted by authenticated user."""
        headers = {
            "api-key": self.api_key,
            "Accept": "application/vnd.forem.api-v1+json",
        }
        client = self._client or httpx.Client(timeout=30.0)
        try:
            resp = client.get(f"{DEVTO_API_BASE}/articles/me", headers=headers)
            if resp.status_code == 200:
                return resp.json()
            return []
        finally:
            if self._client is None:
                client.close()

    def get_article(self, article_id: int) -> dict[str, Any]:
        """Fetch remote article representation by ID."""
        headers = {
            "api-key": self.api_key,
            "Accept": "application/vnd.forem.api-v1+json",
        }
        client = self._client or httpx.Client(timeout=30.0)
        try:
            resp = client.get(f"{DEVTO_API_BASE}/articles/{article_id}", headers=headers)
            if resp.status_code == 200:
                return resp.json()
            return {}
        finally:
            if self._client is None:
                client.close()

    def create_article(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create new article on DEV.to."""
        headers = {
            "api-key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/vnd.forem.api-v1+json",
        }
        client = self._client or httpx.Client(timeout=30.0)
        try:
            resp = client.post(
                f"{DEVTO_API_BASE}/articles", headers=headers, json={"article": payload}
            )
            if resp.status_code in (200, 201):
                return resp.json()
            return {}
        finally:
            if self._client is None:
                client.close()

    def update_article(self, article_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        """Update existing article on DEV.to."""
        headers = {
            "api-key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/vnd.forem.api-v1+json",
        }
        client = self._client or httpx.Client(timeout=30.0)
        try:
            resp = client.patch(
                f"{DEVTO_API_BASE}/articles/{article_id}",
                headers=headers,
                json={"article": payload},
            )
            if resp.status_code in (200, 201):
                return resp.json()
            return {}
        finally:
            if self._client is None:
                client.close()


publish_all = upload_all_drafts
check_all = get_article_status_table

__all__ = [
    "_devto_request",
    "_devto_tags",
    "_publish_draft",
    "_upload_draft",
    "check_all",
    "DEVTO_API_BASE",
    "DevToPublisherAdapter",
    "publish_all",
    "publish_or_upload_single",
    "sync_all_links",
    "upload_all_drafts",
]
