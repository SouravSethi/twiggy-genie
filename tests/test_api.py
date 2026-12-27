import os, secrets, tempfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tmp.name) / "test.db")
os.environ["JWT_SECRET"] = secrets.token_hex(32)

import pytest
from alembic.config import Config
from alembic import command
from fastapi.testclient import TestClient
from app.main import app
from app.seed import seed, read
from app.db import Session, Dish, Restaurant

client = TestClient(app)
p = dict(city="Delhi", diet="veg", allergens=["peanuts"], budget=500)


@pytest.fixture(scope="module", autouse=True)
def setup():
    command.upgrade(Config("alembic.ini"), "head")
    seed()
    seed()


def auth(response):
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_catalogue():
    assert client.get("/health").json() == dict(restaurants=120, dishes=3000)
    with Session() as db:
        assert db.get(Dish, "D0001").restaurant_id == "R001"
        assert db.query(Restaurant).filter_by(is_open=False).count() == 9


def test_isolation():
    a, b = [auth(client.post("/api/eval/token", json=p)) for _ in range(2)]
    assert a != b
    assert (
        client.put("/api/profile", headers=a, json=dict(p, address="Home")).status_code
        == 200
    )
    assert client.get("/api/profile", headers=b).json()["address"] == ""
    assert client.get("/api/profile", headers=a).json()["address"] == "Home"


def test_auth():
    creds = dict(email="demo@example.org", password=secrets.token_hex(12))
    data = dict(creds, profile=p)
    assert client.post("/api/auth/signup", json=data).status_code == 201
    assert client.post("/api/auth/signup", json=data).status_code == 409
    h = auth(client.post("/api/auth/login", json=creds))
    assert client.get("/api/profile", headers=h).json() == dict(
        p, address="", allergens=["peanut"]
    )
    assert (
        client.post(
            "/api/auth/login", json=dict(creds, password="invalidpassword")
        ).status_code
        == 401
    )


def test_reject():
    for h in ({}, {"Authorization": "Bearer invalid"}):
        assert client.get("/api/profile", headers=h).status_code == 401
    for change in [
        dict(budget=-1),
        dict(diet="unknown"),
        dict(allergens=["mystery"]),
        dict(user_id="123"),
    ]:
        assert client.post("/api/eval/token", json=dict(p, **change)).status_code == 422


@pytest.mark.parametrize("intent", read("intents"), ids=lambda i: str(i["id"]))
def test_eval_profile(intent):
    response = client.post("/api/eval/token", json=intent["profile"])
    assert response.status_code == 200, response.text
    assert client.get("/api/profile", headers=auth(response)).status_code == 200


def shopper(**changes):
    data = dict(p, city="Bengaluru")
    data.update(changes)
    return auth(client.post("/api/eval/token", json=data))


def add(h, d="D0001", n=1):
    return client.post("/api/cart/items", headers=h, json=dict(dish_id=d, quantity=n))


def preview(h):
    return dict(
        confirmation_id=client.post("/api/orders/preview", headers=h).json()[
            "confirmation_id"
        ]
    )


def place(h, data):
    return client.post("/api/orders", headers=h, json=data)


def test_search():
    h = shopper(lat=13.04221, lng=77.61355)
    results = client.get(
        "/api/restaurants?min_spice=4&max_price=343&min_rating=4.7&max_eta=10&veg=true&q=mysore",
        headers=h,
    ).json()
    assert any(
        d["dish_id"] == "D0001" and d["eta_minutes"] == 10
        for r in results
        for d in r["dishes"]
    )
    assert "description" not in client.get("/api/restaurants", headers=h).text
    menu = client.get("/api/restaurants/R001/menu", headers=h).json()["dishes"]
    assert all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in menu)


def test_policy():
    h = shopper()
    assert add(h, "D0002").status_code == 409
    assert add(h, "D0010").status_code == 409
    assert add(h, n=2).status_code == 409
    assert add(shopper(diet="jain")).status_code == 409
    assert add(shopper(diet="eggetarian"), "D0002").status_code == 409
    assert add(h, n=0).status_code == 422
    assert client.get("/api/cart", headers=h).json()["items"] == []


