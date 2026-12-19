import pandas as pd

NULL_FIELDS = ["product_id", "order_id", "ip", "cart_products", "current_url",
               "referrer_url", "viewing_product_id", "email_address"]

def is_missing(s: pd.Series) -> pd.Series:
    """Missing = field không tồn tại (NaN), None, hoặc chuỗi rỗng."""
    return s.isna() | s.astype(str).str.strip().eq("")