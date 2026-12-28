import os
import tempfile

os.environ["NEY_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test-ney.db")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "NEY", "version": "1.0.0"}


def test_homepage():
    res = client.get("/")
    assert res.status_code == 200
    assert "NEY" in res.text
    assert "<style>" in res.text
    assert "החנות" in res.text
    assert "עגלת הקניות" in res.text


def test_products_catalog():
    res = client.get("/products")
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 18
    assert len(data["categories"]) == 8
    suppliers = {p["supplier"] for p in data["products"]}
    assert {"Amazon", "AliExpress", "Temu"} <= suppliers
    for p in data["products"]:
        assert p["price_ils"] > 0
        assert p["supplier_url"].startswith("https://")
        assert "לישראל" in p["delivery_text"]


def test_products_filters():
    watches = client.get("/products", params={"category": "watches"}).json()
    assert watches["count"] >= 3
    assert all(p["category"] == "watches" for p in watches["products"])

    amazon = client.get("/products", params={"supplier": "Amazon"}).json()
    assert amazon["count"] >= 3
    assert all(p["supplier"] == "Amazon" for p in amazon["products"])

    search = client.get("/products", params={"search": "שעון"}).json()
    assert search["count"] >= 3


def test_product_detail_and_404():
    res = client.get("/products/1")
    assert res.status_code == 200
    assert res.json()["id"] == 1

    missing = client.get("/products/9999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "product_not_found"


def test_order_flow_free_shipping():
    res = client.post("/orders", json={
        "customer_name": "ישראל ישראלי",
        "phone": "0501234567",
        "email": "israel@example.com",
        "city": "תל אביב",
        "address": "דיזנגוף 100, דירה 5",
        "items": [{"product_id": 9, "quantity": 1}],  # 1299 ₪
    })
    assert res.status_code == 201
    body = res.json()
    assert body["order_id"].startswith("NEY-")
    assert body["subtotal_ils"] == 1299
    assert body["shipping_ils"] == 0
    assert body["total_ils"] == 1299

    fetched = client.get(f"/orders/{body['order_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["customer_name"] == "ישראל ישראלי"
    assert fetched.json()["items"][0]["product_id"] == 9


def test_order_shipping_cost_and_unknown_product():
    res = client.post("/orders", json={
        "customer_name": "דנה כהן",
        "phone": "0521234567",
        "city": "חיפה",
        "address": "הרצל 10",
        "items": [{"product_id": 18, "quantity": 1}],  # 159 ₪
    })
    assert res.status_code == 201
    assert res.json()["shipping_ils"] == 39
    assert res.json()["total_ils"] == 198

    bad = client.post("/orders", json={
        "customer_name": "דנה כהן",
        "phone": "0521234567",
        "city": "חיפה",
        "address": "הרצל 10",
        "items": [{"product_id": 9999, "quantity": 1}],
    })
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "unknown_product"

    missing = client.get("/orders/NEY-NOPE99")
    assert missing.status_code == 404
