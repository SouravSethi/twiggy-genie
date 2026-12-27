"""SSE messages contain only public UI fields, never raw MCP arguments or graph state."""

import asyncio
import json
from contextlib import suppress
from starlette.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from ..commerce import track
from ..db import Session


def event(kind, data):
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def stream(events):
    return StreamingResponse(
        events,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )


async def chat_events(execute):
    queue = asyncio.Queue()

    def emit(kind, data):
        queue.put_nowait((kind, data))

    async def produce():
        try:
            result = await execute(emit)
            emit("done", result)
        except Exception:
            emit(
                "failed",
                {
                    "message": "The connection failed. Check the cart or order before retrying."
                },
            )

    job = asyncio.create_task(produce())
    try:
        yield event("start", {})
        while True:
            try:
                kind, data = await asyncio.wait_for(queue.get(), timeout=12)
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            yield event(kind, data)
            if kind in ("failed", "done"):
                return
    finally:
        if not job.done():
            job.cancel()
        with suppress(asyncio.CancelledError):
            await job


def order_snapshot(user, order_id):
    with Session() as db:
        receipt = track(db, user, order_id)
        return {k: receipt[k] for k in ("order_id", "status", "placed_at")}


async def order_events(user, initial):
    current = initial
    previous = None
    ticks = 0
    while True:
        if current["status"] != previous:
            yield event("order", current)
            previous = current["status"]
            if previous in ("CANCELLED", "DELIVERED"):
                return
        elif ticks % 12 == 0:
            yield ": heartbeat\n\n"
        await asyncio.sleep(1)
        ticks += 1
        current = await run_in_threadpool(order_snapshot, user, current["order_id"])
