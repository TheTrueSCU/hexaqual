"""Unit tests for HexaqueueClusterRunnerAdapter.

Notes/Architectural Intent:
    Verifies that HexaqueueClusterRunnerAdapter translates mutation and pytest invocations
    into Hexaqueue JobSpec DAGs, submits them over HTTP REST, parses SSE progress pulses,
    handles fallback polling, and delegates local repository analysis to base runner.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from rich.console import Console

from hexaqual.adapters.runners.hexaqueue_cluster import HexaqueueClusterRunnerAdapter
from hexaqual.domain.testing import MutationEngine
from hexaqual.ports.testing import TestingRunnerPort


def test_headers_and_initialization() -> None:
    """Verify headers construction with user, elevation, and auth token."""
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="https://cluster.local:8080/",
        user_id="alice",
        elevate=True,
        token="secret-token-123",
        poll_interval=0.1,
    )
    headers = adapter._get_headers()
    assert headers["X-Hexaqueue-User"] == "alice"
    assert headers["X-Hexaqueue-Elevate"] == "true"
    assert headers["Authorization"] == "Bearer secret-token-123"


def test_run_mutation_testing_gremlins_success(tmp_path: Path) -> None:
    """Verify mutation testing with gremlins engine submits run and parses SSE pulses."""
    submitted_payloads: list[dict] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url_path = request.url.path
        if url_path == "/v1/runs" and request.method == "POST":
            payload = json.loads(request.content.decode("utf-8"))
            submitted_payloads.append(payload)
            return httpx.Response(
                status_code=201,
                json={"run_id": payload["run_spec"]["id"], "state": "PENDING"},
            )
        if "/stream" in url_path and request.method == "GET":
            sse_content = (
                "event: run_status\n"
                'data: {"state": "RUNNING", "completed_jobs": 0, "total_jobs": 1, "running_jobs": 1, "failed_jobs": 0}\n\n'
                "event: run_done\n"
                'data: {"state": "DONE", "outcome": "COMPLETED", "completed_jobs": 1, "total_jobs": 1, "running_jobs": 0, "failed_jobs": 0}\n\n'
            )
            return httpx.Response(
                status_code=200,
                headers={"Content-Type": "text/event-stream"},
                text=sse_content,
            )
        return httpx.Response(status_code=404)

    transport = httpx.MockTransport(mock_handler)
    client = httpx.Client(transport=transport, base_url="http://cluster.local:8000")

    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        user_id="bob",
        http_client=client,
        console=Console(quiet=True),
    )

    pkg_dir = tmp_path / "my_pkg"
    pkg_dir.mkdir()
    exit_code = adapter.run_mutation_testing(
        package_dir=pkg_dir,
        engine=MutationEngine.GREMLINS,
        reset_cache=True,
        workers=4,
        numprocesses=2,
        batch_size=20,
    )

    assert exit_code == 0
    assert len(submitted_payloads) == 1
    job = submitted_payloads[0]["jobs"][0]
    assert job["command"] == "pytest"
    assert "--gremlins" in job["args"]
    assert "--gremlin-clear-cache" in job["args"]
    assert "--gremlin-workers=4" in job["args"]
    assert "--gremlin-batch-size=20" in job["args"]
    assert "-n" in job["args"]
    assert "2" in job["args"]


def test_run_mutation_testing_mutmut(tmp_path: Path) -> None:
    """Verify mutation testing with mutmut engine constructs correct command."""
    submitted_payloads: list[dict] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url_path = request.url.path
        if url_path == "/v1/runs" and request.method == "POST":
            payload = json.loads(request.content.decode("utf-8"))
            submitted_payloads.append(payload)
            return httpx.Response(status_code=201, json={"run_id": "r1", "state": "PENDING"})
        if "/stream" in url_path:
            sse_content = (
                "event: run_done\n"
                'data: {"state": "DONE", "outcome": "COMPLETED", "completed_jobs": 1, "total_jobs": 1}\n\n'
            )
            return httpx.Response(status_code=200, text=sse_content)
        return httpx.Response(status_code=404)

    transport = httpx.MockTransport(mock_handler)
    client = httpx.Client(transport=transport, base_url="http://cluster.local:8000")

    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    exit_code = adapter.run_mutation_testing(package_dir=pkg_dir, engine=MutationEngine.MUTMUT)
    assert exit_code == 0
    assert len(submitted_payloads) == 1
    job = submitted_payloads[0]["jobs"][0]
    assert job["command"] == "mutmut"
    assert job["args"] == ["run"]


def test_execute_pytest_and_outcome_mapping(tmp_path: Path) -> None:
    """Verify execute_pytest submits job and maps failed outcome."""

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/runs":
            return httpx.Response(status_code=201, json={"run_id": "r-pytest"})
        if "/stream" in request.url.path:
            sse_content = (
                "event: run_done\n"
                'data: {"state": "DONE", "outcome": "FAILED", "failed_jobs": 1, "total_jobs": 1}\n\n'
            )
            return httpx.Response(status_code=200, text=sse_content)
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    exit_code = adapter.execute_pytest(
        test_nodes=["tests/unit/test_foo.py::test_bar"],
        extra_args=["-v"],
        cwd=tmp_path,
    )
    assert exit_code == 1


def test_submission_failure_handling(tmp_path: Path) -> None:
    """Verify handling when Hexaqueue cluster rejects submission with 500 error."""

    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=500, text="Internal Cluster Scheduler Error")

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    code = adapter.execute_pytest(test_nodes=["tests/test_x.py"], cwd=tmp_path)
    assert code == 1


def test_stream_fallback_to_polling(tmp_path: Path) -> None:
    """Verify SSE streaming failure falls back to REST polling."""
    poll_calls = 0

    def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal poll_calls
        if request.url.path == "/v1/runs" and request.method == "POST":
            return httpx.Response(status_code=201, json={"run_id": "r-poll"})
        if "/stream" in request.url.path:
            # Simulate SSE endpoint failure (e.g. 502 Bad Gateway or proxy failure)
            return httpx.Response(status_code=502, text="Proxy Error")
        if request.url.path.startswith("/v1/runs/") and request.method == "GET":
            poll_calls += 1
            if poll_calls == 1:
                return httpx.Response(
                    status_code=200,
                    json={
                        "run_id": "r-poll",
                        "state": "RUNNING",
                        "completed_jobs": 0,
                        "total_jobs": 1,
                    },
                )
            return httpx.Response(
                status_code=200,
                json={
                    "run_id": "r-poll",
                    "state": "DONE",
                    "outcome": "COMPLETED",
                    "completed_jobs": 1,
                    "total_jobs": 1,
                },
            )
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        poll_interval=0.01,
        http_client=client,
        console=Console(quiet=True),
    )

    code = adapter.execute_pytest(test_nodes=["tests/test_foo.py"], cwd=tmp_path)
    is_zero = code == 0
    assert is_zero is True
    assert poll_calls >= 2


def test_delegated_mutation_and_diff_analysis() -> None:
    """Verify mutation records and git diff analysis delegate to base_runner."""
    mock_base = MagicMock(spec=TestingRunnerPort)
    adapter = HexaqueueClusterRunnerAdapter(base_runner=mock_base)

    adapter.read_mutation_records(Path("db.sqlite"))
    mock_base.read_mutation_records.assert_called_once()

    adapter.get_changed_lines(Path())
    mock_base.get_changed_lines.assert_called_once()


def test_delegated_impact_and_coverage_analysis() -> None:
    """Verify impacted tests and line coverage lookup delegate to base_runner."""
    mock_base = MagicMock(spec=TestingRunnerPort)
    adapter = HexaqueueClusterRunnerAdapter(base_runner=mock_base)

    adapter.find_impacted_tests({})
    mock_base.find_impacted_tests.assert_called_once()

    adapter.get_tests_covering_line("foo.py", 10)
    mock_base.get_tests_covering_line.assert_called_once()


def test_delegated_boundary_and_redundancy_audits() -> None:
    """Verify architectural boundaries and test redundancy audits delegate to base_runner."""
    mock_base = MagicMock(spec=TestingRunnerPort)
    adapter = HexaqueueClusterRunnerAdapter(base_runner=mock_base)

    adapter.audit_layer_boundary_leaks()
    mock_base.audit_layer_boundary_leaks.assert_called_once()

    adapter.audit_redundant_tests()
    mock_base.audit_redundant_tests.assert_called_once()


def test_security_validation_rejects_insecure_remote_http_token() -> None:
    """Verify CWE-319 protection: bearer tokens cannot be transmitted over remote plain HTTP."""
    with pytest.raises(ValueError, match="Insecure transport"):
        HexaqueueClusterRunnerAdapter(
            cluster_url="http://remote-cluster.internal:8000",
            token="secret-token",
        )


def test_security_validation_allows_https_and_localhost() -> None:
    """Verify security validation permits HTTPS and localhost/testcluster."""
    adapter1 = HexaqueueClusterRunnerAdapter(
        cluster_url="https://remote-cluster.internal:8000",
        token="secret-token",
    )
    assert adapter1._token == "secret-token"

    adapter2 = HexaqueueClusterRunnerAdapter(
        cluster_url="http://localhost:8000",
        token="secret-token",
    )
    assert adapter2._token == "secret-token"


def test_process_sse_data_edge_cases_and_outcomes() -> None:
    """Verify _process_sse_data parses error payloads, invalid JSON, and maps exit codes."""
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://localhost:8000",
        console=Console(quiet=True),
    )

    invalid_code = adapter._process_sse_data("invalid-json{")
    assert invalid_code is None

    err_payload = json.dumps(
        {
            "state": "DONE",
            "outcome": "FAILED",
            "error": "SyntaxError in test file",
        }
    )
    failed_code = adapter._process_sse_data(err_payload)
    assert failed_code == 1

    timeout_payload = json.dumps({"state": "DONE", "outcome": "TIMED_OUT"})
    timeout_code = adapter._process_sse_data(timeout_payload)
    assert timeout_code == 2

    cancelled_payload = json.dumps({"state": "DONE", "outcome": "CANCELLED"})
    cancel_code = adapter._process_sse_data(cancelled_payload)
    assert cancel_code == 130

    unknown_payload = json.dumps({"state": "DONE", "outcome": "UNEXPECTED_STATE"})
    unknown_code = adapter._process_sse_data(unknown_payload)
    assert unknown_code == 1


def test_run_mutation_testing_defaults_and_report_file(tmp_path: Path) -> None:
    """Verify mutation testing defaults numprocesses to auto and forwards report_file parent."""
    submitted_payloads: list[dict] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/runs":
            payload = json.loads(request.content.decode("utf-8"))
            submitted_payloads.append(payload)
            return httpx.Response(status_code=201, json={"run_id": "r-defaults"})
        if "/stream" in request.url.path:
            sse_content = (
                "event: run_done\n"
                'data: {"state": "DONE", "outcome": "COMPLETED", "completed_jobs": 1, "total_jobs": 1}\n\n'
            )
            return httpx.Response(status_code=200, text=sse_content)
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    report_path = tmp_path / "reports" / "gremlins.html"
    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    exit_code = adapter.run_mutation_testing(
        package_dir=pkg_dir,
        engine=MutationEngine.GREMLINS,
        reset_cache=False,
        numprocesses=None,
        report_file=report_path,
    )

    assert exit_code == 0
    assert len(submitted_payloads) == 1
    job = submitted_payloads[0]["jobs"][0]
    assert "-n" in job["args"]
    assert "auto" in job["args"]
    assert f"--gremlins-html-dir={report_path.parent}" in job["args"]
    assert "--gremlin-clear-cache" not in job["args"]


def test_submit_and_stream_connect_error(tmp_path: Path) -> None:
    """Verify _submit_and_stream handles httpx.ConnectError gracefully and returns 1."""

    def mock_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Failed to establish cluster connection", request=request)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    code = adapter.execute_pytest(test_nodes=["tests/test_net.py"], cwd=tmp_path)
    assert code == 1


def test_build_client_lifecycle(tmp_path: Path) -> None:
    """Verify _build_client instantiates default httpx.Client and cleans it up when none is injected."""
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://localhost:8000",
        console=Console(quiet=True),
    )
    client = adapter._build_client()
    assert str(client.base_url) == "http://localhost:8000"
    client.close()


def test_stream_exception_falls_back_to_polling() -> None:
    """Verify SSE streaming exception logs debug and falls back to polling."""
    mock_client = MagicMock()
    mock_client.stream.side_effect = httpx.ReadTimeout("Stream connection timed out")

    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://localhost:8000",
        console=Console(quiet=True),
    )
    with pytest.MonkeyPatch.context() as mp:
        mock_poll = MagicMock(return_value=0)
        mp.setattr(adapter, "_poll_run_progress", mock_poll)
        code = adapter._stream_run_progress(client=mock_client, run_id="r-stream-err")
        assert code == 0
        mock_poll.assert_called_once()


def test_stream_cancels_remote_run_on_keyboard_interrupt() -> None:
    """Verify KeyboardInterrupt/SIGTERM during streaming cancels the remote run."""
    mock_client = MagicMock()
    mock_client.stream.side_effect = KeyboardInterrupt()
    mock_client.post.return_value = httpx.Response(200)

    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://localhost:8000",
        console=Console(quiet=True),
    )
    code = adapter._stream_run_progress(client=mock_client, run_id="r-sigterm")
    assert code == 130
    mock_client.post.assert_called_once()
    assert "/v1/runs/r-sigterm/cancel" in str(mock_client.post.call_args.args[0])


def test_poll_run_progress_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify _poll_run_progress cancels timed out run, prints warning on non-200 cancel, and returns 2."""
    cancelled_urls: list[str] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if "/cancel" in request.url.path:
            cancelled_urls.append(request.url.path)
            return httpx.Response(status_code=500, text="Cluster cancellation failed")
        return httpx.Response(status_code=200, json={"state": "RUNNING"})

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        timeout=0.01,
        poll_interval=0.005,
        http_client=client,
        console=Console(quiet=True),
    )

    exit_code = adapter._poll_run_progress(client=client, run_id="r-timed-out", start_time=0.0)
    assert exit_code == 2
    assert len(cancelled_urls) == 1

    # Test when cancel returns 200 and start_time defaults to None
    def mock_success_cancel(request: httpx.Request) -> httpx.Response:
        if "/cancel" in request.url.path:
            return httpx.Response(status_code=200, json={"status": "cancelled"})
        return httpx.Response(status_code=200, json={"state": "RUNNING"})

    client_success = httpx.Client(
        transport=httpx.MockTransport(mock_success_cancel), base_url="http://cluster.local:8000"
    )
    adapter_fast_timeout = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        timeout=-1.0,  # Immediately timeout
        poll_interval=0.001,
        http_client=client_success,
        console=Console(quiet=True),
    )
    exit_code_success = adapter_fast_timeout._poll_run_progress(
        client=client_success, run_id="r-success-cancel"
    )
    assert exit_code_success == 2


