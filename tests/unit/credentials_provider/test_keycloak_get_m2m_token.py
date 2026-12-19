"""The Keycloak token helper must log only the OAuth error code, not the provider's free text.

`error_description` can echo the client id or parts of the credentials, so it must not reach the logs.
"""

import importlib.util
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

_SRC = (
    Path(__file__).resolve().parents[3] / "credentials-provider" / "keycloak" / "get_m2m_token.py"
)
_spec = importlib.util.spec_from_file_location("keycloak_get_m2m_token", _SRC)
helper = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(helper)


def _token_error_response() -> MagicMock:
    response = MagicMock()
    response.json.return_value = {
        "error": "invalid_client",
        "error_description": "client secret s3cr3t-value does not match for client abc",
    }
    return response


def test_error_response_logs_the_error_code_only(caplog):
    generator = helper.TokenGenerator()
    with (
        patch.object(helper.requests, "post", return_value=_token_error_response()),
        caplog.at_level(logging.ERROR, logger=helper.__name__),
    ):
        result = generator.get_token_from_keycloak(
            "abc", "s3cr3t-value", "https://kc.example.com", "realm"
        )
    assert result is None
    assert "invalid_client" in caplog.text
    assert "s3cr3t-value" not in caplog.text
    assert "does not match" not in caplog.text
