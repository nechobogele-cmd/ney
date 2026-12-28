"""אזורי שילוח, מטבעות וזיהוי מדינה מאובטח עבור NEY.

זיהוי מדינה: רק מכותרות CDN (CF-IPCountry / X-Vercel-IP-Country)
עם fallback ל-Accept-Language. לא שומרים IP, לא עוקבים, לא מיקום
מדויק — רק קוד מדינה בן 2 אותיות שעובר אימות קפדני.

שערי ההמרה קבועים ומתועדים כהערכה בלבד (בסיס: שקל), עד חיבור
לשערי מטבע חיים. המחיר הסופי מאושר מול הלקוח לפני חיוב.
"""
import re

# code: name_he, name_en, currency, symbol, rate_from_ils (הערכה),
# shipping_ils, free_from_ils, delivery (ימי עסקים משוערים), language
COUNTRIES = {
    "IL": {"name_he": "ישראל", "name_en": "Israel", "currency": "ILS",
           "symbol": "₪", "rate_from_ils": 1, "shipping_ils": 39,
           "free_from_ils": 500, "delivery": "5–21", "language": "he"},
    "ET": {"name_he": "אתיופיה", "name_en": "Ethiopia", "currency": "ETB",
           "symbol": "Br", "rate_from_ils": 47, "shipping_ils": 149,
           "free_from_ils": 1500, "delivery": "10–25", "language": "am"},
    "KE": {"name_he": "קניה", "name_en": "Kenya", "currency": "KES",
           "symbol": "KSh", "rate_from_ils": 39, "shipping_ils": 149,
           "free_from_ils": 1500, "delivery": "10–24", "language": "en"},
    "NG": {"name_he": "ניגריה", "name_en": "Nigeria", "currency": "NGN",
           "symbol": "₦", "rate_from_ils": 470, "shipping_ils": 179,
           "free_from_ils": 1800, "delivery": "12–28", "language": "en"},
    "GH": {"name_he": "גאנה", "name_en": "Ghana", "currency": "GHS",
           "symbol": "GH₵", "rate_from_ils": 3.6, "shipping_ils": 169,
           "free_from_ils": 1700, "delivery": "12–26", "language": "en"},
    "ZA": {"name_he": "דרום אפריקה", "name_en": "South Africa",
           "currency": "ZAR", "symbol": "R", "rate_from_ils": 5.5,
           "shipping_ils": 159, "free_from_ils": 1600,
           "delivery": "10–22", "language": "en"},
    "EG": {"name_he": "מצרים", "name_en": "Egypt", "currency": "EGP",
           "symbol": "E£", "rate_from_ils": 14.5, "shipping_ils": 99,
           "free_from_ils": 1200, "delivery": "8–20", "language": "ar"},
    "MA": {"name_he": "מרוקו", "name_en": "Morocco", "currency": "MAD",
           "symbol": "د.م.", "rate_from_ils": 3.0, "shipping_ils": 129,
           "free_from_ils": 1400, "delivery": "9–21", "language": "ar"},
    "TZ": {"name_he": "טנזניה", "name_en": "Tanzania", "currency": "TZS",
           "symbol": "TSh", "rate_from_ils": 790, "shipping_ils": 159,
           "free_from_ils": 1600, "delivery": "12–26", "language": "en"},
    "UG": {"name_he": "אוגנדה", "name_en": "Uganda", "currency": "UGX",
           "symbol": "USh", "rate_from_ils": 1120, "shipping_ils": 169,
           "free_from_ils": 1700, "delivery": "12–27", "language": "en"},
    "RW": {"name_he": "רואנדה", "name_en": "Rwanda", "currency": "RWF",
           "symbol": "FRw", "rate_from_ils": 440, "shipping_ils": 169,
           "free_from_ils": 1700, "delivery": "12–27", "language": "en"},
}

DEFAULT_COUNTRY = "IL"
_CODE_RE = re.compile(r"^[A-Z]{2}$")
# קודים מיוחדים של CDN שאינם מדינה
_IGNORED_CODES = {"XX", "T1", "A1", "A2", "O1", "EU", "AP"}


def valid_country_code(value: str | None) -> str | None:
    """מחזיר קוד מדינה תקין (2 אותיות לטיניות) או None. מונע הזרקה."""
    if not value:
        return None
    code = value.strip().upper()
    if not _CODE_RE.match(code) or code in _IGNORED_CODES:
        return None
    return code


