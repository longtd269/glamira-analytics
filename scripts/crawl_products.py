"""Crawl thông tin sản phẩm cho từng product_id trong collection product_urls.

Luồng:
  product_urls (1 doc / product_id, urls sắp theo seen giảm dần)
    -> chọn tối đa --max-urls URL, ưu tiên glamira.com
    -> fetch + parse_product (dataLayer > Magento viewItem > HTML)
    -> thành công: upsert vào `products`; thất bại: ghi `crawl_errors` + logs/crawl_errors.csv

Chạy lại được (resume): product_id đã có trong `products` sẽ được bỏ qua.

Ví dụ:
   uv run --env-file .env python scripts/crawl_products.py --db countly --limit 100 --max-urls 1 --max-blocked 10
"""

import argparse
import csv
import logging
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv

import requests
from fake_useragent import UserAgent
from pymongo import MongoClient
from curl_cffi import requests as cffi_requests
from patchright.sync_api import Page, sync_playwright
from glamira_analytics.parsing import parse_product

load_dotenv()
BLOCKED_STATUSES = {403, 429}
CATALOG_URL = "https://www.glamira.com/catalog/product/view/id/{product_id}"
ERROR_FIELDS = ["product_id", "url", "status", "error", "at"]

PROXY_URL = os.environ.get("PROXY_URL")
BLOCKED_TRACKERS = (
    "google",
    "facebook",
    "doubleclick",
    "hotjar",
    "bing",
    "klaviyo",
    "tiktok",
    "criteo",
    "clarity",
    "trustpilot",
    "sentry",
    "newrelic",
    "paypal",
    "braintree",
    "stripe",
)

# Các file JS/XHR giao diện nặng của Magento 2 & Glamira (không liên quan đến Akamai)
HEAVY_MAGENTO_ASSETS = (
    "/static/version",  # Toàn bộ bundle JS tĩnh của Magento (requirejs, jquery, knockout, gallery...)
    "/customer/section/load",  # API XHR tải giỏ hàng/thông tin khách hàng mỗi lần chuyển trang
    "/rest/",  # API REST phụ trợ giao diện
    "requirejs",
    "knockout",
    "jquery",
    "swiper",
    "owl.carousel",
    "fotorama",
    "magnifier",
    "3d-viewer",
    "three.min.js",  # Bộ dựng hình nhẫn 3D rất nặng của Glamira
)

log = logging.getLogger("crawl")

def setup_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(log_file, encoding="utf-8")],
    )

def get_proxy_config() -> dict | None:
    if not PROXY_URL:
        return None
    parsed = urlparse(PROXY_URL)
    return {
        "server": f"{parsed.scheme}://{parsed.hostname}:{parsed.port}",
        "username": parsed.username,
        "password": parsed.password,
    }

"""Quản lý trạng thái lọc request và danh sách domain đã khởi tạo cookie."""
class CrawlState:

    def __init__(self):
        self.is_warming: bool = False
        self.warmed_hosts: set[str] = set()

    def route_handler(self, route) -> None:
        url = route.request.url.lower()
        res_type = route.request.resource_type

        # 1. Luôn chặn toàn bộ tracker và bên thứ 3
        if any(tracker in url for tracker in BLOCKED_TRACKERS):
            route.abort()
            return

        # 2. Khi tải trang sản phẩm (không phải lúc warm trang chủ), chặn các bundle JS/XHR nặng của Magento
        if not self.is_warming and any(
            heavy in url for heavy in HEAVY_MAGENTO_ASSETS
        ):
            route.abort()
            return

        # 3. Chỉ cho phép document, script, xhr; chặn ảnh/css/font
        if res_type in {"document", "script", "xhr"}:
            route.continue_()
        else:
            route.abort()

