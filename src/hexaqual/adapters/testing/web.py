"""Captioned browser UI demo narrator and WebVTT exporter for Playwright recordings."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hexaqual.adapters.testing.common import BaseNarrator, save_page_video
from hexaqual.adapters.testing.cursor import (
    CAPTION_BANNER_SCRIPT,
    VIRTUAL_CURSOR_SCRIPT,
    resolve_locator,
    smart_click,
)


class WebNarrator(BaseNarrator):
    """Orchestrates captioned browser actions, virtual cursor motion, and WebVTT export.

    Notes/Architectural Intent:
        1. In standard CI / test mode, executes browser interactions at native speed
           with zero artificial delays or injected scripts.
        2. In demo recording mode (``RECORD_DEMO=1``), injects the virtual cursor and
           on-screen subtitle banner, animates cursor travel via ``smart_click``, and
           exports synchronized ``.vtt`` (plus ``.webm`` when Playwright video is active).
    """

    def __init__(
        self,
        page: Any,
        output_name: str | None = None,
        *,
        output_dir: Path | None = None,
        record_mode: bool | None = None,
    ) -> None:
        """Initialize a browser demo narrator attached to a Playwright page.

        Args:
            page: Active Playwright ``Page`` instance.
            output_name: Base filename (without extension) for emitted artifacts.
            output_dir: Destination directory for generated demo artifacts.
            record_mode: Explicit override for ``RECORD_DEMO`` environment detection.
        """
        super().__init__(
            output_name=output_name,
            output_dir=output_dir,
            record_mode=record_mode,
        )
        self.page = page

        if self.record_mode:
            self.page.add_init_script(VIRTUAL_CURSOR_SCRIPT)
            self.page.add_init_script(CAPTION_BANNER_SCRIPT)

    def step(self, caption: str, *, record: bool = True) -> None:
        """Mark a new narrative step with an on-screen subtitle banner and VTT cue.

        Args:
            caption: Human-readable narration explaining the current action.
            record: When ``False``, skip updating captions and the overlay banner.
        """
        if not record:
            return

        self.record_caption_step(caption)

        if not self.record_mode:
            return

        self._render_banner(caption)
        self.page.wait_for_timeout(400)

    def goto(self, url: str, caption: str | None = None) -> None:
        """Navigate to a URL with optional step caption.

        Args:
            url: Target page URL.
            caption: Optional subtitle shown before and refreshed after navigation.
        """
        if caption:
            self.step(caption)
        self.page.goto(url)
        if self.record_mode:
            self.page.wait_for_timeout(600)
            if caption:
                self._render_banner(caption)

    def _render_banner(self, caption: str) -> None:
        """Display ``caption`` in the injected overlay banner without creating a VTT cue."""
        payload = json.dumps(caption)
        self.page.evaluate(
            f"""(() => {{
                const banner = document.getElementById('hexaqual-caption-banner');
                if (banner) {{
                    banner.innerText = {payload};
                    banner.style.display = 'block';
                    banner.style.opacity = '1';
                }}
            }})();"""
        )

    def locator(self, selector: str) -> Any:
        """Return a Playwright ``Locator`` scoped to the attached page.

        Args:
            selector: CSS or Playwright selector string.

        Returns:
            Playwright ``Locator`` targeting ``selector`` on ``self.page``.
        """
        return self.page.locator(selector)

    def click(self, locator: Any, caption: str | None = None, steps: int = 35) -> None:
        """Click a target element or selector with smooth cursor interpolation when recording.

        Args:
            locator: Selector string, Playwright ``Locator``, or element target.
            caption: Optional narration text for this click.
            steps: Mouse interpolation steps used in recording mode.
        """
        if caption:
            self.step(caption)
        target = resolve_locator(self.page, locator)
        smart_click(self.page, target, steps=steps, record_mode=self.record_mode)

    def fill(self, locator: Any, value: str, caption: str | None = None) -> None:
        """Populate an input field or selector with human-like typing cadence in recording mode.

        Args:
            locator: Selector string or Playwright input locator.
            value: Text payload to type into the field.
            caption: Optional narration text for this action.
        """
        if caption:
            self.step(caption)

        target = resolve_locator(self.page, locator)
        element = target.first if hasattr(target, "first") else target

        if not self.record_mode:
            element.fill(value)
            return

        self.click(element)
        element.fill("")
        for char in value:
            self.page.keyboard.type(char, delay=60)
        self.page.wait_for_timeout(400)

    def finish(self) -> dict[str, Path]:
        """Finalize the recording and persist ``.vtt`` (and ``.webm`` if captured).

        Returns:
            Dictionary mapping artifact keys (``"vtt"``, optional ``"webm"``) to paths.
            Returns an empty dictionary when ``record_mode`` is ``False``.
        """
        if not self.record_mode:
            return {}

        self.page.wait_for_timeout(1000)
        base_name = self.output_name or "demo"
        artifacts: dict[str, Path] = {"vtt": self.flush_captions(default_name=base_name)}

        saved_video = save_page_video(self.page, self.output_dir / f"{base_name}.webm")
        if saved_video is not None:
            artifacts["webm"] = saved_video

        return artifacts


__all__ = [
    "WebNarrator",
]
