from app import groups
from app import commerce as shop
from app.db import Cart
from fastapi import Query
from typing import Annotated
from uuid import uuid4

from argon2.exceptions import VerifyMismatchError
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from app.db import database, User, Restaurant, Dish
from .core import (
    Profile,
    Signup,
    Token,
    Credentials,
    Filters,
    Add,
    Changes,
    Confirm,
    issue,
    current_user,
    hasher,
    dummy,
)
from .mcp_server import lifespan as mcp_lifespan, endpoint
from .agent.api import router, checkpoints
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app):
    async with mcp_lifespan(app), checkpoints(app):
        yield


app = FastAPI(title="Twiggy Commerce", version="0.7.0", lifespan=lifespan)
app.router.add_route("/mcp", endpoint, methods=["POST", "GET", "DELETE"])
app.include_router(router)
app.include_router(groups.router)


@app.post("/api/eval/token")
def evaluation(profile: Profile, db=Depends(database)) -> Token:
    user = User(id=uuid4().hex, **profile.model_dump())
    db.add(user)
    db.commit()
    return issue(user)


@app.post("/api/auth/signup", status_code=201)
def signup(data: Signup, db=Depends(database)) -> Token:
    user = User(
        id=uuid4().hex,
        email=data.email.lower(),
        password_hash=hasher.hash(data.password.get_secret_value()),
        **data.profile.model_dump(),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered")
    return issue(user)


@app.post("/api/auth/login")
def login(data: Credentials, db=Depends(database)) -> Token:
    user = db.query(User).filter_by(email=data.email.lower()).first()
    try:
        hasher.verify(
            user.password_hash if user else dummy, data.password.get_secret_value()
        )
    except VerifyMismatchError:
        raise HTTPException(401, "Invalid credentials")
    if not user:
        raise HTTPException(401, "Invalid credentials")
    return issue(user)


@app.get("/api/profile", response_model_exclude_none=True)
def profile(user=Depends(current_user)) -> Profile:
    return Profile.model_validate(user)


@app.put("/api/profile")
def update(
    profile: Profile, user=Depends(current_user), db=Depends(database)
) -> Profile:
    shop.lock(db, user)
    cart = db.get(Cart, user.id)
    if cart:
        shop.invalidate(cart)
        cart.invite_digest = cart.invite_until = None
    for k, v in profile.model_dump().items():
        setattr(user, k, v)
    db.commit()
    return profile


@app.get("/health")
def health(db=Depends(database)):
    return {
        "restaurants": db.query(Restaurant).count(),
        "dishes": db.query(Dish).count(),
    }


@app.get("/api/restaurants")
def search_restaurants(
    filters: Annotated[Filters, Query()],
    user=Depends(current_user),
    db=Depends(database),
):
    return shop.search(db, user, filters)


@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    filters: Annotated[Filters, Query()],
    user=Depends(current_user),
    db=Depends(database),
):
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant or restaurant.city != user.city:
        raise HTTPException(404, "Restaurant not found")
    result = shop.search(db, user, filters, restaurant_id)
    return dict(
        restaurant_id=restaurant_id,
        is_open=restaurant.is_open,
        dishes=result[0]["dishes"] if result else [],
    )


@app.get("/api/cart")
def view_cart(user=Depends(current_user), db=Depends(database)):
    cart = db.get(Cart, user.id)
    return shop.quote(db, user, cart.items if cart else {})


@app.post("/api/cart/items")
def add_to_cart(data: Add, user=Depends(current_user), db=Depends(database)):
    return shop.edit(db, user, {data.dish_id: data.quantity}, True)


@app.patch("/api/cart")
def change_cart(data: Changes, user=Depends(current_user), db=Depends(database)):
    return shop.edit(db, user, data.quantities)


@app.delete("/api/cart")
def clear_cart(user=Depends(current_user), db=Depends(database)):
    return shop.edit(db, user, None)


@app.post("/api/orders/preview")
def preview_order(user=Depends(current_user), db=Depends(database)):
    return shop.preview(db, user)


@app.post("/api/orders")
def place_order(data: Confirm, user=Depends(current_user), db=Depends(database)):
    return shop.place(db, user, data)


@app.get("/api/orders/{order_id}")
def track_order(order_id: str, user=Depends(current_user), db=Depends(database)):
    return shop.track(db, user, order_id)


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: str, user=Depends(current_user), db=Depends(database)):
    return shop.track(db, user, order_id, True)


# Mount last to preserve API, documentation and MCP routing.
from pathlib import Path
from fastapi.staticfiles import StaticFiles

web_root = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if (web_root / "index.html").is_file():
    app.mount("/", StaticFiles(directory=web_root, html=True), name="frontend")
