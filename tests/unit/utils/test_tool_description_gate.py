"""Tests for the registration-time tool description check."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from registry.utils import tool_description_gate as gate


def _tool(name: str, description: object) -> dict:
    return {"name": name, "description": description}


class TestFindToolsWithoutDescription:
    def test_complete_tools_pass(self):
        tools = [_tool("a", "Does a"), _tool("b", "Does b")]
        assert gate.find_tools_without_description(tools) == []

    def test_empty_description_is_reported(self):
        assert gate.find_tools_without_description([_tool("a", "")]) == ["a"]

    @pytest.mark.parametrize("blank", [" ", "   ", "\n", "\t \n"])
    def test_whitespace_only_description_is_reported(self, blank: str):
        assert gate.find_tools_without_description([_tool("a", blank)]) == ["a"]

    def test_missing_and_null_description_are_reported(self):
        tools = [{"name": "no_key"}, _tool("null_value", None)]
        assert gate.find_tools_without_description(tools) == ["no_key", "null_value"]

    def test_non_string_description_is_reported(self):
        assert gate.find_tools_without_description([_tool("a", 123)]) == ["a"]

    def test_unnamed_tool_is_labelled(self):
        assert gate.find_tools_without_description([{"description": ""}]) == ["<unnamed>"]

    def test_only_the_bad_tools_are_returned_in_order(self):
        tools = [_tool("ok", "fine"), _tool("bad1", ""), _tool("ok2", "x"), _tool("bad2", " ")]
        assert gate.find_tools_without_description(tools) == ["bad1", "bad2"]

    def test_a_one_character_description_is_enough(self):
        assert gate.find_tools_without_description([_tool("a", "x")]) == []

    def test_no_tools_is_fine(self):
        assert gate.find_tools_without_description([]) == []


class TestDescribeMissingDescriptions:
    def test_single_tool_message(self):
        message = gate.describe_missing_descriptions(["only"])
        assert message.startswith("1 tool has an empty description: 'only'.")

    def test_plural_message_lists_every_name(self):
        message = gate.describe_missing_descriptions(["a", "b"])
        assert message.startswith("2 tools have an empty description: 'a', 'b'.")

    def test_long_lists_are_truncated_with_a_count(self):
        names = [f"t{i}" for i in range(gate.MAX_TOOL_NAMES_IN_MESSAGE + 5)]
        message = gate.describe_missing_descriptions(names)
        assert f"{len(names)} tools have" in message
        assert "and 5 more" in message
        assert f"'t{gate.MAX_TOOL_NAMES_IN_MESSAGE}'" not in message

    def test_message_tells_the_user_what_to_do(self):
        assert "Add a description to each tool" in gate.describe_missing_descriptions(["a"])


class TestToolsMissingDescriptionForRegistration:
    @pytest.fixture(autouse=True)
    def _enabled(self):
        with (
            patch.object(gate.settings, "require_tool_descriptions", True),
            patch.object(gate.settings, "tool_description_check_timeout_seconds", 5.0),
        ):
            yield

    @staticmethod
    def _client(result):
        return patch.object(
            gate.mcp_client_service,
            "get_tools_from_server_with_server_info",
            new=AsyncMock(return_value=result),
        )

    async def test_disabled_check_never_connects(self):
        with (
            patch.object(gate.settings, "require_tool_descriptions", False),
            self._client([_tool("a", "")]) as client,
        ):
            assert (
                await gate.tools_missing_description_for_registration(
                    {"proxy_pass_url": "https://x.example/mcp"}
                )
                == []
            )
        client.assert_not_called()

    async def test_server_without_url_is_skipped(self):
        with self._client([_tool("a", "")]) as client:
            assert (
                await gate.tools_missing_description_for_registration({"deployment": "local"}) == []
            )
        client.assert_not_called()

    async def test_bad_tools_are_returned(self):
        entry = {"proxy_pass_url": "https://x.example/mcp", "auth_scheme": "none"}
        with self._client([_tool("good", "ok"), _tool("bad", "")]) as client:
            assert await gate.tools_missing_description_for_registration(entry) == ["bad"]
        client.assert_awaited_once_with("https://x.example/mcp", entry)

    async def test_clean_server_passes(self):
        with self._client([_tool("good", "ok")]):
            assert (
                await gate.tools_missing_description_for_registration(
                    {"proxy_pass_url": "https://x.example/mcp"}
                )
                == []
            )

    async def test_unlistable_server_is_not_rejected(self):
        with self._client(None):
            assert (
                await gate.tools_missing_description_for_registration(
                    {"proxy_pass_url": "https://x.example/mcp"}
                )
                == []
            )

    async def test_client_errors_are_not_rejections(self):
        with patch.object(
            gate.mcp_client_service,
            "get_tools_from_server_with_server_info",
            new=AsyncMock(side_effect=RuntimeError("boom")),
        ):
            assert (
                await gate.tools_missing_description_for_registration(
                    {"proxy_pass_url": "https://x.example/mcp"}
                )
                == []
            )

    async def test_slow_servers_are_not_rejected(self):
        async def slow(*_args, **_kwargs):
            await asyncio.sleep(10)
            return [_tool("bad", "")]

        with (
            patch.object(gate.settings, "tool_description_check_timeout_seconds", 1.0),
            patch.object(
                gate.mcp_client_service, "get_tools_from_server_with_server_info", new=slow
            ),
        ):
            assert (
                await gate.tools_missing_description_for_registration(
                    {"proxy_pass_url": "https://x.example/mcp"}
                )
                == []
            )
