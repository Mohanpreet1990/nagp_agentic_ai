"""Hard cases in the business rules: clear errors, never a crash."""
from concierge import hostel_data as h


def test_booking_not_found():
    r = h.get_booking("G001", "204")
    assert r["ok"] is False and "Booking not found" in r["error"]


def test_checked_out_guest_cannot_check_in_or_out():
    assert "already checked out" in h.booking_action("G003", "112", "check_in")["error"]
    assert "already checked out" in h.booking_action("G003", "112", "check_out")["error"]


def test_not_arrived_guest_cannot_check_out_or_check_in_early():
    assert "not checked in" in h.booking_action("G004", "410", "check_out")["error"]
    assert "before your arrival" in h.booking_action("G004", "410", "check_in")["error"]


def test_checkout_tomorrow_7am_is_scheduled():
    r = h.booking_action("G001", "305", "check_out", "2026-12-04T07:00")
    assert r["ok"] and r["booking"]["scheduled_checkout"] == "2026-12-04 07:00"


def test_checkout_after_booking_end_is_refused():
    assert "cannot be later" in h.booking_action("G001", "305", "check_out", "2026-12-06T07:00")["error"]


def test_kitchen_closed(monkeypatch):
    monkeypatch.setenv("HOSTEL_NOW", "2026-12-03T16:00")
    assert h.kitchen_status()["is_open"] is False
    r = h.place_order("G001", "305", [{"name": "Coffee", "quantity": 1}])
    assert r["ok"] is False and "closed" in r["error"]


def test_out_of_stock():
    r = h.place_order("G001", "305", [{"name": "Aloo Paratha", "quantity": 1}])
    assert r["ok"] is False and "out of stock" in r["error"]


def test_unknown_item():
    assert "not on the menu" in h.place_order("G001", "305", [{"name": "Pizza"}])["error"]


def test_peanut_item_is_flagged():
    menu = h.get_menu_and_status()["menu"]
    assert any("peanuts" in m["allergens"] for m in menu)


def test_successful_order_reduces_stock():
    r = h.place_order("G001", "305", [{"name": "Veg Sandwich", "quantity": 2}])
    assert r["ok"] and r["order"]["total"] == 240
    sandwich = next(m for m in h.get_menu_and_status()["menu"] if m["name"] == "Veg Sandwich")
    assert sandwich["stock"] == 13