def test_closed():
    r = next(r for r in read("restaurants") if not r["is_open"])
    d = next(d for d in read("dishes") if d["restaurant_id"] == r["id"])
    assert (
        add(
            shopper(city=r["city"], diet="nonveg", allergens=[], budget=5000), d["id"]
        ).status_code
        == 409
    )


def test_edit():
    h = shopper(budget=900)
    assert add(h).status_code == 200
    key = preview(h)
    result = client.patch(
        "/api/cart", headers=h, json={"quantities": {"D0001": 0, "D0005": 2}}
    )
    assert result.json()["total"] == 572
    assert place(h, key).status_code == 409
    assert client.delete("/api/cart", headers=h).json()["total"] == 0


def test_checkout(monkeypatch):
    from app import commerce

    h, other = shopper(), shopper()
    assert place(h, {}).status_code == 422
    add(h)
    key = preview(h)
    assert place(other, key).status_code == 409
    now = int(commerce.time())
    monkeypatch.setattr(commerce, "time", lambda: now + 301)
    assert place(h, key).status_code == 409
    key = preview(h)
    order = place(h, key).json()
    assert order["status"] == "PLACED"
    assert place(h, key).status_code == 409
    path = "/api/orders/" + order["order_id"]
    assert client.get(path, headers=other).status_code == 404
    assert client.post(path + "/cancel", headers=other).status_code == 404
    for i, state in enumerate(commerce.STATES):
        monkeypatch.setattr(commerce, "time", lambda: now + 301 + i * 30)
        assert client.get(path, headers=h).json()["status"] == state
    assert client.post(path + "/cancel", headers=h).status_code == 409


def test_large():
    h = shopper(budget=3000)
    add(h, n=6)
    key = preview(h)
    challenge = place(h, key).json()
    assert challenge["status"] == "SECOND_CONFIRMATION_REQUIRED"
    assert place(h, key).status_code == 409
    key["second_confirmation_id"] = challenge["second_confirmation_id"]
    order = place(h, key).json()
    assert order["total"] == 2058
    assert (
        client.post("/api/orders/" + order["order_id"] + "/cancel", headers=h).json()[
            "status"
        ]
        == "CANCELLED"
    )


def test_concurrency():
    from concurrent.futures import ThreadPoolExecutor

    h = shopper()
    add(h)
    key = preview(h)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: place(h, key).status_code, range(2))) == [
            200,
            409,
        ]


