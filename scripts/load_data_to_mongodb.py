"""Load toàn bộ dữ liệu vào MongoDB theo batch, rồi kiểm tra số dòng.

Ví dụ:
    uv run --env-file .env python scripts/load_data_to_mongodb.py --input data/sample/sample.jsonl --drop
    uv run --env-file .env python scripts/load_data_to_mongodb.py --input data/raw/summary.bson --drop
"""
import argparse
import logging
import os
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

import bson
from bson import json_util
from pymongo import ASCENDING, MongoClient
from pymongo.errors import BulkWriteError

log = logging.getLogger("load")
INDEX_FIELDS = ["collection", "product_id"]

def iter_batches(path: Path, batch_size: int) -> Iterator[list[dict]]:
    """Đọc .bson hoặc .jsonl theo từng batch để RAM không phụ thuộc kích thước file."""
    batch: list[dict] = []
    if path.suffix == ".bson":
        f = open(path, "rb")
        docs = bson.decode_file_iter(f)
    else:
        f = open(path, encoding="utf-8")
        docs = (json_util.loads(line) for line in f if line.strip())
    with f:
        for doc in docs:
            batch.append(doc)
            if len(batch) >= batch_size:
                yield batch
                batch = []
    if batch:
        yield batch

def insert_batch(coll, docs: list[dict]) -> tuple[int, int]:
    """Insert 1 batch. Trả về (số dòng insert mới, số dòng trùng _id bị bỏ qua)."""
    try:
        result = coll.insert_many(docs, ordered=False)
        return len(result.inserted_ids), 0
    except BulkWriteError as e:
        errors = e.details["writeErrors"]
        dups = sum(1 for err in errors if err["code"] == 11000)  # 11000 = duplicate key
        if dups != len(errors):
            raise  # lỗi khác trùng _id → dừng lại, không nuốt lỗi
        return e.details["nInserted"], dups      

def main() -> None:
    parser = argparse.ArgumentParser(description="Load dữ liệu vào MongoDB")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--uri", default=os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    parser.add_argument("--db", default="glamira")
    parser.add_argument("--collection", default="summary")
    parser.add_argument("--batch-size", type=int, default=10_000)
    parser.add_argument("--log-every", type=int, default=100_000)
    parser.add_argument("--drop", action="store_true", help="xoá collection trước khi load")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    coll = MongoClient(args.uri)[args.db][args.collection]
    if args.drop:
        log.info("drop %s.%s", args.db, args.collection)
        coll.drop()

    loaded_at = datetime.now(timezone.utc)
    source_rows = inserted = dups = 0
    next_log = args.log_every
    start = time.time()
    for batch in iter_batches(args.input.expanduser(), args.batch_size):
        for doc in batch:
            doc["_loaded_at"] = loaded_at
            doc["_source_file"] = args.input.name
        ins, dup = insert_batch(coll, batch)
        source_rows += len(batch)
        inserted += ins
        dups += dup
        if source_rows >= next_log:
            rate = source_rows / (time.time() - start)
            log.info("read %s | inserted %s | duplicates %s | %.0f rows/s",
                     f"{source_rows:,}", f"{inserted:,}", f"{dups:,}", rate)
            next_log += args.log_every

    log.info("done: read %s rows in %.0fs", f"{source_rows:,}", time.time() - start)

    for field in INDEX_FIELDS:
        coll.create_index([(field, ASCENDING)])
    log.info("indexes: %s", list(coll.index_information()))

    count = coll.count_documents({})
    status = "OK" if count == source_rows else f"MISMATCH ({count - source_rows:+,})"
    log.info("VALIDATION countDocuments=%s source_rows=%s → %s", f"{count:,}", f"{source_rows:,}", status)


if __name__ == "__main__":
    main()      