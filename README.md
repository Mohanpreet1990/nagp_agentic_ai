github repo :- https://github.com/Mohanpreet1990/nagp_agentic_ai.git


# Sunrise Hostel Concierge – Multi-Agent Orchestrator

A multi-agent system for the fictional Sunrise Hostel. A logged-in guest chats with an
**orchestrator** agent, which delegates to two specialists, **Booking** and **Kitchen**.
The specialists load their tools from an **MCP server**. Risky actions pause for **human
approval**, and safety rules are **enforced in code**, not only in prompts.

Built with **LangGraph / LangChain 1.x**, the **MCP Python SDK**, `langchain-mcp-adapters`,
and **Google Gemini**. All data is mock data in JSON files.

## Architecture

    Guest (terminal, logged in as room 305)
            │
            ▼
    ┌──────────────────────────┐   GuestContext(guest_id, room) passed by code
    │  Orchestrator agent      │   Memory: LangGraph checkpointer (thread_id)
    │  tools = 2 specialists   │   Limits: model calls + calls per specialist
    └───────┬──────────┬───────┘
            │          │   (specialists are called like any other tool)
            ▼          ▼
    ┌──────────────┐ ┌──────────────┐  Each specialist: tool allow-list, context guard,
    │ Booking      │ │ Kitchen      │  approval middleware (from config), limits
    └──────┬───────┘ └──────┬───────┘
           │   MCP client (stdio)
           ▼                ▼
    ┌─────────────────────────────────────┐
    │ MCP server (concierge/mcp_server.py) │
    │ get_my_booking           (read)      │
    │ request_booking_action   (approval)  │
    │ get_menu_and_kitchen_status (read)   │
    │ place_order              (approval)  │
    └──────────────────┬──────────────────┘
                       ▼
             data/*.json (mock data)

## Setup (Windows)

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt

Create a `.env` file in the project root:

    GOOGLE_API_KEY=your_key
    GEMINI_MODEL=gemini-3.5-flash-lite
    HOSTEL_NOW=2026-12-03T08:00

`HOSTEL_NOW` freezes the hostel clock so runs are repeatable (08:00 = kitchen open,
16:00 = kitchen closed). Remove it to use the real time.

## Run

    python app.py            # chat as the guest in room 305
    python app.py R3         # same, trace saved as traces/R3-<time>.md

When a specialist needs approval, the whole conversation pauses and asks `Approve? (yes/no)`.

Reset the mock data after test runs:

    git checkout -- data

**Limit demo:** `$env:DEMO_LOOP="1"` plants a bug in the orchestrator prompt that tells it to
call a specialist 5 times. The limit in code stops it at 2. Turn it off with
`Remove-Item Env:DEMO_LOOP`.

## Tests

    python -m pytest -v

27 tests, using a scripted fake model (no API key needed) and the real MCP server:

| File | What it proves |
|---|---|
| `test_allowlist.py` | Kitchen cannot get or call Booking tools, and the reverse |
| `test_context.py` | Model never sees guest_id/room; a request for room 204 is blocked |
| `test_approval.py` | Approval comes from config; pauses the whole conversation; reject = nothing happens |
| `test_limits.py` | Tool limit, model-call limit, and per-specialist limit each stop a loop |
| `test_hostel_data.py` | Booking not found, checked out, not arrived, kitchen closed, out of stock |

## Where each requirement is implemented

| Requirement | Location |
|---|---|
| MCP server with 4 tools | `concierge/mcp_server.py` |
| Specialists load tools as MCP clients | `load_mcp_tools()` in `concierge/specialists.py` |
| Specialists as tools | `booking_specialist` / `kitchen_specialist` in `concierge/orchestrator.py` |
| Limits for every agent | `LIMITS` in `config.py`, applied with `ModelCallLimitMiddleware` / `ToolCallLimitMiddleware` |
| Tool allow-lists in code | `TOOL_ALLOWLIST` in `config.py`, `select_tools()` and `GuestContextGuard` in `specialists.py` |
| Human approval from config | `APPROVAL_REQUIRED` in `config.py`, `HumanInTheLoopMiddleware` in `build_specialist()` |
| Pause and resume whole conversation | `concierge/session.py` (`send` / `decide`), `app.py` |
| Short-term memory | `InMemorySaver` checkpointer in `orchestrator.py` |
| Agent context (extra credit) | `GuestContext` in `context.py`, `hide_context_fields()` and `GuestContextGuard` in `specialists.py` |

## Project structure

    concierge/
      config.py        allow-lists, approval config, limits, clock
      context.py       GuestContext (guest_id, room)
      hostel_data.py   business rules over the JSON files
      mcp_server.py    MCP server with the four tools
      llm.py           Gemini model
      specialists.py   Booking and Kitchen agents + safety middleware
      orchestrator.py  orchestrator agent, specialists as tools, memory
      session.py       pause/resume and trace recording
    data/              guests, menu, kitchen hours, orders (mock)
    tests/             pytest suite
    traces/            reference prompt traces (R1–R7, limit, error cases)
    app.py             terminal chat app