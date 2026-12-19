"""Lấy N document đầu tiên từ file dump .bson, ghi ra JSON Lines.

Ví dụ:
    uv run python scripts/make_sample.py --input ~/Downloads/dump/countly/summary.bson --n 10000
    uv run python scripts/make_sample.py --input ~/Downloads/dump/countly/summary.bson --n 100000 --mode random

    --mode random : N document ngẫu nhiên đều trên toàn file (reservoir sampling, đọc hết file 1 lần)
"""
import argparse
import random
import time
from pathlib import Path

import bson
from bson import json_util

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cắt sample từ file .bson (MongoDB dump)")
    parser.add_argument("--input", required=True, type=Path, help="đường dẫn file .bson")
    parser.add_argument("--n", type=int, default=10_000, help="số document cần lấy (mặc định 10000)")
    parser.add_argument("--mode", choices=["head", "random"], default="head")
    parser.add_argument("--seed", type=int, default=42, help="cố định seed để chạy lại ra cùng sample")
    parser.add_argument("--out", type=Path, default=Path("data/sample/sample.jsonl"),help="file output (mặc định data/sample/sample.jsonl)")

    return parser.parse_args()

def sample_head(fin, n: int) -> tuple[list[dict], int]:
    docs = []
    for doc in bson.decode_file_iter(fin):
        docs.append(doc)
        if len(docs) >= n:
            break
    return docs, len(docs)

def sample_random(fin, n: int, seed: int) -> tuple[list[dict], int]:
    rng = random.Random(seed)
    reservoir: list[dict] = []
    seen = 0
    for doc in bson.decode_file_iter(fin):
        seen += 1
        if len(reservoir) < n:
            reservoir.append(doc)
        else:
            j = rng.randrange(seen)
            if j < n:
                reservoir[j] = doc

        if seen % 1_000_000 == 0:
            print(f"  scanned {seen:,} documents...") 
            
    return reservoir, seen

def main() -> None:
    args = parse_args()
    src = args.input.expanduser()

    if not src.exists():
        raise SystemExit(f"Không tìm thấy file: {src}")

    start = time.time()
    with open(src, "rb") as fin:
        if args.mode == "head":
            docs, scanned = sample_head(fin, args.n)
        else:
            docs, scanned = sample_random(fin, args.n, args.seed) 

    args.out.parent.mkdir(parents=True, exist_ok=True)          
    with open(args.out, "w", encoding="utf-8") as fout:
        for doc in docs:
            fout.write(json_util.dumps(doc) + "\n")

    print(f"Scanned {scanned:,} documents in {time.time() - start:.0f}s (mode={args.mode})")
    print(f"Wrote {len(docs):,} documents → {args.out}")

if __name__ == "__main__":
    main()    