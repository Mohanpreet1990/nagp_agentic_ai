"""Shared test helpers: a scripted fake model and MCP tools with a fixed clock."""
import os

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langchain_mcp_adapters.client import MultiServerMCPClient

from concierge import config

FIXED_TIME = "2026-12-03T08:00"  # breakfast time: kitchen open


class FakeModel(FakeMessagesListChatModel):
    """Returns the scripted messages in order. No API key, no network."""

    def bind_tools(self, tools, **kwargs):
        return self


def call(tool_name: str, args: dict, call_id: str = "c1") -> AIMessage:
    """A scripted AI message that calls one tool."""
    return AIMessage(content="", tool_calls=[{"name": tool_name, "args": args, "id": call_id}])


def say(text: str) -> AIMessage:
    return AIMessage(content=text)


async def mcp_tools(now: str = FIXED_TIME):
    """Load the real MCP tools, with the server's clock fixed for repeatable tests."""
    server = {**config.MCP_SERVER["hostel"], "env": {**os.environ, "HOSTEL_NOW": now}}
    return await MultiServerMCPClient({"hostel": server}).get_tools()


def tool_messages(result) -> list:
    return [m for m in result["messages"] if m.type == "tool"]