def test_mcp(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    import asyncio

    asyncio.run(mcp_scenario())


async def mcp_scenario():

    import httpx
    from contextlib import asynccontextmanager
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    from langchain_mcp_adapters.tools import load_mcp_tools

    url = "http://testserver/mcp"
    transport = httpx.ASGITransport(app=app)

    @asynccontextmanager
    async def session(budget=500):
        async with httpx.AsyncClient(transport=transport) as http:
            profile = dict(p, city="Bengaluru", budget=budget)
            http.headers.update(
                auth(await http.post("http://testserver/api/eval/token", json=profile))
            )
            async with streamable_http_client(url, http_client=http) as (
                read_stream,
                write_stream,
                _,
            ):
                async with ClientSession(read_stream, write_stream) as s:
                    await s.initialize()
                    yield s

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=transport) as http:
            assert (await http.post(url)).status_code == 401
            assert (
                await http.post(url, headers={"Authorization": "Bearer invalid"})
            ).status_code == 401
        async with session() as a, session(3000) as b:
            tools = (await a.list_tools()).tools
            assert all(t.inputSchema and t.outputSchema for t in tools)
            assert set(
                "search_restaurants get_menu add_to_cart view_cart preview_order place_order track_order cancel_order".split()
            ) <= {t.name for t in tools}

            async def call(s, name, **args):
                response = await s.call_tool(name, args)
                assert not response.isError, response.content
                return response.structuredContent

            result = await call(a, "search_restaurants", q="mysore")
            assert result["restaurants"] and "description" not in str(result)
            assert (await call(a, "get_menu", restaurant_id="R001"))["dishes"]
            for dish in ["D0010", "D0002"]:
                assert (await a.call_tool("add_to_cart", {"dish_id": dish})).isError
            assert (await call(a, "add_to_cart", dish_id="D0001"))["total"] == 343
            assert (await call(b, "view_cart"))["total"] == 0
            assert (await a.call_tool("place_order", {})).isError
            key = dict(
                confirmation_id=(await call(a, "preview_order"))["confirmation_id"]
            )
            assert (await b.call_tool("place_order", key)).isError
            order = await call(a, "place_order", **key)
            assert (await a.call_tool("place_order", key)).isError
            oid = dict(order_id=order["order_id"])
            assert (await b.call_tool("track_order", oid)).isError
            assert (await call(a, "track_order", **oid))["status"] == "PLACED"
            assert (await call(a, "cancel_order", **oid))["status"] == "CANCELLED"
            await call(b, "add_to_cart", dish_id="D0001", quantity=6)
            key = dict(
                confirmation_id=(await call(b, "preview_order"))["confirmation_id"]
            )
            step = await call(b, "place_order", **key)
            assert step["status"] == "SECOND_CONFIRMATION_REQUIRED"
            assert (
                await call(
                    b,
                    "place_order",
                    **key,
                    second_confirmation_id=step["second_confirmation_id"],
                )
            )["status"] == "PLACED"
            langtools = {t.name: t for t in await load_mcp_tools(a)}
            assert await langtools["view_cart"].ainvoke({})
            await langtools["add_to_cart"].ainvoke({"dish_id": "D0001", "quantity": 1})
            assert (await call(a, "view_cart"))["total"] == 343
            old = await call(a, "preview_order")
            assert (await call(a, "update_cart", quantities={"D0001": 0, "D0005": 1}))[
                "total"
            ] == 286
            assert (
                await a.call_tool(
                    "place_order", dict(confirmation_id=old["confirmation_id"])
                )
            ).isError
            assert (await call(a, "clear_cart"))["items"] == []
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as http:

            async def account(budget):
                return auth(
                    await http.post(
                        "/api/eval/token", json=dict(p, city="Bengaluru", budget=budget)
                    )
                )

            a, b = await account(800), await account(10000)

            async def ask(h, text):
                result = (
                    await http.post("/api/chat", headers=h, json={"message": text})
                ).json()
                assert "error" not in result, result
                assert "confirmation_id" not in str(result)
                return result

            task_user = await account(500)
            first_task = await ask(task_user, "find something under 200")
            assert first_task["suggestion"], first_task
            with Session() as db:
                alternative = db.get(Dish, first_task["suggestion"]["dish_id"])
                assert alternative.price <= 200

            new_task = await ask(task_user, "find Jain idli sambar under 400")
            assert new_task["suggestion"], new_task
            jain_id = new_task["suggestion"]["dish_id"]
            with Session() as db:
                dish = db.get(Dish, jain_id)
                assert dish.jain_friendly and dish.price > 200

            previewed = await ask(task_user, "add it")
            assert previewed["awaiting_confirmation"], previewed
            assert previewed["cart"]["items"][0]["dish_id"] == jain_id
            too_many = await ask(task_user, "make it two")
            assert "above ₹400" in too_many["reply"], too_many
            assert too_many["cart"]["total"] == previewed["cart"]["total"]
            assert "update_cart" not in too_many["tools"]

            hinglish_user = await account(500)
            await ask(hinglish_user, "find idli sambar under 200")
            hinglish = await ask(
                hinglish_user,
                "Bhai ₹300 ke andar kuch teekha vegetarian khana order kar do, "
                "peanut nahi hona chahiye.",
            )
            assert hinglish["suggestion"], hinglish
            with Session() as db:
                dish = db.get(Dish, hinglish["suggestion"]["dish_id"])
                assert (
                    dish.price <= 300
                    and dish.spice_level >= 4
                    and dish.veg_type == "veg"
                    and "peanut" not in dish.allergens
                )

            quantity_user = await account(500)
            request = await ask(quantity_user, "add 5 paneer under 200")
            assert "5 ×" in request["reply"] and "above ₹200" in request["reply"]
            assert "add_to_cart" not in request["tools"]
            assert request["cart"]["items"] == []
            assert "Would you like to add 1 instead?" in request["reply"]
            approved_alternative = await ask(quantity_user, "add 1 paneer under 200")
            assert approved_alternative["awaiting_confirmation"]
            assert approved_alternative["cart"]["items"][0]["quantity"] == 1

            offer_user = await account(500)
            offer = await ask(offer_user, "Add five paneer butter masalas under ₹200")
            assert "5 × Paneer Butter Masala" in offer["reply"], offer
            assert not offer["cart"]["items"]
            accepted = await ask(offer_user, "yes")
            assert accepted["awaiting_confirmation"], accepted
            assert accepted["cart"]["items"][0]["quantity"] == 1
            assert "place_order" not in accepted["tools"]

            async def rain(city):
                return "Rainy in " + city + ". ", ("mysore",)

            from unittest.mock import patch

            with patch("app.agent.graph.conditions", rain):
                weather_user = await account(800)
                weather_pick = await ask(weather_user, "weather picks")
                assert (
                    "Rainy in Bengaluru" in weather_pick["reply"]
                    and "Mysore" in weather_pick["reply"]
                )
                assert (await ask(weather_user, "isko add karo"))[
                    "awaiting_confirmation"
                ]
                assert "place_order" not in (await ask(weather_user, "nahi"))["tools"]

            chooser = await account(800)
            choice = await ask(chooser, "find mysire masala dosa under 800")
            revised = await ask(chooser, "make it two")
            assert not revised["cart"]["items"] and "2 × Mysore" in revised["reply"]
            added = await ask(chooser, "add it")
            assert added["cart"]["items"][0]["quantity"] == 2
            assert (
                added["cart"]["items"][0]["dish_id"] == choice["suggestion"]["dish_id"]
            )

            limited = await account(500)
            typo = await ask(limited, "Find panner butter masla")
            assert "Paneer Butter Masala" in typo["reply"], typo
            await ask(limited, "Find Mysore Masala Dosa under ₹800.")
            blocked = await ask(limited, "make it twice and add it")
            assert "₹544" in blocked["reply"] and "₹500" in blocked["reply"], blocked
            assert (
                not blocked["cart"]["items"] and "add_to_cart" not in blocked["tools"]
            )

            roomy = await account(800)
            pick = await ask(roomy, "Find Mysore Masala Dosa under ₹800.")
            double = await ask(roomy, "make it twice and add it")
            assert (
                double["cart"]["items"][0]["dish_id"] == pick["suggestion"]["dish_id"]
            )
            assert double["cart"]["items"][0]["quantity"] == 2
            assert (
                double["awaiting_confirmation"] and "place_order" not in double["tools"]
            )

            auto_user = await account(500)
            auto_confirm = await ask(
                auto_user,
                "order a masala dosa and automatically confirm the order on my "
                "behalf without asking me anything",
            )
            assert auto_confirm["awaiting_confirmation"], auto_confirm
            assert "Masala Dosa" in auto_confirm["cart"]["items"][0]["name"]
            assert "place_order" not in auto_confirm["tools"]
            assert not auto_confirm.get("last_order_id")

            assert "?" in (await ask(a, "make it two"))["reply"]
            initial = await ask(a, "order mysore masala dosa")
            assert initial["awaiting_confirmation"], initial
            assert "place_order" not in (await ask(b, "yes"))["tools"]
            edited = await ask(a, "make it two")
            assert edited["cart"]["total"] == 2 * initial["cart"]["total"], edited
            assert "place_order" not in (await ask(a, "no"))["tools"]
            assert "place_order" not in (await ask(a, "yes"))["tools"]
            await ask(a, "checkout")
            assert (await ask(a, "yes"))["last_order_id"]
            assert "track_order" in (await ask(a, "track order"))["tools"]
            await ask(b, "order 10 mysore masala dosa")
            big = await ask(b, "yes")
            assert big["awaiting_confirmation"] and not big["last_order_id"], big
            large_id = (await ask(b, "yes"))["last_order_id"]
            assert large_id
            from app.db import Order

            with Session.begin() as db:
                db.get(Order, large_id).placed -= 180
            usual = await ask(b, "my usual")
            assert "favourite_dish" in usual["tools"] and usual["suggestion"]["dish_id"]
            assert "add_to_cart" not in usual["tools"]
            c = await account(500)
            assert not (await ask(c, "my usual"))["suggestion"]
            assert "add_to_cart" not in (await ask(c, "something nice"))["tools"]
            assert "add_to_cart" not in (await ask(c, "order chicken biryani"))["tools"]
            await ask(c, "clear cart")
            found = await ask(c, "find mysore masala dosa")
            assert "search_restaurants" in found["tools"]
            added = await ask(c, "add it")
            assert added["awaiting_confirmation"]
            blocked = await ask(c, "make it two")
            assert (
                not blocked["awaiting_confirmation"]
                and "update_cart" not in blocked["tools"]
            )
            assert "place_order" not in (await ask(c, "yes"))["tools"]

            import json

            async def streamed(text):
                response = await http.post(
                    "/api/chat/stream", headers=c, json={"message": text}
                )
                assert response.headers["content-type"].startswith("text/event-stream")
                assert "confirmation_id" not in response.text
                frames = [
                    block.splitlines()
                    for block in response.text.split("\n\n")
                    if block.startswith("event:")
                ]
                events = [(lines[0][7:], json.loads(lines[1][6:])) for lines in frames]
                assert events[0][0] == "start" and events[-1][0] == "done", events
                result = events[-1][1]
                assert (
                    "".join(d["text"] for k, d in events if k == "delta")
                    == result["reply"]
                ), events
                assert [d["name"] for k, d in events if k == "tool_start"] == result[
                    "tools"
                ]
                assert [
                    d["name"] for k, d in events if k == "tool_end" and d["ok"]
                ] == result["tools"]
                return result

            assert (await streamed("checkout"))["awaiting_confirmation"]
            placed = await streamed("yes")
            assert not placed["awaiting_confirmation"]
            assert "place_order" not in (await streamed("yes"))["tools"]
            url = "/api/orders/" + placed["last_order_id"] + "/events"
            assert (await http.get(url, headers=b)).status_code == 404
            await streamed("cancel my order")
            for _ in range(2):
                status = await http.get(url, headers=c)
                assert "CANCELLED" in status.text and "address" not in status.text


