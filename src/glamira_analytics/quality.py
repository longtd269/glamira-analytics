import pandas as pd
import ipaddress
import re

NULL_FIELDS = ["product_id", "order_id", "ip", "cart_products", "current_url",
               "referrer_url", "viewing_product_id", "email_address"]

PRICE_STANDARD = re.compile(r"^\d+[.,]\d{2}$")  # "1648,00" hoặc "127.00"

def is_missing(s: pd.Series) -> pd.Series:
    """Missing = field không tồn tại (NaN), None, hoặc chuỗi rỗng."""
    return s.isna() | s.astype(str).str.strip().eq("")

def null_rates(df: pd.DataFrame) -> pd.Series:
    """Tỷ lệ missing của từng cột, giảm dần."""
    return pd.Series({c: is_missing(df[c]).mean() for c in df.columns}).sort_values(ascending=False)

def check_duplicates(df: pd.DataFrame) -> dict:
    return {
        "dup_event_id": int(df["_id"].astype(str).duplicated().sum()),
        "dup_ip_timestamp": int(df.duplicated(subset=["ip", "time_stamp"]).sum()),
    }

def check_dates(df: pd.DataFrame, now: pd.Timestamp | None = None) -> dict:
    ts = pd.to_datetime(df["time_stamp"], unit="s", utc=True, errors="coerce")
    now = now or pd.Timestamp.now(tz="UTC")
    return {
        "min": ts.min(),
        "max": ts.max(),
        "future": int((ts > now).sum()),
        "unparsable": int(ts.isna().sum()),
    }

def parse_price(raw) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip()
    m = re.fullmatch(r"(.*)[.,](\d{2})", s)
    if m:
        s = re.sub(r"[.,\s']", "", m.group(1)) + "." + m.group(2)
    else:
        s = re.sub(r"[.,\s']", "", s)
    try:
        return float(s)
    except ValueError:
        return None

def cart_lines(df: pd.DataFrame) -> pd.DataFrame: 
    """Mỗi sản phẩm trong giỏ của checkout_success thành 1 dòng."""  
    co = df[df["collection"] == "checkout_success"]
    rows = []

    for order_id, cart in zip(co["order_id"], co["cart_products"]):
        for item in cart if isinstance(cart, list) else []:
            rows.append({
                "order_id": order_id,
                "price_raw": item.get("price"),
                "price": parse_price(item.get("price")),
                "amount": pd.to_numeric(item.get("amount"), errors="coerce"),
                "currency": item.get("currency"),
            })
    lines = pd.DataFrame(rows, columns=["order_id", "price_raw", "price", "amount", "currency"])
    lines["line_total"] = lines["price"] * lines["amount"]
    return lines

def check_revenue(df: pd.DataFrame, large: float = 50_000) -> dict:
    co = df[df["collection"] == "checkout_success"]
    lines = cart_lines(df)
    unusual = lines.loc[~lines["price_raw"].astype(str).str.fullmatch(PRICE_STANDARD), "price_raw"]
    return {
        "orders": len(co),
        "dup_order_id": int(co["order_id"].duplicated().sum()),
        "lines": len(lines),
        "unparsable_price": int(lines["price"].isna().sum()),
        "unusual_price_format": unusual.astype(str).unique().tolist()[:10],
        "zero_price": int((lines["price"] == 0).sum()),
        "negative": int((lines["line_total"] < 0).sum()),
        f"line_total_gt_{large:,.0f}": int((lines["line_total"] > large).sum()),
    }       

def check_currencies(df: pd.DataFrame) -> pd.Series:
    cur = cart_lines(df)["currency"]
    if "currency" in df.columns:
        cur = pd.concat([cur, df["currency"].dropna()])

    return cur.fillna("<null>").replace("", "<empty>").value_counts()   

def ip_kind(value) -> str:
    try:
        ip = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return "invalid"
    return f"ipv{ip.version}" if ip.is_global else "private/reserved"

def check_ip(df: pd.DataFrame) -> dict:
    kinds = df.loc[~df["ip"].isna(), "ip"].map(ip_kind).value_counts()
    return {"non_null_pct": f"{df['ip'].notna().mean():.2%}", **kinds.to_dict()}

def build_report(df: pd.DataFrame, sample_name: str) -> str:
    n = len(df)
    rates = null_rates(df)
    high = rates[rates > 0.5]
    dup = check_duplicates(df)
    dates = check_dates(df)
    rev = check_revenue(df)
    cur = check_currencies(df)
    ip = check_ip(df)
    large_key = next(k for k in rev if k.startswith("line_total_gt"))
    not_public = ip.get("private/reserved", 0) + ip.get("invalid", 0)

    rows = [
        ("Columns with NULL > 50%", f"{len(high)}/{len(rates)}", "No — field theo loại event"),
        ("Duplicate event ids (`_id`)", f"{dup['dup_event_id']} ({dup['dup_event_id'] / n:.2%})",
         "Yes" if dup["dup_event_id"] else "No"),
        ("Duplicate (ip, time_stamp)", f"{dup['dup_ip_timestamp']} ({dup['dup_ip_timestamp'] / n:.2%})",
         "Investigate" if dup["dup_ip_timestamp"] else "No"),
        ("Date range (UTC)", f"{dates['min']:%Y-%m-%d} → {dates['max']:%Y-%m-%d}", "No"),
        ("Future dates", f"{dates['future']} rows", "Yes" if dates["future"] else "No"),
        ("checkout_success orders / cart lines", f"{rev['orders']} / {rev['lines']}", "No"),
        ("Duplicate order_id", f"{rev['dup_order_id']}", "Yes" if rev["dup_order_id"] else "No"),
        ("Unparsable price", f"{rev['unparsable_price']} lines", "Yes" if rev["unparsable_price"] else "No"),
        ("Non-standard price format", f"{len(rev['unusual_price_format'])}+ values",
         "Yes — locale-aware parsing" if rev["unusual_price_format"] else "No"),
        ("Zero price lines", f"{rev['zero_price']} / {rev['lines']}", "Investigate" if rev["zero_price"] else "No"),
        ("Negative revenue", f"{rev['negative']} lines", "Yes" if rev["negative"] else "No"),
        ("Line total > 50,000 (local currency)", f"{rev[large_key]} lines", "Investigate" if rev[large_key] else "No"),
        ("Currencies", f"{len(cur)} distinct: {', '.join(cur.index[:8])}…", "Yes — need FX conversion (Project 07)"),
        ("NULL ip rate", f"{1 - df['ip'].notna().mean():.2%}", "No"),
        ("IP not public / invalid", f"{not_public} rows (IPv6: {ip.get('ipv6', 0)})",
         "Minor — skip khi geolocate" if not_public else "No"),
    ]

    lines = [f"# Data Quality Report — Sample ({n:,} rows)", "",
             f"Sample: `{sample_name}`", "", "## Summary", "",
             "| Check | Result | Action Needed |", "|-------|--------|---------------|"]
    lines += [f"| {c} | {r} | {a} |" for c, r, a in rows]
    lines += ["", "## Key Findings", "", "- ...", "",
              "## Risks for Full Dataset (41M rows)", "", "- ...", "",
              "## Appendix — Non-standard price formats", "",
              ", ".join(f"`{p}`" for p in rev["unusual_price_format"]) or "-", "",
              "## Appendix — Currencies", "", cur.rename("count").to_markdown(), ""]
    return "\n".join(lines)