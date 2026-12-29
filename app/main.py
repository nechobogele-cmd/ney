"""NEY — חנות דיגיטלית למוצרי יוקרה ללקוחות בישראל.

FastAPI + אתר סטטי בעמוד אחד. הזמנות נשמרות ב-SQLite מקומי.
אין סודות בקוד; קונפיגורציה מ-env בלבד (NEY_DB_PATH, PORT,
GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, SESSION_SECRET, APP_BASE_URL).
"""
import asyncio
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import auth
from app.catalog import CATEGORIES, PRODUCTS, PRODUCT_BY_ID, SUPPLIERS
from app.regions import (COUNTRIES, client_ip, convert, detect_country,
                         lookup_country_by_ip, region_info, shipping_for,
                         valid_country_code)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="NEY — חנות יוקרה דיגיטלית", version="1.1.1")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


def db_path() -> Path:
    configured = os.getenv("NEY_DB_PATH", "").strip()
    if configured:
        return Path(configured)
    return BASE_DIR.parent / "data" / "ney.db"


def get_db() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT DEFAULT '',
            city TEXT NOT NULL,
            address TEXT NOT NULL,
            notes TEXT DEFAULT '',
            items_json TEXT NOT NULL,
            subtotal_ils INTEGER NOT NULL,
            shipping_ils INTEGER NOT NULL,
            total_ils INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'new',
            country TEXT NOT NULL DEFAULT 'IL',
            currency TEXT NOT NULL DEFAULT 'ILS'
        )
        """
    )
    auth.ensure_users_table(conn)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(orders)")}
    if "country" not in cols:
        conn.execute("ALTER TABLE orders ADD COLUMN country TEXT NOT NULL DEFAULT 'IL'")
    if "currency" not in cols:
        conn.execute("ALTER TABLE orders ADD COLUMN currency TEXT NOT NULL DEFAULT 'ILS'")
    if "user_id" not in cols:
        conn.execute("ALTER TABLE orders ADD COLUMN user_id INTEGER")
    conn.commit()
    return conn


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "details": None}},
    )


@app.exception_handler(404)
async def not_found(request: Request, exc) -> JSONResponse:
    return error(404, "not_found", "הדף או הפריט לא נמצאו")


@app.get("/")
async def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "NEY", "version": "1.1.1"}


def current_user(request: Request) -> dict | None:
    payload = auth.unsign_payload(request.cookies.get(auth.SESSION_COOKIE))
    if not payload or not isinstance(payload.get("uid"), int):
        return None
    conn = get_db()
    try:
        return auth.user_by_id(conn, payload["uid"])
    finally:
        conn.close()


@app.get("/auth/me")
async def auth_me(request: Request) -> dict:
    user = current_user(request)
    return {"authenticated": user is not None,
            "google_enabled": auth.google_enabled(),
            "user": auth.public_user(user)}


@app.get("/auth/google/login")
async def google_login(request: Request):
    if not auth.google_enabled():
        return error(503, "google_not_enabled",
                     "ההתחברות עם Google תופעל בקרוב")
    url, cookie = auth.build_login_redirect(request)
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(auth.OAUTH_COOKIE, cookie,
                        **auth.cookie_kwargs(request, auth.OAUTH_MAX_AGE))
    return response


@app.get("/auth/google/callback")
async def google_callback(request: Request, code: str = "", state: str = ""):
    # Google מחזיר ?error=access_denied אם המשתמש ביטל.
    if request.query_params.get("error"):
        return RedirectResponse("/?auth_error=cancelled", status_code=302)
    payload = auth.unsign_payload(request.cookies.get(auth.OAUTH_COOKIE))
    if not code or not payload or not state \
            or not secrets.compare_digest(str(payload.get("state", "")), state):
        return error(401, "google_auth_failed",
                     "ההתחברות נכשלה — נסו שוב מהאתר")
    try:
        claims = auth.exchange_code(request, code, str(payload.get("verifier", "")))
    except auth.AuthError as exc:
        return error(exc.status_code, exc.code, exc.message)
    conn = get_db()
    try:
        user = auth.upsert_user(conn, claims)
    finally:
        conn.close()
    response = RedirectResponse("/?auth=success", status_code=302)
    response.set_cookie(auth.SESSION_COOKIE, auth.make_session_cookie(user["id"]),
                        **auth.cookie_kwargs(request, auth.SESSION_MAX_AGE))
    response.delete_cookie(auth.OAUTH_COOKIE, path="/")
    return response


@app.post("/auth/logout")
async def auth_logout(request: Request):
    response = JSONResponse({"ok": True, "authenticated": False})
    response.delete_cookie(auth.SESSION_COOKIE, path="/",
                           httponly=True, samesite="lax",
                           secure=auth.app_base_url(request).startswith("https://"))
    return response


@app.get("/auth/me/orders")
async def my_orders(request: Request):
    user = current_user(request)
    if user is None:
        return error(401, "unauthorized",
                     "Login required — התחברות נדרשת להזמנות שלי")
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC",
            (user["id"],)).fetchall()
    finally:
        conn.close()
    orders = []
    for row in rows:
        data = dict(row)
        data["items"] = json.loads(data.pop("items_json"))
        orders.append(data)
    return {"count": len(orders), "orders": orders}


@app.get("/region")
async def region(request: Request) -> dict:
    """מדינת המשתמש: כותרות CDN קודם, אחרת lookup לפי IP למדינה בלבד,
    אחרת Accept-Language, אחרת ישראל. ה-IP לא נשמר, לא נרשם ולא מוחזר."""
    code, source = detect_country(request.headers)
    if source in ("default", "accept_language"):
        host = request.client.host if request.client else None
        ip = client_ip(request.headers, host)
        ip_code = await asyncio.to_thread(lookup_country_by_ip, ip)
        if ip_code and ip_code in COUNTRIES:
            return region_info(ip_code, "ip")
        if ip_code:
            return region_info("IL", "ip_unsupported")
    return region_info(code, source)


def resolve_country(country: str = "", region_param: str = "") -> str | None:
    """מדינה מהפרמטר אם תקינה ונתמכת, אחרת None (שגיאת קלט)."""
    raw = country or region_param
    if not raw:
        return "IL"
    code = valid_country_code(raw)
    return code if code in COUNTRIES else None


def enrich(product: dict, code: str) -> dict:
    zone = COUNTRIES[code]
    item = dict(product)
    item["price"] = convert(product["price_ils"], code)
    item["old_price"] = convert(product["old_price_ils"], code)
    item["currency"] = zone["currency"]
    item["currency_symbol"] = zone["symbol"]
    item["country"] = code
    item["delivery_text"] = f"{zone['delivery']} ימי עסקים ל{zone['name_he']}"
    item["free_shipping"] = product["price_ils"] >= zone["free_from_ils"]
    item["shipping"] = {
        "cost_ils": zone["shipping_ils"],
        "cost": convert(zone["shipping_ils"], code),
        "free_from_ils": zone["free_from_ils"],
        "free_from": convert(zone["free_from_ils"], code),
        "delivery_days": zone["delivery"],
        "delivery_text": item["delivery_text"],
    }
    return item


@app.get("/products")
async def list_products(category: str = "", supplier: str = "",
                        search: str = "", country: str = "",
                        region: str = ""):
    items = PRODUCTS
    if category:
        items = [p for p in items if p["category"] == category]
    if supplier:
        items = [p for p in items if p["supplier"].lower() == supplier.lower()]
    if search:
        needle = search.strip().lower()
        items = [p for p in items
                 if needle in p["name"].lower()
                 or needle in p["search_term"].lower()
                 or needle in p["category_name"].lower()]
    code = resolve_country(country, region)
    if code is None:
        return error(400, "invalid_country",
                     "מדינת היעד אינה באזורי השילוח של NEY")
    return {
        "count": len(items),
        "region": region_info(code),
        "products": [enrich(p, code) for p in items],
        "categories": CATEGORIES,
        "suppliers": list(SUPPLIERS.values()),
        "note": "מחירי דוגמה עד חיבור חי לספקים (Amazon/AliExpress/Temu).",
    }


@app.get("/products/{product_id}")
async def get_product(product_id: int, country: str = "", region: str = ""):
    product = PRODUCT_BY_ID.get(product_id)
    if product is None:
        return error(404, "product_not_found", "המוצר לא נמצא")
    code = resolve_country(country, region)
    if code is None:
        return error(400, "invalid_country",
                     "מדינת היעד אינה באזורי השילוח של NEY")
    return enrich(product, code)


class OrderItem(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=20)


class OrderIn(BaseModel):
    customer_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=9, max_length=20)
    email: str = ""
    city: str = Field(min_length=2, max_length=80)
    address: str = Field(min_length=4, max_length=200)
    notes: str = ""
    country: str = "IL"
    items: list[OrderItem] = Field(min_length=1)


@app.post("/orders", status_code=201)
async def create_order(order: OrderIn, request: Request):
    code = resolve_country(order.country)
    if code is None:
        return error(400, "invalid_country",
                     "מדינת היעד אינה באזורי השילוח של NEY")
    zone = COUNTRIES[code]
    lines = []
    subtotal = 0
    for item in order.items:
        product = PRODUCT_BY_ID.get(item.product_id)
        if product is None:
            return error(400, "unknown_product",
                         f"מוצר {item.product_id} לא קיים בקטלוג")
        line_total = product["price_ils"] * item.quantity
        subtotal += line_total
        lines.append({
            "product_id": product["id"],
            "name": product["name"],
            "supplier": product["supplier"],
            "unit_price_ils": product["price_ils"],
            "quantity": item.quantity,
            "line_total_ils": line_total,
        })
    shipping = shipping_for(code, subtotal)
    total = subtotal + shipping
    user = current_user(request)
    order_id = "NEY-" + secrets.token_hex(3).upper()
    created_at = datetime.now(timezone.utc).isoformat()
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO orders (id, created_at, customer_name, phone, email,"
            " city, address, notes, items_json, subtotal_ils, shipping_ils,"
            " total_ils, status, country, currency, user_id)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'new', ?, ?, ?)",
            (order_id, created_at, order.customer_name.strip(),
             order.phone.strip(), order.email.strip(), order.city.strip(),
             order.address.strip(), order.notes.strip(),
             json.dumps(lines, ensure_ascii=False), subtotal, shipping, total,
             code, zone["currency"], user["id"] if user else None),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "order_id": order_id,
        "status": "new",
        "items": lines,
        "subtotal_ils": subtotal,
        "shipping_ils": shipping,
        "total_ils": total,
        "country": code,
        "country_name_he": zone["name_he"],
        "currency": zone["currency"],
        "currency_symbol": zone["symbol"],
        "subtotal": convert(subtotal, code),
        "shipping": convert(shipping, code),
        "total": convert(total, code),
        "user_id": user["id"] if user else None,
        "message": "ההזמנה התקבלה. ניצור קשר לאישור ותשלום לפני ההזמנה מהספק.",
    }


@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM orders WHERE id = ?",
                           (order_id.upper(),)).fetchone()
    finally:
        conn.close()
    if row is None:
        return error(404, "order_not_found", "ההזמנה לא נמצאה")
    data = dict(row)
    data["items"] = json.loads(data.pop("items_json"))
    return data
