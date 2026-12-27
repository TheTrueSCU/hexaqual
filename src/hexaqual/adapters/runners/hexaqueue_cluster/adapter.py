"""Hexaqueue cluster execution adapter for distributed test and mutation runs.

Notes/Architectural Intent:
    Encapsulates remote job submission, Server-Sent Events (SSE) telemetry streaming,
    and log ingestion against a remote Hexaqueue batch cluster via HTTP/SSE.
    Implements TestingRunnerPort by translating local pytest/gremlins invocations into
    Hexaqueue JobSpec DAGs while delegating local file inspection and git diff
    analysis to a local TestingRunnerPort delegate.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import urllib.parse
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from rich.console import Console

from hexaqual.adapters.runners.hexaqueue_cluster.mutation import _MutationJobMixin
from hexaqual.adapters.runners.hexaqueue_cluster.streaming import _ClusterStreamingMixin
from hexaqual.adapters.runners.testing_runner import SubprocessTestingRunnerAdapter
from hexaqual.domain.imports import optional_dependency
from hexaqual.domain.testing import MutationEngine
from hexaqual.ports.testing import TestingRunnerPort

logger = logging.getLogger(__name__)


__all__ = [
    "HexaqueueClusterRunnerAdapter",
]


def _is_pytest_hexaqueue_installed() -> bool:
    """Check if pytest-hexaqueue plugin is installed in current Python environment."""
    return optional_dependency("pytest_hexaqueue") is not None


class HexaqueueClusterRunnerAdapter(_MutationJobMixin, _ClusterStreamingMixin, TestingRunnerPort):
    """Remote runner adapter submitting test and mutation workloads to a Hexaqueue cluster."""

    def __init__(
        self,
        cluster_url: str = "http://localhost:8000",
        user_id: str = "default",
        elevate: bool = False,
        token: str | None = None,
        poll_interval: float = 0.5,
        timeout: float | None = None,
        base_runner: TestingRunnerPort | None = None,
        console: Console | None = None,
        http_client: httpx.Client | None = None,
        run_id_file: Path | str | None = None,
    ) -> None:
        """Initialize Hexaqueue cluster runner adapter.

        Args:
            cluster_url: Base HTTP URL of Hexaqueue Server (e.g. 'http://localhost:8000').
            user_id: Submitting user account or identity.
            elevate: Whether to request administrative elevation.
            token: Optional bearer token for authenticated cluster access.
            poll_interval: Interval in seconds between SSE pulses or polling checks.
            timeout: Maximum overall timeout in seconds for remote job execution (defaults to env HEXAQUEUE_TIMEOUT or 1800.0s).
            base_runner: Optional local delegate for static inspection and git diffs.
            console: Optional Rich Console for progress reporting.
            http_client: Optional preconfigured httpx.Client (e.g. for testing with MockTransport).
            run_id_file: Optional file path where the active run ID is recorded for
                external CI cancellation cleanup (defaults to env ``HEXAQUEUE_RUN_ID_FILE``).

        Notes/Architectural Intent:
            Decouples test execution and mutation crunching from local compute by dispatching
            workloads over HTTP/SSE. Delegates local tasks (git diff extraction, coverage file
            reading) to an underlying base runner.
        """
        self._cluster_url = cluster_url.rstrip("/")
        self._user_id = user_id
        self._elevate = elevate
        self._token = token
        self._poll_interval = poll_interval
        if timeout is not None:
            self._timeout = timeout
        else:
            env_timeout = os.environ.get("HEXAQUEUE_TIMEOUT")
            self._timeout = float(env_timeout) if env_timeout else 1800.0
        if run_id_file is not None:
            self._run_id_file: Path | None = Path(run_id_file)
        else:
            env_run_id_file = os.environ.get("HEXAQUEUE_RUN_ID_FILE", "").strip()
            self._run_id_file = Path(env_run_id_file) if env_run_id_file else None
        self._base_runner = base_runner or SubprocessTestingRunnerAdapter()
        self._console = console or Console()
        self._err_console = console if console is not None else Console(stderr=True)
        self._client = http_client
        self._heartbeat_interval = 30.0
        self._last_status_snapshot: tuple[Any, int, int, int, int] | None = None
        self._last_print_time: float = 0.0
        self._last_cancel_succeeded: bool = False
        self._validate_security()

    def _validate_security(self) -> None:
        """Enforce TLS for remote credential transmission (CWE-319)."""
        if not self._token:
            return
        parsed = urllib.parse.urlsplit(self._cluster_url)
        hostname = (parsed.hostname or "").lower()
        is_local = hostname in (
            "localhost",
            "127.0.0.1",
            "::1",
            "testcluster",
            "local-cluster",
        )
        if parsed.scheme.lower() == "http" and not is_local:
            raise ValueError(
                f"Insecure transport: Bearer token cannot be transmitted over unencrypted HTTP ({self._cluster_url}). "
                "Use HTTPS for remote cluster authentication."
            )

    def _fetch_github_oidc_token(self, *, force_refresh: bool = False) -> str | None:
        """Fetch a short-lived GitHub Actions OIDC JWT for submission attribution."""
        if force_refresh:
            self._cached_github_oidc_token = None
        else:
            cached = getattr(self, "_cached_github_oidc_token", None)
            if isinstance(cached, str) and cached:
                return cached
        request_url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL", "").strip()
        request_token = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "").strip()
        if not request_url or not request_token:
            return None
        audience = (
            os.environ.get("HEXAQUEUE_GITHUB_OIDC_AUDIENCE", "hexaqueue").strip() or "hexaqueue"
        )
        separator = "&" if "?" in request_url else "?"
        target_url = f"{request_url}{separator}audience={urllib.parse.quote(audience, safe='')}"
        try:
            resp = httpx.get(
                target_url,
                headers={
                    "Authorization": f"Bearer {request_token}",
                    "Accept": "application/json",
                },
                timeout=10.0,
            )
            if resp.status_code == 200:
                payload = resp.json()
                token = str(payload.get("value") or "").strip() if isinstance(payload, dict) else ""
                if token:
                    self._cached_github_oidc_token = token
                    return token
        except (httpx.HTTPError, OSError, ValueError):
            # OIDC token endpoint unreachable or returned malformed JSON; caller falls back to unauthenticated headers.
            return None
        return None

    def _get_headers(self, *, force_refresh_oidc: bool = False) -> dict[str, str]:
        """Construct HTTP request headers for Hexaqueue REST API."""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Hexaqueue-User": self._user_id,
            "X-Hexaqueue-Elevate": "true" if self._elevate else "false",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if self._elevate:
            admin_token = os.environ.get("HEXAQUEUE_ADMIN_TOKEN", "").strip()
            if admin_token:
                headers["X-Hexaqueue-Admin-Token"] = admin_token
        oidc_token = self._fetch_github_oidc_token(force_refresh=force_refresh_oidc)
        if oidc_token:
            headers["X-Hexaqueue-GitHub-OIDC"] = oidc_token
        return headers

    def _build_client(self) -> httpx.Client:
        """Create or return an active HTTP client instance."""
        if self._client is not None:
            return self._client
        return httpx.Client(
            base_url=self._cluster_url,
            headers=self._get_headers(),
            timeout=self._timeout,
        )

    def _find_repo_root(self, start_dir: Path) -> Path:
        """Find the enclosing git repository root directory."""
        current = start_dir.resolve()
        while current != current.parent:
            if (current / ".git").exists():
                return current
            current = current.parent
        return start_dir.resolve()

    def _stage_workspace_collateral(self, client: httpx.Client, workspace_dir: Path) -> str | None:
        """Stage repository workspace into cluster CAS and return registered collateral ID.

        Args:
            client: HTTP client connected to Hexaqueue server.
            workspace_dir: Package or repository directory to package.

        Returns:
            Registered CAS collateral bundle ID, or None if archiver is unavailable.
        """
        archiver_mod = optional_dependency("pytest_hexaqueue.adapters.git_archiver")
        if archiver_mod is None:
            msg = (
                "pytest-hexaqueue is not installed in the active environment; "
                "workspace collateral cannot be staged for remote workers. "
                "Install 'hexaqual[cluster]' to enable remote collateral staging."
            )
            logger.warning(msg)
            self._err_console.print(f"Warning: {msg}", style="yellow", markup=False)
            return None

        repo_root = self._find_repo_root(workspace_dir)
        try:
            archiver = archiver_mod.GitWorkspaceArchiver()
            archive_bytes, sha256 = archiver.archive_workspace(repo_root)
        except Exception as exc:
            logger.debug("Failed to package workspace archive: %s", exc)
            return None

        clean_sha = sha256.strip().lower()
        try:
            resp = client.get(
                f"{self._cluster_url}/api/v1/collateral/checksum/{clean_sha}",
                headers=self._get_headers(),
            )
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict):
                    cid = data.get("id") or (data.get("bundle", {}) or {}).get("id")
                    if cid:
                        return str(cid)
        except Exception as exc:
            logger.debug("CAS cache check failed (%s), proceeding to stage", exc)

        stage_headers = dict(self._get_headers())
        stage_headers["Content-Type"] = "application/octet-stream"
        stage_headers["X-Collateral-Name"] = f"{repo_root.name}.tar.gz"
        stage_headers["X-Collateral-SHA256"] = clean_sha

        try:
            resp = client.post(
                f"{self._cluster_url}/api/v1/collateral/stage",
                content=archive_bytes,
                headers=stage_headers,
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                if isinstance(data, dict):
                    cid = data.get("id") or (data.get("bundle", {}) or {}).get("id")
                    if cid:
                        return str(cid)
        except Exception as exc:
            logger.warning("Failed to stage workspace collateral to cluster: %s", exc)

        return None

    def run_mutation_testing(
        self,
        package_dir: Path | Sequence[Path],
        engine: MutationEngine = MutationEngine.GREMLINS,
        reset_cache: bool = False,
        workers: int | str | None = None,
        numprocesses: int | str | None = None,
        batch_size: int | None = None,
        report_file: Path | None = None,
        targets: Sequence[str] | None = None,
        operators: Sequence[str] | None = None,
        mutant_timeout: int | None = None,
        prescan_workers: int | None = None,
        coverage_timeout: int | None = None,
    ) -> int:
        """Run mutation testing on a remote Hexaqueue cluster.

        Args:
            package_dir: Directory path or sequence of package directories to mutate.
            engine: Mutation engine to use (e.g. GREMLINS or MUTMUT).
            reset_cache: Whether to clear incremental analysis cache.
            workers: Number of mutation workers (or 'auto') during mutation phase.
            numprocesses: Pytest-xdist worker count for baseline test execution.
            batch_size: Number of gremlins per worker batch.
            report_file: Path to write the JSON report.
            targets: Optional explicit relative source file paths to mutate.
            operators: Optional subset of gremlin mutation operator names.
            mutant_timeout: Optional per-mutant timeout in seconds.
            prescan_workers: Optional sharded coverage pre-scan worker count.
            coverage_timeout: Optional coverage pre-scan timeout in seconds.

        Returns:
            Exit code of remote mutation testing process (0 for success, non-zero on failure).

        Raises:
            httpx.HTTPError: If network communication with Hexaqueue cluster fails critically.

        Notes/Architectural Intent:
            Converts local mutation flags into a Hexaqueue JobSpec DAG, submits it to
            POST /v1/runs, streams progress via SSE (or polling fallback), and maps
            cluster RunOutcome to process returncode. Supports scheduling multiple packages
            within a single unified run DAG to maximize cluster worker utilization.
        """
        pkg_list = [package_dir] if isinstance(package_dir, Path) else list(package_dir)

        if not pkg_list:
            return 0

        client = self._build_client()
        first_pkg = pkg_list[0]
        repo_root = self._find_repo_root(first_pkg)
        collateral_id = self._stage_workspace_collateral(client, first_pkg)

        env_run_id = os.environ.get("HEXAQUEUE_RUN_ID", "").strip()
        if len(pkg_list) == 1:
            run_id = env_run_id or f"mut-{first_pkg.name}-{uuid4().hex[:8]}"
            run_name = (
                f"CI Run [{env_run_id}]" if env_run_id else f"Mutation Testing [{first_pkg.name}]"
            )
            tags = [f"package:{first_pkg.name}", "type:mutation"]
        else:
            run_id = env_run_id or f"mut-multi-{uuid4().hex[:8]}"
            run_name = (
                f"CI Run [{env_run_id}]"
                if env_run_id
                else f"Mutation Testing [{len(pkg_list)} packages]"
            )
            tags = ["type:mutation", *(f"package:{p.name}" for p in pkg_list)]

        all_job_specs: list[dict[str, Any]] = []
        for pkg in pkg_list:
            job_specs = self._build_mutation_job_specs(
                run_id=run_id,
                package_dir=pkg,
                repo_root=repo_root,
                collateral_id=collateral_id,
                engine=engine,
                reset_cache=reset_cache,
                workers=workers,
                numprocesses=numprocesses,
                batch_size=batch_size,
                report_file=report_file,
                targets=targets,
                operators=operators,
                mutant_timeout=mutant_timeout,
                prescan_workers=prescan_workers,
                coverage_timeout=coverage_timeout,
            )
            all_job_specs.extend(job_specs)

        submission_payload = {
            "run_spec": {
                "id": run_id,
                "name": run_name,
                "tags": tags,
            },
            "jobs": all_job_specs,
            "dependencies": {},
            "user_id": self._user_id,
            "elevate": self._elevate,
        }

        return self._submit_and_stream(run_id=run_id, payload=submission_payload)

    def execute_pytest(
        self,
        test_nodes: list[str],
        extra_args: list[str] | None = None,
        cwd: Path | None = None,
    ) -> int:
        """Run pytest with specific test node IDs on the remote cluster.

        Args:
            test_nodes: List of pytest test node ID targets.
            extra_args: Extra CLI arguments passed to pytest.
            cwd: Optional working directory for pytest execution.

        Returns:
            Exit code of pytest execution.

        Raises:
            httpx.HTTPError: If cluster communication fails.

        Notes/Architectural Intent:
            Dispatches targeted test subsets to the Hexaqueue cluster, monitors execution,
            and returns the resulting outcome code.
        """
        pkg_name = cwd.name if cwd else "workspace"
        env_run_id = os.environ.get("HEXAQUEUE_RUN_ID", "").strip()
        run_id = env_run_id or f"test-{pkg_name}-{uuid4().hex[:8]}"
        run_name = f"CI Run [{env_run_id}]" if env_run_id else f"Pytest Suite [{pkg_name}]"
        all_args = list(test_nodes)
        if extra_args:
            all_args.extend(extra_args)

        if self._client is None and _is_pytest_hexaqueue_installed():
            cmd = [
                sys.executable,
                "-m",
                "pytest",
                *all_args,
                "--hexaqueue",
                "--hq-server",
                self._cluster_url,
            ]
            if self._token:
                cmd.extend(["--hq-token", self._token])
            res = subprocess.run(cmd, cwd=cwd)
            return res.returncode

        client = self._build_client()
        target_dir = cwd.resolve() if cwd else Path.cwd().resolve()
        repo_root = self._find_repo_root(target_dir)
        collateral_id = self._stage_workspace_collateral(client, target_dir)
        try:
            rel_cwd = target_dir.relative_to(repo_root)
        except ValueError:
            rel_cwd = target_dir

        job_spec: dict[str, Any] = {
            "id": f"job-{run_id}-{pkg_name}-0",
            "run_id": run_id,
            "name": f"pytest-{pkg_name}",
            "command": "pytest",
            "args": all_args,
            "group_path": ["packages", pkg_name],
            "env": {
                "PYTHONUNBUFFERED": "1",
                "HEXAQUEUE_CWD": str(rel_cwd),
            },
            "resources": {"cpus": 2, "ram_mb": 2048},
            "tags": [f"package:{pkg_name}", f"owner:{self._user_id}", "type:test"],
            "user": self._user_id,
        }
        if collateral_id:
            job_spec["collateral_ids"] = [collateral_id]

        submission_payload = {
            "run_spec": {
                "id": run_id,
                "name": run_name,
                "tags": [f"package:{pkg_name}", "type:test"],
            },
            "jobs": [job_spec],
            "dependencies": {},
            "user_id": self._user_id,
            "elevate": self._elevate,
        }

        return self._submit_and_stream(run_id=run_id, payload=submission_payload)

    def read_mutation_records(
        self,
        path: Path,
        engine: MutationEngine = MutationEngine.GREMLINS,
        package_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Delegate mutation cache reading to base runner."""
        return self._base_runner.read_mutation_records(
            path=path, engine=engine, package_filter=package_filter
        )

    def get_changed_lines(
        self, repo_root: Path, base_ref: str | None = None
    ) -> dict[Path, set[int]]:
        """Delegate git diff changed line analysis to base runner."""
        return self._base_runner.get_changed_lines(repo_root=repo_root, base_ref=base_ref)

    def find_impacted_tests(
        self, changed_lines: dict[Path, set[int]], cov_path: Path | None = None
    ) -> set[str]:
        """Delegate test impact correlation to base runner."""
        return self._base_runner.find_impacted_tests(changed_lines=changed_lines, cov_path=cov_path)

    def get_tests_covering_line(
        self, file_path: str | Path, line_number: int, cov_path: Path | None = None
    ) -> list[str]:
        """Delegate line test coverage query to base runner."""
        return self._base_runner.get_tests_covering_line(
            file_path=file_path, line_number=line_number, cov_path=cov_path
        )

    def audit_layer_boundary_leaks(self, cov_path: Path | None = None) -> list[tuple[str, str]]:
        """Delegate boundary leak auditing to base runner."""
        return self._base_runner.audit_layer_boundary_leaks(cov_path=cov_path)

    def audit_redundant_tests(self, cov_path: Path | None = None) -> list[str]:
        """Delegate redundancy audit to base runner."""
        return self._base_runner.audit_redundant_tests(cov_path=cov_path)