def ensure_domain_warmed(page: Page, url: str, state: CrawlState) -> None:
    """Nếu gặp domain mới (.de, .fr, .com...) chưa có cookie, ghé trang chủ domain đó 4s."""
    parsed = urlparse(url)
    host = parsed.netloc
    if not host or host in state.warmed_hosts:
        return
    home_url = f"{parsed.scheme or 'https'}://{host}/"
    log.info("Khởi tạo cookie Akamai cho domain mới: %s", home_url)
    try:
        page.goto(home_url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(4000)
        state.warmed_hosts.add(host)
    except Exception as e:
        log.warning("Không thể mở trang chủ %s: %s", home_url, e)
    finally:
        state.is_warming = False

def fetch_page(
    page: Page, url: str, state: CrawlState, timeout: int = 25000
) -> tuple[int | None, str | None, str | None]:
    ensure_domain_warmed(page, url, state)
    try:
        resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout)
        if not resp:
            return None, None, "no_response"
        if resp.status != 200:
            return resp.status, None, f"http_{resp.status}"
        return 200, page.content(), None
    except Exception as e:
        return None, None, f"playwright_error:{type(e).__name__}"


def url_priority(u: dict) -> tuple[bool, int]:
    """glamira.com trước (tên/danh mục tiếng Anh), sau đó theo seen giảm dần."""
    is_com = urlparse(u["url"]).netloc.endswith("glamira.com")
    return (not is_com, -u.get("seen", 0))

def primary_host(doc: dict) -> str:
    """Lấy domain của URL được ưu tiên cao nhất (glamira.com trước, rồi tới seen cao nhất)."""
    urls = doc.get("urls") or []
    if not urls:
        return ""
    top_url = min(urls, key=url_priority).get("url", "")
    return urlparse(top_url).netloc

class ErrorLog:
    """Ghi lỗi song song vào Mongo (crawl_errors) và CSV."""

    def __init__(self, db, csv_path: Path):
        self.coll = db.crawl_errors
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        new_file = not csv_path.exists()
        self._fh = open(csv_path, "a", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._fh, fieldnames=ERROR_FIELDS)
        if new_file:
            self._writer.writeheader()

    def __call__(self, product_id, url, status, error):
        row = {"product_id": product_id, "url": url, "status": status, "error": error,
               "at": datetime.now(timezone.utc)}
        self.coll.insert_one(dict(row))
        self._writer.writerow({**row, "at": row["at"].isoformat()})
        self._fh.flush()

    def close(self):
        self._fh.close()

