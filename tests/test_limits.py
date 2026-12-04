"""Requirement 3: caps on model calls and on each tool (including each specialist)."""
import asyncio

from concierge import config
from concierge.context import logged_in_guest
from concierge.orchestrator import build_orchestrator
from concierge.specialists import build_specialist
from tests.helpers import FakeModel, call, mcp_tools, say


def _status_calls(n):
    return [call("get_menu_and_kitchen_status", {}, f"k{i}") for i in range(n)]


def test_specialist_tool_limit_stops_a_loop():
    limit = config.LIMITS["kitchen"]["tool_calls"]["get_menu_and_kitchen_status"]

    async def run():
        model = FakeModel(responses=_status_calls(10) + [say("never reached")])
        agent = build_specialist("kitchen", model, await mcp_tools())
        return await agent.ainvoke({"messages": [("user", "loop")]}, context=logged_in_guest())

    result = asyncio.run(run())
    executed = [m for m in result["messages"] if m.type == "tool" and m.status != "error"]
    assert len(executed) == limit
    assert "limit" in result["messages"][-1].text.lower()


def test_specialist_model_call_limit(monkeypatch):
    monkeypatch.setitem(config.LIMITS["kitchen"], "model_calls", 2)
    monkeypatch.setitem(config.LIMITS["kitchen"], "tool_calls", {"get_menu_and_kitchen_status": 99})

    async def run():
        model = FakeModel(responses=_status_calls(10))
        agent = build_specialist("kitchen", model, await mcp_tools())
        return await agent.ainvoke({"messages": [("user", "loop")]}, context=logged_in_guest())

    result = asyncio.run(run())
    assert "model call limit" in result["messages"][-1].text.lower()


def test_orchestrator_limits_calls_to_a_specialist():
    limit = config.LIMITS["orchestrator"]["tool_calls"]["kitchen_specialist"]

    async def run():
        tools = await mcp_tools()
        kitchen = build_specialist("kitchen", FakeModel(responses=[say("open")] * 10), tools)
        booking = build_specialist("booking", FakeModel(responses=[say("x")]), tools)
        orch_script = [call("kitchen_specialist", {"instruction": "status?"}, f"o{i}") for i in range(10)]
        agent = build_orchestrator(FakeModel(responses=orch_script), booking, kitchen)
        return await agent.ainvoke({"messages": [("user", "loop")]},
                                   {"configurable": {"thread_id": "lim"}}, context=logged_in_guest())

    result = asyncio.run(run())
    delegated = [m for m in result["messages"] if m.type == "tool" and m.status != "error"]
    assert len(delegated) == limit
    assert "limit" in result["messages"][-1].text.lower()