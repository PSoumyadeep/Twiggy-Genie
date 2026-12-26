"""Start the server first, then: python tests/smoke.py"""
import asyncio, httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
U = "http://localhost:8000"
async def main():
    t = httpx.post(U + "/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}).json()["token"]
    assert httpx.post(U + "/mcp", json={}).status_code == 401
    async with streamablehttp_client(U + "/mcp", headers={"Authorization": "Bearer " + t}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            assert len((await s.list_tools()).tools) == 8
            async def call(n, **a): return await s.call_tool(n, a)
            hit = (await call("search_restaurants", max_price=300)).structuredContent["result"][0]
            assert not (await call("add_to_cart", dish_id=hit["dish_id"])).isError
            assert (await call("add_to_cart", dish_id="D0002")).isError          # nonveg
            assert (await call("place_order", confirmation_id="fake")).isError
            old = (await call("preview_order")).structuredContent["confirmation_id"]
            await call("add_to_cart", dish_id=hit["dish_id"], quantity=50)
            assert (await call("place_order", confirmation_id=old)).isError      # cart changed
            p = (await call("preview_order")).structuredContent
            assert p["high_value"] and (await call("place_order", confirmation_id=p["confirmation_id"])).isError
            o = await call("place_order", confirmation_id=p["confirmation_id"], high_value_total=p["total"])
            assert o.structuredContent["status"] == "PLACED"
            assert (await call("place_order", confirmation_id=p["confirmation_id"])).isError   # reuse
    print("ALL PASSED")
asyncio.run(main())
