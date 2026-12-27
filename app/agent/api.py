import asyncio
import os
from contextlib import asynccontextmanager
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.types import Command
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from ..core import current_user, bearer
from ..db import Session
from .events import stream, chat_events, order_events, order_snapshot
from time import perf_counter
import re
from ..db import engine
from .graph import build

router = APIRouter()


@asynccontextmanager
async def checkpoints(app):
    if engine.dialect.name == "postgresql":
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        url = engine.url.set(drivername="postgresql").render_as_string(
            hide_password=False
        )
        manager = AsyncPostgresSaver.from_conn_string(url)
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        manager = AsyncSqliteSaver.from_conn_string(engine.url.database + ".chat.db")
    async with manager as saver:
        await saver.setup()
        app.state.checkpoints = saver
        app.state.chatlocks = [asyncio.Lock() for _ in range(64)]
        yield


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=1200)


@router.post("/api/chat")
async def chat(data: Turn, request: Request, user=Depends(current_user)):
    return await execute(data, request, user)


def principal(auth=Depends(bearer)):
    # Release the database connection before the long-lived HTTP response starts.
    with Session() as db:
        return current_user(auth, db)


@router.get("/api/orders/{order_id}/events")
def subscribe(order_id: str, user=Depends(principal)):
    initial = order_snapshot(user, order_id)
    return stream(order_events(user, initial))


@router.post("/api/chat/stream")
async def chat_stream(data: Turn, request: Request, user=Depends(principal)):
    return stream(chat_events(lambda emit: execute(data, request, user, emit)))


async def execute(data, request, user, emit=None):
    app = request.app
    trace = []
    config = {"configurable": {"thread_id": "genie-" + user.id}}
    mode = "gemini" if os.getenv("GEMINI_API_KEY") else "offline"
    async with app.state.chatlocks[hash(user.id) % 64]:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            headers={"Authorization": request.headers["authorization"]},
        ) as http:
            async with streamable_http_client(
                "http://twiggy/mcp", http_client=http
            ) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = {t.name: t for t in await load_mcp_tools(session)}

                    async def call(name, **args):
                        trace.append(name)
                        start = perf_counter()
                        if emit:
                            emit("tool_start", {"name": name})
                        try:
                            output = await invoke(name, args)
                        except Exception:
                            if emit:
                                emit("tool_end", {"name": name, "ok": False})
                            raise
                        if emit:
                            emit(
                                "tool_end",
                                {
                                    "name": name,
                                    "ok": True,
                                    "ms": round((perf_counter() - start) * 1000),
                                },
                            )
                            if name in (
                                "view_cart",
                                "add_to_cart",
                                "update_cart",
                                "clear_cart",
                            ):
                                emit("cart", output)
                        return output

                    async def invoke(name, args):
                        result = await tools[name].ainvoke(
                            {
                                "name": name,
                                "args": args,
                                "type": "tool_call",
                                "id": uuid4().hex,
                            }
                        )
                        if result.status == "error" or not result.artifact:
                            raise ValueError("Tool rejected the request")
                        return dict(result.artifact["structured_content"])

                    graph = build(app.state.checkpoints, call, user.budget)
                    previous = await graph.aget_state(config)
                    pending = previous.next == ("gate",)
                    turn = (
                        Command(resume=data.message)
                        if pending
                        else {"text": data.message, "pending": {}}
                    )
                    try:
                        if emit is None:
                            state = await graph.ainvoke(turn, config)
                        else:
                            async for kind, chunk in graph.astream(
                                turn, config, stream_mode=["updates", "values"]
                            ):
                                if kind == "values":
                                    state = chunk
                                else:
                                    for node, update in chunk.items():
                                        if (
                                            node == "interpret"
                                            and isinstance(update, dict)
                                            and update.get("plan")
                                        ):
                                            emit(
                                                "intent",
                                                {"action": update["plan"]["action"]},
                                            )
                                        if isinstance(update, dict) and update.get(
                                            "reply"
                                        ):
                                            # Checkout text comes from validated graph results.
                                            for segment in re.findall(
                                                r"(?:\S+\s*){1,4}", update["reply"]
                                            ):
                                                emit("delta", {"text": segment})
                            snapshot = await graph.aget_state(config)
                            state = dict(
                                snapshot.values,
                                __interrupt__=snapshot.next == ("gate",),
                            )
                    except Exception as exc:
                        # Never retry mutations or return provider diagnostics to the caller.
                        if not trace:
                            return dict(
                                mode=mode,
                                reply="Could not interpret the request. Check model configuration or rephrase.",
                                tools=trace,
                                awaiting_confirmation=False,
                                error=type(exc).__name__,
                            )
                        return dict(
                            mode=mode,
                            reply="The action could not be verified. Check your cart or order before retrying.",
                            tools=trace,
                            awaiting_confirmation=False,
                            error=type(exc).__name__,
                        )
                    return dict(
                        mode=mode,
                        reply=state["reply"],
                        tools=trace,
                        cart=state.get("cart", {}),
                        suggestion=state.get("suggestion", {})
                        if "search_restaurants" in trace
                        else {},
                        awaiting_confirmation=bool(state.get("__interrupt__")),
                        last_order_id=state.get("last_order"),
                    )
