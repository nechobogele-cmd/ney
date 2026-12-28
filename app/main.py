"""NEY — חנות דיגיטלית למוצרי יוקרה ללקוחות בישראל.

FastAPI + אתר סטטי בעמוד אחד. הזמנות נשמרות ב-SQLite מקומי.
אין סודות בקוד; קונפיגורציה מ-env בלבד (NEY_DB_PATH, PORT).
"""
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.catalog import CATEGORIES, PRODUCTS, PRODUCT_BY_ID, SUPPLIERS

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
FREE_SHIPPING_FROM = 500
SHIPPING_COST = 39

app = FastAPI(title="NEY — חנות יוקרה דיגיטלית", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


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
            status TEXT NOT NULL DEFAULT 'new'
        )
        """
    )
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
    return {"status": "ok", "service": "NEY", "version": "1.0.0"}


@app.get("/products")
async def list_products(category: str = "", supplier: str = "",
                        search: str = "") -> dict:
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
    return {
        "count": len(items),
        "products": items,
        "categories": CATEGORIES,
        "suppliers": list(SUPPLIERS.values()),
        "note": "מחירי דוגמה עד חיבור חי לספקים (Amazon/AliExpress/Temu).",
    }


@app.get("/products/{product_id}")
async def get_product(product_id: int):
    product = PRODUCT_BY_ID.get(product_id)
    if product is None:
        return error(404, "product_not_found", "המוצר לא נמצא")
    return product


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
    items: list[OrderItem] = Field(min_length=1)


@app.post("/orders", status_code=201)
async def create_order(order: OrderIn):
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
    shipping = 0 if subtotal >= FREE_SHIPPING_FROM else SHIPPING_COST
    total = subtotal + shipping
    order_id = "NEY-" + secrets.token_hex(3).upper()
    created_at = datetime.now(timezone.utc).isoformat()
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO orders (id, created_at, customer_name, phone, email,"
            " city, address, notes, items_json, subtotal_ils, shipping_ils,"
            " total_ils, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'new')",
            (order_id, created_at, order.customer_name.strip(),
             order.phone.strip(), order.email.strip(), order.city.strip(),
             order.address.strip(), order.notes.strip(),
             json.dumps(lines, ensure_ascii=False), subtotal, shipping, total),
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
