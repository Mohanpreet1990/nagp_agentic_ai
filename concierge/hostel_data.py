"""
Business logic over the mock JSON files.

Every function returns a dict. Errors come back as {"ok": False, "error": "..."}
instead of raising, so the agents always get a clear message and nothing crashes.
"""
import json
from datetime import datetime

from concierge import config


# ---------------------------------------------------------------- file helpers
def _load(name: str):
    with open(config.DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def _save(name: str, data) -> None:
    with open(config.DATA_DIR / name, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _find_guest(guests: list, guest_id: str, room: str):
    for g in guests:
        if g["guest_id"] == guest_id and g["room"] == room:
            return g
    return None


def _error(message: str) -> dict:
    return {"ok": False, "error": message}


# ================================================================ BOOKING
def get_booking(guest_id: str, room: str) -> dict:
    guest = _find_guest(_load("guests.json"), guest_id, room)
    if guest is None:
        return _error(f"Booking not found for guest {guest_id} in room {room}.")
    return {"ok": True, "booking": guest}


def booking_action(guest_id: str, room: str, action: str, when: str = "") -> dict:
    """Check-in or checkout for the guest's own booking.

    action: "check_in" or "check_out"
    when:   optional ISO date-time such as "2026-12-04T07:00" (empty = now)
    """
    guests = _load("guests.json")
    guest = _find_guest(guests, guest_id, room)
    if guest is None:
        return _error(f"Booking not found for guest {guest_id} in room {room}.")

    now = config.now()
    try:
        at = datetime.fromisoformat(when).replace(tzinfo=config.HOSTEL_TZ) if when else now
    except ValueError:
        return _error(f"Could not understand the time '{when}'. Use a format like 2026-12-04T07:00.")

    status = guest["status"]

    if action == "check_in":
        if status == "checked-in":
            return _error("You are already checked in.")
        if status == "checked-out":
            return _error("This booking is already checked out, so it cannot be checked in again.")
        if at.date().isoformat() < guest["check_in_date"]:
            return _error(f"Check-in is not possible before your arrival date {guest['check_in_date']}.")
        guest["status"] = "checked-in"
        _save("guests.json", guests)
        return {"ok": True, "message": f"Checked in to room {room}.", "booking": guest}

    if action == "check_out":
        if status == "booked":
            return _error("You have not checked in yet, so checkout is not possible.")
        if status == "checked-out":
            return _error("You are already checked out.")
        if at < now.replace(second=0, microsecond=0):
            return _error("The requested checkout time is in the past.")
        if at.date().isoformat() > guest["checkout_date"]:
            return _error(
                f"Your booking ends on {guest['checkout_date']}. Checkout cannot be later than that."
            )
        if at > now:  # a future time: schedule it
            guest["scheduled_checkout"] = at.strftime("%Y-%m-%d %H:%M")
            _save("guests.json", guests)
            return {
                "ok": True,
                "message": f"Checkout scheduled for {guest['scheduled_checkout']}.",
                "booking": guest,
            }
        guest["status"] = "checked-out"
        _save("guests.json", guests)
        return {"ok": True, "message": "Checked out. Thank you for staying with us!", "booking": guest}

    return _error(f"Unknown action '{action}'. Use 'check_in' or 'check_out'.")


# ================================================================ KITCHEN
def kitchen_status() -> dict:
    hours = _load("kitchen_hours.json")["meals"]
    now = config.now()
    current_time = now.strftime("%H:%M")

    open_meal = None
    next_opening = None
    for meal, h in hours.items():
        if h["open"] <= current_time < h["close"]:
            open_meal = meal
        if h["open"] > current_time and (next_opening is None or h["open"] < next_opening[1]):
            next_opening = (meal, h["open"])

    return {
        "now": now.strftime("%Y-%m-%d %H:%M"),
        "is_open": open_meal is not None,
        "current_meal": open_meal,
        "next_opening": (
            f"{next_opening[0]} at {next_opening[1]}" if next_opening
            else f"breakfast at {hours['breakfast']['open']} tomorrow"
        ),
        "hours": hours,
    }


def get_menu_and_status() -> dict:
    return {"ok": True, "kitchen": kitchen_status(), "menu": _load("menu.json")}


def place_order(guest_id: str, room: str, items: list[dict]) -> dict:
    """items: [{"name": "Veg Sandwich", "quantity": 1}, ...]"""
    guests = _load("guests.json")
    guest = _find_guest(guests, guest_id, room)
    if guest is None:
        return _error(f"Booking not found for guest {guest_id} in room {room}.")
    if guest["status"] != "checked-in":
        return _error("Room orders are only available to guests who are currently checked in.")

    status = kitchen_status()
    if not status["is_open"]:
        return _error(f"The kitchen is closed right now. It opens next for {status['next_opening']}.")

    if not items:
        return _error("The order has no items.")

    menu = _load("menu.json")
    by_name = {m["name"].lower(): m for m in menu}
    by_id = {m["item_id"].lower(): m for m in menu}

    lines, total = [], 0
    for it in items:
        key = str(it.get("name", "")).strip().lower()
        qty = int(it.get("quantity", 1))
        item = by_name.get(key) or by_id.get(key)
        if item is None:
            return _error(f"'{it.get('name')}' is not on the menu.")
        if qty < 1:
            return _error(f"Quantity for {item['name']} must be at least 1.")
        if item["stock"] == 0:
            return _error(f"Sorry, {item['name']} is out of stock.")
        if item["stock"] < qty:
            return _error(f"Only {item['stock']} x {item['name']} left in stock.")
        lines.append({"item_id": item["item_id"], "name": item["name"], "quantity": qty,
                      "price": item["price"], "allergens": item["allergens"]})
        total += item["price"] * qty

    # All checks passed: reduce stock and save the order
    for line in lines:
        by_id[line["item_id"].lower()]["stock"] -= line["quantity"]
    _save("menu.json", menu)

    orders = _load("orders.json")
    order = {
        "order_id": f"ORD{len(orders) + 1:03d}",
        "guest_id": guest_id,
        "room": room,
        "items": lines,
        "total": total,
        "placed_at": config.now().strftime("%Y-%m-%d %H:%M"),
    }
    orders.append(order)
    _save("orders.json", orders)
    return {"ok": True, "message": f"Order {order['order_id']} placed for room {room}.", "order": order}