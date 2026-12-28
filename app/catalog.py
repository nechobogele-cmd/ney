"""קטלוג דוגמה של NEY — מוצרי יוקרה מספקים ששולחים לישראל.

המחירים והמלאי כאן הם לדוגמה בלבד, עד לחיבור חי לחשבונות שותפים/API
של Amazon Associates, AliExpress Affiliate ו-Temu. לכל מוצר יש קישור
חיפוש אצל הספק כדי לראות את המוצר המקורי.
"""
from urllib.parse import quote_plus

SUPPLIERS = {
    "Amazon": {
        "name": "Amazon",
        "region": "ארה״ב / אירופה",
        "delivery": "7–14 ימי עסקים לישראל",
        "note": "משלוח בינלאומי עם מעקב, מכס מחושב מראש בחלק מהמוצרים.",
        "search_url": "https://www.amazon.com/s?k={q}",
    },
    "AliExpress": {
        "name": "AliExpress",
        "region": "סין / אסיה",
        "delivery": "10–21 ימי עסקים לישראל",
        "note": "מבחר עצום ומחירים נמוכים, משלוח עם מעקב ברוב החנויות.",
        "search_url": "https://www.aliexpress.com/wholesale?SearchText={q}",
    },
    "Temu": {
        "name": "Temu",
        "region": "סין / גלובלי",
        "delivery": "7–15 ימי עסקים לישראל",
        "note": "מבצעים תכופים ומשלוח מהיר יחסית לישראל.",
        "search_url": "https://www.temu.com/search_result.html?search_key={q}",
    },
    "Global Luxury": {
        "name": "Global Luxury",
        "region": "אירופה / דובאי",
        "delivery": "5–10 ימי עסקים לישראל",
        "note": "ספקי בוטיק למותגי יוקרה, אריזת מתנה ותעודת מקוריות.",
        "search_url": "https://www.google.com/search?q={q}+luxury+buy+ship+to+israel",
    },
}

CATEGORIES = [
    {"id": "watches", "name": "שעונים", "emoji": "⌚"},
    {"id": "bags", "name": "תיקים", "emoji": "👜"},
    {"id": "sunglasses", "name": "משקפי שמש", "emoji": "🕶️"},
    {"id": "jewelry", "name": "תכשיטים", "emoji": "💎"},
    {"id": "audio", "name": "אוזניות פרימיום", "emoji": "🎧"},
    {"id": "perfume", "name": "בשמים", "emoji": "🌸"},
    {"id": "shoes", "name": "נעליים", "emoji": "👟"},
    {"id": "home", "name": "בית יוקרתי", "emoji": "🏺"},
]