def test_stream_run_progress_read_timeout_fallback(tmp_path: Path) -> None:
    """Verify _stream_run_progress catches read timeouts and falls back to polling."""

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/runs" and request.method == "POST":
            return httpx.Response(status_code=201, json={"run_id": "r-stream-to"})
        if "/stream" in request.url.path:
            raise httpx.ReadTimeout("SSE idle stream timed out")
        if request.url.path.startswith("/v1/runs/"):
            return httpx.Response(status_code=200, json={"state": "DONE", "outcome": "COMPLETED"})
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        poll_interval=0.01,
        timeout=5.0,
        http_client=client,
        console=Console(quiet=True),
    )
    code = adapter.execute_pytest(test_nodes=["tests/test_foo.py"], cwd=tmp_path)
    is_zero = code == 0
    assert is_zero is True


def test_execute_pytest_delegates_to_pytest_hexaqueue_plugin(tmp_path: Path) -> None:
    """Verify execute_pytest delegates to pytest-hexaqueue when plugin is installed."""
    from unittest.mock import patch

    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="https://cluster.local:8000",
        token="test-token",
        console=Console(quiet=True),
    )
    with (
        patch(
            "hexaqual.adapters.runners.hexaqueue_cluster.adapter._is_pytest_hexaqueue_installed",
            return_value=True,
        ),
        patch("subprocess.run", return_value=MagicMock(returncode=0)) as mock_run,
    ):
        code = adapter.execute_pytest(test_nodes=["tests/unit"], cwd=tmp_path)
        is_zero = code == 0
        assert is_zero is True
        mock_run.assert_called_once()
        args = mock_run.call_args[0][0]
        has_flag = "--hexaqueue" in args
        assert has_flag is True
        has_server = "--hq-server" in args
        assert has_server is True
        server_idx = args.index("--hq-server")
        server_arg = args[server_idx + 1]
        assert server_arg == "https://cluster.local:8000"
        has_token = "--hq-token" in args
        assert has_token is True
        has_secret = "test-token" in args
        assert has_secret is True


