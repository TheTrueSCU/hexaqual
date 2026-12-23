"""Executable narrator showcase demos for CliNarrator, WebNarrator, and SplitViewNarrator.

Notes/Architectural Intent:
    1. In normal CI runs, all three examples execute hermetically with zero
       artificial delays using in-memory Typer apps and ephemeral stdlib HTTP servers.
    2. When ``RECORD_DEMO=1`` is set, Playwright records ``.webm`` videos and
       WebVTT ``.vtt`` subtitle tracks directly into ``docs/assets/demos/`` for
       inclusion in ``docs/demos.md``.
"""

from __future__ import annotations

import html
import threading
from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
import typer

from hexaqual.adapters.testing import CliNarrator, SplitViewNarrator, WebNarrator, is_record_demo

DEMO_OUT_DIR = Path("docs/assets/demos")

_HELLO_WEB_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Hello World Demo</title>
  <style>
    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      font-family: system-ui, -apple-system, sans-serif;
      background: #0d1117;
      color: #e6edf3;
    }
    .card {
      background: #161b22;
      border: 1px solid #30363d;
      border-radius: 12px;
      padding: 2rem;
      width: 380px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
    }
    h1 { margin-top: 0; font-size: 1.4rem; }
    input {
      width: 100%;
      box-sizing: border-box;
      padding: 0.65rem 0.8rem;
      border-radius: 6px;
      border: 1px solid #30363d;
      background: #0d1117;
      color: #e6edf3;
      margin-bottom: 0.75rem;
      font-size: 1rem;
    }
    button {
      width: 100%;
      padding: 0.65rem 1rem;
      border: none;
      border-radius: 6px;
      background: #238636;
      color: #ffffff;
      font-size: 1rem;
      font-weight: 600;
      cursor: pointer;
    }
    #greeting {
      margin-top: 1rem;
      font-size: 1.15rem;
      color: #7ee787;
      min-height: 1.5rem;
    }
  </style>
</head>
<body>
  <main class="card">
    <h1>Hello World Web App</h1>
    <label for="name-input">Your name</label>
    <input id="name-input" type="text" placeholder="Enter your name" />
    <button id="greet-btn" type="button">Greet</button>
    <p id="greeting" aria-live="polite"></p>
  </main>
  <script>
    document.getElementById('greet-btn').addEventListener('click', () => {
      const value = document.getElementById('name-input').value.trim() || 'World';
      document.getElementById('greeting').textContent = `Hello, ${value}!`;
    });
  </script>
</body>
</html>
"""


def _render_crud_html(items: list[dict[str, str]]) -> str:
    """Render the minimal CRUD dashboard HTML reflecting the shared in-memory store."""
    rows = "".join(
        f"<tr><td>{html.escape(item['id'])}</td>"
        f"<td>{html.escape(item['name'])}</td>"
        f'<td><a class="del" href="/delete?id={html.escape(item["id"])}">Delete</a></td></tr>'
        for item in items
    )
    if not rows:
        rows = '<tr><td colspan="3" class="empty">No items yet.</td></tr>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>CRUD Dashboard</title>
  <style>
    body {{
      margin: 0;
      padding: 1.25rem;
      font-family: system-ui, -apple-system, sans-serif;
      background: #0d1117;
      color: #e6edf3;
    }}
    h1 {{ margin: 0 0 0.75rem; font-size: 1.2rem; }}
    .toolbar {{ display: flex; gap: 0.5rem; margin-bottom: 1rem; align-items: center; }}
    .badge {{
      background: #1f6feb;
      color: #fff;
      padding: 0.2rem 0.55rem;
      border-radius: 999px;
      font-size: 0.8rem;
      font-weight: 600;
    }}
    .btn {{
      background: #21262d;
      color: #e6edf3;
      border: 1px solid #30363d;
      border-radius: 6px;
      padding: 0.3rem 0.7rem;
      text-decoration: none;
      font-size: 0.85rem;
    }}
    table {{ width: 100%; border-collapse: collapse; background: #161b22; border-radius: 8px; overflow: hidden; }}
    th, td {{ padding: 0.55rem 0.75rem; border-bottom: 1px solid #30363d; text-align: left; font-size: 0.9rem; }}
    th {{ background: #21262d; color: #8b949e; }}
    .empty {{ color: #8b949e; font-style: italic; }}
    .del {{ color: #ff7b72; text-decoration: none; }}
  </style>
</head>
<body>
  <h1>Items Dashboard</h1>
  <div class="toolbar">
    <span class="badge" id="item-count">{len(items)} item(s)</span>
    <a class="btn" id="refresh-btn" href="/">Refresh</a>
  </div>
  <table>
    <thead><tr><th>ID</th><th>Name</th><th>Action</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</body>
</html>
"""