# id, name, english search term, category, supplier, price, old_price,
# rating, reviews, delivery_days, emoji, gradient, badge, description, specs
_RAW = [
    (1, "שעון זהב קלאסי 41 מ״מ", "luxury gold automatic watch 41mm", "watches", "Global Luxury", 2890, 3650, 4.9, 412, "5–10", "⌚", "linear-gradient(135deg,#3a2a05,#b8860b 55%,#f5d67b)", "רב מכר", "שעון אוטומטי בגימור זהב עם רצועת עור איטלקי, זכוכית ספיר עמידה בשריטות ואטימות למים עד 100 מטר.", ["מנגנון אוטומטי 24 אבני חן", "זכוכית ספיר", "אטימות 100 מטר", "אחריות בינלאומית שנתיים"]),
    (2, "שעון כרונוגרף שחור־זהב", "black gold chronograph luxury watch", "watches", "Amazon", 1749, 2299, 4.8, 268, "7–14", "⌚", "linear-gradient(135deg,#0b0b0f,#5c4a12 60%,#d4af37)", "מבצע", "כרונוגרף ספורט־אלגנטי עם לוח שחור, מחוגי זהב ורצועת פלדת אל־חלד מוברשת.", ["כרונוגרף עם סטופר", "פלדת אל־חלד 316L", "תאורת לילה", "קופסת מתנה יוקרתית"]),
    (3, "תיק עור איטלקי בעבודת יד", "italian handmade leather luxury handbag", "bags", "Global Luxury", 2190, 2790, 4.9, 189, "5–10", "👜", "linear-gradient(135deg,#2b1608,#8a5a2b 55%,#e3b778)", "חדש", "תיק כתף מעור מלא בעבודת יד איטלקית, אבזמי זהב ותא פנימי מרופד ללפטופ 14 אינץ׳.", ["עור מלא איטלקי", "אבזמי זהב 24K מצופה", "תא לפטופ מרופד", "שקית אבק כלולה"]),
    (4, "תיק גב פרימיום שחור", "premium black leather backpack luxury", "bags", "AliExpress", 649, 899, 4.7, 731, "10–21", "🎒", "linear-gradient(135deg,#101014,#3d3d4a 60%,#9a8a5a)", "", "תיק גב מעור טבעוני פרימיום עם כיס נגד גניבה, יציאת USB ותא מחשב נפרד.", ["עמיד במים", "כיס נגד גניבה", "יציאת USB", "תא מחשב 15.6 אינץ׳"]),
    (5, "משקפי שמש טייסים זהב", "gold aviator luxury sunglasses polarized", "sunglasses", "Amazon", 549, 790, 4.8, 503, "7–14", "🕶️", "linear-gradient(135deg,#1a1405,#a67c00 55%,#ffe08a)", "רב מכר", "מסגרת זהב קלה עם עדשות מקוטבות UV400 ומראה טייסים נצחי.", ["עדשות מקוטבות", "הגנת UV400", "מסגרת מתכת קלה", "נרתיק קשיח כלול"]),
    (6, "משקפי שמש אוברסייז שחורים", "oversized black luxury sunglasses women", "sunglasses", "Temu", 189, 320, 4.6, 912, "7–15", "🕶️", "linear-gradient(135deg,#050505,#2e2e38 60%,#6e5f33)", "מבצע", "משקפי אוברסייז בסגנון בתי האופנה, עדשות כהות ומסגרת אצטט איכותית.", ["מסגרת אצטט", "הגנת UV400", "עיצוב אוברסייז", "מטלית מיקרופייבר"]),
    (7, "שרשרת יהלום מעבדה 1 קראט", "1 carat lab diamond necklace gold", "jewelry", "Global Luxury", 3490, 4490, 5.0, 97, "5–10", "💎", "linear-gradient(135deg,#0d1026,#4a4a8a 55%,#cfd6ff)", "יוקרה", "תליון יהלום מעבדה 1 קראט בזהב לבן 14K עם תעודת מעבדה בינלאומית.", ["יהלום מעבדה 1.00ct", "זהב לבן 14K", "תעודת IGI", "קופסת מתנה עם תאורה"]),
    (8, "צמיד זהב קשיח מעוצב", "gold bangle bracelet luxury women", "jewelry", "AliExpress", 329, 499, 4.7, 640, "10–21", "✨", "linear-gradient(135deg,#241a02,#b8860b 55%,#f7dc8f)", "", "צמיד קשיח בציפוי זהב 18K עם חריטת גלים, סגירה מגנטית נסתרת.", ["ציפוי זהב 18K", "היפואלרגני", "סגירה מגנטית", "מידות 58–62 מ״מ"]),
    (9, "אוזניות ביטול רעשים פרימיום", "premium noise cancelling headphones luxury", "audio", "Amazon", 1299, 1699, 4.9, 1520, "7–14", "🎧", "linear-gradient(135deg,#0a0a12,#33335c 55%,#8f7bd8)", "רב מכר", "ביטול רעשים אדפטיבי, 40 שעות סוללה וצליל Hi-Res עם כריות עור רכות.", ["ביטול רעשים ANC", "40 שעות סוללה", "Hi-Res Audio", "בלוטות׳ 5.3"]),
    (10, "אוזניות אלחוטיות זהב־לבן", "gold white wireless earbuds premium", "audio", "Temu", 249, 399, 4.5, 2080, "7–15", "🎵", "linear-gradient(135deg,#171204,#8a6d1f 55%,#f3e2ae)", "מבצע", "אוזניות TWS בעיצוב זהב־לבן, ביטול רעשים לשיחות ומארז טעינה מהיר.", ["ביטול רעשי שיחה", "30 שעות עם המארז", "עמידות IPX5", "טעינה מהירה"]),
    (11, "בושם יוקרה צרפתי 100 מ״ל", "french luxury perfume 100ml oud vanilla", "perfume", "Global Luxury", 890, 1150, 4.9, 356, "5–10", "🌸", "linear-gradient(135deg,#20081c,#7a2a5e 55%,#e8a7c8)", "יוקרה", "בושם נישתי מצרפת: עוד, וניל וענבר. עמידות גבוהה ובקבוק קריסטל כבד.", ["100 מ״ל EDP", "תווי עוד ווניל", "עמידות 10+ שעות", "ייצור צרפתי"]),
    (12, "בושם גברי עץ ואמבר", "mens luxury perfume woody amber", "perfume", "Amazon", 459, 620, 4.7, 488, "7–14", "🪵", "linear-gradient(135deg,#140d05,#6b4a1f 55%,#c9a15e)", "", "ניחוח גברי עמוק של ארז, עור ואמבר, מתאים לערב ולעסקים.", ["100 מ״ל EDT", "תווי ארז ועור", "עמידות 8 שעות", "בקבוק זכוכית כהה"]),
    (13, "סניקרס עור לבנות פרימיום", "premium white leather sneakers luxury", "shoes", "Amazon", 799, 1050, 4.8, 664, "7–14", "👟", "linear-gradient(135deg,#15151c,#55556b 55%,#d9d9e6)", "חדש", "סניקרס מעור מלא עם סוליית גומי איטלקית ותפירה בעבודת יד.", ["עור מלא", "סוליה איטלקית", "מדרס אורטופדי", "מידות 40–46"]),
    (14, "נעלי עקב זהב לאירועים", "gold high heels luxury evening shoes", "shoes", "AliExpress", 379, 560, 4.6, 421, "10–21", "👠", "linear-gradient(135deg,#1c1202,#a67c00 55%,#ffe6a3)", "", "נעלי עקב 8 ס״מ בגימור זהב מטאלי עם רצועת קרסול עדינה.", ["עקב 8 ס״מ", "גימור מטאלי", "רצועת קרסול", "מידות 36–42"]),
    (15, "מנורת שולחן קריסטל זהב", "crystal gold table lamp luxury home", "home", "Temu", 299, 450, 4.7, 358, "7–15", "💡", "linear-gradient(135deg,#191104,#8a6d1f 55%,#f7e3a1)", "מבצע", "מנורת קריסטל עם בסיס זהב, שלושה מצבי אור חם ומגע להדלקה.", ["קריסטל K9", "3 מצבי אור", "מגע חכם", "USB-C"]),
    (16, "סט כוסות ויסקי קריסטל", "crystal whiskey glasses set luxury gift", "home", "Amazon", 349, 490, 4.8, 274, "7–14", "🥃", "linear-gradient(135deg,#0d0d14,#3f3f55 55%,#b9b9d0)", "", "שש כוסות קריסטל כבדות בחיתוך ידני, בקופסת עץ למתנה.", ["6 כוסות 300 מ״ל", "קריסטל ללא עופרת", "חיתוך ידני", "קופסת עץ"]),
    (17, "שעון חכם פרימיום טיטניום", "titanium premium smartwatch luxury", "watches", "Amazon", 1599, 1999, 4.8, 893, "7–14", "⌚", "linear-gradient(135deg,#0b0e14,#2c3e57 55%,#7fb0d8)", "חדש", "גוף טיטניום, מסך AMOLED, מעקב בריאות מתקדם וסוללה לשבועיים.", ["גוף טיטניום", "מסך AMOLED", "GPS מובנה", "סוללה 14 יום"]),
    (18, "תיק קלאץ׳ ערב נצנצים", "glitter evening clutch bag luxury", "bags", "Temu", 159, 260, 4.5, 517, "7–15", "👛", "linear-gradient(135deg,#1a0b1e,#6b2a7a 55%,#d8a7e8)", "מבצע", "קלאץ׳ ערב מנצנץ עם שרשרת זהב נשלפת, מתאים לחתונות ואירועים.", ["שרשרת נשלפת", "סגירת מגנט", "בטנת סאטן", "מתאים לטלפון גדול"]),
]

PRODUCTS = []
for (pid, name, term, cat, supplier, price, old, rating, reviews,
     delivery, emoji, gradient, badge, desc, specs) in _RAW:
    PRODUCTS.append({
        "id": pid,
        "name": name,
        "search_term": term,
        "category": cat,
        "category_name": next(c["name"] for c in CATEGORIES if c["id"] == cat),
        "supplier": supplier,
        "supplier_region": SUPPLIERS[supplier]["region"],
        "price_ils": price,
        "old_price_ils": old,
        "discount_percent": round((1 - price / old) * 100) if old else 0,
        "rating": rating,
        "reviews": reviews,
        "delivery_days": delivery,
        "delivery_text": f"{delivery} ימי עסקים לישראל",
        "emoji": emoji,
        "gradient": gradient,
        "image": f"/static/images/product-{pid}.jpg",
        "badge": badge,
        "description": desc,
        "specs": specs,
        "supplier_url": SUPPLIERS[supplier]["search_url"].format(q=quote_plus(term)),
        "free_shipping": price >= 500,
    })

PRODUCT_BY_ID = {p["id"]: p for p in PRODUCTS}
