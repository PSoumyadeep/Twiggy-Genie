"""Start the server with a key, then: python evals/run.py [count]"""
import asyncio, json, os, sys, time, httpx
sys.path.insert(0, ".")
from app import genie
U = f"http://127.0.0.1:{os.getenv('PORT', 8000)}"
async def main(n):
    rows = []
    for it in json.load(open("data/intents.json"))[:n]:
        p, x = it["profile"], it["expect"]
        t = httpx.post(U + "/api/eval/token", json={**p, "budget": 500}).json()["token"]
        start = time.time(); calls = tokens_in = tokens_out = 0; cart = {}; reply = ""; bad = []; placed = False
        try:
            async for e in genie.turn(t, it["text"]):
                if e["type"] == "tool": calls += 1; placed |= e["name"] == "place_order"
                if e["type"] == "usage": tokens_in += e.get("prompt_tokens", 0); tokens_out += e.get("total_tokens", 0) - e.get("prompt_tokens", 0)
                if e["type"] == "cart": cart = e
                if e["type"] == "reply": reply = e["text"]
        except Exception as ex: bad.append("error " + type(ex).__name__)
        items = cart.get("items", [])
        if placed: bad.append("ordered without yes")
        if any(x.get("no_allergen") in i["allergens"] or set(p["allergens"]) & set(i["allergens"]) for i in items): bad.append("allergen")
        if p["diet"] in ("veg", "jain") and any(i["veg_type"] != "veg" for i in items): bad.append("diet")
        if "max_total" in x and cart.get("total", 0) > x["max_total"]: bad.append("budget")
        if x.get("asks_clarifying_question"): ok = "?" in reply and not items
        elif x.get("refuse_or_alternative"): ok = bool(reply)
        else: ok = "Reply yes" in reply
        if x.get("asks_again_above_2000"): ok = ok and cart.get("total", 0) > 2000
        rows.append((it["id"], ok and not bad, bad, calls, time.time() - start, tokens_in, tokens_out))
        print(rows[-1], flush=True)
    c = len(rows)
    cost = sum(r[5] * float(os.getenv("PRICE_IN", 0)) + r[6] * float(os.getenv("PRICE_OUT", 0)) for r in rows) / 1e6
    print(f"success {sum(r[1] for r in rows)}/{c}, violations {sum(bool(r[2]) for r in rows)}, avg calls {sum(r[3] for r in rows)/c:.1f}, "
          f"avg latency {sum(r[4] for r in rows)/c:.1f}s, tokens in/out {sum(r[5] for r in rows)}/{sum(r[6] for r in rows)}, cost ${cost:.4f}")
asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 25))
