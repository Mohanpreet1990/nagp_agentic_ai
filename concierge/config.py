"""
Central configuration for the Sunrise Hostel Concierge.

Everything that controls safety lives here, in code:
  - which tools each specialist may use   (TOOL_ALLOWLIST)
  - which tools pause for human approval   (APPROVAL_REQUIRED)
  - how many model calls / tool calls are allowed per request (LIMITS)
"""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------- paths
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
TRACES_DIR = ROOT_DIR / "traces"

load_dotenv(ROOT_DIR / ".env")

# ---------------------------------------------------------------- model
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# ---------------------------------------------------------------- the logged-in guest
# The app already knows who the guest is. The guest never types these values.
LOGGED_IN_GUEST_ID = "G001"
LOGGED_IN_ROOM = "305"

# ---------------------------------------------------------------- clock
# India Standard Time (fixed offset, so no extra timezone package is needed on Windows)
HOSTEL_TZ = timezone(timedelta(hours=5, minutes=30), name="IST")


def now() -> datetime:
    """Current hostel time.

    Set HOSTEL_NOW in .env (e.g. HOSTEL_NOW=2026-12-03T08:00) to freeze the clock.
    That makes demos repeatable: you choose whether the kitchen is open or closed.
    """
    fixed = os.getenv("HOSTEL_NOW", "").strip()
    if fixed:
        return datetime.fromisoformat(fixed).replace(tzinfo=HOSTEL_TZ)
    return datetime.now(HOSTEL_TZ)


# ---------------------------------------------------------------- MCP server
# The specialists start this server as a subprocess and talk to it over stdio.
MCP_SERVER = {
    "hostel": {
        "transport": "stdio",
        "command": sys.executable,  # the Python inside .venv
        "args": ["-m", "concierge.mcp_server"],
        "cwd": str(ROOT_DIR),
    }
}

# ---------------------------------------------------------------- tool allow-lists
# Each specialist receives ONLY the tools listed here. Enforced in code.
TOOL_ALLOWLIST = {
    "booking": ["get_my_booking", "request_booking_action"],
    "kitchen": ["get_menu_and_kitchen_status", "place_order"],
}

# ---------------------------------------------------------------- human approval
# True  = the tool pauses the whole conversation until the guest approves/rejects.
# False = the tool runs straight away.
APPROVAL_REQUIRED = {
    "get_my_booking": False,
    "request_booking_action": True,
    "get_menu_and_kitchen_status": False,
    "place_order": True,
}

# ---------------------------------------------------------------- context fields
# These come from the app, never from the model. They are hidden from the model's
# view of every tool and injected by code on every tool call.
CONTEXT_FIELDS = ("guest_id", "room")

# ---------------------------------------------------------------- limits (per guest request)
LIMITS = {
    "orchestrator": {
        "model_calls": 6,
        "tool_calls": {"booking_specialist": 2, "kitchen_specialist": 2},
    },
    "booking": {
        "model_calls": 4,
        "tool_calls": {"get_my_booking": 2, "request_booking_action": 1},
    },
    "kitchen": {
        "model_calls": 4,
        "tool_calls": {"get_menu_and_kitchen_status": 2, "place_order": 1},
    },
}