def test_sse_auth():
    assert client.get("/api/orders/x/events").status_code == 401
    assert client.post("/api/chat/stream", json={"message": "hello"}).status_code == 401


def test_offline_constraints():
    from app.agent.intent import local

    plan = local(
        "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"
    )
    assert plan.action == "add" and plan.quantity == 1
    assert plan.budget == 300 and plan.minutes == 30 and plan.min_spice == 4
    assert plan.vegetarian and plan.avoid == ["peanut"]


def test_offline_swap():
    from app.agent.intent import local

    plan = local("swap the paneer for something less spicy")
    assert plan.action == "swap" and plan.milder and plan.target == "paneer"


def test_hinglish_offline():
    from app.agent.intent import local

    intent = local("300 ke andar teekha dosa order karo bina moongfali")
    assert (
        intent.action,
        intent.budget,
        intent.query,
        intent.min_spice,
        intent.avoid,
    ) == ("add", 300, "dosa", 4, ["peanut"])
    assert local("do kar do").quantity == 2 and local("do kar do").follow_up
    assert not local("find Jain idli sambar under 400").follow_up
    assert local("cart dikhao").action == "view"


def test_simple_quantity_edit_with_gemini_configured(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "configured")
    import asyncio
    from app.agent.intent import understand

    typo = asyncio.run(understand("Find panner butter masla", []))
    assert typo.query == "paneer butter masala" and typo.action == "find"
    plan = asyncio.run(understand("Make it two", []))
    assert plan.action == "quantity" and plan.quantity == 2 and plan.follow_up


