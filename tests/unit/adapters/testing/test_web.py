"""Unit tests for WebNarrator browser UI recording and WebVTT export."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from hexaqual.adapters.testing.web import WebNarrator


def test_web_narrator_fast_mode_skips_scripts_and_artifacts(tmp_path: Path) -> None:
    """Verify CI mode runs actions directly without injecting scripts or writing files."""
    page = MagicMock()
    locator = MagicMock()
    locator.first = locator

    narrator = WebNarrator(page, output_name="web-fast", output_dir=tmp_path, record_mode=False)
    page.add_init_script.assert_not_called()

    narrator.goto("http://localhost:8000", caption="Open app")
    narrator.click(locator, caption="Click button")
    narrator.fill(locator, "hello", caption="Type value")
    narrator.step("Ignored", record=False)

    page.goto.assert_called_once_with("http://localhost:8000")
    locator.click.assert_called_once()
    locator.fill.assert_called_once_with("hello")
    assert narrator.finish() == {}


def test_web_narrator_record_mode_exports_vtt_and_webm(tmp_path: Path) -> None:
    """Verify recording mode injects overlays, uses JSON-safe captions, and writes artifacts."""
    page = MagicMock()
    page.is_closed.return_value = False
    page.video.save_as.side_effect = lambda dst: Path(dst).write_bytes(b"fake-webm")
    element = MagicMock()
    element.bounding_box.return_value = {"x": 0, "y": 0, "width": 50, "height": 20}
    locator = MagicMock(first=element)

    narrator = WebNarrator(page, output_name="web-demo", output_dir=tmp_path, record_mode=True)
    assert page.add_init_script.call_count == 2

    narrator.goto("http://localhost:8000", caption="Open 'quoted' app")
    narrator.click(locator, caption="Press submit")
    narrator.fill(locator, "ab", caption="Enter initials")

    artifacts = narrator.finish()
    assert artifacts["vtt"].exists()
    assert artifacts["webm"].exists()
    assert artifacts["webm"].read_bytes() == b"fake-webm"

    vtt_text = artifacts["vtt"].read_text(encoding="utf-8")
    assert "WEBVTT" in vtt_text
    assert "Open 'quoted' app" in vtt_text
    assert "Enter initials" in vtt_text

    # Confirm quotes were JSON-escaped rather than string-replaced
    eval_scripts = [call.args[0] for call in page.evaluate.call_args_list]
    assert any("\"Open 'quoted' app\"" in script for script in eval_scripts)
    assert page.keyboard.type.call_count == 2


def test_web_narrator_record_mode_without_video(tmp_path: Path) -> None:
    """Verify finish() returns only VTT when Playwright video is not enabled."""
    page = MagicMock()
    page.video = None

    narrator = WebNarrator(page, output_name="no-vid", output_dir=tmp_path, record_mode=True)
    narrator.step("Only captions")
    artifacts = narrator.finish()

    assert set(artifacts.keys()) == {"vtt"}
    assert artifacts["vtt"].exists()


def test_web_narrator_selector_strings_and_locator() -> None:
    """Verify WebNarrator resolves selector strings against the attached page."""
    page = MagicMock()
    target = MagicMock()
    target.first = target
    page.locator.return_value = target

    narrator = WebNarrator(page, output_name="selectors", record_mode=False)
    assert narrator.locator("#greet-btn") is target

    narrator.fill("#name-input", "Alice")
    narrator.click("#greet-btn")
    target.fill.assert_called_once_with("Alice")
    target.click.assert_called_once()
    assert page.locator.call_count == 3
