"""Dev helper: ask one specialist a question and print every message.
Usage:  python try_specialist.py booking "When is my checkout?"
(Only use read-only questions here; approvals are tested through the full app later.)
"""
import asyncio
import sys

from langchain_core.messages import HumanMessage

from concierge.context import logged_in_guest
from concierge.llm import get_model
from concierge.specialists import build_specialist, load_mcp_tools


async def main(specialist: str, question: str):
    tools = await load_mcp_tools()
    agent = build_specialist(specialist, get_model(), tools)
    result = await agent.ainvoke({"messages": [HumanMessage(question)]}, context=logged_in_guest())
    for m in result["messages"]:
        print(f"[{type(m).__name__}]", m.text or m.tool_calls)
        print()


asyncio.run(main(sys.argv[1], sys.argv[2]))