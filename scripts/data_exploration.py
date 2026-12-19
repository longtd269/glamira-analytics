""" Khám phá sample: shape, dtypes, event types, khoảng thời gian, số IP.

Ví dụ:
    uv run python scripts/data_exploration.py
    uv run python scripts/data_exploration.py --sample data/sample/sample.jsonl
"""
import argparse
from pathlib import Path
import pandas as pd

from glamira_analytics.io import load_sample

NULL_FIELDS = ["product_id", "order_id", "ip", "cart_products", "current_url",
               "referrer_url", "viewing_product_id", "email_address"]

def is_missing(s: pd.Series) -> pd.Series:
    """Missing = field không tồn tại (NaN), None, hoặc chuỗi rỗng."""
    return s.isna() | s.astype(str).str.strip().eq("")

def section(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")

def main() -> None:
    parser = argparse.ArgumentParser(description="Khám phá sample Glamira")
    parser.add_argument("--sample", type=Path, default=Path("data/sample/sample.jsonl"))
    args = parser.parse_args()

    pd.set_option("display.width", 200, "display.max_columns", 50, "display.max_colwidth", 60)
    df = load_sample(args.sample)

    section("1. Shape & dtypes")
    print(f"{df.shape[0]:,} rows x {df.shape[1]} cols")
    print(df.dtypes.to_string())

    section("2. head(5)")
    print(df.head(5).T.to_string())

    section("3. Event types (collection)")
    events = df["collection"].unique()
    print(f"{len(events)} event types:")
    for e in sorted(events):
        print(f"  - {e}")

    section("4. Rows per event type")
    counts = df["collection"].value_counts()
    print(pd.DataFrame({"rows": counts, "pct": (counts / len(df) * 100).round(2)}).to_string())

    section("5. Date range (time_stamp → UTC)")
    ts = pd.to_datetime(df["time_stamp"], unit="s", utc=True)
    print(f"min: {ts.min()}")
    print(f"max: {ts.max()}")
    print(f"span: {ts.max() - ts.min()}")

    section("6. Unique IPs")
    print(f"{df['ip'].nunique():,} unique ip in {len(df):,} rows")

    section("7. % NULL by event type")
    fields = [f for f in NULL_FIELDS if f in df.columns]

    null_pct = df[fields].apply(is_missing).groupby(df["collection"]).mean().mul(100).round(1)   
    null_pct.insert(0, "rows", counts)
    print(null_pct.sort_values("rows", ascending=False).to_string())

    section("8. Fields NEVER null")
    print(", ".join(c for c in df.columns if not is_missing(df[c]).any()))

    section("9. Fields present per event type (schema-on-read)")
    for event, sub in df.groupby("collection"):
        present = [c for c in df.columns if c != "collection" and not is_missing(sub[c]).all()]
        print(f"- {event} ({len(present)}): {', '.join(sorted(present))}")    

if __name__ == "__main__":
    main()