def _from_accept_language(header: str | None) -> str | None:
    if not header:
        return None
    for part in header.split(",")[:5]:
        tag = part.split(";")[0].strip()
        pieces = tag.split("-")
        if len(pieces) >= 2:
            code = valid_country_code(pieces[-1])
            if code:
                return code
    return None


def detect_country(headers) -> tuple[str, str]:
    """מזהה מדינה מכותרות CDN בלבד. מחזיר (קוד מדינה נתמך, מקור).

    מדינה שזוהתה אך אינה באזורי השילוח נופלת לברירת המחדל ישראל,
    והמקור מציין זאת. בלי שמירת IP או כל מידע מזהה.
    """
    for name in ("cf-ipcountry", "x-vercel-ip-country"):
        code = valid_country_code(headers.get(name))
        if code:
            if code in COUNTRIES:
                return code, "cdn"
            return DEFAULT_COUNTRY, "cdn_unsupported"
    code = _from_accept_language(headers.get("accept-language"))
    if code and code in COUNTRIES:
        return code, "accept_language"
    return DEFAULT_COUNTRY, "default"


def region_info(code: str, source: str = "manual") -> dict:
    zone = COUNTRIES[code]
    return {
        "country": code,
        "country_name_he": zone["name_he"],
        "country_name_en": zone["name_en"],
        "shipping_region": "israel" if code == "IL" else "africa",
        "currency": zone["currency"],
        "currency_symbol": zone["symbol"],
        "rate_from_ils": zone["rate_from_ils"],
        "rate_note": "שער המרה משוער בלבד; המחיר הסופי מאושר לפני חיוב.",
        "language": zone["language"],
        "shipping_ils": zone["shipping_ils"],
        "shipping": convert(zone["shipping_ils"], code),
        "free_shipping_from_ils": zone["free_from_ils"],
        "free_shipping_from": convert(zone["free_from_ils"], code),
        "delivery_days": zone["delivery"],
        "delivery_text": f"{zone['delivery']} ימי עסקים ל{zone['name_he']}",
        "source": source,
        "supported_countries": [
            {"code": c, "name_he": z["name_he"], "name_en": z["name_en"],
             "currency": z["currency"]}
            for c, z in COUNTRIES.items()
        ],
    }


def convert(amount_ils: float, code: str) -> float:
    rate = COUNTRIES[code]["rate_from_ils"]
    value = amount_ils * rate
    return round(value) if rate >= 3 else round(value, 2)


def shipping_for(code: str, subtotal_ils: float) -> int:
    zone = COUNTRIES[code]
    return 0 if subtotal_ils >= zone["free_from_ils"] else zone["shipping_ils"]


# --- זיהוי מדינה לפי IP (מאובטח) ---
# ה-IP נקרא רק כדי לגזור מדינה: לא נשמר, לא נרשם בלוגים/DB,
# לא מוחזר בתשובה. Lookup חיצוני מחזיר מדינה בלבד, timeout קצר.
import ipaddress
import json
import os
import urllib.request

_IP_LOOKUP_URL = "https://api.country.is/{ip}"


def client_ip(headers, fallback_host: str | None) -> str | None:
    """IP לקוח מכותרות proxy/CDN או מהחיבור, עם אימות מלא.

    מחזיר רק IP ציבורי תקין; פרטי/שמור/פגום -> None.
    """
    candidates = []
    forwarded = headers.get("x-forwarded-for", "")
    if forwarded:
        candidates.append(forwarded.split(",")[0].strip())
    for name in ("cf-connecting-ip", "x-real-ip"):
        if headers.get(name):
            candidates.append(headers.get(name).strip())
    if fallback_host:
        candidates.append(fallback_host)
    for raw in candidates:
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError:
            continue
        if ip.is_global:
            return str(ip)
    return None


def lookup_country_by_ip(ip: str | None) -> str | None:
    """מדינה מ-IP דרך שירות חיצוני. ה-IP לא נשמר ולא נרשם כאן."""
    if not ip or os.getenv("NEY_IP_LOOKUP", "").strip().lower() == "off":
        return None
    url = os.getenv("NEY_IP_LOOKUP_URL", _IP_LOOKUP_URL).strip()
    if "{ip}" not in url or not url.startswith("https://"):
        return None
    try:
        req = urllib.request.Request(
            url.format(ip=ip),
            headers={"User-Agent": "NEY-store/1.0", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=2) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read(4096).decode("utf-8", "replace"))
    except Exception:
        return None
    if isinstance(data, dict):
        return valid_country_code(str(data.get("country", "")))
    return None
