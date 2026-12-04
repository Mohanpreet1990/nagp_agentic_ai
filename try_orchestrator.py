"""Dev helper: send a few messages in ONE session and print the replies.
Tests delegation, memory (follow-ups) and declining off-topic requests.
"""
import asyncio

from concierge.context import logged_in_guest
from concierge.llm import get_model
from concierge.orchestrator import build_orchestrator
from concierge.specialists import build_specialist, load_mcp_tools

MESSAGES = [
    "When is my checkout, and which room am I in?",
    "Is the kitchen open now?",
    "and what's on the menu?",
    "What's the weather today?",
]


async def main():
    tools = await load_mcp_tools()
    model = get_model()
    booking = build_specialist("booking", model, tools)
    kitchen = build_specialist("kitchen", model, tools)
    orchestrator = build_orchestrator(model, booking, kitchen)

    session = {"configurable": {"thread_id": "test-session"}}
    for msg in MESSAGES:
        print(f"GUEST: {msg}")
        result = await orchestrator.ainvoke(
            {"messages": [("user", msg)]}, session, context=logged_in_guest()
        )
        if result.get("__interrupt__"):
            print("(paused for approval - handled in Step 8)")
        else:
            print(f"CONCIERGE: {result['messages'][-1].text}")
        print("-" * 60)


asyncio.run(main())