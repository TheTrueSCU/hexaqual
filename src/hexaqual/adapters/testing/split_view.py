"""Synchronized side-by-side CLI + browser UI demo narrator (#106).

Notes/Architectural Intent:
    Reuses ``CliNarrator``'s ``TerminalEvent`` model and atomic ``.vtt`` writer
    while embedding the live target web UI in an ``<iframe>`` next to a
    JavaScript terminal pane driven by a single monotonic clock. Navigating or
    reloading inside the ``<iframe>`` preserves terminal history and captions.
"""

from __future__ import annotations

import asyncio
import html
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal

from typer.testing import CliRunner, Result

from hexaqual.adapters.testing.events import TerminalEvent
from hexaqual.adapters.testing.narrator import CliNarrator
from hexaqual.adapters.testing.terminal import _atomic_write_text

SplitOrientation = Literal["side-by-side", "stacked"]

_SPLIT_VIEW_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            background: #0d1117;
            color: #e6edf3;
            font-family: 'JetBrains Mono', 'Fira Code', Menlo, Monaco, monospace;
            height: 100vh;
            width: 100vw;
            overflow: hidden;
            display: flex;
            flex-direction: column;
        }}
        .split-container {{
            flex: 1 1 auto;
            display: flex;
            flex-direction: {flex_direction};
            min-height: 0;
            gap: 6px;
            padding: 6px;
        }}
        .pane {{
            display: flex;
            flex-direction: column;
            min-width: 0;
            min-height: 0;
            border-radius: 8px;
            overflow: hidden;
            border: 1px solid rgba(255,255,255,0.12);
            background: #161b22;
        }}
        .ui-pane {{ flex: {ui_ratio} 1 0%; background: #11161d; }}
        .cli-pane {{ flex: {cli_ratio} 1 0%; }}
        .pane-header {{
            background: #21262d;
            color: #8b949e;
            font-size: 12px;
            padding: 6px 12px;
            border-bottom: 1px solid rgba(255,255,255,0.08);
            font-family: system-ui, -apple-system, sans-serif;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        #hq-ui-frame {{
            flex: 1 1 auto;
            width: 100%;
            height: 100%;
            border: none;
            background: #0d1117;
        }}
        #hq-terminal-output {{
            flex: 1 1 auto;
            padding: 14px;
            overflow-y: auto;
            font-size: 13px;
            line-height: 1.5;
            white-space: pre-wrap;
            word-break: break-word;
        }}
        .hq-input {{ color: #58a6ff; font-weight: 600; }}
        .hq-output {{ color: #e6edf3; }}
        .hq-step {{ color: #7ee787; font-style: italic; margin-top: 6px; }}
        #hq-caption-bar {{
            flex: 0 0 auto;
            background: rgba(13, 17, 23, 0.96);
            color: #58a6ff;
            border-top: 1px solid rgba(255,255,255,0.14);
            padding: 8px 18px;
            min-height: 36px;
            font-family: system-ui, -apple-system, sans-serif;
            font-size: 15px;
            font-weight: 500;
            text-align: center;
        }}
    </style>
</head>
<body>
    <div class="split-container">
        <section class="pane ui-pane" aria-label="Web UI Pane">
            <div class="pane-header">
                <span>Web UI</span>
                <span>{url}</span>
            </div>
            <iframe id="hq-ui-frame" src="{url}" title="Target Web UI"></iframe>
        </section>
        <section class="pane cli-pane" aria-label="CLI Terminal Pane">
            <div class="pane-header">
                <span>CLI Terminal</span>
                <span>{title}</span>
            </div>
            <div id="hq-terminal-output"></div>
        </section>
    </div>
    <footer id="hq-caption-bar" aria-live="polite"></footer>
    <script>
        window.__hqAppendTerminal = function(kind, text) {{
            const out = document.getElementById('hq-terminal-output');
            if (!out) return;
            const span = document.createElement('span');
            span.className = kind === 'input' ? 'hq-input' : (kind === 'step' ? 'hq-step' : 'hq-output');
            span.textContent = text;
            out.appendChild(span);
            if (kind === 'step') out.appendChild(document.createElement('br'));
            out.scrollTop = out.scrollHeight;
        }};
        window.__hqSetCaption = function(text) {{
            const bar = document.getElementById('hq-caption-bar');
            if (bar) bar.textContent = text || '';
        }};
    </script>
</body>
</html>
"""


def build_split_view_html(
    url: str,
    *,
    title: str = "Split-View Demo",
    orientation: SplitOrientation = "side-by-side",
    split_ratio: tuple[int, int] = (50, 50),
) -> str:
    """Build the split-screen HTML wrapper pairing a web ``<iframe>`` with a CLI pane.

    Args:
        url: Target web application URL rendered inside ``#hq-ui-frame``.
        title: Window/pane display title.
        orientation: Layout orientation (``"side-by-side"`` or ``"stacked"``).
        split_ratio: Relative ``(ui_weight, cli_weight)`` flex weights.

    Returns:
        Complete HTML document string with JS hooks ``__hqAppendTerminal`` and
        ``__hqSetCaption``.

    Raises:
        ValueError: If either split ratio value is not positive.
    """
    ui_ratio, cli_ratio = split_ratio
    if ui_ratio <= 0 or cli_ratio <= 0:
        msg = f"split_ratio values must be positive integers, got {split_ratio}"
        raise ValueError(msg)
    flex_direction = "row" if orientation == "side-by-side" else "column"
    return _SPLIT_VIEW_HTML_TEMPLATE.format(
        title=html.escape(title, quote=True),
        url=html.escape(url, quote=True),
        flex_direction=flex_direction,
        ui_ratio=ui_ratio,
        cli_ratio=cli_ratio,
    )


class SplitViewNarrator:
    """Records synchronized CLI commands and a live browser UI pane in one timeline.

    Notes/Architectural Intent:
        1. Uses ``time.monotonic()`` as the single clock source for CLI events,
           UI step markers, and exported WebVTT captions.
        2. In normal CI mode (``RECORD_DEMO != 1``), executes CLI commands with
           zero artificial delays while still exposing ``ui_frame`` for assertions.
    """

    def __init__(
        self,
        app: Any,
        url: str,
        *,
        page: Any = None,
        output_name: str | None = None,
        output_dir: Path | None = None,
        bin_name: str | None = None,
        orientation: SplitOrientation = "side-by-side",
        split_ratio: tuple[int, int] = (50, 50),
        title: str | None = None,
        record_mode: bool | None = None,
    ) -> None:
        """Initialize a synchronized CLI + browser UI narrator.

        Args:
            app: Target Typer/Click CLI application instance.
            url: Base URL of the live web UI rendered in the iframe pane.
            page: Optional Playwright ``Page`` used for live rendering and video capture.
            output_name: Base artifact filename (without extension).
            output_dir: Directory for emitted ``.webm`` and ``.vtt`` artifacts.
            bin_name: Display CLI binary name (defaults to app name or ``"hexaqual"``).
            orientation: Pane layout (``"side-by-side"`` or ``"stacked"``).
            split_ratio: Relative ``(ui_weight, cli_weight)`` flex weights.
            title: Optional display title shown on the terminal pane header.
            record_mode: Explicit override for ``RECORD_DEMO`` environment detection.
        """
        self.app = app
        self.url = url
        self.page = page
        self.output_name = output_name or "split-demo"
        self.output_dir = output_dir or Path("docs/assets/demos")
        app_name = getattr(getattr(app, "info", None), "name", None)
        self.bin_name = bin_name or app_name or "hexaqual"
        self.orientation: SplitOrientation = orientation
        self.split_ratio = split_ratio
        self.title = title or f"{self.bin_name} Split-View Demo"
        self.record_mode = (
            bool(record_mode)
            if record_mode is not None
            else os.environ.get("RECORD_DEMO") in ("1", "true", "True")
        )
        self.runner = CliRunner()
        self._start_mono: float = time.monotonic()
        self.events: list[TerminalEvent] = []
        self.captions: list[tuple[float, float, str]] = []
        self._current_step_start: float | None = None
        self._current_step_text: str | None = None
        self._opened = False

    def _elapsed(self) -> float:
        """Return elapsed seconds on the shared monotonic timeline."""
        return max(0.0, time.monotonic() - self._start_mono)

    @property
    def ui_frame(self) -> Any:
        """Return Playwright ``FrameLocator`` targeting the embedded web UI iframe.

        Raises:
            RuntimeError: If no Playwright ``page`` was attached to this narrator.
        """
        if self.page is None:
            msg = "SplitViewNarrator.ui_frame requires an attached Playwright page."
            raise RuntimeError(msg)
        return self.page.frame_locator("#hq-ui-frame")

    def open(self) -> None:
        """Load the split-screen HTML wrapper onto the attached Playwright page."""
        if self.page is None or self._opened:
            return
        wrapper_html = build_split_view_html(
            self.url,
            title=self.title,
            orientation=self.orientation,
            split_ratio=self.split_ratio,
        )
        self.page.set_content(wrapper_html, wait_until="domcontentloaded")
        self._opened = True

    def step(self, title: str, *, record: bool = True) -> None:
        """Mark a new narrative step across both panes and the shared caption track.

        Args:
            title: Subtitle text displayed in the shared caption bar and ``.vtt`` file.
            record: When ``False``, skip recording this step.
        """
        if not record:
            return
        now = self._elapsed()
        if self._current_step_start is not None and self._current_step_text is not None:
            self.captions.append((self._current_step_start, now, self._current_step_text))
        self._current_step_start = now
        self._current_step_text = title

        if self.record_mode:
            self.events.append(TerminalEvent(event_type="step", payload=title, timestamp=now))
        if self.page is not None and self._opened:
            self.page.evaluate(
                "([t]) => window.__hqSetCaption && window.__hqSetCaption(t)", [title]
            )
            if self.record_mode:
                self.page.evaluate(
                    "([k, p]) => window.__hqAppendTerminal && window.__hqAppendTerminal(k, p)",
                    ["step", f"# {title}"],
                )

    def run_command(
        self,
        args: list[str],
        env: dict[str, str] | None = None,
        input: str | None = None,
        record: bool = True,
    ) -> Result:
        """Execute a CLI command and mirror input/output live into the terminal pane.

        Args:
            args: Command-line arguments passed to ``CliRunner.invoke``.
            env: Optional environment overrides.
            input: Optional stdin string.
            record: Whether to record the invocation and output.

        Returns:
            Typer/Click ``Result`` returned by ``CliRunner``.
        """
        cmd_line = f"$ {self.bin_name} {' '.join(args)}\n"
        if self.record_mode and record:
            self.events.append(
                TerminalEvent(event_type="input", payload=cmd_line, timestamp=self._elapsed())
            )
        if self.page is not None and self._opened and record:
            self.page.evaluate(
                "([k, p]) => window.__hqAppendTerminal && window.__hqAppendTerminal(k, p)",
                ["input", cmd_line],
            )

        try:
            asyncio.get_running_loop()
            loop_running = True
        except RuntimeError:
            loop_running = False

        if loop_running:
            with ThreadPoolExecutor(max_workers=1) as pool:
                res = pool.submit(self.runner.invoke, self.app, args, input=input, env=env).result()
        else:
            res = self.runner.invoke(self.app, args, input=input, env=env)

        output_text = res.stdout or ""
        if self.record_mode and record and output_text:
            self.events.append(
                TerminalEvent(event_type="output", payload=output_text, timestamp=self._elapsed())
            )
        if self.page is not None and self._opened and record and output_text:
            self.page.evaluate(
                "([k, p]) => window.__hqAppendTerminal && window.__hqAppendTerminal(k, p)",
                ["output", output_text],
            )
        return res

    def sync(self, delay_seconds: float = 0.6) -> None:
        """Pause briefly in ``RECORD_DEMO=1`` mode so viewers can observe state updates.

        Args:
            delay_seconds: Seconds to wait during demo recording (no-op in normal CI).
        """
        if self.record_mode and delay_seconds > 0:
            time.sleep(delay_seconds)

    def finish(self) -> dict[str, Path]:
        """Finalize recording and persist synchronized ``.vtt`` (and ``.webm`` if captured).

        Returns:
            Dictionary mapping artifact keys (``"vtt"``, optional ``"webm"``) to paths.
        """
        if not self.record_mode:
            return {}

        now = self._elapsed()
        if self._current_step_start is not None and self._current_step_text is not None:
            self.captions.append((self._current_step_start, now, self._current_step_text))
            self._current_step_start = None
            self._current_step_text = None

        self.output_dir.mkdir(parents=True, exist_ok=True)
        artifacts: dict[str, Path] = {}

        vtt_lines = ["WEBVTT", ""]
        for idx, (start_s, end_s, text) in enumerate(self.captions, start=1):
            vtt_lines.append(str(idx))
            vtt_lines.append(
                f"{CliNarrator._format_vtt_time(start_s)} --> {CliNarrator._format_vtt_time(end_s)}"
            )
            vtt_lines.append(text)
            vtt_lines.append("")
        vtt_path = self.output_dir / f"{self.output_name}.vtt"
        _atomic_write_text(vtt_path, "\n".join(vtt_lines), encoding="utf-8")
        artifacts["vtt"] = vtt_path

        video = getattr(self.page, "video", None) if self.page is not None else None
        if video is not None and hasattr(video, "path"):
            raw_video = Path(video.path())
            if raw_video.is_file():
                target_video = self.output_dir / f"{self.output_name}.webm"
                shutil.copy2(raw_video, target_video)
                artifacts["webm"] = target_video

        return artifacts


__all__ = [
    "build_split_view_html",
    "SplitOrientation",
    "SplitViewNarrator",
]
