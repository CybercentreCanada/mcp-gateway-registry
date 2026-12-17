"""The logout handler's error fallback must not redirect to a caller-supplied URL.

The request's redirect_uri is validated early in the handler, but if anything fails before or during
that validation the fallback runs with the raw value, so it uses only the configured redirect.
"""

import asyncio
from unittest.mock import Mock, patch

import pytest


def _logout_with_failure(redirect_uri: str, config: dict):
    import auth_server.server as server_module

    request = Mock()
    request.headers = {}
    with (
        patch.object(server_module, "OAUTH2_CONFIG", config),
        patch.object(server_module, "_evaluate_redirect", side_effect=RuntimeError("boom")),
    ):
        return asyncio.run(
            server_module.oauth2_logout(
                provider="entra", request=request, redirect_uri=redirect_uri, id_token_hint=None
            )
        )


_PROVIDERS = {
    "entra": {"client_id": "c", "logout_url": "https://login.microsoftonline.com/t/logout"}
}


@pytest.mark.parametrize(
    "target", ["https://evil.example/x", "//evil.example", "javascript:alert(1)"]
)
def test_a_failure_never_redirects_to_the_callers_uri(target: str):
    response = _logout_with_failure(target, {"providers": _PROVIDERS})
    assert response.headers["location"] == "/login"


def test_the_configured_success_redirect_is_used_when_it_is_safe():
    config = {"providers": _PROVIDERS, "registry": {"success_redirect": "/home"}}
    assert _logout_with_failure("https://evil.example/x", config).headers["location"] == "/home"


def test_an_unsafe_configured_redirect_falls_back_to_login():
    config = {"providers": _PROVIDERS, "registry": {"success_redirect": "https://evil.example/x"}}
    assert _logout_with_failure("https://evil.example/x", config).headers["location"] == "/login"
