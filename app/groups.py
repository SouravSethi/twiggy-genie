"""An invitation permits viewing a filtered menu and adding to one host cart."""

from hashlib import sha256
from secrets import token_urlsafe
from time import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import commerce as shop
from .core import Filters, current_user
from .db import Cart, Dish, Restaurant, User, database

router = APIRouter(prefix="/api/group")


class Invite(BaseModel):
    code: str = Field(min_length=40, max_length=64)


class Contribution(Invite):
    dish_id: str = Field(min_length=1, max_length=60)


def digest(code):
    return sha256(code.encode()).hexdigest()


@router.post("/invite")
def invite(user=Depends(current_user), db=Depends(database)):
    cart = shop.active(db, user)
    if not cart.items:
        raise HTTPException(409, "Add a dish to choose a restaurant first.")
    shop.quote(db, user, cart.items)
    code = token_urlsafe(32)
    cart.invite_digest = digest(code)
    cart.invite_until = int(time()) + 1800
    db.commit()
    return {"code": code}


@router.delete("/invite")
def close(user=Depends(current_user), db=Depends(database)):
    cart = shop.active(db, user)
    cart.invite_digest = cart.invite_until = None
    db.commit()
    return {"closed": True}


def shared(db, code):
    key = digest(code)
    owner = db.query(Cart.user_id).filter_by(invite_digest=key).scalar()
    expired = HTTPException(410, "This group link expired or was closed.")
    if not owner:
        raise expired
    host = db.get(User, owner)
    # Serialize with normal edits and recheck after obtaining the host lock.
    cart = shop.active(db, host)
    if (
        cart.invite_digest != key
        or (cart.invite_until or 0) <= time()
        or not cart.items
    ):
        raise expired
    return host, cart, shop.quote(db, host, cart.items)


@router.post("/menu")
def menu(data: Invite, guest=Depends(current_user), db=Depends(database)):
    host, cart, basket = shared(db, data.code)
    remaining = min(guest.budget, host.budget - basket["total"])
    matches = shop.search(
        db, host, Filters(max_price=remaining), basket["restaurant_id"]
    )
    dishes = []
    if matches:
        for item in matches[0]["dishes"]:
            if shop.allowed(guest, db.get(Dish, item["dish_id"])):
                dishes.append(item)
    return dict(
        city=host.city,
        total=basket["total"],
        dishes=dishes,
        restaurant=db.get(Restaurant, basket["restaurant_id"]).name,
    )


@router.post("/items")
def contribute(data: Contribution, guest=Depends(current_user), db=Depends(database)):
    host, cart, basket = shared(db, data.code)
    dish = db.get(Dish, data.dish_id)
    if (
        not dish
        or dish.restaurant_id != basket["restaurant_id"]
        or not shop.allowed(guest, dish)
        or dish.price > guest.budget
    ):
        raise HTTPException(409, "That dish is unavailable for this group.")
    updated = shop.edit(db, host, {dish.id: 1}, increment=True)
    return {"total": updated["total"]}
