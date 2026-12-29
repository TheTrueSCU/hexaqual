"""Unit tests for shared narrator timeline, WebVTT, and CLI execution helpers."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer
from typer.testing import CliRunner

from hexaqual.adapters.testing.common import (
    BaseNarrator,
    atomic_write_text,
    format_vtt_time,
    is_record_demo,
    run_typer_command,
    write_vtt,
)


def test_is_record_demo_env_and_override(monkeypatch) -> None:
    """Verify explicit overrides take precedence over RECORD_DEMO env parsing."""
    monkeypatch.delenv("RECORD_DEMO", raising=False)
    assert is_record_demo() is False
    assert is_record_demo(True) is True

    monkeypatch.setenv("RECORD_DEMO", "true")
    assert is_record_demo() is True
    assert is_record_demo(False) is False


def test_format_vtt_time_clamps_and_rolls_over() -> None:
    """Verify WebVTT timestamps handle negatives and millisecond rounding rollover."""
    assert format_vtt_time(-2.5) == "00:00:00.000"
    assert format_vtt_time(0.0) == "00:00:00.000"
    assert format_vtt_time(3661.234) == "01:01:01.234"
    assert format_vtt_time(59.9999) == "00:01:00.000"


def test_atomic_write_text_and_write_vtt(tmp_path: Path) -> None:
    """Verify atomic text and WebVTT writers produce expected UTF-8 output."""
    text_path = tmp_path / "nested" / "note.txt"
    written = atomic_write_text(text_path, "hello")
    assert written == text_path
    assert written.read_text(encoding="utf-8") == "hello"

    vtt_path = tmp_path / "demo.vtt"
    out = write_vtt([(0.0, 1.5, "Step 1"), (1.5, 3.0, "Step 2")], vtt_path)
    content = out.read_text(encoding="utf-8")
    assert content.startswith("WEBVTT\n\n1\n00:00:00.000 --> 00:00:01.500\nStep 1\n")
    assert "2\n00:00:01.500 --> 00:00:03.000\nStep 2\n" in content


def test_run_typer_command_sync_and_running_loop() -> None:
    """Verify run_typer_command works both synchronously and inside asyncio loops."""
    app = typer.Typer()

    @app.command()
    def echo(msg: str) -> None:
        typer.echo(f"echo:{msg}")

    runner = CliRunner()
    sync_res = run_typer_command(runner, app, ["sync"])
    assert sync_res.exit_code == 0
    assert "echo:sync" in sync_res.stdout

    async def invoke_in_loop():
        return run_typer_command(runner, app, ["async"])

    async_res = asyncio.run(invoke_in_loop())
    assert async_res.exit_code == 0
    assert "echo:async" in async_res.stdout


def test_base_narrator_timeline_lifecycle(tmp_path: Path) -> None:
    """Verify BaseNarrator records, flushes, resets, and syncs cleanly."""
    narrator = BaseNarrator(output_name="base", output_dir=tmp_path, record_mode=True)
    narrator.record_caption_step("First")
    narrator.record_caption_step("Second")
    vtt_path = narrator.flush_captions()
    content = vtt_path.read_text(encoding="utf-8")
    assert "First" in content
    assert "Second" in content
    assert len(narrator.captions) == 2

    narrator.sync(0.001)
    narrator.reset_timeline()
    assert narrator.captions == []
    assert narrator.elapsed() >= 0.0


def test_testing_package_lazy_exports() -> None:
    """Verify PEP 562 lazy exports resolve public symbols and reject unknown names."""
    import pytest

    import hexaqual.adapters.testing as testing_pkg

    assert testing_pkg.WebNarrator.__name__ == "WebNarrator"
    assert testing_pkg.CliNarrator.__name__ == "CliNarrator"
    assert testing_pkg.SplitViewNarrator.__name__ == "SplitViewNarrator"
    with pytest.raises(AttributeError, match="no attribute 'NoSuchThing'"):
        _ = testing_pkg.NoSuchThing


def test_save_page_video_paths(tmp_path: Path) -> None:
    """Verify save_page_video handles save_as, path() fallback, and missing video."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from hexaqual.adapters.testing.common import save_page_video

    assert save_page_video(None, tmp_path / "none.webm") is None
    assert save_page_video(SimpleNamespace(video=None), tmp_path / "no-vid.webm") is None

    # save_as path closes open page before saving
    target_save_as = tmp_path / "saved.webm"
    page = MagicMock()
    page.is_closed.return_value = False
    page.video.save_as.side_effect = lambda dst: Path(dst).write_bytes(b"saved-bytes")
    assert save_page_video(page, target_save_as) == target_save_as
    page.close.assert_called_once()
    assert target_save_as.read_bytes() == b"saved-bytes"

    # path() fallback copies existing file
    raw = tmp_path / "raw.webm"
    raw.write_bytes(b"raw-bytes")
    target_copy = tmp_path / "copied.webm"
    page_fallback = SimpleNamespace(video=SimpleNamespace(path=lambda: str(raw)))
    assert save_page_video(page_fallback, target_copy) == target_copy
    assert target_copy.read_bytes() == b"raw-bytes"


def test_format_vtt_time_property_invariants() -> None:
    """Verify format_vtt_time maintains HH:MM:SS.mmm alignment across arbitrary floats."""
    import re

    from hypothesis import given, settings
    from hypothesis import strategies as st

    pattern = re.compile(r"^\d{2,}:\d{2}:\d{2}\.\d{3}$")

    @given(seconds=st.floats(min_value=-1e6, max_value=1e7, allow_nan=False, allow_infinity=False))
    @settings(max_examples=100, deadline=None)
    def _check(seconds: float) -> None:
        formatted = format_vtt_time(seconds)
        assert pattern.match(formatted) is not None
        hh, mm, rest = formatted.split(":")
        ss, mmm = rest.split(".")
        assert 0 <= int(mm) < 60
        assert 0 <= int(ss) < 60
        assert 0 <= int(mmm) < 1000
        if seconds <= 0.0:
            assert formatted == "00:00:00.000"
        _ = hh

    _check()
    # Explicit millisecond rollover boundary
    assert format_vtt_time(0.9995) == "00:00:01.000"
    assert format_vtt_time(3599.9999) == "01:00:00.000"


def test_run_typer_command_in_loop_propagates_exception() -> None:
    """Verify run_typer_command propagates runner exceptions cleanly from worker thread."""
    from unittest.mock import MagicMock

    import pytest

    runner = MagicMock(spec=CliRunner)
    runner.invoke.side_effect = RuntimeError("worker boom")
    app = typer.Typer()

    async def invoke_failing() -> None:
        run_typer_command(runner, app, ["fail"])

    with pytest.raises(RuntimeError, match="worker boom"):
        asyncio.run(invoke_failing())


def test_atomic_write_text_propagates_replace_failure(tmp_path: Path, monkeypatch) -> None:
    """Verify atomic_write_text raises OSError when replace() fails without corrupting destination."""
    import pytest

    dest = tmp_path / "keep.vtt"
    dest.write_text("original", encoding="utf-8")

    def _fail_replace(self: Path, target: Path) -> Path:
        raise OSError("EXDEV cross-device link")

    monkeypatch.setattr(Path, "replace", _fail_replace)
    with pytest.raises(OSError, match="EXDEV"):
        atomic_write_text(dest, "updated")

    assert dest.read_text(encoding="utf-8") == "original"
