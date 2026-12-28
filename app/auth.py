"""התחברות עם Google (OAuth 2.0 / OpenID Connect) + session cookie חתום.

בלי ספריות נוספות: urllib מהספרייה הסטנדרטית להחלפת code ולאימות
id_token מול endpoint ה-tokeninfo של Google (אימות חתימה בצד Google),
ו-HMAC-SHA256 לחתימת cookie ה-session ו-cookie ה-state/PKCE.

קונפיגורציה מ-env בלבד (אין סודות בקוד):
  GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, SESSION_SECRET, APP_BASE_URL
אם אין credentials — ההתחברות מושבתת בצורה נקייה והחנות ממשיכה לעבוד.
כתובת ההפניה (redirect URI) שצריך לאשר ב-Google Cloud:
  https://ney-u6cn.onrender.com/auth/google/callback
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

SESSION_COOKIE = "ney_session"
OAUTH_COOKIE = "ney_oauth"
SESSION_MAX_AGE = 30 * 24 * 3600  # 30 יום
OAUTH_MAX_AGE = 600  # 10 דקות להשלמת ההתחברות

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}

# אם SESSION_SECRET לא הוגדר — מפתח זמני לתהליך (sessions יתאפסו ב-restart).
_EPHEMERAL_SECRET = secrets.token_bytes(32)


class AuthError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 401):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def google_client_id() -> str:
    return os.getenv("GOOGLE_CLIENT_ID", "").strip()


def google_client_secret() -> str:
    return os.getenv("GOOGLE_CLIENT_SECRET", "").strip()


def google_enabled() -> bool:
    return bool(google_client_id() and google_client_secret())


def _secret() -> bytes:
    configured = os.getenv("SESSION_SECRET", "").strip()
    return configured.encode() if configured else _EPHEMERAL_SECRET


def app_base_url(request) -> str:
    configured = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    if configured:
        return configured
    return str(request.base_url).rstrip("/")


def redirect_uri(request) -> str:
    return f"{app_base_url(request)}/auth/google/callback"


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_payload(payload: dict) -> str:
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(_secret(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64encode(signature)}"


def unsign_payload(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    body, _, signature = token.partition(".")
    expected = hmac.new(_secret(), body.encode(), hashlib.sha256).digest()
    try:
        provided = _b64decode(signature)
        payload = json.loads(_b64decode(body))
    except Exception:
        return None
    if not hmac.compare_digest(expected, provided):
        return None
    if not isinstance(payload, dict) or payload.get("exp", 0) < time.time():
        return None
    return payload


def make_session_cookie(user_id: int) -> str:
    return sign_payload({"uid": user_id, "exp": int(time.time()) + SESSION_MAX_AGE})


def cookie_kwargs(request, max_age: int) -> dict:
    return {
        "max_age": max_age,
        "httponly": True,
        "samesite": "lax",
        "secure": app_base_url(request).startswith("https://"),
        "path": "/",
    }


def build_login_redirect(request) -> tuple[str, str]:
    """מחזיר (כתובת Google, ערך cookie state+PKCE חתום)."""
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = _b64encode(hashlib.sha256(verifier.encode()).digest())
    params = {
        "client_id": google_client_id(),
        "redirect_uri": redirect_uri(request),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    cookie = sign_payload({"state": state, "verifier": verifier,
                           "exp": int(time.time()) + OAUTH_MAX_AGE})
    return f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}", cookie


def _http_json(url: str, data: dict | None = None) -> tuple[int, dict]:
    """POST form / GET JSON מול Google בלבד, עם timeout."""
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode() or "{}")
        except Exception:
            return exc.code, {}
    except Exception:
        return 0, {}


def exchange_code(request, code: str, verifier: str) -> dict:
    """מחליף authorization code ב-tokens ומאמת את ה-id_token מול Google."""
    status, tokens = _http_json(GOOGLE_TOKEN_URL, {
        "code": code,
        "client_id": google_client_id(),
        "client_secret": google_client_secret(),
        "redirect_uri": redirect_uri(request),
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    })
    if status != 200:
        raise AuthError("google_auth_failed", "Google token exchange failed")
    id_token = tokens.get("id_token")
    if not id_token:
        raise AuthError("google_auth_failed", "Google did not return id_token")
    info_url = GOOGLE_TOKENINFO_URL + "?" + urllib.parse.urlencode(
        {"id_token": id_token})
    status, claims = _http_json(info_url)
    if status != 200:
        raise AuthError("google_auth_failed",
                        "Google id_token verification failed")
    try:
        exp_ok = int(claims.get("exp", 0)) >= time.time()
    except (TypeError, ValueError):
        exp_ok = False
    if claims.get("aud") != google_client_id() \
            or claims.get("iss") not in GOOGLE_ISSUERS \
            or not claims.get("sub") or not exp_ok:
        raise AuthError("google_auth_failed",
                        "Google id_token claims are invalid")
    return claims


def ensure_users_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            google_sub TEXT NOT NULL UNIQUE,
            email TEXT DEFAULT '',
            name TEXT DEFAULT '',
            picture TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            last_login_at TEXT NOT NULL
        )
        """
    )


def upsert_user(conn: sqlite3.Connection, claims: dict) -> dict:
    ensure_users_table(conn)
    now = datetime.now(timezone.utc).isoformat()
    email = (claims.get("email") or "")[:200]
    name = (claims.get("name") or "")[:200]
    picture = (claims.get("picture") or "")[:500]
    conn.execute(
        """
        INSERT INTO users (google_sub, email, name, picture, created_at, last_login_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(google_sub) DO UPDATE SET
            email = excluded.email, name = excluded.name,
            picture = excluded.picture, last_login_at = excluded.last_login_at
        """,
        (claims["sub"], email, name, picture, now, now),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE google_sub = ?",
                       (claims["sub"],)).fetchone()
    return dict(row)


def user_by_id(conn: sqlite3.Connection, user_id: int) -> dict | None:
    ensure_users_table(conn)
    row = conn.execute("SELECT * FROM users WHERE id = ?",
                       (user_id,)).fetchone()
    return dict(row) if row else None


def public_user(user: dict | None) -> dict | None:
    if not user:
        return None
    return {"id": user["id"], "email": user.get("email", ""),
            "name": user.get("name", ""), "picture": user.get("picture", "")}