def test_cluster_timeout_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify cluster timeout honors explicit timeout, env HEXAQUEUE_TIMEOUT, and default."""
    # 1. Explicit timeout
    adapter = HexaqueueClusterRunnerAdapter(timeout=60.0)
    assert adapter._timeout == 60.0

    # 2. Environment variable fallback
    monkeypatch.setenv("HEXAQUEUE_TIMEOUT", "900.5")
    adapter_env = HexaqueueClusterRunnerAdapter()
    assert adapter_env._timeout == 900.5

    # 3. Default fallback (1800.0)
    monkeypatch.delenv("HEXAQUEUE_TIMEOUT", raising=False)
    adapter_default = HexaqueueClusterRunnerAdapter()
    assert adapter_default._timeout == 1800.0


def test_collect_mutation_targets_and_partitioning(tmp_path: Path) -> None:
    """Verify Python source target discovery and slice partitioning."""
    pkg = tmp_path / "pkg_a"
    src = pkg / "src" / "pkg_a"
    src.mkdir(parents=True)
    (src / "__init__.py").write_text("")
    (src / "mod1.py").write_text("def a(): pass")
    (src / "mod2.py").write_text("def b(): pass")
    (src / "mod3.py").write_text("def c(): pass")
    (src / "mod4.py").write_text("def d(): pass")

    adapter = HexaqueueClusterRunnerAdapter()
    targets = adapter._collect_mutation_targets(pkg)
    count = len(targets)
    assert count == 4
    has_init = any("__init__.py" in t for t in targets)
    assert has_init is False

    # Partition into 2 slices
    slices = adapter._partition_targets(targets, 2)
    slice_count = len(slices)
    assert slice_count == 2
    s0_len = len(slices[0])
    s1_len = len(slices[1])
    assert s0_len == 2
    assert s1_len == 2

    # Partition with single target
    single_slice = adapter._partition_targets(["only.py"], 4)
    single_count = len(single_slice)
    assert single_count == 1

    # Empty targets
    empty_slice = adapter._partition_targets([], 4)
    empty_count = len(empty_slice)
    assert empty_count == 1
    empty_content = empty_slice[0]
    assert empty_content == []


def test_partition_targets_ast_weighted_heavy_file_isolation(tmp_path: Path) -> None:
    """Verify AST-weighted LPT isolates heavy files and dispatches them first."""
    pkg = tmp_path / "pkg"
    src = pkg / "src" / "pkg"
    src.mkdir(parents=True)
    (src / "heavy.py").write_text(
        "\n".join(f"x_{i} = {i} + 1 if {i} > 0 else 0" for i in range(120)),
        encoding="utf-8",
    )
    (src / "med_a.py").write_text(
        "\n".join(f"a_{i} = {i} + 1" for i in range(50)),
        encoding="utf-8",
    )
    (src / "med_b.py").write_text(
        "\n".join(f"b_{i} = {i} + 1" for i in range(50)),
        encoding="utf-8",
    )
    (src / "tiny.py").write_text("z = 1\n", encoding="utf-8")

    adapter = HexaqueueClusterRunnerAdapter()
    targets = adapter._collect_mutation_targets(pkg)
    slices = adapter._partition_targets(
        targets,
        1,
        package_dir=pkg,
        max_slice_weight=450,
        max_slices=16,
    )
    slice_count = len(slices)
    assert slice_count >= 2
    first_slice = slices[0]
    assert first_slice == ["src/pkg/heavy.py"]
    flattened = sorted(p for group in slices for p in group)
    assert flattened == sorted(targets)


def test_stage_workspace_collateral_cas_hit(tmp_path: Path) -> None:
    """Verify _stage_workspace_collateral returns cached collateral ID on CAS hit."""
    from unittest.mock import patch

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if "/api/v1/collateral/checksum/" in request.url.path:
            return httpx.Response(status_code=200, json={"id": "col-cached-99"})
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
    )

    mock_archiver = MagicMock()
    mock_archiver.archive_workspace.return_value = (b"fake_tar_bytes", "abc123sha")
    mock_module = MagicMock(GitWorkspaceArchiver=MagicMock(return_value=mock_archiver))

    with patch(
        "hexaqual.adapters.runners.hexaqueue_cluster.adapter.optional_dependency",
        return_value=mock_module,
    ):
        col_id = adapter._stage_workspace_collateral(client, tmp_path)
        is_hit = col_id == "col-cached-99"
        assert is_hit is True


def test_stage_workspace_collateral_cas_miss_upload(tmp_path: Path) -> None:
    """Verify _stage_workspace_collateral streams upload on CAS miss."""
    from unittest.mock import patch

    uploaded_bodies: list[bytes] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if "/api/v1/collateral/checksum/" in request.url.path:
            return httpx.Response(status_code=404)
        if "/api/v1/collateral/stage" in request.url.path and request.method == "POST":
            uploaded_bodies.append(request.content)
            return httpx.Response(status_code=201, json={"id": "col-new-uploaded-77"})
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
    )

    mock_archiver = MagicMock()
    mock_archiver.archive_workspace.return_value = (b"test_archive_data", "sha777")
    mock_module = MagicMock(GitWorkspaceArchiver=MagicMock(return_value=mock_archiver))

    with patch(
        "hexaqual.adapters.runners.hexaqueue_cluster.adapter.optional_dependency",
        return_value=mock_module,
    ):
        col_id = adapter._stage_workspace_collateral(client, tmp_path)
        is_new = col_id == "col-new-uploaded-77"
        assert is_new is True
        upload_count = len(uploaded_bodies)
        assert upload_count == 1
        body_len = len(uploaded_bodies[0])
        assert body_len == len(b"test_archive_data")


def test_stage_workspace_collateral_missing_archiver(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Verify _stage_workspace_collateral warns cleanly and returns None if archiver is unavailable."""
    from unittest.mock import patch

    err_console = Console(file=io.StringIO(), record=True, width=200)
    client = httpx.Client(base_url="http://cluster.local:8000")
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=err_console,
    )

    with patch(
        "hexaqual.adapters.runners.hexaqueue_cluster.adapter.optional_dependency",
        return_value=None,
    ):
        col_id = adapter._stage_workspace_collateral(client, tmp_path)
        is_none = col_id is None
        assert is_none is True

    log_text = caplog.text
    rendered_err = err_console.export_text()
    assert "hexaqual[cluster]" in log_text
    assert "hexaqual[cluster]" in rendered_err


