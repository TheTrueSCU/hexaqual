"""Unit tests for Hexaqueue cluster SSE streaming mixin."""

from hexaqual.adapters.runners.hexaqueue_cluster.streaming import _ClusterStreamingMixin


def test_streaming_mixin_outcome_mapping() -> None:
    """Verify _ClusterStreamingMixin maps cluster outcomes to exit codes."""
    assert _ClusterStreamingMixin._outcome_to_exit_code("completed") == 0
    assert _ClusterStreamingMixin._outcome_to_exit_code("failed") == 1


def test_register_github_callback_forces_fresh_oidc_and_retries_401(monkeypatch) -> None:
    """Verify callback registration refreshes OIDC JWT and retries once on HTTP 401."""
    from unittest.mock import MagicMock

    from hexaqual.adapters.runners.hexaqueue_cluster.adapter import HexaqueueClusterRunnerAdapter

    monkeypatch.setenv("HEXAQUEUE_GH_REPOSITORY", "TheTrueSCU/hexaqueue")
    monkeypatch.setenv("HEXAQUEUE_GH_HEAD_SHA", "deadbeef")
    monkeypatch.setenv("HEXAQUEUE_GH_RUN_ID", "12345")

    adapter = HexaqueueClusterRunnerAdapter(cluster_url="https://cluster.example.com")
    refresh_calls: list[bool] = []

    def _fake_get_headers(*, force_refresh_oidc: bool = False) -> dict[str, str]:
        refresh_calls.append(force_refresh_oidc)
        return {"X-Hexaqueue-GitHub-OIDC": f"jwt-{len(refresh_calls)}"}

    monkeypatch.setattr(adapter, "_get_headers", _fake_get_headers)

    resp_401 = MagicMock(status_code=401)
    resp_200 = MagicMock(status_code=200)
    fake_client = MagicMock()
    fake_client.post.side_effect = [resp_401, resp_200]

    ok = adapter._register_github_callback(fake_client, "run-abc")
    assert ok is True
    assert refresh_calls == [True, True]
    assert fake_client.post.call_count == 2


def test_fetch_github_oidc_token_force_refresh_clears_cache(monkeypatch) -> None:
    """Verify force_refresh bypasses and replaces the cached GitHub OIDC token."""
    from unittest.mock import MagicMock, patch

    from hexaqual.adapters.runners.hexaqueue_cluster.adapter import HexaqueueClusterRunnerAdapter

    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", "https://token.actions.example/id")
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "req-tok")

    adapter = HexaqueueClusterRunnerAdapter(cluster_url="https://cluster.example.com")
    adapter._cached_github_oidc_token = "stale-jwt"

    cached = adapter._fetch_github_oidc_token()
    assert cached == "stale-jwt"

    fake_resp = MagicMock(status_code=200)
    fake_resp.json.return_value = {"value": "fresh-jwt"}
    with patch("httpx.get", return_value=fake_resp) as mock_get:
        refreshed = adapter._fetch_github_oidc_token(force_refresh=True)
        assert refreshed == "fresh-jwt"
        assert mock_get.call_count == 1
        assert adapter._cached_github_oidc_token == "fresh-jwt"


def test_register_github_callback_double_401_fails_closed(monkeypatch) -> None:
    """Verify callback registration stops after one 401 retry and falls back to polling."""
    from unittest.mock import MagicMock

    from hexaqual.adapters.runners.hexaqueue_cluster.adapter import HexaqueueClusterRunnerAdapter

    monkeypatch.setenv("HEXAQUEUE_GH_REPOSITORY", "TheTrueSCU/hexaqueue")
    monkeypatch.setenv("HEXAQUEUE_GH_HEAD_SHA", "deadbeef")
    monkeypatch.setenv("HEXAQUEUE_GH_RUN_ID", "12345")

    adapter = HexaqueueClusterRunnerAdapter(cluster_url="https://cluster.example.com")
    monkeypatch.setattr(
        adapter,
        "_get_headers",
        lambda *, force_refresh_oidc=False: {"X-Hexaqueue-GitHub-OIDC": "jwt"},
    )

    fake_client = MagicMock()
    fake_client.post.side_effect = [MagicMock(status_code=401), MagicMock(status_code=401)]

    ok = adapter._register_github_callback(fake_client, "run-abc")
    assert ok is False
    assert fake_client.post.call_count == 2


def test_fetch_github_oidc_token_concurrent_force_refresh(monkeypatch) -> None:
    """Verify concurrent force_refresh=True calls leave a valid cached token without errors."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from unittest.mock import MagicMock, patch

    from hexaqual.adapters.runners.hexaqueue_cluster.adapter import HexaqueueClusterRunnerAdapter

    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", "https://token.actions.example/id")
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "req-tok")

    adapter = HexaqueueClusterRunnerAdapter(cluster_url="https://cluster.example.com")
    barrier = Barrier(6)

    def _fake_get(*args, **kwargs):
        resp = MagicMock(status_code=200)
        resp.json.return_value = {"value": "fresh-jwt"}
        return resp

    def _worker(_: int) -> str | None:
        barrier.wait(timeout=5)
        return adapter._fetch_github_oidc_token(force_refresh=True)

    with (
        patch("httpx.get", side_effect=_fake_get),
        ThreadPoolExecutor(max_workers=6) as pool,
    ):
        results = list(pool.map(_worker, range(6)))

    assert all(tok == "fresh-jwt" for tok in results)
    assert adapter._cached_github_oidc_token == "fresh-jwt"
