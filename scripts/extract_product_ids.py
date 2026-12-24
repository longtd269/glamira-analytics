"""Gom các cặp (product_id, url) duy nhất từ summary để chuẩn bị crawl.

Ví dụ:
    uv run --env-file .env python scripts/extract_product_ids.py

Kết quả: collection `product_urls` (1 document / product_id, kèm danh sách URL) + CSV backup.
"""
import argparse
import csv
import logging
import os
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

log = logging.getLogger("extract")

JOBS = [
    # Theo khung: các event thao tác trực tiếp trên 1 sản phẩm
    (["view_product_detail", "select_product_option", "select_product_option_quality",
      "add_to_cart_action", "back_to_product_action", "view_all_recommend"],
     "product_id", "current_url"),
    # các event này có product_id = NULL, sản phẩm đang xem nằm ở viewing_product_id
    (["product_detail_recommendation_visible", "product_detail_recommendation_noticed",
      "product_detail_recommendation_clicked"],
     "viewing_product_id", "current_url"),
    # Theo khung: trang "xem tất cả gợi ý" → trang sản phẩm là referrer_url
    (["product_view_all_recommend_clicked"], "viewing_product_id", "referrer_url"),
]

def normalize_id(val) -> str | None:
    if val is None:
        return None

    s = str(val).strip()

    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]

    return s or None

def normalize_url(url) -> str | None:
    if not isinstance(url, str) or not url.startswith("http"):
        return None
    p = urlsplit(url.strip())
    return urlunsplit((p.scheme, p.netloc.lower(), p.path, "", ""))

def main() -> None:
    parser = argparse.ArgumentParser(description="Extract (product_id, url)")
    parser.add_argument("--uri", default=os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    parser.add_argument("--db", default="glamira")
    parser.add_argument("--export", type=Path, default=Path("data/exports/product_urls.csv"))
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        client = MongoClient(args.uri, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        db = client[args.db]
    except PyMongoError as e:
        raise RuntimeError(f"Không thể kết nối MongoDB: {e}") from e


    pairs: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    sources: dict[str, set] = defaultdict(set)

    for collections, id_field, url_field in JOBS:
        log.info("%s + %s from %s", id_field, url_field, collections)
        pipeline = [
            {"$match": {"collection": {"$in": collections},
                        id_field: {"$nin": [None, ""]}, url_field: {"$nin": [None, ""]}}},
            {"$group": {"_id": {"pid": f"${id_field}", "url": f"${url_field}", "c": "$collection"},
                        "n": {"$sum": 1}}},
        ]

        for row in db["summary"].aggregate(pipeline, allowDiskUse=True):
            pid, url = normalize_id(row["_id"]["pid"]), normalize_url(row["_id"]["url"])
            if pid and url:
                pairs[pid][url] += row["n"]
                sources[pid].add(row["_id"]["c"])


    # Ghi vào MongoDB:
    docs = []
    for pid, urls in pairs.items():
        ranked = sorted(urls.items(), key=lambda kv: -kv[1])
        docs.append({"product_id": pid,
                     "urls": [{"url": u, "seen": n} for u, n in ranked],
                     "total_seen": sum(urls.values()),
                     "sources": sorted(sources[pid])})    

    target = db["product_urls"]
    target.drop()
    for i in range(0, len(docs), 10_000):
        target.insert_many(docs[i:i + 10_000])
    target.create_index([("product_id", ASCENDING)], unique=True)      

    args.export.parent.mkdir(parents=True, exist_ok=True) 
    with open(args.export, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["product_id", "url", "seen"])
        for d in docs:
            for u in d["urls"]:
                w.writerow([d["product_id"], u["url"], u["seen"]])

    n_pairs = sum(len(u) for u in pairs.values())     
    log.info("unique product_ids: %s", f"{len(pairs):,}")
    log.info("unique (product_id, url) pairs: %s", f"{n_pairs:,}")
    log.info("product_urls count: %s | CSV → %s", f"{target.count_documents({}):,}", args.export)       

if __name__ == "__main__":
    main()