@contextmanager
def _serve_html(handler_cls: type[BaseHTTPRequestHandler]) -> Generator[str]:
    """Start an ephemeral localhost HTTP server on a free port and shut it down on exit."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    host, port = server.server_address[:2]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _make_hello_cli() -> typer.Typer:
    """Create a minimal Hello World Typer application for ``CliNarrator``."""
    app = typer.Typer(name="hello", add_completion=False)

    @app.command()
    def greet(name: str = "World") -> None:
        """Print a friendly greeting."""
        typer.echo(f"Hello, {name}!")

    return app


def _make_crud_cli(store: list[dict[str, str]]) -> typer.Typer:
    """Create a minimal CRUD Typer CLI backed by a shared in-memory item list."""
    app = typer.Typer(name="items", add_completion=False)

    @app.command("list")
    def list_items() -> None:
        """List all stored items."""
        if not store:
            typer.echo("(empty)")
            return
        for item in store:
            typer.echo(f"{item['id']}: {item['name']}")

    @app.command("add")
    def add_item(item_id: str, name: str) -> None:
        """Add an item to the store."""
        store.append({"id": item_id, "name": name})
        typer.echo(f"Added {item_id}: {name}")

    @app.command("delete")
    def delete_item(item_id: str) -> None:
        """Remove an item by ID."""
        before = len(store)
        store[:] = [item for item in store if item["id"] != item_id]
        if len(store) < before:
            typer.echo(f"Deleted {item_id}")
        else:
            typer.echo(f"Not found: {item_id}")

    return app


@contextmanager
def _playwright_page(
    *,
    record_mode: bool,
    tmp_path: Path,
    viewport: dict[str, int] | None = None,
) -> Generator[Any]:
    """Open a Playwright Chromium page with optional video recording."""
    from playwright.sync_api import sync_playwright

    size = viewport or {"width": 1280, "height": 720}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context_kwargs: dict[str, Any] = {"viewport": size}
        if record_mode:
            context_kwargs["record_video_dir"] = str(tmp_path / "video")
            context_kwargs["record_video_size"] = size
        context = browser.new_context(**context_kwargs)
        page = context.new_page()
        try:
            yield page
        finally:
            if not page.is_closed():
                page.close()
            context.close()
            browser.close()


@pytest.mark.demo
def test_example_cli_narrator_hello_world(tmp_path: Path) -> None:
    """Example 1: Record a minimal Hello World CLI app with CliNarrator."""
    record_mode = is_record_demo()
    out_dir = DEMO_OUT_DIR if record_mode else tmp_path
    narrator = CliNarrator(
        _make_hello_cli(),
        output_name="example-cli-hello",
        output_dir=out_dir,
        bin_name="hello",
    )

    # --8<-- [start:cli-example]
    narrator.step("Run the default Hello World greeting")
    res_default = narrator.run_command([])
    assert res_default.exit_code == 0
    assert res_default.stdout.strip() == "Hello, World!"

    narrator.step("Pass a custom --name option")
    res_custom = narrator.run_command(["--name", "Hexaqual"])
    assert res_custom.exit_code == 0
    assert res_custom.stdout.strip() == "Hello, Hexaqual!"

    artifacts = narrator.finish()
    # --8<-- [end:cli-example]
    if record_mode:
        assert artifacts["vtt"].is_file()
        assert artifacts["webm"].is_file()
    else:
        assert artifacts == {}


@pytest.mark.demo
def test_example_web_narrator_hello_world(tmp_path: Path) -> None:
    """Example 2: Record a captioned Hello World webpage with WebNarrator."""
    record_mode = is_record_demo()
    out_dir = DEMO_OUT_DIR if record_mode else tmp_path

    class _HelloHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = _HELLO_WEB_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            return

    with (
        _serve_html(_HelloHandler) as url,
        _playwright_page(record_mode=record_mode, tmp_path=tmp_path) as page,
    ):
        narrator = WebNarrator(
            page,
            output_name="example-web-hello",
            output_dir=out_dir,
            record_mode=record_mode,
        )
        # --8<-- [start:web-example]
        narrator.goto(url, caption="Open the Hello World web app")
        assert narrator.locator("h1").text_content() == "Hello World Web App"
        assert narrator.locator("#greeting").text_content() == ""

        narrator.fill("#name-input", "Hexaqual", caption="Type a name")
        assert narrator.locator("#name-input").input_value() == "Hexaqual"

        narrator.click("#greet-btn", caption="Click Greet to update the page")
        greeting_text = narrator.locator("#greeting").text_content()
        assert greeting_text == "Hello, Hexaqual!"
        narrator.sync(0.8)

        artifacts = narrator.finish()
        # --8<-- [end:web-example]
        if record_mode:
            assert artifacts["vtt"].is_file()
            assert artifacts["webm"].stat().st_size > 0
        else:
            assert artifacts == {}


@pytest.mark.demo
def test_example_split_view_narrator_crud(tmp_path: Path) -> None:
    """Example 3: Record a CRUD CLI + live HTML dashboard with SplitViewNarrator."""
    record_mode = is_record_demo()
    out_dir = DEMO_OUT_DIR if record_mode else tmp_path
    store: list[dict[str, str]] = []

    class _CrudHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/delete":
                item_id = parse_qs(parsed.query).get("id", [""])[0]
                store[:] = [item for item in store if item["id"] != item_id]
                self.send_response(302)
                self.send_header("Location", "/")
                self.end_headers()
                return
            body = _render_crud_html(store).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            return

    with (
        _serve_html(_CrudHandler) as url,
        _playwright_page(record_mode=record_mode, tmp_path=tmp_path) as page,
    ):
        narrator = SplitViewNarrator(
            _make_crud_cli(store),
            url,
            page=page,
            output_name="example-split-crud",
            output_dir=out_dir,
            bin_name="items",
            title="items CRUD Demo",
            record_mode=record_mode,
        )
        narrator.open()

        # --8<-- [start:split-example]
        narrator.step("Start with an empty store")
        list_empty = narrator.run_command(["list"])
        assert list_empty.exit_code == 0
        assert list_empty.stdout.strip() == "(empty)"
        assert narrator.locator("#item-count").text_content() == "0 item(s)"
        assert "No items yet." in (narrator.locator("tbody").text_content() or "")
        narrator.sync(0.6)

        narrator.step("Create two items from the CLI")
        add_alpha = narrator.run_command(["add", "1", "alpha"])
        add_beta = narrator.run_command(["add", "2", "beta"])
        assert add_alpha.exit_code == 0
        assert add_alpha.stdout.strip() == "Added 1: alpha"
        assert add_beta.exit_code == 0
        assert add_beta.stdout.strip() == "Added 2: beta"
        assert store == [{"id": "1", "name": "alpha"}, {"id": "2", "name": "beta"}]
        narrator.sync(0.8)

        narrator.click("#refresh-btn", caption="Refresh dashboard")
        assert narrator.locator("#item-count").text_content() == "2 item(s)"
        rows_after_add = narrator.locator("tbody").text_content() or ""
        assert "alpha" in rows_after_add
        assert "beta" in rows_after_add
        narrator.sync(0.8)

        narrator.step("Delete an item via the CLI and verify live UI sync")
        del_alpha = narrator.run_command(["delete", "1"])
        assert del_alpha.exit_code == 0
        assert del_alpha.stdout.strip() == "Deleted 1"
        assert [item["id"] for item in store] == ["2"]
        narrator.sync(0.8)

        narrator.click("#refresh-btn", caption="Confirm item removed")
        assert narrator.locator("#item-count").text_content() == "1 item(s)"
        rows_after_delete = narrator.locator("tbody").text_content() or ""
        assert "alpha" not in rows_after_delete
        assert "beta" in rows_after_delete

        # Unrecorded edge-case assertions verify CLI state without cluttering the demo
        missing_res = narrator.run_command(["delete", "999"], record=False)
        assert missing_res.exit_code == 0
        assert missing_res.stdout.strip() == "Not found: 999"
        assert [item["id"] for item in store] == ["2"]
        narrator.sync(1.0)

        artifacts = narrator.finish()
        # --8<-- [end:split-example]
        if record_mode:
            assert artifacts["vtt"].is_file()
            assert artifacts["webm"].stat().st_size > 0
        else:
            assert artifacts == {}
