"""Shared timeline, WebVTT caption, and CLI execution helpers for demo narrators."""

from __future__ import annotations

import asyncio
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from typer.testing import CliRunner, Result

DEFAULT_OUTPUT_DIR = Path("docs/assets/demos")


def is_record_demo(override: bool | None = None) -> bool:
    """Determine whether demo recording mode is enabled.

    Args:
        override: Optional explicit boolean override. When ``None``, reads the
            ``RECORD_DEMO`` environment variable.

    Returns:
        ``True`` when recording is active, otherwise ``False``.

    Notes/Architectural Intent:
        Centralizing ``RECORD_DEMO`` parsing guarantees identical CI vs. recording
        behavior across ``CliNarrator``, ``WebNarrator``, ``SplitViewNarrator``,
        and ``smart_click``.
    """
    if override is not None:
        return bool(override)
    return os.environ.get("RECORD_DEMO") in ("1", "true", "True")


def atomic_write_text(path: Path | str, content: str, encoding: str = "utf-8") -> Path:
    """Atomically write text content to a destination file via a temporary sibling.

    Args:
        path: Destination file path.
        content: Text content to write.
        encoding: File encoding (defaults to ``"utf-8"``).

    Returns:
        Resolved ``Path`` written to disk.

    Raises:
        OSError: If directory creation, writing, or atomic replacement fails.

    Notes/Architectural Intent:
        Using write-then-replace avoids leaving truncated ``.vtt`` subtitle files
        if a Playwright recording session is interrupted.
    """
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destination.with_suffix(f"{destination.suffix}.tmp")
    tmp_path.write_text(content, encoding=encoding)
    tmp_path.replace(destination)
    return destination


def format_vtt_time(seconds: float) -> str:
    """Format an elapsed duration in seconds into a WebVTT timestamp.

    Args:
        seconds: Elapsed duration in seconds (negative values clamp to ``0.0``).

    Returns:
        Formatted ``HH:MM:SS.mmm`` timestamp string.

    Notes/Architectural Intent:
        Clamping negative inputs ensures monotonic subtitle cues even if callers
        supply manually adjusted timestamps.
    """
    clamped = max(0.0, seconds)
    whole_seconds = int(clamped)
    millis = round((clamped - whole_seconds) * 1000)
    if millis == 1000:
        whole_seconds += 1
        millis = 0
    hrs = whole_seconds // 3600
    mins = (whole_seconds % 3600) // 60
    secs = whole_seconds % 60
    return f"{hrs:02d}:{mins:02d}:{secs:02d}.{millis:03d}"


def write_vtt(captions: list[tuple[float, float, str]], output_path: Path | str) -> Path:
    """Serialize caption intervals to an atomic WebVTT subtitle file.

    Args:
        captions: Sequence of ``(start_seconds, end_seconds, text)`` tuples.
        output_path: Destination ``.vtt`` file path.

    Returns:
        Path to the written ``.vtt`` file.

    Raises:
        OSError: If writing the file fails.

    Notes/Architectural Intent:
        Unifies WebVTT serialization previously duplicated across CLI, web,
        terminal-renderer, and split-view recorders.
    """
    lines = ["WEBVTT", ""]
    for idx, (start_s, end_s, text) in enumerate(captions, start=1):
        lines.append(str(idx))
        lines.append(f"{format_vtt_time(start_s)} --> {format_vtt_time(end_s)}")
        lines.append(text)
        lines.append("")
    return atomic_write_text(output_path, "\n".join(lines), encoding="utf-8")


def run_typer_command(
    runner: CliRunner,
    app: Any,
    args: list[str],
    *,
    env: dict[str, str] | None = None,
    input: str | None = None,
) -> Result:
    """Invoke a Typer/Click app safely whether or not an asyncio event loop is running.

    Args:
        runner: Active ``CliRunner`` instance.
        app: Target Typer or Click application object.
        args: Command-line argument strings.
        env: Optional environment variable overrides.
        input: Optional stdin string payload.

    Returns:
        ``Result`` returned by ``CliRunner.invoke``.

    Notes/Architectural Intent:
        Playwright async tests and pytest-asyncio fixtures run with an active
        event loop; offloading ``CliRunner.invoke`` to a single worker thread
        prevents nested event-loop failures while keeping sync tests zero-overhead.
    """
    try:
        asyncio.get_running_loop()
        loop_running = True
    except RuntimeError:
        loop_running = False

    if loop_running:
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(runner.invoke, app, args, input=input, env=env).result()
    return runner.invoke(app, args, input=input, env=env)


