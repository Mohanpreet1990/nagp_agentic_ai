"""Requirement 5: approval is decided by config and enforced in code,
and an approval inside a specialist pauses the whole conversation."""
import asyncio
import json

from langgraph.types import Command

from concierge import config
from concierge.context import logged_in_guest
from concierge.orchestrator import build_orchestrator
from concierge.specialists import build_specialist
from tests.helpers import FakeModel, call, mcp_tools, say

ORDER = {"items": [{"name": "Veg Sandwich", "quantity": 1}, {"name": "Coffee", "quantity": 1}]}


def _orders():
    return json.loads((config.DATA_DIR / "orders.json").read_text(encoding="utf-8"))


async def _build(kitchen_script, orch_script):
    tools = await mcp_tools()
    booking = build_specialist("booking", FakeModel(responses=[say("unused")]), tools)
    kitchen = build_specialist("kitchen", FakeModel(responses=kitchen_script), tools)
    return build_orchestrator(FakeModel(responses=orch_script), booking, kitchen)


KITCHEN = [call("get_menu_and_kitchen_status", {}, "k1"), call("place_order", ORDER, "k2"),
           say("kitchen finished")]
ORCH = [call("kitchen_specialist", {"instruction": "Order 1 Veg Sandwich and 1 Coffee"}, "o1"),
        say("concierge reply")]


def test_gated_tools_come_from_config():
    assert {t for t, v in config.APPROVAL_REQUIRED.items() if v} == {"request_booking_action", "place_order"}


def test_order_pauses_whole_conversation_and_nothing_happens_yet():
    before = len(_orders())

    async def run():
        agent = await _build(KITCHEN, ORCH)
        cfg = {"configurable": {"thread_id": "pause"}}
        return await agent.ainvoke({"messages": [("user", "order")]}, cfg, context=logged_in_guest())
    result = asyncio.run(run())
    assert result["__interrupt__"], "the orchestrator should be paused"
    request = result["__interrupt__"][0].value["action_requests"][0]
    assert request["name"] == "place_order"
    assert len(_orders()) == before  # nothing placed before the guest decides


def test_reject_means_no_order():
    before = len(_orders())

    async def run():
        agent = await _build(KITCHEN, ORCH)
        cfg = {"configurable": {"thread_id": "reject"}}
        await agent.ainvoke({"messages": [("user", "order")]}, cfg, context=logged_in_guest())
        return await agent.ainvoke(Command(resume={"decisions": [{"type": "reject", "message": "no"}]}),
                                   cfg, context=logged_in_guest())
    result = asyncio.run(run())
    assert not result.get("__interrupt__")
    assert len(_orders()) == before


def test_approve_places_order_for_context_room():
    before = len(_orders())

    async def run():
        agent = await _build(KITCHEN, ORCH)
        cfg = {"configurable": {"thread_id": "approve"}}
        await agent.ainvoke({"messages": [("user", "order")]}, cfg, context=logged_in_guest())
        return await agent.ainvoke(Command(resume={"decisions": [{"type": "approve"}]}),
                                   cfg, context=logged_in_guest())
    asyncio.run(run())
    orders = _orders()
    assert len(orders) == before + 1 and orders[-1]["room"] == "305"