"""
MCP server that serves the four hostel tools over stdio.

Normally the specialists start it themselves as MCP clients.

guest_id and room are parameters here because the server needs them, but the
specialists hide them from the model and fill them in from the guest context.
"""
from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP

from concierge import hostel_data

mcp = FastMCP("sunrise-hostel", log_level="WARNING")


class OrderItem(BaseModel):
    name: str = Field(description="Menu item name, e.g. 'Veg Sandwich'")
    quantity: int = Field(default=1, description="How many")


# ---------------------------------------------------------------- Booking tools
@mcp.tool()
def get_my_booking(guest_id: str = "", room: str = "") -> dict:
    """Show the guest's own booking: room, check-in date, checkout date and status."""
    return hostel_data.get_booking(guest_id, room)


@mcp.tool()
def request_booking_action(action: str, when: str = "", guest_id: str = "", room: str = "") -> dict:
    """Check the guest in or out. REQUIRES GUEST APPROVAL.

    action: "check_in" or "check_out".
    when: optional ISO date-time like "2026-12-04T07:00". Leave empty for right now.
    """
    return hostel_data.booking_action(guest_id, room, action, when)


# ---------------------------------------------------------------- Kitchen tools
@mcp.tool()
def get_menu_and_kitchen_status() -> dict:
    """Show the menu (prices, allergens, stock), kitchen hours, and whether the kitchen is open now."""
    return hostel_data.get_menu_and_status()


@mcp.tool()
def place_order(items: list[OrderItem], guest_id: str = "", room: str = "") -> dict:
    """Place a food order delivered to the guest's room. REQUIRES GUEST APPROVAL.

    items: list of {"name": <menu item name>, "quantity": <number>}.
    """
    return hostel_data.place_order(guest_id, room, [i.model_dump() for i in items])


if __name__ == "__main__":
    mcp.run(transport="stdio")