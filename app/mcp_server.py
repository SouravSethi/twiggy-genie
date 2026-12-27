"""Streamable HTTP transport. Only the authenticated request supplies identity."""

from contextlib import asynccontextmanager
from typing import Annotated
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from mcp.server.fastmcp import FastMCP, Context
from pydantic import BaseModel, Field, StrictInt
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from . import commerce as shop
from .db import Session, User, Cart, Restaurant
from .core import current_user, Filters, Confirm

server = FastMCP(
    "Twiggy Genie",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/mcp",
    host="0.0.0.0",
)
transport = server.streamable_http_app()


@asynccontextmanager
async def lifespan(app):
    async with server.session_manager.run():
        yield


def authenticate(header):
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401)
    with Session() as db:
        return current_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db
        ).id


class Endpoint:
    async def __call__(self, scope, receive, send):
        request = Request(scope)
        if request.headers.get("origin"):
            return await JSONResponse({"detail": "Use a server-side MCP client"}, 403)(
                scope, receive, send
            )
        try:
            scope["twiggy.user"] = await run_in_threadpool(
                authenticate, request.headers.get("authorization", "")
            )
        except HTTPException:
            return await JSONResponse(
                {"detail": "Invalid or missing bearer token"},
                401,
                headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
        await transport(scope, receive, send)


endpoint = Endpoint()


class Dish(BaseModel):
    dish_id: str
    name: str
    price: int
    rating: float
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    spice_level: int
    prep_minutes: int
    eta_minutes: int


class Match(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    rating: float
    dishes: list[Dish]


class Search(BaseModel):
    restaurants: list[Match]
    total_matches: int


class Menu(BaseModel):
    restaurant_id: str
    is_open: bool
    dishes: list[Dish]


class Line(Dish):
    quantity: int
    subtotal: int


class Basket(BaseModel):
    restaurant_id: str | None
    items: list[Line]
    total: int
    eta_minutes: int
    city: str


class Preview(Basket):
    confirmation_id: str
    expires_at: int
    requires_second_confirmation: bool


class Receipt(Basket):
    order_id: str
    status: str
    placed_at: int


class Placement(BaseModel):
    status: str
    total: int
    order_id: str | None = None
    second_confirmation_id: str | None = None
    items: list[Line] | None = None
    eta_minutes: int | None = None


async def run(ctx, model, operation):
    uid = ctx.request_context.request.scope["twiggy.user"]

    def execute():
        with Session() as db:
            user = db.get(User, uid)
            if not user:
                raise ValueError("Account unavailable")
            try:
                return model.model_validate(operation(db, user))
            except HTTPException as exc:
                raise ValueError(str(exc.detail)) from None

    return await run_in_threadpool(execute)


@server.tool()
async def search_restaurants(
    ctx: Context,
    cuisine: str = "",
    q: str = "",
    veg: bool = False,
    max_price: int = 1000000,
    min_rating: float = 0,
    max_eta: int = 100000,
    min_spice: int = 1,
    exclude: list[str] | None = None,
    offset: Annotated[int, Field(ge=0)] = 0,
    limit: Annotated[int, Field(ge=1, le=20)] = 5,
) -> Search:
    """Find open restaurants in the profile city. q matches dish or restaurant. Price is INR per dish, ETA minutes, spice 1–5. Page with offset."""
    filters = Filters(
        cuisine=cuisine,
        q=q,
        veg=veg,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
        min_spice=min_spice,
        exclude=exclude or [],
    )

    def find(db, user):
        matches = shop.search(db, user, filters)
        return dict(
            restaurants=matches[offset : offset + limit], total_matches=len(matches)
        )

    return await run(ctx, Search, find)


@server.tool()
async def get_menu(ctx: Context, restaurant_id: str) -> Menu:
    """Return eligible dishes by restaurant ID within the saved budget."""

    def menu(db, user):
        r = db.get(Restaurant, restaurant_id)
        if not r or r.city != user.city:
            raise ValueError("Restaurant not found")
        rows = shop.search(db, user, Filters(), restaurant_id)
        return dict(
            restaurant_id=r.id,
            is_open=r.is_open,
            dishes=rows[0]["dishes"] if rows else [],
        )

    return await run(ctx, Menu, menu)


@server.tool()
async def add_to_cart(
    ctx: Context, dish_id: str, quantity: Annotated[StrictInt, Field(ge=1, le=100)] = 1
) -> Basket:
    """Increment one dish quantity. A successful edit invalidates any prior preview."""
    return await run(
        ctx, Basket, lambda db, u: shop.edit(db, u, {dish_id: quantity}, True)
    )


@server.tool()
async def update_cart(
    ctx: Context, quantities: dict[str, Annotated[StrictInt, Field(ge=0, le=100)]]
) -> Basket:
    """Set absolute quantities by dish ID. Zero removes a dish. Send both IDs to swap."""
    return await run(ctx, Basket, lambda db, u: shop.edit(db, u, quantities))


@server.tool()
async def clear_cart(ctx: Context) -> Basket:
    """Remove all items when requested."""
    return await run(ctx, Basket, lambda db, u: shop.edit(db, u, None))


@server.tool()
async def view_cart(ctx: Context) -> Basket:
    """Show current items and total in INR."""

    def view(db, u):
        cart = db.get(Cart, u.id)
        return shop.quote(db, u, cart.items if cart else {})

    return await run(ctx, Basket, view)


@server.tool()
async def preview_order(ctx: Context) -> Preview:
    """Show this preview and wait for explicit approval. Confirmation expires in five minutes."""
    return await run(ctx, Preview, shop.preview)


@server.tool()
async def place_order(
    ctx: Context, confirmation_id: str, second_confirmation_id: str | None = None
) -> Placement:
    """Only after user approval. On SECOND_CONFIRMATION_REQUIRED ask again, then supply both IDs."""
    return await run(
        ctx,
        Placement,
        lambda db, u: shop.place(
            db,
            u,
            Confirm(
                confirmation_id=confirmation_id,
                second_confirmation_id=second_confirmation_id,
            ),
        ),
    )


@server.tool()
async def track_order(ctx: Context, order_id: str) -> Receipt:
    """Track an order belonging to this user."""
    return await run(ctx, Receipt, lambda db, u: shop.track(db, u, order_id))


@server.tool()
async def cancel_order(ctx: Context, order_id: str) -> Receipt:
    """Cancel a requested order before preparation."""
    return await run(ctx, Receipt, lambda db, u: shop.track(db, u, order_id, True))


class Favourite(BaseModel):
    dish_id: str | None = None
    name: str | None = None
    times_ordered: int = 0


@server.tool()
async def favourite_dish(ctx: Context) -> Favourite:
    """Most frequently ordered eligible dish from this user's delivered orders."""
    from collections import Counter
    from .db import Order, Dish as MenuDish

    def select(db, user):
        counts = Counter()
        for order in (
            db.query(Order)
            .filter_by(user_id=user.id, cancelled=False)
            .order_by(Order.placed.desc())
            .limit(100)
        ):
            if shop.status(order)["status"] == "DELIVERED":
                counts.update({item["dish_id"] for item in order.receipt["items"]})
        for key, n in counts.most_common():
            dish = db.get(MenuDish, key)
            if dish and dish.price <= user.budget and shop.allowed(user, dish):
                restaurant = db.get(Restaurant, dish.restaurant_id)
                if restaurant.city == user.city and restaurant.is_open:
                    return dict(dish_id=key, name=dish.name, times_ordered=n)
        return {}

    return await run(ctx, Favourite, select)
