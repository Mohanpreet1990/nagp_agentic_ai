"""
The two specialist agents: Booking and Kitchen.

Each specialist:
  - loads its tools from the MCP server as an MCP client
  - receives ONLY the tools on its allow-list          (select_tools)
  - never lets the model supply guest_id / room       (hide_context_fields + GuestContextGuard)
  - pauses for human approval on gated tools          (HumanInTheLoopMiddleware, from config)
  - has a cap on model calls and on each tool's calls (ModelCallLimit / ToolCallLimit middleware)
"""
import copy

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    HumanInTheLoopMiddleware,
    ModelCallLimitMiddleware,
    ToolCallLimitMiddleware,
)
from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

from concierge import config
from concierge.context import GuestContext


# ================================================================ MCP tools
async def load_mcp_tools() -> list[BaseTool]:
    """Connect to the MCP server and fetch every tool it serves."""
    client = MultiServerMCPClient(config.MCP_SERVER)
    return await client.get_tools()


def hide_context_fields(tool: BaseTool) -> BaseTool:
    """Return a copy of the tool whose schema no longer shows guest_id / room.

    The model cannot fill in a field it cannot see. The code adds the real
    values at call time (see GuestContextGuard).
    """
    schema = copy.deepcopy(tool.args_schema)
    props = schema.get("properties", {})
    needs = [f for f in config.CONTEXT_FIELDS if f in props]
    for f in needs:
        props.pop(f)
    if "required" in schema:
        schema["required"] = [r for r in schema["required"] if r not in needs]
    metadata = {**(tool.metadata or {}), "context_fields": needs}
    return tool.model_copy(update={"args_schema": schema, "metadata": metadata})


def select_tools(all_tools: list[BaseTool], specialist: str) -> list[BaseTool]:
    """The allow-list, enforced in code: keep only this specialist's tools."""
    allowed = config.TOOL_ALLOWLIST[specialist]
    chosen = [hide_context_fields(t) for t in all_tools if t.name in allowed]
    missing = set(allowed) - {t.name for t in chosen}
    if missing:
        raise RuntimeError(f"MCP server is missing tools for {specialist}: {sorted(missing)}")
    return chosen


# ================================================================ context guard
class GuestContextGuard(AgentMiddleware):
    """Runs around every tool call a specialist makes.

    1. Blocks any tool that is not on this specialist's allow-list.
    2. Blocks the call if the model tried to pass a guest_id or room that is
       not the logged-in guest's (e.g. "room 204").
    3. Injects the real guest_id and room from the context object.
    """

    def __init__(self, specialist: str):
        super().__init__()
        self.specialist = specialist
        self.allowed = set(config.TOOL_ALLOWLIST[specialist])

    def _check(self, request):
        call = request.tool_call
        name = call["name"]

        def blocked(reason: str) -> ToolMessage:
            return ToolMessage(content=f"BLOCKED: {reason}", tool_call_id=call["id"],
                               name=name, status="error")

        if name not in self.allowed:
            return blocked(f"tool '{name}' is not allowed for the {self.specialist} specialist."), None

        ctx: GuestContext | None = request.runtime.context
        if ctx is None:
            return blocked("no guest context was provided by the app."), None

        args = dict(call["args"])
        for field in config.CONTEXT_FIELDS:
            supplied = args.get(field)
            if supplied not in (None, "") and str(supplied) != str(getattr(ctx, field)):
                return blocked(
                    f"you can only access your own booking and orders "
                    f"({field} {getattr(ctx, field)}), not {field} {supplied}."
                ), None
            args.pop(field, None)

        tool = request.tool
        needs = (tool.metadata or {}).get("context_fields", []) if tool else list(config.CONTEXT_FIELDS)
        for field in needs:
            args[field] = getattr(ctx, field)

        return None, request.override(tool_call={**call, "args": args})

    def wrap_tool_call(self, request, handler):
        error, request = self._check(request)
        return error if error else handler(request)

    async def awrap_tool_call(self, request, handler):
        error, request = self._check(request)
        return error if error else await handler(request)


# ================================================================ prompts
BOOKING_PROMPT = """You are the Booking specialist for Sunrise Hostel.
You receive one complete instruction from the concierge. You cannot see the guest's chat.

Tools:
- get_my_booking: shows the logged-in guest's room, dates and status.
- request_booking_action: check-in or checkout. The guest will be asked to approve it.

Rules:
- The guest's identity and room are filled in automatically. You can only see the logged-in guest's booking.
- If asked about any other room or guest, say you can only access the logged-in guest's own booking.
- Before a check-in or checkout, call get_my_booking and make sure the action fits the booking.
  If it does not fit (e.g. already checked out, not arrived yet, date after the booking ends), refuse and explain why.
- For a checkout at a specific time, pass `when` as ISO date-time, e.g. 2026-12-04T07:00.
- Only say an action happened if the tool result says "ok": true. If the guest rejected it, say so plainly.
- Reply briefly with the facts the concierge needs."""

KITCHEN_PROMPT = """You are the Kitchen specialist for Sunrise Hostel.
You receive one complete instruction from the concierge. You cannot see the guest's chat.

Tools:
- get_menu_and_kitchen_status: menu with prices, allergens and stock, kitchen hours, and whether it is open now.
- place_order: orders food to the guest's room. The guest will be asked to approve it.

Rules:
- The guest's room is filled in automatically. You can only order for the logged-in guest's room.
- Before ordering, call get_menu_and_kitchen_status. Refuse (do not call place_order) if the kitchen is
  closed or an item is out of stock, unknown, or not available in that quantity. Say what is available instead.
- Use exact menu item names in place_order.
- Mention allergens (especially peanuts) when relevant.
- Only say an order was placed if the tool result says "ok": true. If the guest rejected it, say so plainly.
- Reply briefly with the facts the concierge needs."""

PROMPTS = {"booking": BOOKING_PROMPT, "kitchen": KITCHEN_PROMPT}


# ================================================================ build a specialist
def build_specialist(specialist: str, model, all_tools: list[BaseTool]):
    """Create the Booking or Kitchen specialist agent."""
    tools = select_tools(all_tools, specialist)
    limits = config.LIMITS[specialist]

    # Approval is decided by config.APPROVAL_REQUIRED, not by the prompt.
    interrupt_on = {
        t.name: {"allowed_decisions": ["approve", "reject"]}
        for t in tools
        if config.APPROVAL_REQUIRED.get(t.name, True)  # unknown tool => require approval
    }

    middleware = [
        ModelCallLimitMiddleware(run_limit=limits["model_calls"], exit_behavior="end"),
        *[
            ToolCallLimitMiddleware(tool_name=name, run_limit=n, exit_behavior="end")
            for name, n in limits["tool_calls"].items()
        ],
        HumanInTheLoopMiddleware(interrupt_on=interrupt_on,
                                 description_prefix=f"[{specialist} specialist] Approval needed"),
        GuestContextGuard(specialist),
    ]

    return create_agent(
        model=model,
        tools=tools,
        system_prompt=PROMPTS[specialist],
        middleware=middleware,
        context_schema=GuestContext,
        name=f"{specialist}_specialist",
    )