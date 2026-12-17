"""Unit tests for DEV.to frontmatter helpers."""

from hexaqual.adapters.publishers.devto.frontmatter import _parse_article


def test_parse_article_smoke(tmp_path) -> None:
    """Verify _parse_article parses minimal frontmatter."""
    p = tmp_path / "sample.md"
    res = _parse_article("---\ntitle: Hello\n---\nBody\n", p)
    assert res.front_matter.title == "Hello"
