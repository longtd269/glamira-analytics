"""Tra vị trí (quốc gia/vùng/thành phố) cho mọi IP trong summary bằng IP2Location.

Ví dụ:
    uv run --env-file .env python scripts/enrich_ip_locations.py --bin data/ip2location/IP-COUNTRY-REGION-CITY.BIN

Kết quả: collection `ip_locations` (1 dòng / IP, unique index trên `ip`) + file CSV backup.
"""
import argparse
import csv
import ipaddress
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import IP2Location
from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

log = logging.getLogger("ip")

FIELDS = ["ip", "country_code", "country_name", "region_name", "city_name",
          "latitude", "longitude", "event_count", "status"]

def clean(val):
    """IP2Location trả '-' hoặc câu thông báo khi không có dữ liệu → đổi thành None."""
    if val is None:
        return None
    s = str(val).strip()

    if s in ("", "-") or "MISSING" in s or "unavailable" in s or s.startswith("INVALID"):
        return None
    return s

def lookup(db, ip: str) -> dict:
    out = {"ip": ip, "country_code": None, "country_name": None, "region_name": None,
           "city_name": None, "latitude": None, "longitude": None}

    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return {**out, "status": "invalid"}  

    if not addr.is_global:
        return {**out, "status": "non_public"} 

    rec = db.get_all(ip)
    if rec is None:
        return {**out, "status": "not_found"}
    out.update(country_code=clean(rec.country_short), country_name=clean(rec.country_long),
               region_name=clean(rec.region), city_name=clean(rec.city))

    if out["country_name"]:
        out["status"] = "ok"
    else:
        out["status"] = "not_found"
    return out

def main() -> None:
    parser = argparse.ArgumentParser(description="IP → location")
    parser.add_argument("--bin", required=True, type=Path)
    parser.add_argument("--uri", default=os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    parser.add_argument("--db", default="glamira")
    parser.add_argument("--batch-size", type=int, default=10_000)
    parser.add_argument("--export", type=Path, default=Path("data/exports/ip_locations.csv"))
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    ip_db = IP2Location.IP2Location(str(args.bin), "SHARED_MEMORY")

    try:
        client = MongoClient(args.uri, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        mongo = client[args.db]
    except PyMongoError as e:
        raise RuntimeError(f"Không thể kết nối MongoDB: {e}") from e
    
    target = mongo["ip_locations"]
    target.drop()

    log.info("grouping distinct IPs in summary...")
    start = time.time()
    cursor = mongo["summary"].aggregate(
        [{"$group": {"_id": "$ip", "event_count": {"$sum": 1}}}], allowDiskUse=True)

    args.export.parent.mkdir(parents=True, exist_ok=True)
    stats = {"ips": 0, "ips_ok": 0, "events": 0, "events_ok": 0}
    status_count: dict[str, int] = {}
    now = datetime.now(timezone.utc)
    batch = []
    with open(args.export, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()

        for row in cursor:
            if row["_id"] is None:
                continue     
            doc = lookup(ip_db, str(row["_id"]).strip())
            doc["event_count"] = row["event_count"]
            writer.writerow(doc)
            doc["_enriched_at"] = now
            batch.append(doc)

            stats["ips"] += 1
            stats["events"] += doc["event_count"]
            status_count[doc["status"]] = status_count.get(doc["status"], 0) + 1  

            if doc["status"] == "ok":
                stats["ips_ok"] += 1
                stats["events_ok"] += doc["event_count"]
                
            if len(batch) >= args.batch_size:
                target.insert_many(batch)
                batch = []
                if stats["ips"] % 500_000 < args.batch_size:
                    log.info("processed %s IPs", f"{stats['ips']:,}")   
        
        if batch:
            target.insert_many(batch)

    target.create_index([("ip", ASCENDING)], unique=True)  
    # Báo cáo coverage
    ip_cov = stats["ips_ok"] / max(stats["ips"], 1)
    ev_cov = stats["events_ok"] / max(stats["events"], 1)
    log.info("done in %.0fs", time.time() - start)
    log.info("distinct IPs: %s | located: %s (%.2f%%)", f"{stats['ips']:,}", f"{stats['ips_ok']:,}", ip_cov * 100)
    log.info("events with IP: %s | located: %s (%.2f%%)", f"{stats['events']:,}", f"{stats['events_ok']:,}", ev_cov * 100)
    log.info("status: %s", status_count)
    log.info("ip_locations count: %s | CSV → %s", f"{target.count_documents({}):,}", args.export)
    log.info("Checkpoint #8: %s", "PASSED" if ev_cov >= 0.8 else "NOT YET (< 80%)")

if __name__ == "__main__":
    main()
