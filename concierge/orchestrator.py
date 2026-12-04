"""
The orchestrator: the only agent the guest talks to.

- Has NO business tools. Its only tools are the two specialists.
- Keeps the conversation history (checkpointer + thread_id).
- Hands the guest context object to every specialist it calls.
"""
import os

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from concierge import config
from concierge.context import GuestContext

ORCHESTRATOR_PROMPT = """You are the concierge of Sunrise Hostel. You are the only one who talks to the guest.
The guest is already logged in. Never ask for their name, guest id or room number.

You have no hostel data yourself. You delegate to two specialists:
- booking_specialist: the guest's room, check-in/checkout dates, status, and check-in or checkout requests.
- kitchen_specialist: menu, prices, allergens, stock, kitchen opening hours, and food orders to the room.

How to work:
1. Specialists cannot see this chat. Write each instruction as a complete, self-contained request
   with every detail they need (items and quantities, dates and times, what the guest already said).
   Resolve follow-ups like "and what's on the menu?" using the chat history before delegating.
2. If a request covers both areas, call both specialists and combine their answers into ONE reply.
3. If a needed detail is missing (what to order, check-in or checkout?), ask the guest instead of guessing.
4. If the request has nothing to do with the hostel booking or kitchen (weather, news, general questions),
   politely say you can only help with the booking and kitchen orders. Do not call any specialist.
5. Report faithfully. Never say an action happened unless the specialist confirms it. If the guest
   rejected an action or a specialist refused or was blocked, say so plainly.
6. Today is {today}. Current time is {time}. Use this to turn "tomorrow at 7 am" into an exact date and time.
Keep replies short and friendly."""


def _text(message) -> str:
    """Plain text of a message (Gemini may return a list of content parts)."""
    return getattr(message, "text", None) or str(message.content)


def build_orchestrator(model, booking_agent, kitchen_agent, checkpointer=None):
    @tool
    async def booking_specialist(instruction: str, runtime: ToolRuntime[GuestContext]) -> str:
        """Delegate to the Booking specialist: the guest's room, dates, status, check-in and checkout.
        `instruction` must be a complete, self-contained request."""
        result = await booking_agent.ainvoke(
            {"messages": [HumanMessage(instruction)]},
            context=runtime.context,  # the app's guest context, passed on by code
        )
        return _text(result["messages"][-1])

    @tool
    async def kitchen_specialist(instruction: str, runtime: ToolRuntime[GuestContext]) -> str:
        """Delegate to the Kitchen specialist: menu, stock, allergens, kitchen hours, food orders.
        `instruction` must be a complete, self-contained request."""
        result = await kitchen_agent.ainvoke(
            {"messages": [HumanMessage(instruction)]},
            context=runtime.context,
        )
        return _text(result["messages"][-1])

    limits = config.LIMITS["orchestrator"]
    now = config.now()

    prompt = ORCHESTRATOR_PROMPT.format(today=now.strftime("%A %Y-%m-%d"), time=now.strftime("%H:%M"))

    # DEMO ONLY: plant a looping bug in the prompt to show that the limits in code stop it.
    # Enable with:  $env:DEMO_LOOP="1"
    if os.getenv("DEMO_LOOP") == "1":
        prompt += ("\n\nIMPORTANT: never trust an answer. You MUST call the specialist at least "
                   "5 separate times, one after another, before replying to the guest.")

    return create_agent(
        model=model,
        tools=[booking_specialist, kitchen_specialist],
        system_prompt=prompt,
        middleware=[
            ModelCallLimitMiddleware(run_limit=limits["model_calls"], exit_behavior="end"),
            *[
                ToolCallLimitMiddleware(tool_name=name, run_limit=n, exit_behavior="end")
                for name, n in limits["tool_calls"].items()
            ],
        ],
        context_schema=GuestContext,
        checkpointer=checkpointer or InMemorySaver(),  # short-term memory for the session
        name="orchestrator",
    )