import re
import secrets
from decimal import Decimal

from catalog.models import Car, Product

CART_KEY = "cart"
CHECKOUT_KEY = "checkout"


def position_key(kind, object_id):
    return f"{kind}:{object_id}"


def available_positions(kind):
    if kind == "car":
        return Car.objects.filter(is_available=True)
    return Product.objects.filter(is_active=True)


def read_quantities(session):
    stored = session.get(CART_KEY, {})
    if not isinstance(stored, dict):
        return {}

    quantities = {}
    for key, quantity in stored.items():
        if not isinstance(key, str) or type(quantity) is not int:
            continue
        match = re.fullmatch(r"(car|product):([1-9][0-9]{0,18})", key)
        if not match:
            continue
        kind, object_id = match.groups()
        limit = 1 if kind == "car" else 99
        if int(object_id) <= 2**63 - 1 and 1 <= quantity <= limit:
            quantities[key] = quantity
    return quantities


def store_quantities(session, quantities):
    if session.get(CART_KEY) != quantities:
        session[CART_KEY] = quantities
        session.pop(CHECKOUT_KEY, None)


def read_items(session):
    quantities = read_quantities(session)
    ids = {"car": [], "product": []}
    for key in quantities:
        kind, object_id = key.split(":")
        ids[kind].append(int(object_id))

    records = {
        "car": Car.objects.in_bulk(ids["car"]),
        "product": Product.objects.in_bulk(ids["product"]),
    }
    items = []
    for key, quantity in quantities.items():
        kind, value = key.split(":")
        object_id = int(value)
        record = records[kind].get(object_id)
        unit_price = record.price if record else None
        if kind == "car":
            available = bool(record and record.is_available)
            fallback_title = f"Автомобиль №{object_id}"
        else:
            available = bool(record and record.is_active)
            fallback_title = f"Товар №{object_id}"
        items.append({
            "kind": kind,
            "object_id": object_id,
            "title": record.title if record else fallback_title,
            "unit_price": unit_price,
            "quantity": quantity,
            "line_total": unit_price * quantity if unit_price is not None else None,
            "available": available,
        })
    return items


def cart_context(items):
    return {
        "cart_items": items,
        "cart_total": sum(
            (item["line_total"] for item in items if item["line_total"] is not None),
            Decimal("0.00"),
        ),
        "cart_has_unavailable": any(not item["available"] for item in items),
    }


def checkout_snapshot(items):
    return [
        [item["kind"], item["object_id"], item["quantity"], str(item["unit_price"]), item["available"]]
        for item in items
    ]


def checkout_token(session, items):
    if not items:
        return ""
    saved = session.get(CHECKOUT_KEY, {})
    snapshot = checkout_snapshot(items)
    if saved.get("snapshot") != snapshot:
        saved = {"token": secrets.token_urlsafe(32), "snapshot": snapshot}
        session[CHECKOUT_KEY] = saved
    return saved["token"]
