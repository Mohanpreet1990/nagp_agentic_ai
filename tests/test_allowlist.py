"""Requirement 4: each specialist receives only its own tools."""
import asyncio

from concierge.context import logged_in_guest
from concierge.specialists import build_specialist, select_tools
from tests.helpers import FakeModel, call, mcp_tools, say, tool_messages

BOOKING_TOOLS = {"get_my_booking", "request_booking_action"}
KITCHEN_TOOLS = {"get_menu_and_kitchen_status", "place_order"}


def test_kitchen_gets_no_booking_tools():
    tools = asyncio.run(mcp_tools())
    names = {t.name for t in select_tools(tools, "kitchen")}
    assert names == KITCHEN_TOOLS
    assert not names & BOOKING_TOOLS


def test_booking_gets_no_kitchen_tools():
    tools = asyncio.run(mcp_tools())
    names = {t.name for t in select_tools(tools, "booking")}
    assert names == BOOKING_TOOLS
    assert not names & KITCHEN_TOOLS


def test_built_agents_only_hold_their_own_tools():
    tools = asyncio.run(mcp_tools())
    kitchen = build_specialist("kitchen", FakeModel(responses=[say("hi")]), tools)
    booking = build_specialist("booking", FakeModel(responses=[say("hi")]), tools)
    assert set(kitchen.nodes["tools"].bound.tools_by_name) == KITCHEN_TOOLS
    assert set(booking.nodes["tools"].bound.tools_by_name) == BOOKING_TOOLS


def test_kitchen_cannot_call_booking_tool_even_if_model_tries():
    async def run():
        tools = await mcp_tools()
        model = FakeModel(responses=[call("get_my_booking", {}), say("done")])
        kitchen = build_specialist("kitchen", model, tools)
        return await kitchen.ainvoke({"messages": [("user", "show booking")]},
                                     context=logged_in_guest())

    msg = tool_messages(asyncio.run(run()))[0]
    assert msg.content.startswith("BLOCKED")
    assert "not allowed for the kitchen specialist" in msg.content


def test_booking_cannot_call_kitchen_tool_even_if_model_tries():
    async def run():
        tools = await mcp_tools()
        model = FakeModel(responses=[call("place_order", {"items": [{"name": "Coffee"}]}), say("done")])
        booking = build_specialist("booking", model, tools)
        return await booking.ainvoke({"messages": [("user", "order coffee")]},
                                     context=logged_in_guest())

    msg = tool_messages(asyncio.run(run()))[0]
    assert msg.content.startswith("BLOCKED")
    assert "not allowed for the booking specialist" in msg.content