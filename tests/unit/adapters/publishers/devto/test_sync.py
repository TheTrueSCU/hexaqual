"""Unit tests for DEV.to docs/index sync helpers."""

from hexaqual.adapters.publishers.devto.sync import get_article_status_table


def test_get_article_status_table_empty(tmp_path) -> None:
    """Verify get_article_status_table handles empty directory."""
    rows = get_article_status_table(tmp_path)
    assert rows == []
