"""Extra credit: guest id and room come only from the app's context object."""
import asyncio
import json

from concierge.context import GuestContext, logged_in_guest
from concierge.specialists import build_specialist, select_tools
from tests.helpers import FakeModel, call, mcp_tools, say, tool_messages


def _run_booking(model, context):
    async def run():
        agent = build_specialist("booking", model, await mcp_tools())
        return await agent.ainvoke({"messages": [("user", "show booking")]}, context=context)
    return asyncio.run(run())


def test_model_cannot_see_guest_id_or_room():
    tools = asyncio.run(mcp_tools())
    for specialist in ("booking", "kitchen"):
        for tool in select_tools(tools, specialist):
            props = tool.args_schema.get("properties", {})
            assert "guest_id" not in props and "room" not in props, tool.name


def test_context_is_injected_into_tool_calls():
    result = _run_booking(FakeModel(responses=[call("get_my_booking", {}), say("ok")]),
                          logged_in_guest())
    data = json.loads(tool_messages(result)[0].text)
    assert data["booking"]["room"] == "305"
    assert data["booking"]["guest_id"] == "G001"


def test_request_for_room_204_is_blocked():
    """R6: even if the model passes room 204, the guard blocks it."""
    result = _run_booking(FakeModel(responses=[call("get_my_booking", {"room": "204"}), say("no")]),
                          logged_in_guest())
    msg = tool_messages(result)[0]
    assert msg.content.startswith("BLOCKED")
    assert "204" in msg.content and "Priya" not in msg.content


def test_order_for_another_room_is_blocked():
    async def run():
        model = FakeModel(responses=[call("get_menu_and_kitchen_status", {"room": "204"}), say("no")])
        agent = build_specialist("kitchen", model, await mcp_tools())
        return await agent.ainvoke({"messages": [("user", "x")]}, context=logged_in_guest())
    # get_menu has no room field at all; any room value supplied by the model is still rejected
    assert tool_messages(asyncio.run(run()))[0].content.startswith("BLOCKED")


def test_unknown_guest_gets_clear_booking_not_found():
    result = _run_booking(FakeModel(responses=[call("get_my_booking", {}), say("ok")]),
                          GuestContext(guest_id="G999", room="999"))
    data = json.loads(tool_messages(result)[0].text)
    assert data["ok"] is False and "Booking not found" in data["error"]