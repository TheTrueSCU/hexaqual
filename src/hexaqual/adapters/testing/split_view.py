"""Synchronized side-by-side CLI + browser UI demo narrator (#106).

Notes/Architectural Intent:
    Reuses ``BaseNarrator``'s monotonic timeline and atomic ``.vtt`` writer,
    ``run_typer_command``, and ``smart_click`` while embedding the live target
    web UI in an ``<iframe>`` next to a JavaScript terminal pane. Navigating or
    reloading inside the ``<iframe>`` preserves terminal history and captions.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from typer.testing import CliRunner, Result

from hexaqual.adapters.testing.common import BaseNarrator, run_typer_command, save_page_video
from hexaqual.adapters.testing.cursor import resolve_locator, smart_click
from hexaqual.adapters.testing.events import TerminalEvent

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


class SplitViewNarrator(BaseNarrator):
    """Records synchronized CLI commands and a live browser UI pane in one timeline.

    Notes/Architectural Intent:
        1. Inherits ``BaseNarrator``'s ``time.monotonic()`` timeline so CLI events,
           UI step markers, and exported WebVTT captions share one clock source.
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
        super().__init__(
            output_name=output_name or "split-demo",
            output_dir=output_dir,
            record_mode=record_mode,
        )
        self.app = app
        self.url = url
        self.page = page
        app_name = getattr(getattr(app, "info", None), "name", None)
        self.bin_name = bin_name or app_name or "hexaqual"
        self.orientation: SplitOrientation = orientation
        self.split_ratio = split_ratio
        self.title = title or f"{self.bin_name} Split-View Demo"
        self.runner = CliRunner()
        self.events: list[TerminalEvent] = []
        self._opened = False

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
        """Load the split-screen HTML wrapper onto the attached Playwright page.

        Notes/Architectural Intent:
            Serves the wrapper HTML on a same-origin virtual path (``/__split_view__``)
            for HTTP(S) targets so Chromium preserves ``SameSite=Lax``/``Strict``
            session cookies inside the embedded iframe. Falls back to
            ``page.set_content()`` for non-HTTP(S) URLs or lightweight page doubles
            that do not implement ``route``/``goto``.
        """
        if self.page is None or self._opened:
            return
        wrapper_html = build_split_view_html(
            self.url,
            title=self.title,
            orientation=self.orientation,
            split_ratio=self.split_ratio,
        )
        parsed = urlsplit(self.url)
        route_fn = getattr(self.page, "route", None)
        goto_fn = getattr(self.page, "goto", None)
        if (
            parsed.scheme in ("http", "https")
            and parsed.netloc
            and callable(route_fn)
            and callable(goto_fn)
        ):
            wrapper_url = f"{parsed.scheme}://{parsed.netloc}/__split_view__"
            route_fn(
                wrapper_url,
                lambda route: route.fulfill(
                    status=200,
                    content_type="text/html; charset=utf-8",
                    body=wrapper_html,
                ),
            )
            goto_fn(wrapper_url, wait_until="domcontentloaded")
        else:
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
        now = self.record_caption_step(title)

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

    def locator(self, selector: str) -> Any:
        """Return a Playwright ``Locator`` scoped to the embedded UI iframe.

        Args:
            selector: CSS or Playwright selector string.

        Returns:
            Playwright ``Locator`` targeting ``selector`` inside ``self.ui_frame``.

        Raises:
            RuntimeError: If no Playwright ``page`` was attached to this narrator.
        """
        return self.ui_frame.locator(selector)

    def click(self, locator: Any, caption: str | None = None, steps: int = 35) -> None:
        """Click an element or selector inside the split-view UI iframe.

        Args:
            locator: Selector string or Playwright ``Locator`` inside ``self.ui_frame``.
            caption: Optional subtitle displayed before clicking.
            steps: Mouse interpolation steps used in recording mode.

        Raises:
            RuntimeError: If no Playwright ``page`` was attached to this narrator.
        """
        if self.page is None:
            msg = "SplitViewNarrator.click requires an attached Playwright page."
            raise RuntimeError(msg)
        if caption:
            self.step(caption)
        target = resolve_locator(self.ui_frame, locator)
        smart_click(self.page, target, steps=steps, record_mode=self.record_mode)

    def fill(self, locator: Any, value: str, caption: str | None = None) -> None:
        """Populate an input field or selector inside the embedded UI iframe.

        Args:
            locator: Selector string or Playwright input ``Locator`` inside ``self.ui_frame``.
            value: Text payload to type into the field.
            caption: Optional subtitle displayed before typing.

        Raises:
            RuntimeError: If no Playwright ``page`` was attached to this narrator.
        """
        if self.page is None:
            msg = "SplitViewNarrator.fill requires an attached Playwright page."
            raise RuntimeError(msg)
        if caption:
            self.step(caption)

        target = resolve_locator(self.ui_frame, locator)
        element = target.first if hasattr(target, "first") else target
        if not self.record_mode:
            element.fill(value)
            return

        self.click(element)
        element.fill("")
        for char in value:
            self.page.keyboard.type(char, delay=60)
        self.page.wait_for_timeout(400)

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
                TerminalEvent(event_type="input", payload=cmd_line, timestamp=self.elapsed())
            )
        if self.page is not None and self._opened and record:
            self.page.evaluate(
                "([k, p]) => window.__hqAppendTerminal && window.__hqAppendTerminal(k, p)",
                ["input", cmd_line],
            )

        res = run_typer_command(self.runner, self.app, args, env=env, input=input)

        output_text = res.stdout or ""
        if self.record_mode and record and output_text:
            self.events.append(
                TerminalEvent(event_type="output", payload=output_text, timestamp=self.elapsed())
            )
        if self.page is not None and self._opened and record and output_text:
            self.page.evaluate(
                "([k, p]) => window.__hqAppendTerminal && window.__hqAppendTerminal(k, p)",
                ["output", output_text],
            )
        return res

    def finish(self) -> dict[str, Path]:
        """Finalize recording and persist synchronized ``.vtt`` (and ``.webm`` if captured).

        Returns:
            Dictionary mapping artifact keys (``"vtt"``, optional ``"webm"``) to paths.
        """
        if not self.record_mode:
            return {}

        base_name = self.output_name or "split-demo"
        artifacts: dict[str, Path] = {"vtt": self.flush_captions(default_name=base_name)}

        saved_video = save_page_video(self.page, self.output_dir / f"{base_name}.webm")
        if saved_video is not None:
            artifacts["webm"] = saved_video

        return artifacts


__all__ = [
    "build_split_view_html",
    "SplitOrientation",
    "SplitViewNarrator",
]
