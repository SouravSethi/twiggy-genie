"""Run against a started Twiggy instance. Never prints the bearer token."""

import asyncio
import os
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from langchain_mcp_adapters.tools import load_mcp_tools


async def main():
    base = os.getenv("TWIGGY_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    async with httpx.AsyncClient(timeout=30) as http:
        response = await http.post(
            base + "/api/eval/token",
            json=dict(city="Bengaluru", diet="veg", allergens=["peanut"], budget=500),
        )
        response.raise_for_status()
        http.headers["Authorization"] = "Bearer " + response.json()["token"]
        async with streamable_http_client(base + "/mcp", http_client=http) as (
            read,
            write,
            _,
        ):
            async with ClientSession(read, write) as client:
                await client.initialize()
                tools = {tool.name: tool for tool in await load_mcp_tools(client)}
                print("Available tools", sorted(tools))
                result = await tools["add_to_cart"].ainvoke(
                    {"dish_id": "D0001", "quantity": 1}
                )
                print(result)
                basket = await client.call_tool("view_cart", {})
                assert not basket.isError and basket.structuredContent["total"] == 343
                print("Verified cart. No order placed.")


if __name__ == "__main__":
    asyncio.run(main())
