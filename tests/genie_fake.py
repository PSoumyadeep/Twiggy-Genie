"""Server not needed: starts one and drives Genie with a scripted model."""
import asyncio, json, os, sys, threading, time, uvicorn, httpx
os.environ.update(PORT="8011", DB=":memory:"); sys.path.insert(0, ".")
from app import genie, server
script = [("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {}), None]
async def fake(messages, tools):
    s = script.pop(0)
    m = {"role": "assistant", "content": "ok"} if not s else {"role": "assistant", "tool_calls": [{"id": "1", "type": "function", "function": {"name": s[0], "arguments": json.dumps(s[1])}}]}
    return {"choices": [{"message": m}]}
genie.llm = fake
threading.Thread(target=uvicorn.run, args=(server.app,), kwargs={"port": 8011, "log_level": "error"}, daemon=True).start(); time.sleep(2)
async def main():
    t = httpx.post("http://127.0.0.1:8011/api/login", json={"email": "demo@twiggy.test", "password": "demo1234"}).json()["token"]
    a = [e async for e in genie.turn(t, "masala dosa")]
    assert "Reply yes" in a[-1]["text"], a
    b = [e async for e in genie.turn(t, "yes")]
    assert "placed" in b[-1]["text"], b
    assert "data:" in httpx.post("http://127.0.0.1:8011/api/chat", headers={"Authorization": "Bearer " + t}, json={"text": "hi"}).text
    print("GENIE PASSED")
asyncio.run(main())
