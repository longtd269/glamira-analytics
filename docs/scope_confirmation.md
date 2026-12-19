# Scope Confirmation — Glamira Analytics Mini Project

Dựa trên: `notebooks/data_exploration.ipynb`, `reports/data_quality_report.md`
(sample 100.000 document ngẫu nhiên / tổng 41.432.473).

## Requirements
- Dashboard cần: Revenue by country, Revenue by product category, Time trends
- Data available: Events (`summary`), IP location (optional), Product metadata (optional)

## Question 1: Có cần IP Location không?
- Dashboard cần "Revenue by country/region": **YES**
- IP location available in raw data: **NO** — không có field country/city/region; `store_id`/domain là shop, không phải vị trí khách
- `ip`: 0% NULL, 99,98% IP public (có IPv6 → dùng IP2Location DB5.IPV6)
- Decision: **BUILD**
- Reason: Quốc gia của khách chỉ suy ra được từ IP. IP2Location LITE miễn phí, chạy offline, không giới hạn request (~2 giờ).

## Question 2: Có cần Product Crawling không?
- Dashboard cần product category/name: **YES**
- Product info có sẵn trong raw events không: **NO** — `view_product_detail` chỉ có `product_id`, `current_url` (slug), không có `product_name`/`category`
- Decision: **BUILD** (~8 giờ, rủi ro cao nhất: có thể bị chặn 403)
- Reason: Không có tên/danh mục thì không làm được "Revenue by product category".
- Lưu ý các event `product_detail_recommendation_*` và `product_view_all_recommend_clicked` dùng `viewing_product_id` thay cho `product_id`.

## Question 3: Cần load bao nhiêu data?
- Full: 41.432.473 document (33,5 GB) → cần VM + MongoDB
- `checkout_success` trong sample: 56 (0,056%) → ước tính ~23.000 trong full data
- Decision: **FULL**
- Reason: 56 đơn không đủ chia theo quốc gia/danh mục; cần toàn bộ `product_id`; bản ghi trùng chỉ kiểm tra được trên full data.

## GO / NO-GO Decision
- [x] GO: Proceed to Phase 1 infrastructure
- Confirmed scope: IP=YES, Products=YES, Full data=YES
- Thay đổi scope sau này phải ghi lại lý do tại file này.