def test_run_mutation_testing_sliced_batches(tmp_path: Path) -> None:
    """Verify run_mutation_testing slices multiple target files into parallel JobSpecs."""
    from unittest.mock import patch

    pkg_dir = tmp_path / "sliced_pkg"
    src_dir = pkg_dir / "src" / "sliced_pkg"
    src_dir.mkdir(parents=True)
    (src_dir / "a.py").write_text("x = 1")
    (src_dir / "b.py").write_text("y = 2")
    (src_dir / "c.py").write_text("z = 3")
    (src_dir / "d.py").write_text("w = 4")

    submitted_payloads: list[dict] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url_path = request.url.path
        if url_path == "/v1/runs" and request.method == "POST":
            payload = json.loads(request.content.decode("utf-8"))
            submitted_payloads.append(payload)
            return httpx.Response(
                status_code=201,
                json={"run_id": payload["run_spec"]["id"], "state": "PENDING"},
            )
        if "/stream" in url_path:
            sse_content = (
                "event: run_done\n"
                'data: {"state": "DONE", "outcome": "COMPLETED", "completed_jobs": 2, "total_jobs": 2}\n\n'
            )
            return httpx.Response(status_code=200, text=sse_content)
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    with patch.object(adapter, "_stage_workspace_collateral", return_value="col-bundle-123"):
        exit_code = adapter.run_mutation_testing(
            package_dir=pkg_dir,
            engine=MutationEngine.GREMLINS,
            workers=2,
            batch_size=10,
        )

    assert exit_code == 0
    payload = submitted_payloads[0]
    jobs = payload["jobs"]
    job_count = len(jobs)
    assert job_count == 2

    # Check job 0
    j0 = jobs[0]
    has_target0 = any("--gremlin-targets=" in arg for arg in j0["args"])
    assert has_target0 is True
    assert j0["collateral_ids"] == ["col-bundle-123"]

    # Check job 1
    j1 = jobs[1]
    has_target1 = any("--gremlin-targets=" in arg for arg in j1["args"])
    assert has_target1 is True
    assert j1["collateral_ids"] == ["col-bundle-123"]


def test_find_repo_root_traversal(tmp_path: Path) -> None:
    """Verify _find_repo_root traverses parent directories until finding .git."""
    root = tmp_path / "my_repo"
    git_dir = root / ".git"
    git_dir.mkdir(parents=True)
    nested = root / "packages" / "pkg_x" / "src"
    nested.mkdir(parents=True)

    adapter = HexaqueueClusterRunnerAdapter()
    found = adapter._find_repo_root(nested)
    assert found == root.resolve()


def test_stage_workspace_collateral_exceptions_and_resilience(tmp_path: Path) -> None:
    """Verify _stage_workspace_collateral handles archive errors, network timeouts, and recovers."""
    from unittest.mock import patch

    # 1. Archiving throws exception
    mock_archiver_err = MagicMock()
    mock_archiver_err.archive_workspace.side_effect = RuntimeError("tarfile error")
    mock_mod_err = MagicMock(GitWorkspaceArchiver=MagicMock(return_value=mock_archiver_err))

    client = httpx.Client(base_url="http://cluster.local:8000")
    adapter = HexaqueueClusterRunnerAdapter(cluster_url="http://cluster.local:8000")

    with patch(
        "hexaqual.adapters.runners.hexaqueue_cluster.adapter.optional_dependency",
        return_value=mock_mod_err,
    ):
        res = adapter._stage_workspace_collateral(client, tmp_path)
        assert res is None

    # 2. CAS cache check throws network error, falls through to upload
    mock_archiver_ok = MagicMock()
    mock_archiver_ok.archive_workspace.return_value = (b"bytes", "sha999")
    mock_mod_ok = MagicMock(GitWorkspaceArchiver=MagicMock(return_value=mock_archiver_ok))

    def mock_cache_err_handler(request: httpx.Request) -> httpx.Response:
        if "/api/v1/collateral/checksum/" in request.url.path:
            raise httpx.ConnectError("Network blip on cache check")
        if "/api/v1/collateral/stage" in request.url.path:
            return httpx.Response(status_code=200, json={"bundle": {"id": "col-from-fallback"}})
        return httpx.Response(status_code=404)

    client_resilient = httpx.Client(
        transport=httpx.MockTransport(mock_cache_err_handler), base_url="http://cluster.local:8000"
    )
    with patch(
        "hexaqual.adapters.runners.hexaqueue_cluster.adapter.optional_dependency",
        return_value=mock_mod_ok,
    ):
        col_res = adapter._stage_workspace_collateral(client_resilient, tmp_path)
        assert col_res == "col-from-fallback"

    # 3. Upload throws network error
    def mock_upload_err_handler(request: httpx.Request) -> httpx.Response:
        if "/api/v1/collateral/checksum/" in request.url.path:
            return httpx.Response(status_code=404)
        if "/api/v1/collateral/stage" in request.url.path:
            raise httpx.ConnectError("Upload connection dropped")
        return httpx.Response(status_code=404)

    client_upload_err = httpx.Client(
        transport=httpx.MockTransport(mock_upload_err_handler),
        base_url="http://cluster.local:8000",
    )
    with patch(
        "hexaqual.adapters.runners.hexaqueue_cluster.adapter.optional_dependency",
        return_value=mock_mod_ok,
    ):
        fail_res = adapter._stage_workspace_collateral(client_upload_err, tmp_path)
        assert fail_res is None


def test_execute_pytest_fallback_attaches_collateral(tmp_path: Path) -> None:
    """Verify execute_pytest attaches collateral_ids when collateral is staged."""
    from unittest.mock import patch

    submitted_payloads: list[dict] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/runs" and request.method == "POST":
            payload = json.loads(request.content.decode("utf-8"))
            submitted_payloads.append(payload)
            return httpx.Response(
                status_code=201,
                json={"run_id": payload["run_spec"]["id"], "state": "PENDING"},
            )
        if "/stream" in request.url.path:
            return httpx.Response(
                status_code=200,
                text='data: {"state": "DONE", "outcome": "COMPLETED"}\n\n',
            )
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    with patch.object(adapter, "_stage_workspace_collateral", return_value="col-pytest-456"):
        code = adapter.execute_pytest(test_nodes=["tests/unit"], cwd=tmp_path)
        assert code == 0

    assert len(submitted_payloads) == 1
    job = submitted_payloads[0]["jobs"][0]
    assert job["collateral_ids"] == ["col-pytest-456"]


