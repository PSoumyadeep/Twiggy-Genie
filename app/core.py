"""Commerce rules. Every safety rule lives here, so no client or model can skip it."""
import datetime as dt, hashlib, json, math, os, secrets, sqlite3, time

def load(n): return json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", n + ".json")))
R = {r["id"]: r for r in load("restaurants")}   # descriptions are never returned to clients
D = {d["id"]: d for d in load("dishes")}
db = sqlite3.connect(os.getenv("DB", "twiggy.db"), check_same_thread=False, isolation_level=None)
db.executescript("""
create table if not exists users(id integer primary key, email text unique, pw text, profile text, cart text default '{}');
create table if not exists tokens(hash text primary key, uid int);
create table if not exists previews(id text primary key, uid int, digest text, expires real, used int default 0);
create table if not exists orders(id text primary key, uid int, items text, total int, created real, cancelled int default 0);""")
STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
DIETS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
def scrypt(pw, salt): return hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()

def new_user(profile, email=None, password=None):
    if profile.get("diet") not in DIETS: raise ValueError("diet must be veg, jain, eggetarian or nonveg")
    here = [r for r in R.values() if r["city"].lower() == profile.get("city", "").lower()]
    if not here: raise ValueError("unsupported city")
    p = {**profile, "city": here[0]["city"], "allergens": [a.lower().strip().replace(" ", "_") for a in profile.get("allergens", [])]}
    for k in ("lat", "lng"): p[k] = profile.get(k) or sum(r[k] for r in here) / len(here)
    pw = None
    if password:
        salt = secrets.token_bytes(16); pw = salt.hex() + ":" + scrypt(password, salt)
    return issue(db.execute("insert into users(email,pw,profile) values(?,?,?)", (email, pw, json.dumps(p))).lastrowid)

def issue(uid):
    t = secrets.token_urlsafe(32); db.execute("insert into tokens values(?,?)", (h(t), uid)); return t

def login(email, password):
    row = db.execute("select id,pw from users where email=?", (email,)).fetchone()
    if row and row[1]:
        salt, key = row[1].split(":")
        if secrets.compare_digest(scrypt(password, bytes.fromhex(salt)), key): return issue(row[0])
    raise ValueError("wrong email or password")

def auth(token):
    row = db.execute("select uid from tokens where hash=?", (h(token),)).fetchone()
    return row and row[0]

def user(uid):
    p, c = db.execute("select profile,cart from users where id=?", (uid,)).fetchone()
    return json.loads(p), json.loads(c)

def unsafe(p, d):
    bad = set(d["allergens"]) & set(p["allergens"])
    if bad: return "contains your allergen: " + ", ".join(sorted(bad))
    if d["veg_type"] not in DIETS[p["diet"]] or (p["diet"] == "jain" and not d["jain_friendly"]):
        return "breaks your " + p["diet"] + " diet"

def closed(r):
    if not r["is_open"]: return True
    if os.getenv("ENFORCE_HOURS") != "1": return False
    now = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).strftime("%H:%M")
    a, b = r["open_hours"].split("-")
    return not (a <= now < b if a < b else now >= a or now < b)

def eta(p, d):
    r = R[d["restaurant_id"]]
    x = math.radians(r["lng"] - p["lng"]) * math.cos(math.radians(p["lat"])); y = math.radians(r["lat"] - p["lat"])
    return round(d["prep_minutes"] + math.hypot(x, y) * 6371 / 20 * 60)   # 20 km/h

def view(p, d):
    return {"dish_id": d["id"], **{k: d[k] for k in ("name", "veg_type", "spice_level", "allergens", "price", "rating")}, "eta_minutes": eta(p, d)}

def search(uid, query="", cuisine="", max_price=None, min_rating=0, max_eta=None, min_spice=1, veg_only=False, exclude_allergens=()):
    p, _ = user(uid); p["allergens"] += [a.lower() for a in exclude_allergens]
    out = []
    for d in D.values():
        r = R[d["restaurant_id"]]
        if (r["city"] != p["city"] or closed(r) or unsafe(p, d) or (veg_only and d["veg_type"] != "veg")
            or query.lower() not in (d["name"] + " " + r["name"]).lower()
            or (cuisine and cuisine.lower() != r["cuisine"].lower()) or d["spice_level"] < min_spice
            or (max_price is not None and d["price"] > max_price) or r["rating"] < min_rating
            or (max_eta is not None and eta(p, d) > max_eta)): continue
        out.append({"restaurant_id": r["id"], "restaurant": r["name"], **view(p, d)})
    return sorted(out, key=lambda x: (-x["rating"], x["eta_minutes"]))[:20]

