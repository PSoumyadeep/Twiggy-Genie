import json, os
from typing import Optional
from typing_extensions import TypedDict
import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.responses import HTMLResponse, JSONResponse, StreamingResponse
from . import core, genie

class Dish(TypedDict):
    dish_id: str; name: str; veg_type: str; spice_level: int; allergens: list[str]; price: int; rating: float; eta_minutes: int
class Hit(Dish): restaurant_id: str; restaurant: str
class Line(Dish): quantity: int
class Cart(TypedDict): items: list[Line]; total: int
class Preview(Cart): confirmation_id: str; over_budget: bool; high_value: bool
class Order(TypedDict): order_id: str; total: int; status: str

mcp = FastMCP("twiggy", stateless_http=True, host="0.0.0.0")
def me():   # the bearer token of this very request
    return core.auth(mcp.get_context().request_context.request.headers.get("authorization", "")[7:])

@mcp.tool()
def search_restaurants(query: str = "", cuisine: str = "", max_price: Optional[int] = None, min_rating: float = 0,
    max_eta: Optional[int] = None, min_spice: int = 1, veg_only: bool = False, exclude_allergens: list[str] = []) -> list[Hit]:
    """Find safe dishes at open restaurants in the user's city. Pass allergens mentioned in chat as exclude_allergens."""
    return core.search(me(), query, cuisine, max_price, min_rating, max_eta, min_spice, veg_only, exclude_allergens)
@mcp.tool()
def get_menu(restaurant_id: str) -> list[Dish]:
    """Menu filtered to the user's diet and allergens."""
    return core.menu(me(), restaurant_id)
@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> Cart:
    """Set a dish's quantity; 0 removes it."""
    return core.add(me(), dish_id, quantity)
@mcp.tool()
def view_cart() -> Cart:
    """Current cart."""
    return core.cart(me())
@mcp.tool()
def preview_order(max_total: Optional[int] = None) -> Preview:
    """Show this to the user and wait for an explicit yes before place_order."""
    return core.preview(me(), max_total)
@mcp.tool()
def place_order(confirmation_id: str, high_value_total: Optional[int] = None) -> Order:
    """Only after the user said yes. Above Rs 2000 ask a second time."""
    return core.place(me(), confirmation_id, high_value_total)
@mcp.tool()
def track_order(order_id: str) -> Order:
    """Order status."""
    return core.track(me(), order_id)
@mcp.tool()
def cancel_order(order_id: str) -> Order:
    """Cancel before preparation starts."""
    return core.cancel(me(), order_id)

def rest(path, fn):
    @mcp.custom_route(path, methods=["POST"])
    async def route(req):
        try: return JSONResponse({"token": fn(await req.json())})
        except Exception as e: return JSONResponse({"error": str(e)}, 400)
rest("/api/eval/token", core.new_user)
rest("/api/signup", lambda b: core.new_user(b["profile"], b["email"], b["password"]))
rest("/api/login", lambda b: core.login(b["email"], b["password"]))

@mcp.custom_route("/", methods=["GET"])
async def home(req):
    return HTMLResponse(open(os.path.join(os.path.dirname(__file__), "index.html"), encoding="utf-8").read())

@mcp.custom_route("/api/chat", methods=["POST"])
async def chat(req):
    token = req.headers.get("authorization", "")[7:]
    if not core.auth(token): return JSONResponse({"error": "unauthorized"}, 401)
    text = str((await req.json())["text"])[:1000]
    async def events():
        try:
            async for e in genie.turn(token, text): yield f"data: {json.dumps(e)}\n\n"
        except Exception as ex:
            genie.SESSIONS.pop(token, None); print(repr(ex))
            yield 'data: {"type": "error", "text": "Something went wrong. Please try again."}\n\n'
    return StreamingResponse(events(), media_type="text/event-stream")

if not core.db.execute("select 1 from users where email='demo@twiggy.test'").fetchone():
    core.new_user({"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 500}, "demo@twiggy.test", "demo1234")

inner = mcp.streamable_http_app()
async def app(scope, receive, send):
    if scope["type"] == "http" and scope["path"].startswith("/mcp"):
        token = dict(scope["headers"]).get(b"authorization", b"").decode()
        if not (token.startswith("Bearer ") and core.auth(token[7:])):
            return await JSONResponse({"error": "unauthorized"}, 401)(scope, receive, send)
    await inner(scope, receive, send)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 8000)))
