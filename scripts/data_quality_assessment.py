"""Data quality assessment trên sample.

    uv run python scripts/data_quality_assessment.py
    uv run python scripts/data_quality_assessment.py --sample data/sample/head_10k.jsonl
"""
import argparse
from pathlib import Path

from glamira_analytics.io import load_sample
from glamira_analytics.quality import (check_currencies, check_dates, check_duplicates,
                                       check_ip, check_revenue, null_rates, build_report)

def main() -> None:
    parser = argparse.ArgumentParser(description="Data quality checks")
    parser.add_argument("--sample", type=Path, default=Path("data/sample/sample.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("reports/data_quality_report.md"))
    args = parser.parse_args()

    df = load_sample(args.sample)
    n = len(df)

    print("1. NULL > 50%")
    rates = null_rates(df)
    high = rates[rates > 0.5]
    print(f"   {len(high)}/{len(rates)} columns: {', '.join(high.index)}")

    print("2. Duplicates")
    for k, v in check_duplicates(df).items():
        print(f"   {k}: {v:,} ({v / n:.2%})")

    print("3. Date range")
    for k, v in check_dates(df).items():
        print(f"   {k}: {v}")    

    print("4. Revenue (checkout_success)")
    for k, v in check_revenue(df).items():
        print(f"   {k}: {v}")

    print("5. Currencies")
    print(check_currencies(df).to_string())

    print("6. IP")
    for k, v in check_ip(df).items():
        print(f"   {k}: {v}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(build_report(df, args.sample.name), encoding="utf-8")        
    print(f"\nReport → {args.out}")
    
if __name__ == "__main__":
    main()