def test_run_mutation_testing_multi_package_dag(tmp_path: Path) -> None:
    """Verify run_mutation_testing consolidates multiple packages into a single unified Run DAG."""
    from unittest.mock import patch

    pkg1 = tmp_path / "pkg1"
    src1 = pkg1 / "src" / "pkg1"
    src1.mkdir(parents=True)
    (src1 / "a.py").write_text("x = 1")

    pkg2 = tmp_path / "pkg2"
    src2 = pkg2 / "src" / "pkg2"
    src2.mkdir(parents=True)
    (src2 / "b.py").write_text("y = 2")

    submitted_payloads: list[dict] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url_path = request.url.path
        if url_path == "/v1/runs" and request.method == "POST":
            payload = json.loads(request.content.decode("utf-8"))
            submitted_payloads.append(payload)
            return httpx.Response(
                status_code=201,
                json={"run_id": payload["run_spec"]["id"], "state": "PENDING"},
            )
        if "/stream" in url_path:
            sse_content = (
                "event: run_done\n"
                'data: {"state": "DONE", "outcome": "COMPLETED", "completed_jobs": 2, "total_jobs": 2}\n\n'
            )
            return httpx.Response(status_code=200, text=sse_content)
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    with patch.object(adapter, "_stage_workspace_collateral", return_value="col-bundle-unified"):
        exit_code = adapter.run_mutation_testing(
            package_dir=[pkg1, pkg2],
            engine=MutationEngine.GREMLINS,
            workers=1,
            batch_size=10,
        )

    assert exit_code == 0
    assert len(submitted_payloads) == 1
    payload = submitted_payloads[0]
    assert payload["run_spec"]["name"] == "Mutation Testing [2 packages]"
    assert "package:pkg1" in payload["run_spec"]["tags"]
    assert "package:pkg2" in payload["run_spec"]["tags"]
    jobs = payload["jobs"]
    assert len(jobs) == 2
    assert jobs[0]["id"] != jobs[1]["id"]
    assert any(j["name"] == "mutation-pkg1-batch-0" for j in jobs)
    assert any(j["name"] == "mutation-pkg2-batch-0" for j in jobs)


def test_run_mutation_testing_empty_package_list() -> None:
    """Verify run_mutation_testing returns 0 immediately when given an empty sequence."""
    adapter = HexaqueueClusterRunnerAdapter(cluster_url="http://localhost:8000")
    res = adapter.run_mutation_testing(package_dir=[])
    assert res == 0


def test_process_sse_data_deduplicates_unchanged_status_with_heartbeat() -> None:
    """Verify _process_sse_data prints on change or heartbeat and includes UTC timestamp."""
    console = MagicMock()
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://localhost:8000",
        console=console,
    )
    adapter._heartbeat_interval = 30.0

    payload_1 = json.dumps(
        {
            "state": "RUNNING",
            "completed_jobs": 1,
            "total_jobs": 4,
            "running_jobs": 3,
            "failed_jobs": 0,
        }
    )
    adapter._process_sse_data(payload_1)
    first_count = console.print.call_count
    assert first_count == 1
    first_msg = str(console.print.call_args[0][0])
    assert "UTC]" in first_msg

    # Same snapshot before heartbeat interval should not print again
    adapter._process_sse_data(payload_1)
    second_count = console.print.call_count
    assert second_count == 1

    # Changed snapshot prints immediately
    payload_2 = json.dumps(
        {
            "state": "RUNNING",
            "completed_jobs": 2,
            "total_jobs": 4,
            "running_jobs": 2,
            "failed_jobs": 0,
        }
    )
    adapter._process_sse_data(payload_2)
    third_count = console.print.call_count
    assert third_count == 2

    # Force heartbeat expiration for unchanged snapshot
    adapter._last_print_time -= 35.0
    adapter._process_sse_data(payload_2)
    fourth_count = console.print.call_count
    assert fourth_count == 3


