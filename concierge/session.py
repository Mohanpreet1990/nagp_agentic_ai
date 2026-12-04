"""
One chat session with the concierge, plus trace recording.

ConciergeSession.send(text)      -> runs the orchestrator for one guest message
ConciergeSession.decide(approve) -> resumes a paused conversation after approve / reject

Both return a Turn: either a final reply, or an approval request.
Every step (delegations, tool calls, tool results, approvals, replies) is
printed live and written to a trace file in traces/.
"""
import json
from dataclasses import dataclass, field
from datetime import datetime

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import Command

from concierge import config
from concierge.context import GuestContext, logged_in_guest
from concierge.llm import get_model
from concierge.orchestrator import build_orchestrator
from concierge.specialists import build_specialist, load_mcp_tools


@dataclass
class Turn:
    reply: str | None = None                                # final answer for the guest
    approval: list[dict] = field(default_factory=list)      # pending actions, if paused


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # Gemini / MCP content blocks
        return " ".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content)


def _short(text: str, limit: int = 400) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + " ..."


class ConciergeSession:
    def __init__(self, name: str = "session", context: GuestContext | None = None,
                 verbose: bool = True, model=None):
        self.context = context or logged_in_guest()
        self.verbose = verbose
        self.model = model
        self.config = {"configurable": {"thread_id": name}}
        config.TRACES_DIR.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.trace_path = config.TRACES_DIR / f"{name}-{stamp}.md"
        self.agent = None
        self._seen: set[str] = set()

    # ------------------------------------------------------------ setup
    async def start(self):
        tools = await load_mcp_tools()
        model = self.model or get_model()
        booking = build_specialist("booking", model, tools)
        kitchen = build_specialist("kitchen", model, tools)
        self.agent = build_orchestrator(model, booking, kitchen)
        self._log(f"# Trace: {self.trace_path.stem}\n\n"
                  f"Guest context (from the app): guest_id={self.context.guest_id}, "
                  f"room={self.context.room}  \nHostel time: {config.now():%Y-%m-%d %H:%M}\n")

    # ------------------------------------------------------------ public API
    async def send(self, text: str) -> Turn:
        self._log(f"\n## GUEST: {text}\n")
        return await self._run({"messages": [("user", text)]})

    async def decide(self, approve: bool, pending: list[dict]) -> Turn:
        if approve:
            decision = {"type": "approve"}
            self._log("- **GUEST DECISION:** APPROVED")
        else:
            decision = {"type": "reject",
                        "message": "The guest REJECTED this action. It was not performed."}
            self._log("- **GUEST DECISION:** REJECTED")
        decisions = [decision for _ in pending]  # one decision per pending action
        return await self._run(Command(resume={"decisions": decisions}))

    # ------------------------------------------------------------ core loop
    async def _run(self, graph_input) -> Turn:
        interrupts = []
        async for namespace, update in self.agent.astream(
            graph_input, self.config, context=self.context,
            stream_mode="updates", subgraphs=True,
        ):
            who = self._who(namespace)
            for node, data in update.items():
                if node == "__interrupt__":
                    # The same pause is reported by the specialist and by the
                    # orchestrator, so keep each interrupt only once.
                    for intr in data:
                        if intr.id not in {i.id for i in interrupts}:
                            interrupts.append(intr)
                    continue
                for msg in (data or {}).get("messages", []) if isinstance(data, dict) else []:
                    self._log_message(who, msg)

        if interrupts:
            pending = []
            for intr in interrupts:
                pending.extend(intr.value.get("action_requests", []))
            for a in pending:
                self._log(f"- **APPROVAL REQUIRED** -> `{a['name']}` {json.dumps(a['args'])}")
            return Turn(approval=pending)

        state = await self.agent.aget_state(self.config)
        reply = _text(state.values["messages"][-1].content)
        self._log(f"\n**CONCIERGE:** {reply}\n")
        return Turn(reply=reply)

    # ------------------------------------------------------------ tracing helpers
    @staticmethod
    def _who(namespace) -> str:
        # Empty namespace = the orchestrator graph. Anything deeper = a specialist
        # running inside the orchestrator's tool node.
        return "orchestrator" if not namespace else "specialist"

    @staticmethod
    def _owner(msg) -> str:
        """Which specialist produced this message."""
        name = getattr(msg, "name", None) or ""
        if name.endswith("_specialist"):            # AI messages carry the agent's name
            return name.removesuffix("_specialist")
        for call in getattr(msg, "tool_calls", []):  # otherwise use the tool it calls / answers
            name = call["name"]
        for specialist, names in config.TOOL_ALLOWLIST.items():
            if name in names:
                return specialist
        return "specialist"

    def _log_message(self, who: str, msg):
        # When resuming after an approval, LangGraph replays a few steps. Log each message once.
        if msg.id and msg.id in self._seen:
            return
        if msg.id:
            self._seen.add(msg.id)
        if who == "specialist":
            who = self._owner(msg)
        if isinstance(msg, AIMessage):
            for call in msg.tool_calls:
                arrow = "DELEGATES ->" if who == "orchestrator" else "CALLS TOOL ->"
                self._log(f"- [{who}] {arrow} `{call['name']}` {json.dumps(call['args'])}")
            text = _text(msg.content).strip()
            # (the orchestrator's final reply is logged once, at the end of the turn)
            if text and (who != "orchestrator" or msg.tool_calls):
                self._log(f"- [{who}] says: {_short(text)}")
        elif isinstance(msg, ToolMessage):
            label = "RESULT" if who != "orchestrator" else "SPECIALIST REPLIED"
            self._log(f"- [{who}] {label} from `{msg.name}`: {_short(_text(msg.content))}")

    def _log(self, line: str):
        if self.verbose:
            print(line)
        with open(self.trace_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")