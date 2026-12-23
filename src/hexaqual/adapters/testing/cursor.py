"""Playwright virtual cursor, caption banner scripts, and smooth click helpers."""

from __future__ import annotations

from typing import Any

from hexaqual.adapters.testing.common import is_record_demo

VIRTUAL_CURSOR_SCRIPT = """
(() => {
    let mouseX = 100;
    let mouseY = 100;
    let cursor = null;
    let isPressed = false;

    window.addEventListener('mousemove', (e) => {
        mouseX = e.clientX;
        mouseY = e.clientY;
        if (cursor) {
            cursor.style.left = mouseX + 'px';
            cursor.style.top = mouseY + 'px';
        }
    }, { passive: true });

    window.addEventListener('mousedown', () => {
        isPressed = true;
        if (cursor) {
            cursor.style.backgroundColor = 'rgba(16, 185, 129, 0.9)';
            cursor.style.transform = 'translate(-50%, -50%) scale(1.4)';
        }
    }, { passive: true });

    window.addEventListener('mouseup', () => {
        isPressed = false;
        if (cursor) {
            cursor.style.backgroundColor = 'rgba(239, 68, 68, 0.8)';
            cursor.style.transform = 'translate(-50%, -50%) scale(1.0)';
        }
    }, { passive: true });

    const initCursor = () => {
        if (document.getElementById('playwright-virtual-cursor')) return;

        cursor = document.createElement('div');
        cursor.id = 'playwright-virtual-cursor';
        cursor.style.position = 'fixed';
        cursor.style.left = mouseX + 'px';
        cursor.style.top = mouseY + 'px';
        cursor.style.width = '24px';
        cursor.style.height = '24px';
        cursor.style.borderRadius = '50%';
        cursor.style.backgroundColor = isPressed ? 'rgba(16, 185, 129, 0.9)' : 'rgba(239, 68, 68, 0.8)';
        cursor.style.border = '3px solid #fff';
        cursor.style.boxShadow = '0 0 10px rgba(0,0,0,0.5), 0 0 5px rgba(239, 68, 68, 0.8)';
        cursor.style.pointerEvents = 'none';
        cursor.style.zIndex = '2147483647';
        cursor.style.transition = 'transform 0.1s ease-out, background-color 0.1s ease';
        cursor.style.transform = isPressed ? 'translate(-50%, -50%) scale(1.4)' : 'translate(-50%, -50%) scale(1.0)';

        const root = document.documentElement || document.body;
        if (root) {
            root.appendChild(cursor);
        }
    };

    const interval = setInterval(() => {
        const parent = document.documentElement || document.body;
        if (parent) {
            initCursor();
            clearInterval(interval);
        }
    }, 50);

    window.addEventListener('DOMContentLoaded', initCursor);
})();
"""

CAPTION_BANNER_SCRIPT = """
(() => {
    const initBanner = () => {
        if (document.getElementById('hexaqual-caption-banner')) return;
        const banner = document.createElement('div');
        banner.id = 'hexaqual-caption-banner';
        banner.style.position = 'fixed';
        banner.style.bottom = '32px';
        banner.style.left = '50%';
        banner.style.transform = 'translateX(-50%)';
        banner.style.backgroundColor = 'rgba(15, 23, 42, 0.92)';
        banner.style.color = '#ffffff';
        banner.style.padding = '12px 24px';
        banner.style.borderRadius = '8px';
        banner.style.fontSize = '17px';
        banner.style.fontFamily = 'system-ui, -apple-system, sans-serif';
        banner.style.fontWeight = '500';
        banner.style.boxShadow = '0 10px 25px rgba(0, 0, 0, 0.5)';
        banner.style.border = '1px solid rgba(255, 255, 255, 0.15)';
        banner.style.backdropFilter = 'blur(8px)';
        banner.style.zIndex = '2147483646';
        banner.style.display = 'none';
        banner.style.transition = 'opacity 0.2s ease-in-out';
        banner.style.pointerEvents = 'none';
        banner.style.maxWidth = '80%';
        banner.style.textAlign = 'center';

        const root = document.documentElement || document.body;
        if (root) root.appendChild(banner);
    };

    window.addEventListener('DOMContentLoaded', initBanner);
    setInterval(() => {
        const root = document.documentElement || document.body;
        if (root) initBanner();
    }, 100);
})();
"""


def resolve_locator(scope: Any, target: Any) -> Any:
    """Resolve a selector string against a Playwright scope or return an existing locator.

    Args:
        scope: Playwright ``Page`` or ``FrameLocator`` providing ``.locator(selector)``.
        target: CSS/Playwright selector string or pre-built ``Locator`` object.

    Returns:
        Resolved Playwright ``Locator`` (or original ``target`` when non-string).
    """
    return scope.locator(target) if isinstance(target, str) else target


def smart_click(
    page: Any,
    locator: Any,
    *,
    steps: int = 35,
    record_mode: bool | None = None,
) -> None:
    """Emulate smooth mouse movement and click feedback for recorded browser demos.

    Args:
        page: Active Playwright ``Page`` instance.
        locator: Target Playwright ``Locator`` or element handle.
        steps: Number of mouse interpolation steps for smooth cursor travel.
        record_mode: Explicit override for ``RECORD_DEMO`` environment detection.

    Notes/Architectural Intent:
        Uses duck-typed ``Any`` annotations rather than importing ``playwright`` at
        module import time so minimal ``hexaqual`` installs and ``pytest11`` startup
        remain free of optional browser dependencies.
    """
    active = is_record_demo(record_mode)
    element = locator.first if hasattr(locator, "first") else locator

    if not active:
        element.click()
        return

    element.scroll_into_view_if_needed()
    box = element.bounding_box()
    if not box:
        element.click()
        return

    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2

    page.mouse.move(x, y, steps=steps)
    page.wait_for_timeout(800)

    page.mouse.down()
    page.wait_for_timeout(300)
    page.mouse.up()
    page.wait_for_timeout(600)


__all__ = [
    "CAPTION_BANNER_SCRIPT",
    "resolve_locator",
    "smart_click",
    "VIRTUAL_CURSOR_SCRIPT",
]
