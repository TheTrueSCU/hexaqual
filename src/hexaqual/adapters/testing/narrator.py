"""Feature demo narrator and Playwright terminal video recorder for CLI commands."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from typer.testing import CliRunner, Result

from hexaqual.adapters.testing.common import BaseNarrator, run_typer_command
from hexaqual.adapters.testing.events import TerminalEvent
from hexaqual.adapters.testing.terminal import render_cli_demo_video


class CliNarrator(BaseNarrator):
    """Orchestrates structured narrative CLI execution, step recording, and video rendering.

    Notes/Architectural Intent:
        1. In standard CI/unit test mode, runs instantly with zero delay via in-memory CliRunner.
        2. In demo recording mode (``RECORD_DEMO=1``), captures keystrokes, output tokens, and
           narrative steps, and directly renders a fixed-window, auto-scrolling ``.webm`` video
           via Playwright.
    """

    def __init__(
        self,
        app: Any,
        output_name: str | None = None,
        output_dir: Path | None = None,
        width: int = 100,
        height: int = 24,
        bin_name: str | None = None,
        record_mode: bool | None = None,
    ) -> None:
        """Initialize CLI narrator attached to a Typer or Click application.

        Args:
            app: Target Typer application instance.
            output_name: Base filename (without extension) for saving recordings.
            output_dir: Target output directory for generated demo artifacts.
            width: Terminal column width.
            height: Terminal row height.
            bin_name: Display binary name for recorded command lines (defaults to app name or 'hexaqual').
            record_mode: Explicit override for ``RECORD_DEMO`` environment detection.

        Notes/Architectural Intent:
            Configurable ``bin_name`` allows narrating commands from across the hexa- family
            of tools (e.g., hexaflow, hexaqual, hexastack, hq) with accurate terminal prompts.
        """
        super().__init__(
            output_name=output_name,
            output_dir=output_dir,
            record_mode=record_mode,
        )
        self.app = app
        self.width = width
        self.height = height
        app_name = getattr(getattr(app, "info", None), "name", None)
        self.bin_name = bin_name or app_name or "hexaqual"
        self.runner = CliRunner()
        self.events: list[TerminalEvent] = []
        self._segment_count: int = 0
        self.segments: dict[str, dict[str, Path]] = {}

    def step(self, title: str, *, record: bool = True) -> None:
        """Mark a new narrative step in the CLI demo recording.

        Args:
            title: Human-readable narrative explanation shown in subtitle banner.
            record: Whether to emit the step subtitle and recording marker (defaults to True).
        """
        if not record:
            return

        now = self.record_caption_step(title)
        if self.record_mode:
            self.events.append(TerminalEvent(event_type="step", payload=title, timestamp=now))

    def run_command(
        self,
        args: list[str],
        env: dict[str, str] | None = None,
        input: str | None = None,
        record: bool = True,
    ) -> Result:
        """Execute a CLI command within the active Typer application.

        Args:
            args: Command-line argument strings.
            env: Optional environment variables.
            input: Optional stdin input string.
            record: Whether to record this command invocation and output (defaults to True).

        Returns:
            CliRunner Result containing exit code, stdout, and stderr.
        """
        cmd_str = f"{self.bin_name} {' '.join(args)}"

        if self.record_mode and record:
            self.events.append(
                TerminalEvent(
                    event_type="input",
                    payload=f"$ {cmd_str}\n",
                    timestamp=self.elapsed(),
                )
            )

        res = run_typer_command(self.runner, self.app, args, env=env, input=input)

        if self.record_mode and record and res.stdout:
            self.events.append(
                TerminalEvent(
                    event_type="output",
                    payload=res.stdout,
                    timestamp=self.elapsed(),
                )
            )

        return res

    def _collect_segment_artifacts(self) -> dict[str, Path]:
        """Flatten recorded segment artifact maps with latest segment shortcuts."""
        all_artifacts: dict[str, Path] = {}
        for seg_name, arts in self.segments.items():
            for key, value in arts.items():
                all_artifacts[f"{seg_name}_{key}"] = value
        if self.segments:
            all_artifacts.update(list(self.segments.values())[-1])
        return all_artifacts

    def checkpoint_segment(self, name: str | None = None) -> dict[str, Path]:
        """Flush the current recording segment to video and subtitle artifacts.

        Args:
            name: Suffix or name for this segment.

        Returns:
            Dictionary containing paths to generated segment artifacts ('webm', 'vtt').
        """
        self._segment_count += 1
        if name:
            segment_name = (
                f"{self.output_name}-{name}"
                if self.output_name and not name.startswith(f"{self.output_name}-")
                else name
            )
        else:
            base = self.output_name or "cli-demo"
            segment_name = f"{base}-segment-{self._segment_count}"

        if not self.record_mode:
            self.events = []
            self.reset_timeline()
            return {}

        self.close_current_caption()
        self.output_dir.mkdir(parents=True, exist_ok=True)

        if self.events:
            base_ts = self.events[0].timestamp
            segment_events = [
                TerminalEvent(
                    event_type=e.event_type,
                    payload=e.payload,
                    timestamp=max(0.0, e.timestamp - base_ts),
                )
                for e in self.events
            ]
        else:
            segment_events = []

        video_path = self.output_dir / f"{segment_name}.webm"
        video_file, vtt_file = render_cli_demo_video(
            events=segment_events,
            output_path=video_path,
            title=f"{self.bin_name} CLI — {segment_name}",
        )
        artifacts = {"webm": video_file, "vtt": vtt_file}
        self.segments[segment_name] = artifacts

        self.events = []
        self.reset_timeline()
        return artifacts

    def finish(self) -> dict[str, Path]:
        """Finalize the recording and render video and caption artifacts.

        Returns:
            Dictionary containing paths to generated artifact files (e.g. 'webm', 'vtt').
        """
        if not self.record_mode:
            return {}

        if self.events:
            if self._segment_count > 0:
                self.checkpoint_segment("final")
                return self._collect_segment_artifacts()

            base_name = self.output_name or "cli-demo"
            vtt_path = self.flush_captions(default_name=base_name)
            video_path = self.output_dir / f"{base_name}.webm"
            render_cli_demo_video(
                events=self.events,
                output_path=video_path,
                title=f"{self.bin_name} CLI — {base_name}",
            )
            return {"vtt": vtt_path, "webm": video_path}

        return self._collect_segment_artifacts()


__all__ = [
    "CliNarrator",
    "TerminalEvent",
]
