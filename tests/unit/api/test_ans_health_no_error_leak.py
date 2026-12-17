"""The ANS health route must not return raw exception text (it can name internal hosts or URLs)."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from registry.api import ans_routes


def _health():
    with (
        patch.object(ans_routes, "_check_ans_enabled"),
        patch.object(ans_routes, "_check_admin"),
        patch("registry.services.ans_client._check_circuit_breaker", return_value=True),
        patch.object(ans_routes.settings, "ans_api_endpoint", "https://ans.internal.example"),
        patch.object(ans_routes.settings, "ans_api_key", "k"),
        patch.object(ans_routes.settings, "ans_api_secret", "s"),
    ):
        return asyncio.run(
            ans_routes.get_ans_health(request=MagicMock(), user_context={"username": "admin"})
        )


def test_a_failed_request_returns_a_generic_error():
    client = MagicMock()
    client.get = AsyncMock(
        side_effect=httpx.ConnectError("could not reach https://ans.internal.example/v1")
    )
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    with patch.object(ans_routes.httpx, "AsyncClient", return_value=client):
        result = _health()
    assert result == {
        "status": "unhealthy",
        "api_reachable": False,
        "error": "ANS API request failed",
    }
    assert "internal.example" not in str(result)
