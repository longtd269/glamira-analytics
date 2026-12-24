import os
from urllib.parse import urlparse
from patchright.sync_api import sync_playwright

proxy_url = os.environ.get("PROXY_URL")
proxy_cfg = None
if proxy_url:
    parsed = urlparse(proxy_url)
    proxy_cfg = {
        "server": f"{parsed.scheme}://{parsed.hostname}:{parsed.port}",
        "username": parsed.username,
        "password": parsed.password,
    }

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False, proxy=proxy_cfg)
    context = browser.new_context()
    page = context.new_page()

    # Thử vào trực tiếp 1 trang sản phẩm
    url = "https://glamira.com"
    resp = page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)  # Chờ 5s cho Akamai JS chạy xong

    print("Status:", resp.status if resp else None)
    print("Title:", page.title())
    print("Cookies:", [c["name"] for c in context.cookies()])
    browser.close()
