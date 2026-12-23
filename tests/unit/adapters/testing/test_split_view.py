"""Hermetic unit tests for SplitViewNarrator and split-screen HTML builder (#106)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import typer

from hexaqual.adapters.testing import (
    SplitViewNarrator,
    build_split_view_html,
)


def _make_sample_app() -> typer.Typer:
    app = typer.Typer(name="hq")

    @app.command()
    def greet(name: str = "world") -> None:
        typer.echo(f"hello {name}")

    return app


class _FakeVideo:
    def __init__(self, path: Path) -> None:
        self._path = path

    def path(self) -> str:
        return str(self._path)


class _FakePage:
    def __init__(self, video_path: Path | None = None) -> None:
        self.html: str | None = None
        self.eval_calls: list[tuple[str, Any]] = []
        self.video = _FakeVideo(video_path) if video_path is not None else None

    def set_content(self, content: str, wait_until: str = "load") -> None:
        self.html = content

    def evaluate(self, script: str, arg: Any = None) -> None:
        self.eval_calls.append((script, arg))

    def frame_locator(self, selector: str) -> str:
        return f"FrameLocator({selector})"


class _FakeRoute:
    def __init__(self) -> None:
        self.fulfilled: dict[str, Any] | None = None

    def fulfill(self, **kwargs: Any) -> None:
        self.fulfilled = kwargs


class _FakeRoutedPage(_FakePage):
    def __init__(self) -> None:
        super().__init__()
        self.routes: dict[str, Any] = {}
        self.goto_calls: list[tuple[str, str]] = []

    def route(self, url: str, handler: Any) -> None:
        self.routes[url] = handler

    def goto(self, url: str, wait_until: str = "load") -> None:
        self.goto_calls.append((url, wait_until))
        handler = self.routes[url]
        fake_route = _FakeRoute()
        handler(fake_route)
        if fake_route.fulfilled is not None:
            self.html = str(fake_route.fulfilled["body"])


def test_split_view_narrator_open_uses_same_origin_route_for_http() -> None:
    """Verify HTTP(S) targets use same-origin page.route() to preserve SameSite cookies."""
    page = _FakeRoutedPage()
    narrator = SplitViewNarrator(
        _make_sample_app(),
        "http://127.0.0.1:8080/dashboard/ui",
        page=page,
        record_mode=False,
    )
    narrator.open()
    expected_wrapper = "http://127.0.0.1:8080/__split_view__"
    assert page.goto_calls == [(expected_wrapper, "domcontentloaded")]
    assert expected_wrapper in page.routes
    assert page.html is not None
    assert 'src="http://127.0.0.1:8080/dashboard/ui"' in page.html


def test_split_view_narrator_open_falls_back_to_set_content_for_non_http() -> None:
    """Verify non-HTTP(S) URLs fall back cleanly to page.set_content()."""
    page = _FakeRoutedPage()
    narrator = SplitViewNarrator(
        _make_sample_app(),
        "file:///tmp/demo.html",
        page=page,
        record_mode=False,
    )
    narrator.open()
    assert page.goto_calls == []
    assert page.routes == {}
    assert page.html is not None
    assert 'src="file:///tmp/demo.html"' in page.html


def test_build_split_view_html_orientations_and_validation() -> None:
    """Verify side-by-side/stacked HTML layout, escaping, and ratio validation."""
    html_sbs = build_split_view_html(
        "http://127.0.0.1:8080/dashboard?a=1&b=2",
        title="Team <Demo>",
        orientation="side-by-side",
        split_ratio=(60, 40),
    )
    assert "flex-direction: row;" in html_sbs
    assert "flex: 60 1 0%;" in html_sbs
    assert "flex: 40 1 0%;" in html_sbs
    assert 'id="hq-ui-frame"' in html_sbs
    assert "Team &lt;Demo&gt;" in html_sbs
    assert "a=1&amp;b=2" in html_sbs

    html_stacked = build_split_view_html(
        "http://localhost:3000",
        orientation="stacked",
        split_ratio=(50, 50),
    )
    assert "flex-direction: column;" in html_stacked

    with pytest.raises(ValueError, match="positive integers"):
        build_split_view_html("http://localhost:3000", split_ratio=(0, 50))


def test_split_view_narrator_ci_mode_zero_delay_and_ui_frame() -> None:
    """Verify non-record CI mode executes instantly and returns no artifacts."""
    app = _make_sample_app()
    narrator = SplitViewNarrator(
        app,
        "http://127.0.0.1:8080",
        record_mode=False,
    )
    with pytest.raises(RuntimeError, match="attached Playwright page"):
        _ = narrator.ui_frame

    narrator.open()
    narrator.step("Run greeting command")
    res = narrator.run_command(["--name", "rjdw"])
    assert res.exit_code == 0
    assert "hello rjdw" in res.stdout
    narrator.sync(delay_seconds=5.0)  # Must be a zero-delay no-op
    assert narrator.finish() == {}
    assert narrator.events == []


def test_split_view_narrator_record_mode_writes_vtt_and_webm(tmp_path: Path) -> None:
    """Verify record mode mirrors events to Playwright page and emits .vtt/.webm."""
    raw_webm = tmp_path / "raw.webm"
    raw_webm.write_bytes(b"fake-webm-bytes")
    page = _FakePage(video_path=raw_webm)

    app = _make_sample_app()
    narrator = SplitViewNarrator(
        app,
        "http://127.0.0.1:8080/dashboard",
        page=page,
        output_name="hxq-split-smoke",
        output_dir=tmp_path / "out",
        bin_name="hq",
        record_mode=True,
    )
    assert narrator.ui_frame == "FrameLocator(#hq-ui-frame)"
    narrator.open()
    narrator.open()  # Idempotent
    assert page.html is not None
    assert "hq-ui-frame" in page.html

    narrator.step("Skipped step", record=False)
    narrator.step("CLI updates UI")
    res = narrator.run_command(["--name", "teams"])
    assert res.exit_code == 0
    assert "hello teams" in res.stdout
    narrator.sync(delay_seconds=0.0)
    narrator.step("Verify result")

    artifacts = narrator.finish()
    assert set(artifacts.keys()) == {"vtt", "webm"}
    vtt_text = artifacts["vtt"].read_text(encoding="utf-8")
    assert vtt_text.startswith("WEBVTT")
    assert "CLI updates UI" in vtt_text
    assert "Verify result" in vtt_text
    assert artifacts["webm"].read_bytes() == b"fake-webm-bytes"

    event_types = [e.event_type for e in narrator.events]
    assert "step" in event_types
    assert "input" in event_types
    assert "output" in event_types
    assert any("window.__hqAppendTerminal" in s for s, _ in page.eval_calls)
    assert any("window.__hqSetCaption" in s for s, _ in page.eval_calls)


@pytest.mark.asyncio
async def test_split_view_narrator_running_loop_and_no_video(tmp_path: Path) -> None:
    """Verify run_command works inside an active event loop and finish handles no video."""
    page = _FakePage(video_path=tmp_path / "missing.webm")
    app = _make_sample_app()
    narrator = SplitViewNarrator(
        app,
        "http://127.0.0.1:8080/ui",
        page=page,
        output_name="loop-demo",
        output_dir=tmp_path / "out",
        record_mode=True,
    )
    narrator.open()
    res = narrator.run_command(["--name", "async"], record=False)
    assert res.exit_code == 0
    assert "hello async" in res.stdout

    res_rec = narrator.run_command(["--name", "recorded"])
    assert res_rec.exit_code == 0
    assert "hello recorded" in res_rec.stdout

    # finish() with no active step and missing video emits only .vtt
    artifacts = narrator.finish()
    assert set(artifacts.keys()) == {"vtt"}
    assert artifacts["vtt"].is_file()


def test_split_view_narrator_click_delegates_and_requires_page() -> None:
    """Verify click() requires an attached page and delegates to smart_click when present."""
    from unittest.mock import MagicMock

    app = _make_sample_app()
    headless = SplitViewNarrator(app, "http://127.0.0.1:8080/ui", record_mode=False)
    with pytest.raises(RuntimeError, match="attached Playwright page"):
        headless.click(MagicMock())

    page = _FakePage()
    locator = MagicMock()
    locator.first = locator
    narrator = SplitViewNarrator(app, "http://127.0.0.1:8080/ui", page=page, record_mode=False)
    narrator.open()
    narrator.click(locator, caption="Click refresh")
    locator.click.assert_called_once()
    assert any("window.__hqSetCaption" in s for s, _ in page.eval_calls)


def test_split_view_narrator_selector_strings_and_fill(tmp_path: Path) -> None:
    """Verify locator(), click(), and fill() accept selector strings scoped to ui_frame."""
    from unittest.mock import MagicMock

    app = _make_sample_app()
    headless = SplitViewNarrator(app, "http://127.0.0.1:8080/ui", record_mode=False)
    with pytest.raises(RuntimeError, match="attached Playwright page"):
        headless.fill("#name-input", "x")

    page = MagicMock()
    target = MagicMock()
    target.first = target
    target.bounding_box.return_value = {"x": 0, "y": 0, "width": 40, "height": 20}
    page.frame_locator.return_value.locator.return_value = target

    # Fast mode
    fast = SplitViewNarrator(app, "http://127.0.0.1:8080/ui", page=page, record_mode=False)
    assert fast.locator("#item-count") is target
    fast.fill("#name-input", "alpha")
    fast.click("#refresh-btn")
    target.fill.assert_called_once_with("alpha")
    target.click.assert_called_once()

    # Recording mode
    rec = SplitViewNarrator(
        app,
        "http://127.0.0.1:8080/ui",
        page=page,
        output_dir=tmp_path,
        record_mode=True,
    )
    rec.open()
    rec.fill("#name-input", "ab", caption="Type item name")
    assert page.keyboard.type.call_count == 2
