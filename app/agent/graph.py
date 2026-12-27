"""One persistent LangGraph thread per authenticated account."""

import re
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from .intent import Intent, understand
from .weather import conditions


class State(TypedDict, total=False):
    text: str
    history: list
    plan: dict
    cart: dict
    pending: dict
    last_order: str
    reply: str
    route: str
    limits: dict
    suggestion: dict
    accept_offer: bool
    selected_id: str


def answer(reply, **fields):
    fields.setdefault("accept_offer", False)
    return dict(reply=reply, route="finish", pending={}, **fields)


def describe(cart):
    return (
        ", ".join(f"{d['quantity']} × {d['name']}" for d in cart["items"])
        + f" · ₹{cart['total']} · {cart['eta_minutes']} min"
    )


def build(saver, call, budget):
    async def interpret(s):
        msg = s["text"].strip()
        command = msg.casefold().strip(" .!?")
        if command in (
            "ise add karo",
            "isko add karo",
            "ye add kar do",
            "yeh add karo",
            "isko cart mein daalo",
        ):
            command = "add it"
        if command in ("do kar ke add karo", "isko do karke add karo"):
            command = "add it twice"
        choice = s.get("suggestion") or {}
        approved_offer = s.get("accept_offer") and command in ("yes", "haan", "ha")
        double_add = re.fullmatch(
            r"(?:please )?(?:(?:make (?:it|that) (?:twice|two|2|double)|double it),? (?:and |then )?add (?:it|them|that)|add (?:it|that) twice)(?: to (?:my |the )?cart)?",
            command,
        )
        if (
            approved_offer
            or double_add
            or command in ("add it", "order it", "add that", "order that")
        ):
            if not choice:
                return answer("Which dish should I add?")
            plan = Intent(
                action="add",
                quantity=2 if double_add else choice["quantity"],
                follow_up=True,
            )
            return dict(
                plan=plan.model_dump(),
                route="act",
                accept_offer=False,
                selected_id=choice["dish_id"],
            )
        if command in ("yes", "confirm", "haan", "ha"):
            return answer("There is no pending approval. Ask for a cart preview first.")
        if msg.casefold().strip(" .!?") in ("my usual", "order my usual", "mera usual"):
            favourite = await call("favourite_dish")
            if not favourite.get("dish_id"):
                return answer(
                    "I don't have an eligible delivered favourite yet. What would you like?"
                )
            return dict(
                plan=Intent(
                    action="add" if msg.lower().startswith("order") else "find"
                ).model_dump(),
                route="act",
                selected_id=favourite["dish_id"],
                suggestion=dict(dish_id=favourite["dish_id"], quantity=1),
            )
        plan = await understand(msg, s.get("history", []))
        if plan.action in ("quantity", "swap", "preview") and not plan.follow_up:
            plan = plan.model_copy(update={"follow_up": True})
        if plan.action == "ask":
            return answer(plan.question)
        if plan.action == "cancel" and msg.casefold().strip(" .!") not in (
            "cancel my order",
            "cancel order",
            "cancel the order",
            "mera order cancel karo",
            "order cancel karo",
        ):
            return answer(
                "Do you want to cancel the last order? Type “cancel my order” to proceed."
            )
        selected_id = ""
        if (
            plan.action == "add"
            and plan.follow_up
            and not plan.query
            and not plan.cuisine
        ):
            if not choice:
                return answer("Which dish should I add?")
            selected_id = choice["dish_id"]
        return dict(plan=plan.model_dump(), route="act", selected_id=selected_id)

    async def act(s):
        p = Intent(**s["plan"])
        action = p.action
        if action in ("track", "cancel"):
            if not s.get("last_order"):
                return answer("There is no recent Genie order to " + action + ".")
            order = await call(action + "_order", order_id=s["last_order"])
            return answer(f"Order {order['order_id']} · {order['status']}")
        if action == "clear":
            return answer(
                "Cart cleared.", cart=await call("clear_cart"), limits={}, suggestion={}
            )
        cart = await call("view_cart")
        lines = cart["items"]
        if action == "view":
            return answer(describe(cart) if lines else "The cart is empty.", cart=cart)
        limits = dict(s.get("limits") or {}) if p.follow_up else {}
        if p.budget is not None:
            limits["budget"] = p.budget
        cap = min(budget, limits.get("budget", budget))
        if p.minutes is not None:
            limits["minutes"] = p.minutes
        eta = limits.get("minutes", 1440)
        avoid = sorted(set(limits.get("avoid", [])) | set(p.avoid))
        veg = p.vegetarian or limits.get("vegetarian", False)
        jain = p.jain or limits.get("jain", False)
        limits.update(avoid=avoid, vegetarian=veg, jain=jain)

        def safe(d):
            return (
                not set(avoid).intersection(d["allergens"])
                and (not (veg or jain) or d["veg_type"] == "veg")
                and (not jain or d["jain_friendly"])
                and d["eta_minutes"] <= eta
            )

        old = None
        # Editing an unadded recommendation must not mutate the cart.
        suggestion = s.get("suggestion") or {}
        if (
            action == "quantity"
            and not lines
            and suggestion.get("price")
            and not p.target
        ):
            total = p.quantity * suggestion["price"]
            if total > cap:
                return answer(
                    f"That would cost ₹{total}, above ₹{cap}. What quantity would you like?",
                    cart=cart,
                )
            return answer(
                f"{p.quantity} × {suggestion['name']} · ₹{total}. Say “add it” to add this choice.",
                cart=cart,
                suggestion={**suggestion, "quantity": p.quantity},
            )
        if action in ("quantity", "swap"):
            matches = [d for d in lines if p.target.casefold() in d["name"].casefold()]
            if len(matches) != 1:
                return answer("Which dish should I change?", cart=cart)
            old = matches[0]
        if any(not safe(d) for d in lines if d != old or action != "swap"):
            return answer(
                "An existing item conflicts with your request. Which item should I remove?",
                cart=cart,
            )
        if action == "quantity":
            total = cart["total"] - old["subtotal"] + p.quantity * old["price"]
            if total > cap:
                return answer(
                    f"That would cost ₹{total}, above ₹{cap}. What quantity would you like?",
                    cart=cart,
                )
            await call("update_cart", quantities={old["dish_id"]: p.quantity})
        elif action in ("add", "find", "swap"):
            n = old["quantity"] if old else p.quantity
            remaining = cap - cart["total"] + (old["subtotal"] if old else 0)
            unit = remaining // n
            if unit < 1:
                return answer(
                    f"Your cart already uses ₹{cart['total']} of the ₹{cap} limit. "
                    "Remove an item or choose a higher allowed budget before adding more.",
                    cart=cart,
                )
            selected_id = s.get("selected_id")
            results = await call(
                "search_restaurants",
                q=p.query,
                cuisine=p.cuisine,
                veg=veg or jain,
                max_price=1000000 if selected_id else unit,
                max_eta=eta,
                min_spice=p.min_spice,
                exclude=avoid,
                limit=20,
            )

            # MCP search also matches restaurant names. A dish request must
            # match the dish itself, including in the over-budget path.
            def eligible(d):
                return p.query.casefold() in d["name"].casefold() and safe(d)

            options = []
            for r in results["restaurants"]:
                if (
                    cart["restaurant_id"]
                    and cart["restaurant_id"] != r["restaurant_id"]
                ):
                    continue
                if p.restaurant and r["name"].casefold() != p.restaurant.casefold():
                    continue
                for d in r["dishes"]:
                    if selected_id and selected_id != d["dish_id"]:
                        continue
                    if old and (
                        old["dish_id"] == d["dish_id"]
                        or (p.milder and d["spice_level"] >= old["spice_level"])
                    ):
                        continue
                    if eligible(d):
                        options.append((d, r))
            if selected_id:
                # Never substitute another dish when the chosen ID is unavailable.
                if not options:
                    return answer(
                        "That choice is no longer eligible. Would you like another dish?",
                        cart=cart,
                        suggestion={},
                    )
                dish = options[0][0]
                total = cart["total"] + n * dish["price"]
                if total > cap:
                    return answer(
                        f"{n} × {dish['name']} would bring your cart to ₹{total}, above ₹{cap}. What quantity would you like?",
                        cart=cart,
                        limits=limits,
                    )
            if not options:
                requested = []
                if p.query:
                    candidates = await call(
                        "search_restaurants",
                        q=p.query,
                        cuisine=p.cuisine,
                        veg=veg or jain,
                        max_eta=eta,
                        min_spice=p.min_spice,
                        exclude=avoid,
                        limit=20,
                    )
                    requested = [
                        (d, r)
                        for r in candidates["restaurants"]
                        if (
                            not cart["restaurant_id"]
                            or cart["restaurant_id"] == r["restaurant_id"]
                        )
                        and (
                            not p.restaurant
                            or r["name"].casefold() == p.restaurant.casefold()
                        )
                        for d in r["dishes"]
                        if eligible(d)
                    ]
                if requested:
                    d, r = min(requested, key=lambda pair: pair[0]["price"])
                    total = d["price"] * n
                    if total > remaining:
                        affordable = remaining // d["price"]
                        if affordable:
                            second_confirmation = (
                                " Orders above ₹2,000 also require a second confirmation."
                                if total > 2000
                                else ""
                            )
                            return answer(
                                f"{n} × {d['name']} would cost ₹{total}, above "
                                f"₹{remaining}. Up to {affordable} would cost "
                                f"₹{affordable * d['price']}.{second_confirmation} "
                                f"Would you like to add {affordable} instead?",
                                suggestion=dict(
                                    dish_id=d["dish_id"], quantity=affordable
                                ),
                                accept_offer=True,
                                cart=cart,
                                limits=limits,
                            )
                        second_confirmation = (
                            " Orders above ₹2,000 also require a second confirmation."
                            if total > 2000
                            else ""
                        )
                        return answer(
                            f"{n} × {d['name']} would cost ₹{total}, above "
                            f"₹{remaining}.{second_confirmation} No quantity of "
                            "that dish fits this budget. Would you like another dish?",
                            cart=cart,
                            limits=limits,
                        )

                alternatives = []
                if remaining > 0 and not p.query:
                    candidates = await call(
                        "search_restaurants",
                        q="",
                        cuisine=p.cuisine,
                        veg=veg or jain,
                        max_price=remaining,
                        max_eta=eta,
                        min_spice=p.min_spice,
                        exclude=avoid,
                        limit=20,
                    )
                    for r in candidates["restaurants"]:
                        if (
                            cart["restaurant_id"]
                            and cart["restaurant_id"] != r["restaurant_id"]
                        ):
                            continue
                        if (
                            p.restaurant
                            and r["name"].casefold() != p.restaurant.casefold()
                        ):
                            continue
                        for d in r["dishes"]:
                            if not safe(d):
                                continue
                            quantity = min(n, remaining // d["price"])
                            if quantity:
                                alternatives.append((d, r, quantity))
                if alternatives:
                    d, r, quantity = max(
                        alternatives,
                        key=lambda option: (
                            option[0]["rating"],
                            -option[0]["price"],
                        ),
                    )
                    total = quantity * d["price"]
                    return answer(
                        f"No eligible match for {n} item(s) of "
                        f"{p.query or 'that request'} within ₹{remaining}. "
                        f"A safe alternative is {quantity} × {d['name']} from "
                        f"{r['name']} for ₹{total} ({d['eta_minutes']} min). "
                        "Would you like me to add it?",
                        cart=cart,
                        limits=limits,
                        suggestion=dict(dish_id=d["dish_id"], quantity=quantity),
                        accept_offer=True,
                    )
                return answer(
                    f"No safe match for {n} item(s) within ₹{remaining} remaining "
                    "in your cart and the requested diet, allergy, and delivery limits. "
                    "Would you like to try another dish?",
                    cart=cart,
                    limits=limits,
                    suggestion={},
                )
            note = ""
            if action == "find" and p.weather:
                note, keywords = await conditions(cart["city"])
                matches = [
                    pair
                    for pair in options
                    if any(k in pair[0]["name"].casefold() for k in keywords)
                ]
                if matches:
                    options = matches
                elif keywords:
                    note += "No matching seasonal dish. Top eligible pick: "
            d, r = max(options, key=lambda pair: (pair[0]["rating"], -pair[0]["price"]))
            if action == "find":
                return answer(
                    f"{note}{n} × {d['name']} from {r['name']} · ₹{n * d['price']} · {d['eta_minutes']} min. Say “add it” to add this choice.",
                    suggestion=dict(
                        dish_id=d["dish_id"],
                        quantity=n,
                        price=d["price"],
                        name=d["name"],
                    ),
                    cart=cart,
                    limits=limits,
                )
            if old:
                await call(
                    "update_cart", quantities={old["dish_id"]: 0, d["dish_id"]: n}
                )
            else:
                await call("add_to_cart", dish_id=d["dish_id"], quantity=n)
        elif not lines:
            return answer("Your cart is empty. What would you like?", cart=cart)
        preview = await call("preview_order")
        key = preview.pop("confirmation_id")
        if preview["total"] > cap or not all(safe(d) for d in preview["items"]):
            return answer(
                "This cart conflicts with your limits. Please review it.", cart=preview
            )
        return dict(
            cart=preview,
            limits=limits,
            suggestion={},
            accept_offer=False,
            pending={"confirmation_id": key},
            reply=describe(preview) + ". Place this order? Reply yes or no.",
            route="gate",
        )

    def gate(s):
        # No side effects here. LangGraph replays this node on resume.
        text = interrupt({"question": s["reply"]})
        decision = text.casefold().strip(" .!")
        if decision in ("yes", "haan", "ha"):
            return dict(text=text, route="place")
        if decision in ("no", "nope", "nahi", "cancel", "stop"):
            return dict(
                text=text, **answer("Order not placed. Your cart is unchanged.")
            )
        return dict(text=text, pending={}, route="interpret")

    async def place(s):
        result = await call("place_order", **s["pending"])
        if result["status"] == "SECOND_CONFIRMATION_REQUIRED":
            return dict(
                route="gate",
                pending=dict(
                    **s["pending"],
                    second_confirmation_id=result["second_confirmation_id"],
                ),
                reply=describe(s["cart"])
                + ". This exceeds ₹2,000. Confirm again with yes?",
            )
        return answer(
            f"Order {result['order_id']} placed for ₹{result['total']}.",
            last_order=result["order_id"],
            cart={},
            limits={},
            suggestion={},
        )

    def finish(s):
        return dict(history=(s.get("history", []) + [[s["text"], s["reply"]]])[-4:])

    graph = StateGraph(State)
    for node in [interpret, act, gate, place, finish]:
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "interpret")
    for name, targets in [
        ("interpret", ["act", "finish"]),
        ("act", ["gate", "finish"]),
        ("gate", ["place", "finish", "interpret"]),
        ("place", ["gate", "finish"]),
    ]:
        graph.add_conditional_edges(name, lambda state: state["route"], targets)
    graph.add_edge("finish", END)
    return graph.compile(checkpointer=saver)
