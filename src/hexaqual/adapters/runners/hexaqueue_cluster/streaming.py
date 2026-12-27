"""SSE telemetry streaming, polling, cancellation, and callback mixin."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import signal
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
from rich.console import Console

if TYPE_CHECKING:
    from hexaqual.ports.testing import TestingRunnerPort

logger = logging.getLogger(__name__)


class _ClusterStreamingMixin:
    """Mixin managing cluster job submission, SSE streaming, polling, and cancellation."""

    if TYPE_CHECKING:
        _local_delegate: TestingRunnerPort
        _run_id_file: Path | None
        _console: Console
        _err_console: Console
        _client: httpx.Client | None
        _cluster_url: str
        _base_url: str
        _timeout: float
        _timeout_seconds: float
        _poll_interval: float
        _poll_interval_seconds: float
        _heartbeat_interval: float
        _last_status_snapshot: tuple[Any, ...] | None
        _last_print_time: float
        _last_cancel_succeeded: bool

        def _get_headers(self, *, force_refresh_oidc: bool = False) -> dict[str, str]:
            raise NotImplementedError

        def _build_client(self) -> httpx.Client:
            raise NotImplementedError

        def _find_repo_root(self, start_dir: Path) -> Path:
            raise NotImplementedError

    def _write_active_run_id(self, run_id: str) -> None:
        """Persist the active remote run ID to ``_run_id_file`` if configured."""
        if self._run_id_file is None:
            return
        with contextlib.suppress(OSError):
            self._run_id_file.parent.mkdir(parents=True, exist_ok=True)
            self._run_id_file.write_text(f"{run_id}\n", encoding="utf-8")

    def _clear_active_run_id(self, run_id: str) -> None:
        """Remove ``_run_id_file`` when empty or still holding ``run_id``."""
        if self._run_id_file is None or not self._run_id_file.exists():
            return
        with contextlib.suppress(OSError):
            current = self._run_id_file.read_text(encoding="utf-8").strip()
            if not current or current == run_id:
                self._run_id_file.unlink()

    def _is_async_mode(self) -> bool:
        """Return True when ``HEXAQUEUE_ACTION_MODE`` requests async submission."""
        return os.environ.get("HEXAQUEUE_ACTION_MODE", "sync").strip().lower() == "async"

    def _register_github_callback(self, client: httpx.Client, run_id: str) -> bool:
        """Register GitHub correlation metadata for async completion callbacks.

        Args:
            client: Active HTTP client targeting the cluster controller.
            run_id: Accepted Hexaqueue run identifier.

        Returns:
            True if callback registration succeeded or no GitHub correlation
            metadata was present; False if the server rejected registration.
        """
        repo = os.environ.get("HEXAQUEUE_GH_REPOSITORY", "").strip()
        head_sha = os.environ.get("HEXAQUEUE_GH_HEAD_SHA", "").strip()
        gh_run_id = os.environ.get("HEXAQUEUE_GH_RUN_ID", "").strip()
        if not (repo and head_sha and gh_run_id):
            return True

        callback_payload: dict[str, Any] = {
            "repository": repo,
            "head_sha": head_sha,
            "gh_run_id": gh_run_id,
            "callback_kind": (
                os.environ.get("HEXAQUEUE_GH_CALLBACK_KIND", "repository_dispatch").strip()
                or "repository_dispatch"
            ),
        }
        pr_raw = os.environ.get("HEXAQUEUE_GH_PR_NUMBER", "").strip()
        if pr_raw.isdigit():
            callback_payload["pr_number"] = int(pr_raw)

        callback_url = f"{self._cluster_url}/v1/runs/{run_id}/callbacks/github"
        try:
            resp = client.post(
                callback_url,
                json=callback_payload,
                headers=self._get_headers(force_refresh_oidc=True),
            )
            if resp.status_code == 401:
                self._err_console.print(
                    "[yellow]Async callback registration returned HTTP 401; "
                    "retrying once with refreshed OIDC token.[/yellow]"
                )
                resp = client.post(
                    callback_url,
                    json=callback_payload,
                    headers=self._get_headers(force_refresh_oidc=True),
                )
        except httpx.HTTPError as exc:
            self._err_console.print(
                f"[yellow]Async callback registration failed ({exc}); falling back to sync polling.[/yellow]"
            )
            return False

        if resp.status_code not in (200, 201, 202, 204):
            self._err_console.print(
                f"[yellow]Async callback registration returned HTTP {resp.status_code}; "
                "falling back to sync polling.[/yellow]"
            )
            return False
        return True

    def _submit_and_stream(self, run_id: str, payload: dict[str, Any]) -> int:
        """Submit run specification to Hexaqueue and stream progress (or exit early in async mode)."""
        client = self._build_client()
        should_close = self._client is None
        submit_url = f"{self._cluster_url}/v1/runs"

        self._console.print(
            f"[bold blue]Submitting workload to Hexaqueue cluster:[/bold blue] {run_id}"
        )
        self._last_status_snapshot = None
        self._last_print_time = 0.0
        self._last_cancel_succeeded = False
        submitted = False
        exit_code = 1
        try:
            try:
                resp = client.post(submit_url, json=payload, headers=self._get_headers())
                if resp.status_code not in (200, 201):
                    self._err_console.print(
                        f"[bold red]Cluster run submission failed ({resp.status_code}):[/bold red] {resp.text}"
                    )
                    return 1
            except httpx.HTTPError as exc:
                self._err_console.print(
                    f"[bold red]Failed to connect to Hexaqueue cluster:[/bold red] {exc}"
                )
                return 1

            submitted = True
            self._write_active_run_id(run_id)
            self._emit_step_summary(run_id, payload)
            if self._is_async_mode() and self._register_github_callback(client, run_id):
                self._console.print(
                    f"[bold green]Async mode active:[/bold green] {run_id} submitted; exiting without polling."
                )
                exit_code = 0
                return 0
            exit_code = self._stream_run_progress(client=client, run_id=run_id)
            return exit_code
        finally:
            if submitted and (exit_code in (0, 1) or self._last_cancel_succeeded):
                self._clear_active_run_id(run_id)
            if should_close:
                client.close()

    def _emit_step_summary(self, run_id: str, payload: dict[str, Any]) -> None:
        """Append run and job inspection CLI commands to GITHUB_STEP_SUMMARY."""
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
        if not summary_path:
            return
        jobs = payload.get("jobs", [])
        job_ids = [str(j["id"]) for j in jobs if isinstance(j, dict) and j.get("id")]
        lines = [
            f"### Hexaqueue Remote Run: `{run_id}`\n",
            f"- **Run Status**: `hq status {run_id}`",
            "- **Live Monitor**: `hq top`",
        ]
        for job_id in job_ids[:10]:
            lines.append(f"- **Job Logs**: `hq logs {job_id}`")
        if len(job_ids) > 10:
            lines.append(f"- _...and {len(job_ids) - 10} more jobs (`hq status {run_id}`)_")
        with (
            contextlib.suppress(OSError),
            Path(summary_path).open("a", encoding="utf-8") as fh,
        ):
            fh.write("\n".join(lines) + "\n\n")

    def _post_cancel_request(self, client: httpx.Client, run_id: str, timeout: float) -> bool:
        """Send a single run-cancellation POST request and return True on acceptance."""
        cancel_resp = client.post(
            f"{self._cluster_url}/v1/runs/{run_id}/cancel",
            headers=self._get_headers(),
            timeout=timeout,
        )
        if cancel_resp.status_code in (200, 202, 204, 404):
            return True
        self._err_console.print(
            f"Warning: Remote run cancellation returned status {cancel_resp.status_code}",
            style="yellow",
            markup=False,
        )
        return False

    def _cancel_remote_run(self, client: httpx.Client, run_id: str) -> bool:
        """Best-effort cancellation of a remote Hexaqueue run."""
        try:
            return self._post_cancel_request(client, run_id, timeout=5.0)
        except Exception as initial_exc:
            reported_exc: Exception = initial_exc
            if self._client is None:
                try:
                    with httpx.Client(
                        base_url=self._cluster_url,
                        headers=self._get_headers(),
                        timeout=3.0,
                    ) as retry_client:
                        return self._post_cancel_request(retry_client, run_id, timeout=3.0)
                except Exception as retry_exc:
                    reported_exc = retry_exc
            self._err_console.print(
                f"Warning: Failed to cancel remote run {run_id}: {reported_exc}",
                style="yellow",
                markup=False,
            )
            return False

    @staticmethod
    def _install_interrupt_handlers() -> dict[int, Any]:
        """Install KeyboardInterrupt signal traps on the main thread."""
        if threading.current_thread() is not threading.main_thread():
            return {}

        def _raise_interrupt(_signum: int, _frame: Any) -> None:
            raise KeyboardInterrupt

        signals_to_trap = [signal.SIGINT, signal.SIGTERM]
        if hasattr(signal, "SIGHUP"):
            signals_to_trap.append(signal.SIGHUP)
        return {sig: signal.signal(sig, _raise_interrupt) for sig in signals_to_trap}

    @staticmethod
    def _restore_signal_handlers(prev_handlers: dict[int, Any]) -> None:
        """Restore previously registered main-thread signal handlers."""
        for sig, handler in prev_handlers.items():
            signal.signal(sig, handler)

    def _consume_sse_stream(
        self,
        client: httpx.Client,
        run_id: str,
        start_time: float,
    ) -> int | None:
        """Read SSE run status events until completion, overall timeout, or fallback."""
        stream_url = f"{self._cluster_url}/v1/runs/{run_id}/stream"
        params = {"poll_interval": self._poll_interval, "timeout": self._timeout}
        read_timeout = (
            max(1.0, min(max(float(self._poll_interval) * 3, 15.0), float(self._timeout)))
            if self._timeout > 0
            else float(self._timeout)
        )
        stream_timeout = httpx.Timeout(timeout=float(self._timeout), read=read_timeout)
        try:
            with client.stream(
                "GET",
                stream_url,
                params=params,
                headers=self._get_headers(),
                timeout=stream_timeout,
            ) as stream_resp:
                if stream_resp.status_code != 200:
                    return None
                for line in stream_resp.iter_lines():
                    if time.time() - start_time > self._timeout:
                        break
                    if not line or not line.startswith("data: "):
                        continue
                    outcome_code = self._process_sse_data(line[6:].strip())
                    if outcome_code is not None:
                        return outcome_code
        except Exception as exc:
            logger.debug("SSE streaming connection interrupted (%s), falling back to polling", exc)
        return None

    def _stream_run_progress(self, client: httpx.Client, run_id: str) -> int:
        """Stream SSE run progress pulses, falling back to polling if necessary."""
        start_time = time.time()
        prev_handlers = self._install_interrupt_handlers()
        try:
            outcome_code = self._consume_sse_stream(
                client=client, run_id=run_id, start_time=start_time
            )
            if outcome_code is not None:
                return outcome_code
            return self._poll_run_progress(client=client, run_id=run_id, start_time=start_time)
        except KeyboardInterrupt:
            self._err_console.print(
                f"[yellow]Interrupted; cancelling remote Hexaqueue run {run_id}...[/yellow]"
            )
            self._last_cancel_succeeded = self._cancel_remote_run(client, run_id)
            return 130
        finally:
            self._restore_signal_handlers(prev_handlers)

    def _process_sse_data(self, raw_data: str) -> int | None:
        """Parse SSE JSON payload and print status pulses."""
        try:
            data = json.loads(raw_data)
        except json.JSONDecodeError:
            return None

        state = data.get("state")
        completed = data.get("completed_jobs", 0)
        total = data.get("total_jobs", 1)
        failed = data.get("failed_jobs", 0)
        running = data.get("running_jobs", 0)
        outcome = data.get("outcome")

        snapshot = (state, completed, total, running, failed)
        is_terminal = state == "DONE" or outcome is not None
        now = time.monotonic()
        should_print = (
            is_terminal
            or snapshot != self._last_status_snapshot
            or (now - self._last_print_time) >= self._heartbeat_interval
        )
        if should_print:
            self._last_status_snapshot = snapshot
            self._last_print_time = now
            timestamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
            self._console.print(
                f"[dim][Hexaqueue {timestamp}][/dim] State: [cyan]{state}[/cyan] | "
                f"Progress: [green]{completed}/{total}[/green] completed, "
                f"[yellow]{running}[/yellow] running, "
                f"[red]{failed}[/red] failed"
            )

        if is_terminal:
            if outcome in ("FAILED", "failed", "CANCELLED", "cancelled"):
                err = data.get("error") or data.get("failure_reason") or data.get("message")
                if err:
                    self._err_console.print(f"[bold red]Run failure details:[/bold red] {err}")
            return self._outcome_to_exit_code(outcome)
        return None

    def _poll_run_progress(
        self, client: httpx.Client, run_id: str, start_time: float | None = None
    ) -> int:
        """Poll run status endpoint periodically until completion."""
        poll_url = f"{self._cluster_url}/v1/runs/{run_id}"
        if start_time is None:
            start_time = time.time()

        while True:
            if time.time() - start_time > self._timeout:
                self._last_cancel_succeeded = self._cancel_remote_run(client, run_id)
                self._err_console.print(
                    f"[bold red]Run {run_id} timed out after {self._timeout}s[/bold red]"
                )
                return 2

            with contextlib.suppress(httpx.HTTPError):
                resp = client.get(poll_url, headers=self._get_headers())
                if resp.status_code == 200:
                    data = resp.json()
                    exit_code = self._process_sse_data(json.dumps(data))
                    if exit_code is not None:
                        return exit_code

            time.sleep(self._poll_interval)

    @staticmethod
    def _outcome_to_exit_code(outcome: str | None) -> int:
        """Map Hexaqueue RunOutcome to process exit code."""
        if outcome in ("COMPLETED", "completed", "SUCCEEDED", "succeeded"):
            return 0
        if outcome in ("FAILED", "failed"):
            return 1
        if outcome in ("TIMED_OUT", "timed_out"):
            return 2
        if outcome in ("CANCELLED", "cancelled"):
            return 130
        return 1

    # --- Delegated Local Methods ---