def crawl_one(page: Page, doc, max_urls, state: CrawlState, log_error) -> tuple[dict | None, bool]:
    """Thử lần lượt các URL của 1 product_id. Trả về (info | None, bị_chặn)."""
    product_id = doc["product_id"]
    blocked = False
    candidates = [u["url"] for u in sorted(doc["urls"], key=url_priority)[:max_urls]]
    # Dự phòng: route mặc định của Magento theo id, dùng khi URL slug đã chết (404)
    candidates.append(CATALOG_URL.format(product_id=product_id))
    for url in candidates:
        status, html, err = fetch_page(page, url, state)
        time.sleep(random.uniform(1.5, 4.2))

        if err:
            blocked = status in BLOCKED_STATUSES
            log_error(product_id, url, status, err)
            # Nếu vẫn bị 403/429 sau khi đã retry proxy, dừng thử URL sau cho sản phẩm này
            if blocked:
                state.warmed_hosts.discard(urlparse(url).netloc)
                return None, True
            continue

        info = parse_product(html)
        if not info["product_name"]:
            log_error(product_id, url, status, "no_product_name")
            continue

        page_pid, _, page_store = (info.pop("page_product_id") or "").partition("_")
        if page_pid and page_pid != str(product_id):
            log_error(product_id, url, status, f"id_mismatch:{page_pid}_{page_store}")
            continue

        info.update(product_id=product_id, store_id=page_store or None, url=url,
                    crawled_at=datetime.now(timezone.utc))
        return info, False   # lấy được ở 1 URL thì không thử URL sau
    return None, blocked

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--uri", default=os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    ap.add_argument("--db", default="glamira")
    ap.add_argument("--limit", type=int, default=0, help="số product_id tối đa (0 = tất cả)")
    ap.add_argument("--max-urls", type=int, default=3, help="số URL thử tối đa cho mỗi product_id")
    ap.add_argument("--pause-every", type=int, default=500, help="nghỉ 30s sau mỗi N product_id")
    ap.add_argument("--max-blocked", type=int, default=20, help="dừng khi N product_id liên tiếp bị 403/429")
    ap.add_argument("--headless", action="store_true", help="chạy trình duyệt ẩn (dùng trên server Linux)")
    ap.add_argument("--log-file", type=Path, default=Path("logs/crawl.log"))
    ap.add_argument("--errors-csv", type=Path, default=Path("logs/crawl_errors.csv"))
    args = ap.parse_args()

    setup_logging(args.log_file)
    db = MongoClient(args.uri)[args.db]
    db.products.create_index("product_id", unique=True)

    done = set(db.products.distinct("product_id"))
    not_found = set(db.crawl_errors.distinct("product_id", {"error": "http_404"}))
    skip_ids = list(done | not_found)
    query = {"product_id": {"$nin": skip_ids}} if done else {}
    cursor = db.product_urls.find(query, {"product_id": 1, "urls": 1, "total_seen": 1}) \
                            .sort("total_seen", -1)
    if args.limit:
        cursor = cursor.limit(args.limit)

     # Nạp vào list và gom nhóm theo domain chính để giảm số lần mở trang chủ lấy cookie
    docs = sorted(
        list(cursor), key=lambda d: (primary_host(d), -d.get("total_seen", 0))
    )

    proxy_cfg = get_proxy_config()
    log.info(
        "start: db=%s already_done=%d to_crawl=%d max_urls=%d proxy=%s",
        args.db,
        len(done),
        len(docs),
        args.max_urls,
        "enabled" if proxy_cfg else "direct",
    )

    log_error = ErrorLog(db, args.errors_csv)
    stats = {"processed": 0, "saved": 0, "failed": 0}
    consecutive_blocked = 0
    state = CrawlState()
    t0 = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless, proxy=proxy_cfg)
        context = browser.new_context()
        page = context.new_page()

        # Chỉ tải HTML và JS để Akamai chạy cookie, chặn toàn bộ ảnh/css/font cho nhẹ proxy
        page.route("**/*", state.route_handler)

        try:
            for doc in docs:
                info, blocked = crawl_one(
                    page, doc, args.max_urls, state, log_error
                )
                stats["processed"] += 1

                if info:
                    db.products.update_one(
                        {"product_id": info["product_id"]},
                        {"$set": info},
                        upsert=True,
                    )
                    stats["saved"] += 1
                    consecutive_blocked = 0
                    log.info(
                        "OK  %s | %s | %s",
                        doc["product_id"],
                        info["product_name"],
                        info["category"],
                    )
                else:
                    stats["failed"] += 1
                    consecutive_blocked = (
                        consecutive_blocked + 1 if blocked else 0
                    )
                    log.warning(
                        "ERR %s (blocked=%s, streak=%d)",
                        doc["product_id"],
                        blocked,
                        consecutive_blocked,
                    )

                if consecutive_blocked >= args.max_blocked:
                    log.error(
                        "STOP: %d product_id liên tiếp bị 403/429 -> dừng lại",
                        consecutive_blocked,
                    )
                    break

                if stats["processed"] % args.pause_every == 0:
                    log.info("progress %s, pause 30s", stats)
                    time.sleep(30)
        finally:
            log_error.close()
            browser.close()

    elapsed = time.time() - t0
    rate = stats["saved"] / stats["processed"] * 100 if stats["processed"] else 0
    log.info("done in %.0fs: %s, success_rate=%.1f%%", elapsed, stats, rate)
    log.info("products total=%d, crawl_errors total=%d",
             db.products.count_documents({}), db.crawl_errors.count_documents({}))


if __name__ == "__main__":
    main()        