class BaseNarrator:
    """Shared monotonic timeline, caption accumulator, and artifact writer base class.

    Notes/Architectural Intent:
        Uses ``time.monotonic()`` as the single clock source across all narrator
        modalities (CLI, Web, and Split-View) so exported ``.vtt`` cues never jump
        due to NTP or wall-clock adjustments.
    """

    def __init__(
        self,
        *,
        output_name: str | None = None,
        output_dir: Path | None = None,
        record_mode: bool | None = None,
    ) -> None:
        """Initialize shared narrator timeline state.

        Args:
            output_name: Base filename (without extension) for emitted artifacts.
            output_dir: Destination directory for emitted artifacts.
            record_mode: Explicit override for ``RECORD_DEMO`` environment detection.
        """
        self.output_name = output_name
        self.output_dir = output_dir or DEFAULT_OUTPUT_DIR
        self.record_mode = is_record_demo(record_mode)
        self._start_mono: float = time.monotonic()
        self.captions: list[tuple[float, float, str]] = []
        self._current_step_start: float | None = None
        self._current_step_text: str | None = None

    def elapsed(self) -> float:
        """Return elapsed seconds on the narrator's monotonic timeline.

        Returns:
            Non-negative elapsed seconds since creation or last ``reset_timeline()``.
        """
        return max(0.0, time.monotonic() - self._start_mono)

    def record_caption_step(self, title: str) -> float:
        """Close the previous caption interval (if any) and open a new one.

        Args:
            title: Subtitle text for the new narrative step.

        Returns:
            Monotonic timestamp (in elapsed seconds) when the new step started.
        """
        now = self.elapsed()
        if self._current_step_start is not None and self._current_step_text is not None:
            self.captions.append((self._current_step_start, now, self._current_step_text))
        self._current_step_start = now
        self._current_step_text = title
        return now

    def close_current_caption(self) -> float:
        """Finalize any currently active caption interval without starting a new one.

        Returns:
            Monotonic timestamp (in elapsed seconds) at which the interval closed.
        """
        now = self.elapsed()
        if self._current_step_start is not None and self._current_step_text is not None:
            self.captions.append((self._current_step_start, now, self._current_step_text))
            self._current_step_start = None
            self._current_step_text = None
        return now

    def flush_captions(self, default_name: str = "demo") -> Path:
        """Close any active caption interval and write accumulated captions to ``.vtt``.

        Args:
            default_name: Fallback base filename when ``output_name`` is ``None``.

        Returns:
            Path to the written ``.vtt`` file.

        Raises:
            OSError: If writing the subtitle file fails.
        """
        self.close_current_caption()
        base_name = self.output_name or default_name
        vtt_path = self.output_dir / f"{base_name}.vtt"
        return write_vtt(self.captions, vtt_path)

    def reset_timeline(self) -> None:
        """Clear accumulated captions and reset the monotonic clock to zero."""
        self.captions = []
        self._start_mono = time.monotonic()
        self._current_step_start = None
        self._current_step_text = None

    def sync(self, delay_seconds: float = 0.6) -> None:
        """Pause briefly in recording mode so viewers can observe state transitions.

        Args:
            delay_seconds: Seconds to sleep when ``record_mode`` is enabled.
        """
        if self.record_mode and delay_seconds > 0:
            time.sleep(delay_seconds)


def save_page_video(page: Any, target_path: Path) -> Path | None:
    """Finalize and persist a Playwright page's recorded ``.webm`` video.

    Args:
        page: Playwright ``Page`` instance (or ``None`` when running headless without Playwright).
        target_path: Destination ``.webm`` file path.

    Returns:
        Destination ``Path`` when a video file was written, otherwise ``None``.

    Notes/Architectural Intent:
        Playwright only flushes recorded WebM streams once the page closes. Closing
        the page before calling ``video.save_as(...)`` prevents 0-byte artifacts in
        both ``WebNarrator`` and ``SplitViewNarrator`` while staying compatible with
        simple mock objects that only expose ``video.path()``.
    """
    video = getattr(page, "video", None) if page is not None else None
    if video is None:
        return None
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if callable(getattr(video, "save_as", None)):
        is_closed = getattr(page, "is_closed", None)
        if callable(is_closed) and not is_closed():
            page.close()
        video.save_as(target_path)
        return target_path if target_path.is_file() else None
    if callable(getattr(video, "path", None)):
        raw_video = Path(video.path())
        if raw_video.is_file():
            shutil.copy2(raw_video, target_path)
            return target_path
    return None


__all__ = [
    "atomic_write_text",
    "BaseNarrator",
    "DEFAULT_OUTPUT_DIR",
    "format_vtt_time",
    "is_record_demo",
    "run_typer_command",
    "save_page_video",
    "write_vtt",
]
