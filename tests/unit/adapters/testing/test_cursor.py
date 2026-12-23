"""Unit tests for shared Playwright cursor/banner scripts and smart_click."""

from __future__ import annotations

from unittest.mock import MagicMock

from hexaqual.adapters.testing.cursor import (
    CAPTION_BANNER_SCRIPT,
    VIRTUAL_CURSOR_SCRIPT,
    resolve_locator,
    smart_click,
)


def test_scripts_contain_expected_dom_ids() -> None:
    """Verify injected scripts define stable DOM element identifiers."""
    assert "playwright-virtual-cursor" in VIRTUAL_CURSOR_SCRIPT
    assert "hexaqual-caption-banner" in CAPTION_BANNER_SCRIPT


def test_smart_click_fast_mode_clicks_first_immediately() -> None:
    """Verify fast CI mode bypasses mouse interpolation and calls click directly."""
    page = MagicMock()
    element = MagicMock()
    locator = MagicMock(first=element)

    smart_click(page, locator, record_mode=False)
    element.click.assert_called_once()
    page.mouse.move.assert_not_called()


def test_smart_click_record_mode_interpolates_mouse() -> None:
    """Verify recording mode scrolls into view, moves mouse smoothly, and clicks."""
    page = MagicMock()
    element = MagicMock()
    element.bounding_box.return_value = {"x": 10, "y": 20, "width": 100, "height": 40}
    locator = MagicMock(first=element)

    smart_click(page, locator, steps=12, record_mode=True)
    element.scroll_into_view_if_needed.assert_called_once()
    page.mouse.move.assert_called_once_with(60.0, 40.0, steps=12)
    page.mouse.down.assert_called_once()
    page.mouse.up.assert_called_once()


def test_smart_click_record_mode_falls_back_when_no_bounding_box() -> None:
    """Verify recording mode falls back to direct click when bounding box is unavailable."""
    page = MagicMock()
    element = MagicMock()
    element.first = element
    element.bounding_box.return_value = None

    smart_click(page, element, record_mode=True)
    element.click.assert_called_once()
    page.mouse.move.assert_not_called()


def test_resolve_locator_supports_strings_and_locators() -> None:
    """Verify resolve_locator delegates string selectors and passes locators through."""
    scope = MagicMock()
    existing = MagicMock()

    assert resolve_locator(scope, "#submit") is scope.locator.return_value
    scope.locator.assert_called_once_with("#submit")
    assert resolve_locator(scope, existing) is existing
