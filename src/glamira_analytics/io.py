"""Đọc file sample JSON Lines (MongoDB Extended JSON) thành DataFrame."""
from pathlib import Path
import pandas as pd
from bson import json_util

def load_sample(path: str | Path) -> pd.DataFrame:
    with open(path, encoding="utf8") as f:
        docs = [json_util.loads(line) for line in f if line.strip()]

    return pd.DataFrame(docs)