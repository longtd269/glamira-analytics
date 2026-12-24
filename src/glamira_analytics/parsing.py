"""Bóc thông tin sản phẩm từ HTML trang sản phẩm Glamira."""
import json
import re

from bs4 import BeautifulSoup

_DECODER = json.JSONDecoder()


def _product_page_datalayer(html: str) -> dict | None:
    """Tìm object trong window.dataLayer.push({"event":"productPage","product":{...}}).
    Dùng raw_decode để đọc đúng 1 object JSON (kể cả lồng nhau) bắt đầu từ vị trí tìm thấy."""
    m = re.search(r'dataLayer\.push\(\s*(\{\s*"event"\s*:\s*"productPage")', html)
    if not m:
        return None
    try:
        obj, _ = _DECODER.raw_decode(html, m.start(1))
    except ValueError:
        return None
    return obj.get("product")


def _magento_view_item(soup: BeautifulSoup) -> dict | None:
    """Dự phòng: object viewItem trong <script type="text/x-magento-init"> (chuẩn GA4 ecommerce)."""
    for tag in soup.find_all("script", type="text/x-magento-init"):
        try:
            data = json.loads(tag.string or "")
        except ValueError:
            continue
        for cfg in data.get("*", {}).values():
            if isinstance(cfg, dict) and isinstance(cfg.get("viewItem"), dict):
                return cfg["viewItem"]
    return None


def _text(soup, selector):
    el = soup.select_one(selector)
    return el.get_text(" ", strip=True) if el else None


def parse_product(html: str) -> dict:
    """Bóc thông tin sản phẩm Glamira. Thứ tự ưu tiên:
    1. dataLayer "productPage" (đầy đủ nhất: id, sku, name, category, path, price, gender, alloy, stone)
    2. Magento viewItem (GA4: item_id, item_name, item_category, price, currency)
    3. HTML hiển thị (span.product-name, span.category-name)"""
    soup = BeautifulSoup(html, "html.parser")
    info = {"page_product_id": None, "sku": None, "product_name": None, "category": None,
            "category_path": None, "price": None, "currency": None, "gender": None,
            "alloy": None, "stone": None, "image_url": None,
            "meta_description": None, "description": None, "parse_source": None}

    p = _product_page_datalayer(html)
    if p:
        info.update(page_product_id=p.get("id"), sku=p.get("sku"), product_name=p.get("name"),
                    category=p.get("category"), category_path=p.get("path"),
                    price=float(p["price"]) if p.get("price") else None, gender=p.get("gender"),
                    alloy=p.get("alloy"), stone=p.get("stone"), parse_source="datalayer")

    v = _magento_view_item(soup)
    if v:
        info["currency"] = v.get("currency")
        if not info["product_name"]:
            info.update(page_product_id=v.get("item_id"), product_name=v.get("item_name"),
                        category=v.get("item_category"), price=v.get("price"), parse_source="magento_view_item")

    # image_url trong dataLayer là placeholder ".../productno_selection" -> lấy og:image
    og = soup.find("meta", property="og:image")
    if og and og.get("content"):
        info["image_url"] = og["content"]

    # meta description: 1 câu ngắn, chứa thông số biến thể mặc định (carat, kiểu cắt, kim loại, đá)
    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        info["meta_description"] = meta["content"].strip()
    # mô tả đầy đủ trong accordion "Description" (~1.500 ký tự, theo ngôn ngữ domain)
    info["description"] = _text(soup, "details.description-accordion div.product-description")

    if not info["product_name"]:
        info.update(product_name=_text(soup, "span.product-name"),
                    category=_text(soup, "span.category-name"),
                    parse_source="html" if _text(soup, "span.product-name") else None)
    return info
