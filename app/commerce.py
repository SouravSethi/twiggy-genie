"""Shared commerce policy and transactional checkout."""

from math import radians, sin, cos, asin, sqrt, ceil
from secrets import token_urlsafe
from time import time
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import update
from .db import User, Restaurant, Dish, Cart, Order

CENTRES = {
    "Delhi": (28.6139, 77.209),
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.076, 72.8777),
    "Pune": (18.5204, 73.8567),
    "Chennai": (13.0827, 80.2707),
    "Hyderabad": (17.385, 78.4867),
}
STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def travel(user, r):
    lat, lng = CENTRES[user.city] if user.lat is None else (user.lat, user.lng)
    a = (
        sin(radians(lat - r.lat) / 2) ** 2
        + cos(radians(lat)) * cos(radians(r.lat)) * sin(radians(lng - r.lng) / 2) ** 2
    )
    km = 12742 * asin(sqrt(min(1, a)))
    return ceil(km * 60 / 25)


def allowed(user, d):
    if set(user.allergens).intersection(d.allergens):
        return False
    if user.diet == "jain":
        return d.veg_type == "veg" and d.jain_friendly
    if user.diet == "eggetarian":
        return d.veg_type in ("egg", "veg")
    return user.diet == "nonveg" or d.veg_type == "veg"


def listing(d, minutes):
    return dict(
        dish_id=d.id,
        name=d.name,
        price=d.price,
        rating=d.rating,
        veg_type=d.veg_type,
        jain_friendly=d.jain_friendly,
        allergens=d.allergens,
        spice_level=d.spice_level,
        prep_minutes=d.prep_minutes,
        eta_minutes=d.prep_minutes + minutes,
    )


def search(db, user, f, restaurant_id=None):
    query = (
        db.query(Restaurant, Dish)
        .join(Dish)
        .filter(
            Restaurant.city == user.city,
            Restaurant.is_open.is_(True),
            Restaurant.rating >= f.min_rating,
            Dish.price <= min(user.budget, f.max_price),
        )
    )
    if restaurant_id:
        query = query.filter(Restaurant.id == restaurant_id)
    results = {}
    for r, d in query.order_by(
        Restaurant.rating.desc(), Restaurant.id, Dish.price, Dish.id
    ):
        if (
            f.cuisine.casefold() not in r.cuisine.casefold()
            or f.q.casefold() not in (r.name + " " + d.name).casefold()
        ):
            continue
        if (
            not allowed(user, d)
            or (f.veg and d.veg_type != "veg")
            or d.spice_level < f.min_spice
            or set(f.exclude).intersection(d.allergens)
        ):
            continue
        item = listing(d, travel(user, r))
        if item["eta_minutes"] <= f.max_eta:
            results.setdefault(
                r.id,
                dict(
                    restaurant_id=r.id,
                    name=r.name,
                    cuisine=r.cuisine,
                    rating=r.rating,
                    dishes=[],
                ),
            )["dishes"].append(item)
    return list(results.values())


def lock(db, user):
    # A write obtains a per-user row lock on Postgres and serializes SQLite writers.
    db.execute(update(User).where(User.id == user.id).values(id=User.id))
    db.refresh(user)


def invalidate(cart):
    cart.confirmation = cart.challenge = cart.expires = cart.snapshot = None


def active(db, user):
    lock(db, user)
    cart = db.get(Cart, user.id)
    if not cart:
        cart = Cart(user_id=user.id, items={})
        db.add(cart)
    return cart


def quote(db, user, items):
    lines = []
    restaurant = None
    total = eta = 0
    for key, count in sorted(items.items()):
        d = db.get(Dish, key, with_for_update={"read": True})
        if not d:
            raise HTTPException(404, "Unknown dish")
        r = db.get(Restaurant, d.restaurant_id, with_for_update={"read": True})
        if not r.is_open or r.city != user.city:
            raise HTTPException(409, "Restaurant closed or outside delivery city")
        if restaurant and restaurant != r.id:
            raise HTTPException(409, "Choose one restaurant per order")
        if not allowed(user, d):
            raise HTTPException(409, "Diet or allergen conflict")
        restaurant = r.id
        item = listing(d, travel(user, r))
        lines.append(dict(**item, quantity=count, subtotal=d.price * count))
        total += d.price * count
        eta = max(eta, item["eta_minutes"])
    if total > user.budget:
        raise HTTPException(
            409,
            dict(
                reason="Budget exceeded",
                total=total,
                budget=user.budget,
                above_2000=total > 2000,
            ),
        )
    return dict(
        restaurant_id=restaurant,
        items=lines,
        total=total,
        eta_minutes=eta,
        city=user.city,
        address=user.address,
        lat=user.lat,
        lng=user.lng,
    )


def edit(db, user, changes, increment=False):
    cart = active(db, user)
    items = dict(cart.items) if changes is not None else {}
    for key, n in (changes or {}).items():
        if increment:
            n += items.get(key, 0)
        if n > 100:
            raise HTTPException(422, "Quantity exceeds 100")
        if n:
            items[key] = n
        else:
            items.pop(key, None)
    result = quote(db, user, items)
    if not items:
        cart.invite_digest = cart.invite_until = None
    cart.items = items
    invalidate(cart)
    db.commit()
    return result


def preview(db, user):
    cart = active(db, user)
    if not cart.items:
        raise HTTPException(409, "Empty cart")
    cart.snapshot = quote(db, user, cart.items)
    cart.confirmation = token_urlsafe(32)
    cart.challenge = None
    cart.expires = int(time()) + 300
    db.commit()
    return dict(
        **cart.snapshot,
        confirmation_id=cart.confirmation,
        expires_at=cart.expires,
        requires_second_confirmation=cart.snapshot["total"] > 2000,
    )


def place(db, user, data):
    cart = active(db, user)
    now = int(time())
    if (
        not cart.confirmation
        or cart.confirmation != data.confirmation_id
        or cart.expires <= now
    ):
        raise HTTPException(409, "Invalid or expired confirmation. Preview again.")
    receipt = quote(db, user, cart.items)
    if receipt != cart.snapshot:
        raise HTTPException(409, "Order changed. Preview again.")
    if receipt["total"] > 2000:
        if not cart.challenge:
            cart.challenge = token_urlsafe(32)
            db.commit()
            return dict(
                status="SECOND_CONFIRMATION_REQUIRED",
                second_confirmation_id=cart.challenge,
                total=receipt["total"],
            )
        if data.second_confirmation_id != cart.challenge:
            raise HTTPException(409, "Additional confirmation required")
    order = Order(
        id=uuid4().hex, user_id=user.id, receipt=receipt, placed=now, cancelled=False
    )
    db.add(order)
    cart.items = {}
    cart.invite_digest = cart.invite_until = None
    invalidate(cart)
    db.commit()
    return status(order)


def status(order):
    step = max(0, int(time()) - order.placed) // 30
    state = "CANCELLED" if order.cancelled else STATES[min(step, len(STATES) - 1)]
    return dict(
        order_id=order.id, status=state, placed_at=order.placed, **order.receipt
    )


def track(db, user, key, cancel=False):
    if cancel:
        lock(db, user)
    order = db.query(Order).filter_by(user_id=user.id, id=key).first()
    if not order:
        raise HTTPException(404, "Order not found")
    if cancel:
        if status(order)["status"] not in ("PLACED", "ACCEPTED", "CANCELLED"):
            raise HTTPException(409, "Too late to cancel")
        order.cancelled = True
        db.commit()
    return status(order)