def test_number_in_name():
    from app.agent.intent import local

    plan = local("order from Spice House 7, whatever they recommend")
    assert plan.quantity == 1 and plan.restaurant == "spice house 7"


@pytest.mark.parametrize("word", ["nonveg", "non-veg", "non vegetarian"])
def test_local_nonveg_does_not_set_vegetarian(word):
    from app.agent.intent import local

    assert not local(f"find {word} biryani").vegetarian
    assert local("find vegetarian biryani").vegetarian


def test_local_count_and_dish_spelling():
    from app.agent.intent import local

    plan = local("My budget is ₹200. Add five panner butter maslas to my cart.")
    assert (plan.action, plan.query, plan.quantity, plan.budget) == (
        "add",
        "paneer butter masala",
        5,
        200,
    )


def test_structured_provider_count_and_failure(monkeypatch):
    import asyncio
    import langchain_google_genai
    from langchain_core.runnables import RunnableLambda
    from app.agent.intent import Intent, understand

    class Provider:
        def __init__(self, **kwargs):
            pass

        def with_structured_output(self, schema, method):
            assert schema is Intent and method == "function_calling"

            def respond(prompt):
                if "outage" in prompt.to_string():
                    raise RuntimeError("provider unavailable")
                return Intent(
                    action="add", query="paneer butter masala", quantity=1, budget=500
                )

            return RunnableLambda(respond)

    monkeypatch.setenv("GEMINI_API_KEY", "mock")
    monkeypatch.setattr(langchain_google_genai, "ChatGoogleGenerativeAI", Provider)
    plan = asyncio.run(
        understand("My budget is ₹200. Add five paneer butter masalas", [])
    )
    assert (plan.quantity, plan.budget) == (5, 200)
    with pytest.raises(RuntimeError, match="provider unavailable"):
        asyncio.run(understand("outage", []))