def test_emit_step_summary_writes_run_and_job_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify _emit_step_summary writes run and job CLI commands to GITHUB_STEP_SUMMARY."""
    summary_file = tmp_path / "step_summary.md"
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))

    adapter = HexaqueueClusterRunnerAdapter()
    adapter._emit_step_summary(
        "run-abc-123",
        {"jobs": [{"id": "job-1"}, {"id": "job-2"}]},
    )

    content = summary_file.read_text(encoding="utf-8")
    assert "run-abc-123" in content
    assert "hq status run-abc-123" in content
    assert "hq logs job-1" in content
    assert "hq logs job-2" in content


def test_run_mutation_testing_heavy_file_operator_subsharding(tmp_path: Path) -> None:
    """Verify heavy solo files sub-shard across gremlin operators in parallel cluster jobs."""
    pkg_dir = tmp_path / "heavy_pkg"
    src_dir = pkg_dir / "src" / "heavy_pkg"
    src_dir.mkdir(parents=True)
    lines = []
    for i in range(60):
        lines.extend(
            [
                f"def fn_{i}(a: int, b: int) -> bool:",
                f"    c = a + b + {i}",
                "    c += 1",
                "    if c > 10 and (a == b or not (b <= 0)):",
                "        return True",
                "    return False",
            ]
        )
    (src_dir / "heavy.py").write_text("\n".join(lines), encoding="utf-8")

    submitted_payloads: list[dict] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/runs" and request.method == "POST":
            payload = json.loads(request.content.decode("utf-8"))
            submitted_payloads.append(payload)
            return httpx.Response(
                status_code=201,
                json={"run_id": payload["run_spec"]["id"], "state": "PENDING"},
            )
        if "/stream" in request.url.path:
            return httpx.Response(
                status_code=200,
                text='event: run_done\ndata: {"state": "DONE", "outcome": "COMPLETED"}\n\n',
            )
        return httpx.Response(status_code=404)

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    with patch.object(adapter, "_stage_workspace_collateral", return_value="col-heavy"):
        code = adapter.run_mutation_testing(
            package_dir=pkg_dir,
            engine=MutationEngine.GREMLINS,
            reset_cache=True,
            targets=["src/heavy_pkg/heavy.py"],
        )

    assert code == 0
    assert len(submitted_payloads) == 1
    jobs = submitted_payloads[0]["jobs"]
    assert len(jobs) == 4
    job_ids = [j["id"] for j in jobs]
    assert len(set(job_ids)) == 4
    assert "-op0" in job_ids[0]

    seen_ops: list[str] = []
    for idx, job in enumerate(jobs):
        args = job["args"]
        assert "--cov=src" not in args
        assert "--cov-fail-under=0" not in args
        assert "--gremlin-prescan-workers=4" in args
        assert "--gremlin-coverage-timeout=300" in args
        assert "--gremlin-mutant-timeout=30" in args
        assert "--gremlin-batch" not in args
        assert not any(a.startswith("--gremlin-batch-size=") for a in args)
        if idx == 0:
            assert "--gremlin-clear-cache" in args
        else:
            assert "--gremlin-clear-cache" not in args
        op_args = [a for a in args if a.startswith("--gremlin-operators=")]
        assert len(op_args) == 1
        seen_ops.extend(op_args[0].split("=", 1)[1].split(","))

    assert sorted(seen_ops) == ["arithmetic", "boolean", "boundary", "comparison", "return"]

    # Explicit operators bypass automatic sub-sharding even for heavy files
    submitted_payloads.clear()
    with patch.object(adapter, "_stage_workspace_collateral", return_value="col-heavy"):
        explicit_code = adapter.run_mutation_testing(
            package_dir=pkg_dir,
            engine=MutationEngine.GREMLINS,
            targets=["src/heavy_pkg/heavy.py"],
            operators=["boolean"],
            batch_size=12,
            mutant_timeout=90,
            prescan_workers=2,
            coverage_timeout=450,
        )

    assert explicit_code == 0
    explicit_jobs = submitted_payloads[0]["jobs"]
    assert len(explicit_jobs) == 1
    exp_args = explicit_jobs[0]["args"]
    assert "--gremlin-operators=boolean" in exp_args
    assert "--gremlin-batch-size=12" in exp_args
    assert "--gremlin-batch" in exp_args
    assert "--gremlin-mutant-timeout=90" in exp_args
    assert "--gremlin-prescan-workers=2" in exp_args
    assert "--gremlin-coverage-timeout=450" in exp_args

    # Light files keep 1 job without --gremlin-operators
    (src_dir / "light.py").write_text("x = 1 + 2\n", encoding="utf-8")
    submitted_payloads.clear()
    with patch.object(adapter, "_stage_workspace_collateral", return_value="col-light"):
        light_code = adapter.run_mutation_testing(
            package_dir=pkg_dir,
            engine=MutationEngine.GREMLINS,
            targets=["src/heavy_pkg/light.py"],
        )
    assert light_code == 0
    light_jobs = submitted_payloads[0]["jobs"]
    assert len(light_jobs) == 1
    assert light_jobs[0]["group_path"] == ["packages", "heavy_pkg"]
    assert not any(a.startswith("--gremlin-operators=") for a in light_jobs[0]["args"])


def test_expand_operator_shards_multi_file_slice_with_heavy_file(tmp_path: Path) -> None:
    """Verify multi-file slices containing a heavy file (>= 250 weight) still sub-shard operators."""
    pkg_dir = tmp_path / "mixed_pkg"
    src_dir = pkg_dir / "src" / "mixed_pkg"
    src_dir.mkdir(parents=True)

    heavy_lines = []
    for i in range(11):
        heavy_lines.extend(
            [
                f"def mod_{i}(a: int, b: int) -> bool:",
                f"    c = a + b + {i}",
                "    if c > 10 and (a == b or not (b <= 0)):",
                "        return True",
                "    return False",
            ]
        )
    (src_dir / "heavy_mod.py").write_text("\n".join(heavy_lines), encoding="utf-8")
    (src_dir / "tiny_helper.py").write_text("VALUE = 1 + 2\n", encoding="utf-8")
    (src_dir / "other_light.py").write_text("OTHER = 3 + 4\n", encoding="utf-8")

    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        console=Console(quiet=True),
    )

    mixed_jobs = adapter._build_mutation_job_specs(
        run_id="run-mixed",
        package_dir=pkg_dir,
        repo_root=tmp_path,
        collateral_id="col-mixed",
        engine=MutationEngine.GREMLINS,
        reset_cache=False,
        workers="auto",
        numprocesses=None,
        batch_size=None,
        report_file=None,
        targets=["src/mixed_pkg/heavy_mod.py", "src/mixed_pkg/tiny_helper.py"],
    )
    assert len(mixed_jobs) == 4
    seen_ops: list[str] = []
    for job in mixed_jobs:
        assert job["group_path"] == ["packages", "mixed_pkg", "batch-0"]
        args = job["args"]
        target_arg = next(a for a in args if a.startswith("--gremlin-targets="))
        assert "src/mixed_pkg/heavy_mod.py" in target_arg
        assert "src/mixed_pkg/tiny_helper.py" in target_arg
        op_arg = next(a for a in args if a.startswith("--gremlin-operators="))
        seen_ops.extend(op_arg.split("=", 1)[1].split(","))
    assert sorted(seen_ops) == ["arithmetic", "boolean", "boundary", "comparison", "return"]

    light_jobs = adapter._build_mutation_job_specs(
        run_id="run-light",
        package_dir=pkg_dir,
        repo_root=tmp_path,
        collateral_id="col-light",
        engine=MutationEngine.GREMLINS,
        reset_cache=False,
        workers="auto",
        numprocesses=None,
        batch_size=None,
        report_file=None,
        targets=["src/mixed_pkg/tiny_helper.py", "src/mixed_pkg/other_light.py"],
    )
    assert len(light_jobs) == 2
    assert all(j["group_path"] == ["packages", "mixed_pkg", "batch-0"] for j in light_jobs)
    assert all(any(a.startswith("--gremlin-operators=") for a in j["args"]) for j in light_jobs)

    # Multi-file slice of medium files (< 250 weight each) with multiple operators splits by operator
    (src_dir / "medium_a.py").write_text(
        "def check_a(x: int) -> bool:\n    return x > 1 and not (x + 2 == 5)\n",
        encoding="utf-8",
    )
    (src_dir / "medium_b.py").write_text(
        "def check_b(y: int) -> int:\n    return -y if y < 10 else y + 1\n",
        encoding="utf-8",
    )
    multi_op_jobs = adapter._build_mutation_job_specs(
        run_id="run-multi-op",
        package_dir=pkg_dir,
        repo_root=tmp_path,
        collateral_id="col-multi-op",
        engine=MutationEngine.GREMLINS,
        reset_cache=False,
        workers="auto",
        numprocesses=None,
        batch_size=None,
        report_file=None,
        targets=["src/mixed_pkg/medium_a.py", "src/mixed_pkg/medium_b.py"],
    )
    assert len(multi_op_jobs) > 1
    assert all(j["group_path"] == ["packages", "mixed_pkg", "batch-0"] for j in multi_op_jobs)
    assert all(any(a.startswith("--gremlin-operators=") for a in j["args"]) for j in multi_op_jobs)


def test_submit_writes_and_clears_active_run_id_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify active run ID file is written on submit and removed on clean completion."""
    run_id_file = tmp_path / "nested" / "active-run.id"
    seen_during_stream: list[str] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/runs" and request.method == "POST":
            return httpx.Response(status_code=201, json={"run_id": "run-track-1"})
        if request.url.path.endswith("/stream"):
            if run_id_file.exists():
                seen_during_stream.append(run_id_file.read_text(encoding="utf-8").strip())
            return httpx.Response(
                status_code=200,
                text='data: {"state": "DONE", "outcome": "COMPLETED"}\n\n',
            )
        if request.url.path == "/v1/runs/run-track-1":
            if run_id_file.exists():
                seen_during_stream.append(run_id_file.read_text(encoding="utf-8").strip())
            return httpx.Response(status_code=200, json={"state": "DONE", "outcome": "COMPLETED"})
        return httpx.Response(status_code=404)

    monkeypatch.setenv("HEXAQUEUE_ADMIN_TOKEN", "adm-tok")
    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        elevate=True,
        http_client=client,
        run_id_file=run_id_file,
        console=Console(quiet=True),
    )
    headers = adapter._get_headers()
    assert headers["X-Hexaqueue-Admin-Token"] == "adm-tok"

    exit_code = adapter._submit_and_stream("run-track-1", {"run_id": "run-track-1", "jobs": []})
    assert exit_code == 0
    assert seen_during_stream == ["run-track-1"]
    file_exists = run_id_file.exists()
    assert file_exists is False


