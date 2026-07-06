"""Transaction categorization: keyword rules (demo mode) + optional Gemini."""
import hashlib
import json
import re
import pandas as pd

CATEGORIES = [
    "Food Delivery", "Groceries", "Dining Out", "Transport", "Shopping",
    "Subscriptions", "Entertainment", "Bills & Utilities", "Rent",
    "Health", "Travel", "Transfers", "Income", "Investments", "Other",
]

# Merchant keyword -> category. Order matters (first match wins).
RULES = [
    (r"zomato|swiggy(?!.*instamart)|eatsure|dominos|domino's|magicpin", "Food Delivery"),
    (r"instamart|blinkit|zepto|bigbasket|jiomart|grofers|dmart|reliance fresh|more supermarket", "Groceries"),
    (r"mcdonald|kfc|burger king|starbucks|barista|cafe|caf\u00e9|restaurant|biryani|pizza hut|haldiram|chai point|third wave", "Dining Out"),
    (r"uber|\bola\b|rapido|irctc|redbus|metro|indianoil|\bhpcl\b|bharat petroleum|\bbpcl\b|fastag|petrol|fuel|shell\b", "Transport"),
    (r"netflix|\bhotstar\b|jiohotstar|prime video|amazon prime|spotify|youtube premium|sony ?liv|zee5|apple\.com|apple services|google one|icloud|gym|cult ?fit|cultfit", "Subscriptions"),
    (r"amazon(?! prime)|flipkart|myntra|ajio|meesho|nykaa|snapdeal|decathlon|croma|tata cliq|vijay sales", "Shopping"),
    (r"bookmyshow|paytm insider|pvr|inox|cinepolis|gaming|steam|playstation|xbox", "Entertainment"),
    (r"electricity|wbsedcl|bescom|mseb|tneb|broadband|jio(?!mart)|airtel|\bvi\b|vodafone|bsnl|recharge|dth|tata sky|gas cylinder|indane|lpg|water bill|postpaid", "Bills & Utilities"),
    (r"rent|nobroker|nestaway|zolo|stanza|landlord|housing society|maintenance", "Rent"),
    (r"pharmeasy|1mg|tata 1mg|netmeds|apollo|practo|hospital|clinic|diagnostic|medical|pharmacy|medplus", "Health"),
    (r"makemytrip|goibibo|yatra|cleartrip|oyo|airbnb|indigo|air india|vistara|spicejet|akasa|hotel|hostel|zostel", "Travel"),
    (r"zerodha|groww|upstox|kuvera|coin\b|mutual fund|\bsip\b|nps\b|ppf\b|etmoney|smallcase", "Investments"),
    (r"salary|stipend|interest credit|dividend|refund|cashback|reversal", "Income"),
    (r"upi.*(transfer|p2p)|imps|neft|rtgs|paid to [a-z]+ [a-z]+$|received from|transfer to|transfer from|self transfer", "Transfers"),
]

_COMPILED = [(re.compile(p, re.I), c) for p, c in RULES]


def categorize_rule(description: str, credit: float = 0.0) -> str:
    for rx, cat in _COMPILED:
        if rx.search(description):
            return cat
    return "Income" if credit > 0 else "Other"


def clean_merchant(description: str) -> str:
    """Extract a human-readable merchant from a raw narration."""
    d = re.sub(r"^(UPI|IMPS|NEFT|RTGS|POS|ATM|ACH|BIL)[/\- ]*", "", description, flags=re.I)
    d = re.sub(r"(Paid to|Received from|Payment to|Transfer to|Transfer from)\s+", "", d, flags=re.I)
    d = re.split(r"[/@]|--|UTR|Ref\b", d, flags=re.I)[0]
    d = re.sub(r"\b\d{6,}\b", "", d)
    d = re.sub(r"\s+", " ", d).strip(" -.").title()
    return d[:40] if d else "Unknown"


def apply_categories(df: pd.DataFrame, api_key: str | None = None,
                     cache: dict | None = None) -> pd.DataFrame:
    """Add merchant + category columns. Uses Gemini if key given, else rules."""
    out = df.copy()
    out["merchant"] = out["description"].map(clean_merchant)
    if api_key:
        out["category"] = _gemini_categorize(out, api_key, cache if cache is not None else {})
    else:
        out["category"] = [
            categorize_rule(d, c) for d, c in zip(out["description"], out["credit"])
        ]
    return out


# ------------------------------------------------------------------ Gemini --
def _gemini_categorize(df: pd.DataFrame, api_key: str, cache: dict) -> list[str]:
    import urllib.request

    results: dict[str, str] = {}
    todo = []
    for desc in df["description"].unique():
        h = hashlib.md5(desc.encode()).hexdigest()
        if h in cache:
            results[desc] = cache[h]
        else:
            todo.append(desc)

    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        prompt = (
            "Categorize each Indian bank/UPI transaction description into exactly one of: "
            + ", ".join(CATEGORIES)
            + ". Respond with ONLY a JSON object mapping each description to its category. "
              "No markdown, no explanation.\n\n" + json.dumps(batch)
        )
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={api_key}",
            data=body, headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                data = json.loads(r.read())
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            text = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.M).strip()
            mapping = json.loads(text)
            for desc in batch:
                cat = mapping.get(desc, "Other")
                cat = cat if cat in CATEGORIES else "Other"
                results[desc] = cat
                cache[hashlib.md5(desc.encode()).hexdigest()] = cat
        except Exception:
            for desc in batch:  # graceful fallback to rules
                results[desc] = categorize_rule(desc)
    return [results.get(d, "Other") for d in df["description"]]
