"""Tests for the admin-only registration path policy and the slug helpers it uses."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from registry.utils.path_utils import (
    derive_registration_path,
    slugify_name,
)
from registry.utils.registration_path_policy import enforce_registration_path_policy

_SETTINGS = "registry.utils.registration_path_policy.settings"
_ADMIN = {"username": "root", "is_admin": True}
_USER = {"username": "dev", "is_admin": False}


async def _enforce(
    *,
    name: str = "Test Bot Agent",
    path: str | None = "/test-bot-agent",
    user: dict | None = _USER,
    exists: bool = False,
    enabled: bool = True,
) -> str | None:
    with patch(_SETTINGS, SimpleNamespace(registration_path_admin_only=enabled)):
        return await enforce_registration_path_policy(
            name=name,
            path=path,
            user_context=user,
            path_exists=AsyncMock(return_value=exists),
            entity_label="agent",
        )


class TestSlugHelpers:
    """The backend slug has to equal the one the UI pre-fills (frontend/src/utils/slug.ts)."""

    @pytest.mark.parametrize(
        ("name", "slug"),
        [
            ("test_bot_agent", "test-bot-agent"),
            ("Test Bot Agent", "test-bot-agent"),
            ("  --Weird__Name!!  ", "weird-name"),
            ("A", "a"),
            ("Caf\u00e9 2", "caf-2"),
            ("!!!", ""),
            ("", ""),
        ],
    )
    def test_slugify_name(self, name: str, slug: str) -> None:
        assert slugify_name(name) == slug

    def test_derive_path(self) -> None:
        assert derive_registration_path("test_bot_agent") == "/test-bot-agent"

    def test_derive_path_with_prefix(self) -> None:
        assert derive_registration_path("Dev Essentials", "virtual") == "/virtual/dev-essentials"

    def test_derive_path_is_empty_without_a_slug(self) -> None:
        assert derive_registration_path("???") == ""


class TestPolicyDisabled:
    @pytest.mark.asyncio
    async def test_any_path_is_left_alone(self) -> None:
        assert await _enforce(path="/anything", enabled=False) is None


class TestAdmin:
    @pytest.mark.asyncio
    async def test_admin_may_choose_any_path(self) -> None:
        assert await _enforce(path="/custom", user=_ADMIN) is None


class TestNonAdmin:
    @pytest.mark.asyncio
    async def test_derived_path_is_accepted(self) -> None:
        assert await _enforce(name="test_bot_agent", path="/test-bot-agent") is None

    @pytest.mark.asyncio
    async def test_missing_leading_slash_and_trailing_slash_are_tolerated(self) -> None:
        assert await _enforce(path="test-bot-agent/") is None

    @pytest.mark.asyncio
    async def test_other_path_is_forbidden_and_names_the_derived_path(self) -> None:
        with pytest.raises(HTTPException) as err:
            await _enforce(path="/test-bot-agent-2")

        assert err.value.status_code == 403
        assert "'/test-bot-agent'" in err.value.detail

    @pytest.mark.asyncio
    async def test_case_difference_is_not_the_derived_path(self) -> None:
        with pytest.raises(HTTPException) as err:
            await _enforce(path="/Test-Bot-Agent")

        assert err.value.status_code == 403

    @pytest.mark.asyncio
    async def test_blank_path_is_replaced_by_the_derived_one(self) -> None:
        assert await _enforce(path="  ") == "/test-bot-agent"
        assert await _enforce(path=None) == "/test-bot-agent"

    @pytest.mark.asyncio
    async def test_path_that_already_exists_is_left_to_the_existing_checks(self) -> None:
        """Overwrite and new-version registrations target an existing path."""
        assert await _enforce(path="/older-name", exists=True) is None

    @pytest.mark.asyncio
    async def test_name_without_a_slug_is_rejected(self) -> None:
        with pytest.raises(HTTPException) as err:
            await _enforce(name="???", path="/x")

        assert err.value.status_code == 422

    @pytest.mark.asyncio
    async def test_missing_user_context_is_treated_as_non_admin(self) -> None:
        """Fail closed: no identity never earns the admin exemption."""
        with pytest.raises(HTTPException):
            await _enforce(path="/custom", user=None)