def test_run_id_file_retained_on_cancel_failure_and_cleared_on_cancel_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify HEXAQUEUE_RUN_ID_FILE stays on failed cancel and clears on accepted cancel."""
    run_id_file = tmp_path / "env-run.id"
    monkeypatch.setenv("HEXAQUEUE_RUN_ID_FILE", str(run_id_file))

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/runs":
            return httpx.Response(status_code=201)
        return httpx.Response(status_code=200, json={"state": "RUNNING"})

    client = httpx.Client(
        transport=httpx.MockTransport(mock_handler), base_url="http://cluster.local:8000"
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    # 1. Interrupted run where remote cancel fails -> run_id_file retained for external CI cleanup
    with (
        patch.object(client, "stream", side_effect=KeyboardInterrupt()),
        patch.object(
            client,
            "post",
            side_effect=[
                httpx.Response(status_code=201),
                httpx.Response(status_code=500, text="server error"),
            ],
        ),
    ):
        code_fail = adapter._submit_and_stream(
            "run-int-fail", {"run_id": "run-int-fail", "jobs": []}
        )
    assert code_fail == 130
    retained_text = run_id_file.read_text(encoding="utf-8").strip()
    assert retained_text == "run-int-fail"

    # 2. Interrupted run where remote cancel succeeds -> run_id_file cleared
    with (
        patch.object(client, "stream", side_effect=KeyboardInterrupt()),
        patch.object(
            client,
            "post",
            side_effect=[
                httpx.Response(status_code=201),
                httpx.Response(status_code=200, json={"status": "cancelled"}),
            ],
        ),
    ):
        code_ok = adapter._submit_and_stream("run-int-ok", {"run_id": "run-int-ok", "jobs": []})
    assert code_ok == 130
    exists_after_ok = run_id_file.exists()
    assert exists_after_ok is False

    # 3. Timeout path: retained on failed cancel, cleared on accepted cancel
    adapter_timeout = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        timeout=-1.0,
        poll_interval=0.001,
        http_client=client,
        console=Console(quiet=True),
    )
    with (
        patch.object(client, "stream", side_effect=RuntimeError("skip sse")),
        patch.object(
            client,
            "post",
            side_effect=[
                httpx.Response(status_code=201),
                httpx.Response(status_code=503, text="unavailable"),
            ],
        ),
    ):
        to_fail = adapter_timeout._submit_and_stream(
            "run-to-fail", {"run_id": "run-to-fail", "jobs": []}
        )
    assert to_fail == 2
    retained_to = run_id_file.read_text(encoding="utf-8").strip()
    assert retained_to == "run-to-fail"

    with (
        patch.object(client, "stream", side_effect=RuntimeError("skip sse")),
        patch.object(
            client,
            "post",
            side_effect=[
                httpx.Response(status_code=201),
                httpx.Response(status_code=202),
            ],
        ),
    ):
        to_ok = adapter_timeout._submit_and_stream("run-to-ok", {"run_id": "run-to-ok", "jobs": []})
    assert to_ok == 2
    exists_after_to_ok = run_id_file.exists()
    assert exists_after_to_ok is False


def test_cancel_remote_run_retries_with_fresh_client_on_transport_error() -> None:
    """Verify _cancel_remote_run retries once with a fresh client on transport error."""
    mock_client = MagicMock(spec=httpx.Client)
    mock_client.post.side_effect = httpx.ConnectError("closed stream socket")

    mock_retry_client = MagicMock()
    mock_retry_client.post.return_value = httpx.Response(status_code=202)
    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_retry_client
    mock_cm.__exit__.return_value = False

    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        console=Console(quiet=True),
    )
    with patch(
        "hexaqual.adapters.runners.hexaqueue_cluster.adapter.httpx.Client", return_value=mock_cm
    ):
        ok = adapter._cancel_remote_run(mock_client, "run-retry-1")
    assert ok is True
    mock_client.post.assert_called_once()
    mock_retry_client.post.assert_called_once()


def test_stream_read_timeout_bounded_by_overall_timeout() -> None:
    """Verify SSE read timeout never exceeds overall configured cluster timeout."""
    captured_timeouts: list[httpx.Timeout] = []

    class DummyStream:
        status_code = 200

        def __enter__(self) -> DummyStream:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def iter_lines(self) -> list[str]:
            return ['data: {"state": "DONE", "outcome": "COMPLETED"}']

    mock_client = MagicMock(spec=httpx.Client)

    def _capture_stream(*args: object, **kwargs: object) -> DummyStream:
        timeout_arg = kwargs["timeout"]
        assert isinstance(timeout_arg, httpx.Timeout)
        captured_timeouts.append(timeout_arg)
        return DummyStream()

    mock_client.stream.side_effect = _capture_stream

    adapter_short = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        timeout=8.0,
        poll_interval=0.5,
        http_client=mock_client,
        console=Console(quiet=True),
    )
    code_short = adapter_short._stream_run_progress(mock_client, "run-short-to")
    assert code_short == 0
    assert captured_timeouts[0].read == 8.0

    adapter_long = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        timeout=3300.0,
        poll_interval=0.5,
        http_client=mock_client,
        console=Console(quiet=True),
    )
    code_long = adapter_long._stream_run_progress(mock_client, "run-long-to")
    assert code_long == 0
    assert captured_timeouts[1].read == 15.0


def test_submit_and_stream_async_mode_registers_callback_and_exits_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify HEXAQUEUE_ACTION_MODE=async registers callback and skips SSE polling."""
    monkeypatch.setenv("HEXAQUEUE_ACTION_MODE", "async")
    monkeypatch.setenv("HEXAQUEUE_GH_REPOSITORY", "TheTrueSCU/hexaqueue")
    monkeypatch.setenv("HEXAQUEUE_GH_HEAD_SHA", "a" * 40)
    monkeypatch.setenv("HEXAQUEUE_GH_RUN_ID", "99999")
    monkeypatch.setenv("HEXAQUEUE_GH_PR_NUMBER", "263")

    posted: list[tuple[str, dict[str, object]]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        posted.append((request.url.path, json.loads(request.content.decode("utf-8"))))
        return httpx.Response(status_code=201)

    client = httpx.Client(
        base_url="http://cluster.local:8000",
        transport=httpx.MockTransport(_handler),
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    with patch.object(
        adapter, "_stream_run_progress", side_effect=AssertionError("should not poll")
    ):
        rc = adapter._submit_and_stream("run-async-1", {"run_id": "run-async-1", "jobs": []})

    assert rc == 0
    assert len(posted) == 2
    assert posted[0][0] == "/v1/runs"
    assert posted[1][0] == "/v1/runs/run-async-1/callbacks/github"
    assert posted[1][1]["pr_number"] == 263
    assert posted[1][1]["callback_kind"] == "repository_dispatch"


def test_submit_and_stream_async_mode_falls_back_to_sync_when_callback_unsupported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify 404 on /callbacks/github falls back to synchronous SSE polling."""
    monkeypatch.setenv("HEXAQUEUE_ACTION_MODE", "async")
    monkeypatch.setenv("HEXAQUEUE_GH_REPOSITORY", "TheTrueSCU/hexaqueue")
    monkeypatch.setenv("HEXAQUEUE_GH_HEAD_SHA", "b" * 40)
    monkeypatch.setenv("HEXAQUEUE_GH_RUN_ID", "88888")

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/callbacks/github"):
            return httpx.Response(status_code=404)
        return httpx.Response(status_code=201)

    client = httpx.Client(
        base_url="http://cluster.local:8000",
        transport=httpx.MockTransport(_handler),
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    with patch.object(adapter, "_stream_run_progress", return_value=0) as mock_stream:
        rc = adapter._submit_and_stream("run-async-fb", {"run_id": "run-async-fb", "jobs": []})

    assert rc == 0
    assert mock_stream.call_count == 1


def test_submit_and_stream_async_mode_transport_error_and_no_gh_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify transport error falls back to sync and missing GH env skips callback."""
    monkeypatch.setenv("HEXAQUEUE_ACTION_MODE", "async")
    monkeypatch.setenv("HEXAQUEUE_GH_REPOSITORY", "TheTrueSCU/hexaqueue")
    monkeypatch.setenv("HEXAQUEUE_GH_HEAD_SHA", "c" * 40)
    monkeypatch.setenv("HEXAQUEUE_GH_RUN_ID", "77777")

    def _err_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/callbacks/github"):
            raise httpx.ConnectError("boom")
        return httpx.Response(status_code=201)

    client1 = httpx.Client(
        base_url="http://cluster.local:8000",
        transport=httpx.MockTransport(_err_handler),
    )
    adapter1 = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client1,
        console=Console(quiet=True),
    )
    with patch.object(adapter1, "_stream_run_progress", return_value=0) as mock_stream:
        rc1 = adapter1._submit_and_stream("run-async-err", {"run_id": "run-async-err", "jobs": []})
    assert rc1 == 0
    assert mock_stream.call_count == 1

    # Missing GH env vars -> skips callback registration and still exits 0
    monkeypatch.delenv("HEXAQUEUE_GH_REPOSITORY", raising=False)
    client2 = httpx.Client(
        base_url="http://cluster.local:8000",
        transport=httpx.MockTransport(lambda _req: httpx.Response(status_code=201)),
    )
    adapter2 = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client2,
        console=Console(quiet=True),
    )
    rc2 = adapter2._submit_and_stream("run-async-nogh", {"run_id": "run-async-nogh", "jobs": []})
    assert rc2 == 0