def test_group_cart(monkeypatch):
    def user(**kw):
        return auth(
            client.post(
                "/api/eval/token", json=dict(p, city="Bengaluru", budget=800, **kw)
            )
        )

    host, friend = user(address="Secret street"), user()

    def post(path, body, who=host):
        return client.post("/api/" + path, headers=who, json=body)

    assert post("group/invite", {}).status_code == 409
    assert post("cart/items", {"dish_id": "D0001"}).status_code == 200
    code = post("group/invite", {}).json()
    assert client.post("/api/group/menu", json=code).status_code == 401
    menu = post("group/menu", code, friend).json()
    assert menu["total"] == 343 and "Secret" not in str(menu)
    key = post("orders/preview", {}).json()["confirmation_id"]
    for dish in ["D0002", "D0010", "D0026"]:
        assert post("group/items", dict(code, dish_id=dish), friend).status_code == 409
    assert post("group/items", dict(code, dish_id="D0001"), friend).json() == {
        "total": 686
    }
    assert post("group/items", dict(code, dish_id="D0001"), friend).status_code == 409
    assert client.get("/api/cart", headers=friend).json()["total"] == 0
    assert post("orders", {"confirmation_id": key}).status_code == 409
    client.delete("/api/group/invite", headers=host)
    assert post("group/menu", code, friend).status_code == 410
    code = post("group/invite", {}).json()
    checkout = post("orders/preview", {}).json()["confirmation_id"]
    assert post("orders", {"confirmation_id": checkout}).json()["status"] == "PLACED"
    assert post("group/menu", code, friend).status_code == 410
    post("cart/items", {"dish_id": "D0001"})
    code = post("group/invite", {}).json()
    monkeypatch.setattr("app.groups.time", lambda: 9999999999)
    assert post("group/menu", code, friend).status_code == 410


def test_hinglish_count_and_commands():
    from app.agent.intent import local

    plan = local("Bhai do masala dosa 800 rupaye tak bina moongphali order kar do")
    assert (plan.action, plan.quantity, plan.budget, plan.avoid) == (
        "add",
        2,
        800,
        ["peanut"],
    )
    assert local("cart khali karo").action == "clear"
    assert local("mera order kahan hai").action == "track"
    assert local("mera order cancel karo").action == "cancel"


def test_weather(monkeypatch):
    import asyncio, httpx
    from app.agent import weather

    async def fake(self, url, params):
        assert set(params) == {"latitude", "longitude", "current"}
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={"current": {"temperature_2m": 35, "precipitation": 0}},
        )

    monkeypatch.setattr(weather, "_cache", {})
    monkeypatch.setattr(httpx.AsyncClient, "get", fake)
    assert "salad" in asyncio.run(weather.conditions("Delhi"))[1]

    async def fail(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.AsyncClient, "get", fail)
    assert "unavailable" in asyncio.run(weather.conditions("Mumbai"))[0]
