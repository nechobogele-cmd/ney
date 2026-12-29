import os
import tempfile
from urllib.parse import parse_qs, urlparse

os.environ.setdefault(
    "NEY_DB_PATH", os.path.join(tempfile.mkdtemp(), "test-ney-auth.db"))

from fastapi.testclient import TestClient  # noqa: E402

from app import auth  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="https://ney-u6cn.onrender.com")

GOOGLE_ENV = {
    "GOOGLE_CLIENT_ID": "test-client.apps.googleusercontent.com",
    "GOOGLE_CLIENT_SECRET": "test-secret",
    "SESSION_SECRET": "test-session-secret",
    "APP_BASE_URL": "https://ney-u6cn.onrender.com",
}


def clear_google_env(monkeypatch):
    for key in GOOGLE_ENV:
        monkeypatch.delenv(key, raising=False)


def set_google_env(monkeypatch):
    for key, value in GOOGLE_ENV.items():
        monkeypatch.setenv(key, value)


def test_me_anonymous_and_login_disabled(monkeypatch):
    clear_google_env(monkeypatch)
    client.cookies.clear()
    res = client.get("/auth/me")
    assert res.status_code == 200
    assert res.json() == {"authenticated": False, "google_enabled": False,
                          "user": None}

    login = client.get("/auth/google/login", follow_redirects=False)
    assert login.status_code == 503
    assert login.json()["error"]["code"] == "google_not_enabled"
    assert "בקרוב" in login.json()["error"]["message"]

    orders = client.get("/auth/me/orders")
    assert orders.status_code == 401
    assert orders.json()["error"]["code"] == "unauthorized"


def test_forged_session_cookie_rejected(monkeypatch):
    set_google_env(monkeypatch)
    client.cookies.clear()
    client.cookies.set(auth.SESSION_COOKIE, "forged.payload")
    res = client.get("/auth/me")
    assert res.json()["authenticated"] is False
    assert res.json()["google_enabled"] is True
    assert client.get("/auth/me/orders").status_code == 401
    client.cookies.clear()


def test_google_flow_with_mock_and_my_orders(monkeypatch):
    set_google_env(monkeypatch)
    client.cookies.clear()

    login = client.get("/auth/google/login", follow_redirects=False)
    assert login.status_code == 302
    location = login.headers["location"]
    assert location.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    params = parse_qs(urlparse(location).query)
    assert params["client_id"] == [GOOGLE_ENV["GOOGLE_CLIENT_ID"]]
    assert params["redirect_uri"] == [
        "https://ney-u6cn.onrender.com/auth/google/callback"]
    assert params["code_challenge_method"] == ["S256"]
    assert params["code_challenge"][0]
    state = params["state"][0]
    assert auth.OAUTH_COOKIE in login.cookies

    # state שגוי נדחה
    bad = client.get("/auth/google/callback",
                     params={"code": "abc", "state": "wrong-state"},
                     follow_redirects=False)
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "google_auth_failed"

    claims = {"sub": "google-sub-123", "email": "nacho@example.com",
              "name": "Nacho Test", "picture": "https://example.com/p.jpg",
              "aud": GOOGLE_ENV["GOOGLE_CLIENT_ID"],
              "iss": "https://accounts.google.com", "exp": 9999999999}
    seen = {}

    def fake_exchange(request, code, verifier):
        seen["code"] = code
        seen["verifier"] = verifier
        return claims

    monkeypatch.setattr(auth, "exchange_code", fake_exchange)
    callback = client.get("/auth/google/callback",
                          params={"code": "auth-code", "state": state},
                          follow_redirects=False)
    assert callback.status_code == 302
    assert callback.headers["location"] == "/?auth=success"
    assert seen["code"] == "auth-code"
    assert seen["verifier"]
    assert auth.SESSION_COOKIE in callback.cookies

    me = client.get("/auth/me").json()
    assert me["authenticated"] is True
    assert me["google_enabled"] is True
    assert me["user"]["email"] == "nacho@example.com"
    assert me["user"]["name"] == "Nacho Test"
    assert me["user"]["picture"] == "https://example.com/p.jpg"

    order = client.post("/orders", json={
        "customer_name": "Nacho Test", "phone": "0501234567",
        "email": "nacho@example.com", "city": "תל אביב",
        "address": "דיזנגוף 100",
        "items": [{"product_id": 18, "quantity": 1}],
    })
    assert order.status_code == 201
    assert order.json()["user_id"] == me["user"]["id"]

    mine = client.get("/auth/me/orders").json()
    assert mine["count"] >= 1
    assert any(o["id"] == order.json()["order_id"] for o in mine["orders"])
    assert mine["orders"][0]["items"][0]["product_id"] == 18

    logout = client.post("/auth/logout")
    assert logout.status_code == 200
    assert client.get("/auth/me").json()["authenticated"] is False
    assert client.get("/auth/me/orders").status_code == 401
    client.cookies.clear()


def test_homepage_has_google_and_connected_sites():
    res = client.get("/")
    assert res.status_code == 200
    for text in ("התחברות עם Google", "האתרים המחוברים", "Amazon", "Temu",
                 "AliExpress", "Instagram", "TikTok", "YouTube", "Facebook",
                 "Telegram", "Threads", "+251 92 270 9756", "ההזמנות שלי",
                 "שתפו", "צפה אצל הספק"):
        assert text in res.text, text
    # המספר הישראלי הישן הושמד — נשאר רק האתיופי
    assert "055" + "9522534" not in res.text
    assert "972" + "559522534" not in res.text
    assert "+251 92 270 9756" in res.text