def test_execute_mutation_and_pytest_honor_hexaqueue_run_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify HEXAQUEUE_RUN_ID overrides generated run IDs in mutation and pytest execution."""
    pkg_dir = tmp_path / "packages" / "demo_pkg"
    (pkg_dir / "src" / "demo_pkg").mkdir(parents=True)
    (pkg_dir / "src" / "demo_pkg" / "mod.py").write_text("X = 1\n", encoding="utf-8")

    monkeypatch.setenv("HEXAQUEUE_RUN_ID", "github-action-987654")
    captured_payloads: list[dict[str, Any]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/runs" and request.method == "POST":
            captured_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(status_code=201, json={"run_id": "github-action-987654"})
        if request.url.path.endswith("/stream"):
            return httpx.Response(
                status_code=200,
                text='data: {"state": "DONE", "outcome": "COMPLETED"}\n\n',
            )
        return httpx.Response(status_code=404)

    client = httpx.Client(
        base_url="http://cluster.local:8000",
        transport=httpx.MockTransport(_handler),
    )
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://cluster.local:8000",
        http_client=client,
        console=Console(quiet=True),
    )

    mut_rc = adapter.run_mutation_testing(package_dir=pkg_dir, engine=MutationEngine.GREMLINS)
    assert mut_rc == 0
    pytest_rc = adapter.execute_pytest(test_nodes=["tests/unit"], cwd=pkg_dir)
    assert pytest_rc == 0

    assert len(captured_payloads) == 2
    mut_payload, test_payload = captured_payloads
    assert mut_payload["run_spec"]["id"] == "github-action-987654"
    assert mut_payload["run_spec"]["name"] == "CI Run [github-action-987654]"
    assert all(job["run_id"] == "github-action-987654" for job in mut_payload["jobs"])

    assert test_payload["run_spec"]["id"] == "github-action-987654"
    assert test_payload["run_spec"]["name"] == "CI Run [github-action-987654]"
    assert test_payload["jobs"][0]["id"] == "job-github-action-987654-demo_pkg-0"
    assert test_payload["jobs"][0]["run_id"] == "github-action-987654"
    assert test_payload["jobs"][0]["group_path"] == ["packages", "demo_pkg"]


def test_mutation_job_ids_disambiguate_distinct_targets(tmp_path: Path) -> None:
    """Verify _build_mutation_job_spec hashes target_files to prevent matrix Job ID collisions."""
    pkg_dir = tmp_path / "packages" / "demo_pkg"
    pkg_dir.mkdir(parents=True)
    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="http://localhost:8000",
        console=Console(quiet=True),
    )

    job_a = adapter._build_single_mutation_job_spec(
        run_id="github-action-42",
        package_dir=pkg_dir,
        rel_cwd=Path("packages/demo_pkg"),
        collateral_id=None,
        engine=MutationEngine.GREMLINS,
        reset_cache=False,
        workers=None,
        numprocesses=None,
        batch_size=10,
        report_file=None,
        target_files=["src/demo_pkg/a.py"],
        operators=None,
        mutant_timeout=None,
        prescan_workers=None,
        coverage_timeout=None,
        idx=0,
        op_idx=0,
        has_op_shards=False,
    )
    job_b = adapter._build_single_mutation_job_spec(
        run_id="github-action-42",
        package_dir=pkg_dir,
        rel_cwd=Path("packages/demo_pkg"),
        collateral_id=None,
        engine=MutationEngine.GREMLINS,
        reset_cache=False,
        workers=None,
        numprocesses=None,
        batch_size=10,
        report_file=None,
        target_files=["src/demo_pkg/b.py"],
        operators=None,
        mutant_timeout=None,
        prescan_workers=None,
        coverage_timeout=None,
        idx=0,
        op_idx=0,
        has_op_shards=False,
    )
    id_a = job_a["id"]
    id_b = job_b["id"]
    assert id_a != id_b
    assert id_a.startswith("job-github-action-42-demo_pkg-")
    assert id_b.startswith("job-github-action-42-demo_pkg-")


def test_cluster_runner_attaches_github_oidc_header(monkeypatch: Any) -> None:
    """Verify HexaqueueClusterRunnerAdapter attaches X-Hexaqueue-GitHub-OIDC in Actions."""
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", "https://oidc.example.com/token")
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "gha-req-tok")
    monkeypatch.setenv("HEXAQUEUE_GITHUB_OIDC_AUDIENCE", "hexaqueue")

    adapter = HexaqueueClusterRunnerAdapter(
        cluster_url="https://ctrl.example.com",
        console=Console(quiet=True),
    )

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {"value": "signed.oidc.jwt"}

    with patch(
        "hexaqual.adapters.runners.hexaqueue_cluster.adapter.httpx.get", return_value=fake_resp
    ) as mock_get:
        headers = adapter._get_headers()

    assert headers["X-Hexaqueue-GitHub-OIDC"] == "signed.oidc.jwt"
    mock_get.assert_called_once()
