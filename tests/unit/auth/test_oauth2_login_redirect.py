"""Tests for the registry's /auth/{provider} login redirect.

The provider comes from the URL path, so it must be a plain provider name before it is put in
the auth-server URL, and the redirect URL (which carries the registry URL) must not be logged.
"""

import asyncio
import logging
import urllib.parse
from unittest.mock import MagicMock, patch

import pytest

from registry.auth import routes

AUTH_URL = "https://auth.example.com"
REGISTRY_URL = "https://reg.example.com/registry/"


def _login(provider: str):
    with (
        patch.object(routes, "_build_external_url", return_value=REGISTRY_URL),
        patch.object(routes.settings, "auth_server_external_url", AUTH_URL),
    ):
        return asyncio.run(routes.oauth2_login_redirect(provider, MagicMock()))


class TestLoginRedirect:
    def test_redirects_to_the_auth_server_login_for_the_provider(self):
        response = _login("entra")
        assert response.status_code == 302
        assert response.headers["location"].startswith(
            f"{AUTH_URL}/oauth2/login/entra?redirect_uri="
        )

    def test_registry_url_is_percent_encoded_in_the_query(self):
        location = _login("entra").headers["location"]
        query = urllib.parse.urlparse(location).query
        assert query == "redirect_uri=" + urllib.parse.quote(REGISTRY_URL, safe="")
        assert urllib.parse.parse_qs(query)["redirect_uri"] == [REGISTRY_URL]

    @pytest.mark.parametrize(
        "provider",
        ["keycloak", "cognito", "entra", "okta", "github", "auth0", "pingfederate", "google"],
    )
    def test_every_configured_provider_name_is_accepted(self, provider: str):
        assert (
            _login(provider).headers["location"].startswith(f"{AUTH_URL}/oauth2/login/{provider}?")
        )

    @pytest.mark.parametrize(
        "provider",
        [
            "..",
            "a/b",
            "a?x=1",
            "a#f",
            "a@evil.com",
            "a\r\nSet-Cookie: x=1",
            "a b",
            "",
            "x" * 65,
            "ü",
        ],
    )
    def test_anything_that_is_not_a_provider_name_is_refused(self, provider: str):
        response = _login(provider)
        assert response.status_code == 302
        assert response.headers["location"] == "/login?error=oauth2_redirect_failed"

    def test_the_redirect_url_is_not_logged(self, caplog: pytest.LogCaptureFixture):
        with caplog.at_level(logging.INFO, logger=routes.logger.name):
            _login("entra")
        assert "redirect_uri" not in caplog.text
        assert REGISTRY_URL not in caplog.text
        assert "provider entra" in caplog.text

    def test_a_rejected_provider_is_logged_by_length_only(self, caplog: pytest.LogCaptureFixture):
        with caplog.at_level(logging.WARNING, logger=routes.logger.name):
            _login("a\r\nforged log line")
        assert "forged" not in caplog.text
        assert "invalid provider name" in caplog.text

    def test_failure_while_building_the_url_falls_back_to_the_login_page(self):
        with patch.object(routes, "_build_external_url", side_effect=RuntimeError("boom")):
            response = asyncio.run(routes.oauth2_login_redirect("entra", MagicMock()))
        assert response.headers["location"] == "/login?error=oauth2_redirect_failed"
