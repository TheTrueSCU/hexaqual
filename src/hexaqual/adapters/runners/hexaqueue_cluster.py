"""Hexaqueue cluster execution adapter for distributed test and mutation runs.

Notes/Architectural Intent:
    Encapsulates remote job submission, Server-Sent Events (SSE) telemetry streaming,
    and log ingestion against a remote Hexaqueue batch cluster via HTTP/SSE.
    Implements TestingRunnerPort by translating local pytest/gremlins invocations into
    Hexaqueue JobSpec DAGs while delegating local file inspection and git diff
    analysis to a local TestingRunnerPort delegate.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from rich.console import Console

from hexaqual.adapters.runners.testing_runner import SubprocessTestingRunnerAdapter
from hexaqual.domain.imports import optional_dependency
from hexaqual.domain.testing import MutationEngine
from hexaqual.ports.testing import TestingRunnerPort
from hexaqual.utils.mutation_slicing import (
    DEFAULT_MAX_CLUSTER_SLICES,
    DEFAULT_MAX_OPERATOR_SHARDS,
    DEFAULT_MAX_SLICE_WEIGHT,
    DEFAULT_OPERATOR_SHARD_WEIGHT,
    estimate_file_mutation_weight,
    estimate_file_operator_weights,
    partition_operators_lpt,
    partition_targets_lpt,
)

logger = logging.getLogger(__name__)


__all__ = [
    "HexaqueueClusterRunnerAdapter",
]


def _is_pytest_hexaqueue_installed() -> bool:
    """Check if pytest-hexaqueue plugin is installed in current Python environment."""
    return optional_dependency("pytest_hexaqueue") is not None


class HexaqueueClusterRunnerAdapter(TestingRunnerPort):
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

    def _fetch_github_oidc_token(self) -> str | None:
        """Fetch a short-lived GitHub Actions OIDC JWT for submission attribution."""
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
            pass
        return None

    def _get_headers(self) -> dict[str, str]:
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
        oidc_token = self._fetch_github_oidc_token()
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

    def _collect_mutation_targets(self, package_dir: Path) -> list[str]:
        """Discover candidate Python source files within package directory.

        Args:
            package_dir: Base package directory.

        Returns:
            List of relative source file paths.
        """
        src_dir = package_dir / "src"
        search_root = src_dir if src_dir.is_dir() else package_dir
        targets: list[str] = []
        for py_file in sorted(search_root.rglob("*.py")):
            if "__pycache__" in py_file.parts or py_file.name == "__init__.py":
                continue
            try:
                rel = py_file.relative_to(package_dir)
                targets.append(str(rel))
            except ValueError:
                targets.append(py_file.name)
        return targets

    def _partition_targets(
        self,
        targets: list[str],
        slice_count: int,
        *,
        package_dir: Path | None = None,
        max_slice_weight: int | None = None,
        max_slices: int | None = None,
    ) -> list[list[str]]:
        """Partition target file list into AST-weighted LPT slice groups.

        Args:
            targets: List of relative file paths.
            slice_count: Minimum number of slice groups (bounded by file count).
            package_dir: Optional package directory used to compute AST mutation
                weights for each target file on disk.
            max_slice_weight: Optional per-slice AST weight cap enabling
                heavy-file isolation and dynamic slice expansion.
            max_slices: Upper bound on slices when capacity-capped expansion is
                active (defaults to ``max(slice_count, DEFAULT_MAX_CLUSTER_SLICES)``).

        Returns:
            List of partitioned file lists ordered heaviest-first (LPT).
        """
        if not targets:
            return [[]]
        if slice_count <= 1 and max_slice_weight is None:
            return [targets]

        weighted = [
            (
                estimate_file_mutation_weight(package_dir / target)
                if package_dir is not None
                else 1,
                target,
            )
            for target in targets
        ]
        upper_bound = (
            max(slice_count, max_slices)
            if max_slices is not None
            else max(slice_count, DEFAULT_MAX_CLUSTER_SLICES)
        )
        packed = partition_targets_lpt(
            weighted,
            min_slices=max(1, slice_count),
            max_slices=upper_bound,
            max_slice_weight=max_slice_weight,
        )
        return [paths for _weight, paths in packed] or [[]]

    def _expand_operator_shards(
        self,
        package_dir: Path,
        group: list[str],
        operators: Sequence[str] | None,
    ) -> list[list[str] | None]:
        """Sub-shard slices containing heavy files across gremlin operators."""
        if operators:
            cleaned = [op.strip() for op in operators if op.strip()]
            return [cleaned] if cleaned else [None]
        if not group:
            return [None]
        existing_paths = [package_dir / rel for rel in group if (package_dir / rel).is_file()]
        if not any(
            estimate_file_mutation_weight(path) >= DEFAULT_OPERATOR_SHARD_WEIGHT
            for path in existing_paths
        ):
            return [None]
        combined_weights: dict[str, int] = {}
        for path in existing_paths:
            for op, weight in estimate_file_operator_weights(path).items():
                combined_weights[op] = combined_weights.get(op, 0) + weight
        op_shards = partition_operators_lpt(
            combined_weights, max_shards=DEFAULT_MAX_OPERATOR_SHARDS
        )
        shards: list[list[str] | None] = list(op_shards)
        return shards if len(shards) > 1 else [None]

    def _build_mutation_job_specs(
        self,
        run_id: str,
        package_dir: Path,
        repo_root: Path,
        collateral_id: str | None,
        engine: MutationEngine,
        reset_cache: bool,
        workers: int | str | None,
        numprocesses: int | str | None,
        batch_size: int | None,
        report_file: Path | None,
        targets: Sequence[str] | None = None,
        operators: Sequence[str] | None = None,
        mutant_timeout: int | None = None,
        prescan_workers: int | None = None,
        coverage_timeout: int | None = None,
    ) -> list[dict[str, Any]]:
        """Construct constituent JobSpecs for mutation testing across worker slots.

        Args:
            run_id: Parent run identifier.
            package_dir: Directory path of package to mutate.
            repo_root: Enclosing repository root.
            collateral_id: Optional CAS collateral bundle ID.
            engine: Mutation engine to use.
            reset_cache: Whether to clear incremental analysis cache.
            workers: Number of mutation workers.
            numprocesses: Baseline test worker count.
            batch_size: Gremlins per worker batch.
            report_file: Path to write the JSON report.
            targets: Optional explicit relative source file paths to mutate.
            operators: Optional subset of gremlin mutation operator names.
            mutant_timeout: Optional per-mutant timeout in seconds.
            prescan_workers: Optional sharded coverage pre-scan worker count.
            coverage_timeout: Optional coverage pre-scan timeout in seconds.

        Returns:
            List of JobSpec dictionaries.
        """
        try:
            rel_cwd = package_dir.relative_to(repo_root)
        except ValueError:
            rel_cwd = package_dir.resolve()

        resolved_targets: list[str] = []
        min_slices = 1
        max_slice_weight: int | None = None
        is_gremlins = engine == MutationEngine.GREMLINS or str(engine).lower() == "gremlins"
        if is_gremlins:
            resolved_targets = (
                [t.strip() for t in targets if t.strip()]
                if targets
                else self._collect_mutation_targets(package_dir)
            )
            max_slice_weight = DEFAULT_MAX_SLICE_WEIGHT
            if isinstance(workers, int) and workers > 1:
                min_slices = workers
            elif workers == "auto" or workers is None:
                min_slices = 1

        target_groups = self._partition_targets(
            resolved_targets,
            min_slices,
            package_dir=package_dir,
            max_slice_weight=max_slice_weight,
            max_slices=max(min_slices, DEFAULT_MAX_CLUSTER_SLICES),
        )
        job_specs: list[dict[str, Any]] = []

        for idx, group in enumerate(target_groups):
            op_shard_list: list[list[str] | None] = (
                self._expand_operator_shards(package_dir, group, operators)
                if is_gremlins
                else [None]
            )
            for op_idx, op_shard in enumerate(op_shard_list):
                job_specs.append(
                    self._build_single_mutation_job_spec(
                        run_id=run_id,
                        package_dir=package_dir,
                        rel_cwd=rel_cwd,
                        collateral_id=collateral_id,
                        engine=engine,
                        reset_cache=reset_cache and idx == 0 and op_idx == 0,
                        workers=workers,
                        numprocesses=numprocesses,
                        batch_size=batch_size,
                        report_file=report_file,
                        target_files=group if group else None,
                        operators=op_shard,
                        mutant_timeout=mutant_timeout,
                        prescan_workers=prescan_workers,
                        coverage_timeout=coverage_timeout,
                        idx=idx,
                        op_idx=op_idx,
                        has_op_shards=len(op_shard_list) > 1,
                    )
                )

        return job_specs

    def _build_single_mutation_job_spec(
        self,
        *,
        run_id: str,
        package_dir: Path,
        rel_cwd: Path,
        collateral_id: str | None,
        engine: MutationEngine,
        reset_cache: bool,
        workers: int | str | None,
        numprocesses: int | str | None,
        batch_size: int | None,
        report_file: Path | None,
        target_files: list[str] | None,
        operators: list[str] | None,
        mutant_timeout: int | None,
        prescan_workers: int | None,
        coverage_timeout: int | None,
        idx: int,
        op_idx: int,
        has_op_shards: bool,
    ) -> dict[str, Any]:
        """Build a single mutation JobSpec dictionary for a slice/operator shard."""
        cmd, args = self._build_mutation_command(
            package_dir=package_dir,
            engine=engine,
            reset_cache=reset_cache,
            workers=workers,
            numprocesses=numprocesses,
            batch_size=batch_size,
            report_file=report_file,
            target_files=target_files,
            operators=operators,
            mutant_timeout=mutant_timeout,
            prescan_workers=prescan_workers,
            coverage_timeout=coverage_timeout,
        )
        base_suffix = f"{idx}-op{op_idx}" if has_op_shards else str(idx)
        if target_files:
            target_digest = hashlib.sha256(
                "|".join(sorted(target_files)).encode("utf-8")
            ).hexdigest()[:8]
            id_suffix = f"{target_digest}-{base_suffix}"
        else:
            id_suffix = base_suffix
        group_path = (
            ["packages", package_dir.name, f"batch-{idx}"]
            if has_op_shards
            else ["packages", package_dir.name]
        )
        job_spec: dict[str, Any] = {
            "id": f"job-{run_id}-{package_dir.name}-{id_suffix}",
            "run_id": run_id,
            "name": f"mutation-{package_dir.name}-batch-{base_suffix}",
            "command": cmd,
            "args": args,
            "group_path": group_path,
            "env": {
                "PYTHONUNBUFFERED": "1",
                "HEXAQUEUE_CWD": str(rel_cwd),
            },
            "resources": {"cpus": 2, "ram_mb": 2048},
            "tags": [
                f"package:{package_dir.name}",
                f"owner:{self._user_id}",
                "type:mutation",
            ],
            "user": self._user_id,
        }
        if collateral_id:
            job_spec["collateral_ids"] = [collateral_id]
        return job_spec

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

    def _build_gremlins_args(
        self,
        *,
        package_dir: Path,
        reset_cache: bool,
        workers: int | str | None,
        numprocesses: int | str | None,
        batch_size: int | None,
        report_file: Path | None,
        target_files: list[str] | None,
        operators: Sequence[str] | None,
        mutant_timeout: int | None,
        prescan_workers: int | None,
        coverage_timeout: int | None,
    ) -> list[str]:
        """Build pytest-gremlins argument vector for a remote cluster job."""
        args = ["--rootdir=.", "-o", "addopts=", "--gremlins"]
        if target_files:
            args.append(f"--gremlin-targets={','.join(target_files)}")
        op_items = [op.strip() for op in (operators or ()) if op.strip()]
        if op_items:
            args.append(f"--gremlin-operators={','.join(op_items)}")
        if reset_cache:
            args.append("--gremlin-clear-cache")
        args.append(f"--gremlin-workers={workers if workers is not None else 'auto'}")
        if batch_size is not None and batch_size > 1:
            args.append(f"--gremlin-batch-size={batch_size}")
            args.append("--gremlin-batch")
        eff_prescan = prescan_workers if prescan_workers is not None else 4
        eff_cov_timeout = coverage_timeout if coverage_timeout is not None else 300
        eff_mutant_timeout = mutant_timeout if mutant_timeout is not None else 120
        args.extend(
            [
                f"--gremlin-prescan-workers={eff_prescan}",
                f"--gremlin-coverage-timeout={eff_cov_timeout}",
                f"--gremlin-mutant-timeout={eff_mutant_timeout}",
                "-m",
                "not demo and not e2e and not integration",
                "-n",
                str(numprocesses) if numprocesses is not None else "auto",
            ]
        )
        if report_file is not None:
            args.append(f"--gremlins-html-dir={report_file.parent}")
        args.append("--gremlin-report=json,console")
        if (package_dir / "tests" / "unit").is_dir():
            args.append("tests/unit")
        return args

    def _build_mutation_command(
        self,
        package_dir: Path,
        engine: MutationEngine,
        reset_cache: bool,
        workers: int | str | None,
        numprocesses: int | str | None,
        batch_size: int | None,
        report_file: Path | None,
        target_files: list[str] | None = None,
        operators: Sequence[str] | None = None,
        mutant_timeout: int | None = None,
        prescan_workers: int | None = None,
        coverage_timeout: int | None = None,
    ) -> tuple[str, list[str]]:
        """Construct executable command and arguments for mutation testing."""
        if engine == MutationEngine.GREMLINS or str(engine).lower() == "gremlins":
            args = self._build_gremlins_args(
                package_dir=package_dir,
                reset_cache=reset_cache,
                workers=workers,
                numprocesses=numprocesses,
                batch_size=batch_size,
                report_file=report_file,
                target_files=target_files,
                operators=operators,
                mutant_timeout=mutant_timeout,
                prescan_workers=prescan_workers,
                coverage_timeout=coverage_timeout,
            )
            return "pytest", args

        return "mutmut", ["run"]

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
            resp = client.post(callback_url, json=callback_payload, headers=self._get_headers())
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
