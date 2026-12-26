"""Testing utilities, narrative demo recorders, and terminal event capture.

Notes/Architectural Intent:
    Uses PEP 562 lazy ``__getattr__`` exports so loading the ``pytest11`` entry
    point (``hexaqual.adapters.testing.github_fixtures``) does not eagerly import
    narrator or rendering modules before ``pytest-cov`` attaches tracing.
"""

from typing import TYPE_CHECKING, Any

from hexaqual.utils.lazy_exports import get_lazy_dir, resolve_lazy_export

if TYPE_CHECKING:
    from hexaqual.adapters.testing.common import (
        DEFAULT_OUTPUT_DIR,
        BaseNarrator,
        atomic_write_text,
        format_vtt_time,
        is_record_demo,
        run_typer_command,
        save_page_video,
        write_vtt,
    )
    from hexaqual.adapters.testing.cursor import (
        CAPTION_BANNER_SCRIPT,
        VIRTUAL_CURSOR_SCRIPT,
        resolve_locator,
        smart_click,
    )
    from hexaqual.adapters.testing.events import TerminalEvent
    from hexaqual.adapters.testing.narrator import CliNarrator
    from hexaqual.adapters.testing.split_view import (
        SplitOrientation,
        SplitViewNarrator,
        build_split_view_html,
    )
    from hexaqual.adapters.testing.terminal import render_cli_demo_video
    from hexaqual.adapters.testing.web import WebNarrator

_LAZY_EXPORTS: dict[str, tuple[str, str | None]] = {
    "atomic_write_text": ("hexaqual.adapters.testing.common", "atomic_write_text"),
    "BaseNarrator": ("hexaqual.adapters.testing.common", "BaseNarrator"),
    "build_split_view_html": ("hexaqual.adapters.testing.split_view", "build_split_view_html"),
    "CAPTION_BANNER_SCRIPT": ("hexaqual.adapters.testing.cursor", "CAPTION_BANNER_SCRIPT"),
    "CliNarrator": ("hexaqual.adapters.testing.narrator", "CliNarrator"),
    "DEFAULT_OUTPUT_DIR": ("hexaqual.adapters.testing.common", "DEFAULT_OUTPUT_DIR"),
    "format_vtt_time": ("hexaqual.adapters.testing.common", "format_vtt_time"),
    "is_record_demo": ("hexaqual.adapters.testing.common", "is_record_demo"),
    "render_cli_demo_video": ("hexaqual.adapters.testing.terminal", "render_cli_demo_video"),
    "resolve_locator": ("hexaqual.adapters.testing.cursor", "resolve_locator"),
    "run_typer_command": ("hexaqual.adapters.testing.common", "run_typer_command"),
    "save_page_video": ("hexaqual.adapters.testing.common", "save_page_video"),
    "smart_click": ("hexaqual.adapters.testing.cursor", "smart_click"),
    "SplitOrientation": ("hexaqual.adapters.testing.split_view", "SplitOrientation"),
    "SplitViewNarrator": ("hexaqual.adapters.testing.split_view", "SplitViewNarrator"),
    "TerminalEvent": ("hexaqual.adapters.testing.events", "TerminalEvent"),
    "VIRTUAL_CURSOR_SCRIPT": ("hexaqual.adapters.testing.cursor", "VIRTUAL_CURSOR_SCRIPT"),
    "WebNarrator": ("hexaqual.adapters.testing.web", "WebNarrator"),
    "write_vtt": ("hexaqual.adapters.testing.common", "write_vtt"),
}


def __dir__() -> list[str]:
    """Return module globals and lazily declared public exports.

    Returns:
        Sorted list of exposed attribute names.
    """
    return get_lazy_dir(_LAZY_EXPORTS, globals())


def __getattr__(name: str) -> Any:
    """Lazily import testing exports on first attribute access.

    Args:
        name: Public attribute name requested from this package.

    Returns:
        Resolved module attribute.

    Raises:
        AttributeError: If ``name`` is not a declared public export.
    """
    return resolve_lazy_export(name, _LAZY_EXPORTS, __name__, globals())


__all__ = [
    "atomic_write_text",
    "BaseNarrator",
    "build_split_view_html",
    "CAPTION_BANNER_SCRIPT",
    "CliNarrator",
    "DEFAULT_OUTPUT_DIR",
    "format_vtt_time",
    "is_record_demo",
    "render_cli_demo_video",
    "resolve_locator",
    "run_typer_command",
    "save_page_video",
    "smart_click",
    "SplitOrientation",
    "SplitViewNarrator",
    "TerminalEvent",
    "VIRTUAL_CURSOR_SCRIPT",
    "WebNarrator",
    "write_vtt",
]
