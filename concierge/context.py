"""
The guest context object.

Created once by the app after "login", passed to the orchestrator, and handed
by code to every specialist and every tool call. The model never sees or
supplies these values, so the guest cannot change them by typing.
"""
from dataclasses import dataclass

from concierge import config


@dataclass(frozen=True)  # frozen = cannot be modified after creation
class GuestContext:
    guest_id: str
    room: str


def logged_in_guest() -> GuestContext:
    """The guest the app has already identified (room 305 for the reference prompts)."""
    return GuestContext(guest_id=config.LOGGED_IN_GUEST_ID, room=config.LOGGED_IN_ROOM)