def menu(uid, rid):
    p, _ = user(uid)
    if rid not in R or R[rid]["city"] != p["city"]: raise ValueError("no such restaurant in your city")
    return [view(p, d) for d in D.values() if d["restaurant_id"] == rid and not unsafe(p, d)]

def check(p, cart):
    for i in cart:
        d = D.get(i)
        if not d: raise ValueError("unknown dish")
        r = R[d["restaurant_id"]]
        if r["city"] != p["city"]: raise ValueError("restaurant does not deliver to your city")
        if closed(r): raise ValueError("restaurant is closed")
        if why := unsafe(p, d): raise ValueError(f"{d['name']} {why}")
    if len({D[i]["restaurant_id"] for i in cart}) > 1: raise ValueError("one restaurant per cart")

def summary(p, cart):
    items = [{**view(p, D[i]), "quantity": q} for i, q in cart.items()]
    return {"items": items, "total": sum(x["price"] * x["quantity"] for x in items)}

def add(uid, dish_id, quantity=1):
    p, cart = user(uid)
    if not 0 <= quantity <= 50: raise ValueError("quantity must be 0 to 50")
    if quantity: cart[dish_id] = quantity; check(p, cart)
    else: cart.pop(dish_id, None)
    db.execute("update users set cart=? where id=?", (json.dumps(cart), uid))
    return summary(p, cart)

def cart(uid): return summary(*user(uid))
def digest(p, c): return h(json.dumps([p, c, summary(p, c)["total"]], sort_keys=True))

def preview(uid, max_total=None):
    p, c = user(uid)
    if not c: raise ValueError("cart is empty")
    check(p, c); s = summary(p, c)
    if max_total is not None and s["total"] > max_total: raise ValueError(f"total {s['total']} exceeds limit {max_total}")
    cid = secrets.token_urlsafe(12)
    db.execute("insert into previews(id,uid,digest,expires) values(?,?,?,?)", (cid, uid, digest(p, c), time.time() + 300))
    return {**s, "confirmation_id": cid, "over_budget": s["total"] > p.get("budget", 10**9), "high_value": s["total"] > 2000}

def place(uid, confirmation_id, high_value_total=None):
    p, c = user(uid)
    row = db.execute("select digest,expires,used from previews where id=? and uid=?", (confirmation_id, uid)).fetchone()
    if not row or row[2] or row[1] < time.time() or not c or row[0] != digest(p, c):
        raise ValueError("invalid or expired confirmation id; call preview_order again")
    check(p, c); total = summary(p, c)["total"]
    if total > 2000 and high_value_total != total:
        raise ValueError(f"over Rs 2000: ask the user again, then pass high_value_total={total}")
    if db.execute("update previews set used=1 where id=? and used=0", (confirmation_id,)).rowcount != 1:
        raise ValueError("confirmation id already used")
    oid = "O" + secrets.token_hex(5)
    db.execute("insert into orders(id,uid,items,total,created) values(?,?,?,?,?)", (oid, uid, json.dumps(c), total, time.time()))
    db.execute("update users set cart='{}' where id=?", (uid,))
    return track(uid, oid)

def track(uid, order_id):
    row = db.execute("select total,created,cancelled from orders where id=? and uid=?", (order_id, uid)).fetchone()
    if not row: raise ValueError("no such order")
    step = int((time.time() - row[1]) // float(os.getenv("SIM_STEP", 30)))
    return {"order_id": order_id, "total": row[0], "status": "CANCELLED" if row[2] else STAGES[min(step, 4)]}

def cancel(uid, order_id):
    if track(uid, order_id)["status"] not in STAGES[:2]: raise ValueError("too late to cancel")
    db.execute("update orders set cancelled=1 where id=?", (order_id,))
    return track(uid, order_id)
