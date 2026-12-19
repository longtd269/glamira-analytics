# Data Quality Report — Sample (100,000 rows)

Sample: `sample.jsonl`

## Summary

| Check | Result | Action Needed |
|-------|--------|---------------|
| Columns with NULL > 50% | 17/32 | No — field theo loại event |
| Duplicate event ids (`_id`) | 0 (0.00%) | No |
| Duplicate (ip, time_stamp) | 3 (0.00%) | Investigate |
| Date range (UTC) | 2020-04-01 → 2020-06-04 | No |
| Future dates | 0 rows | No |
| checkout_success orders / cart lines | 56 / 80 | No |
| Duplicate order_id | 0 | No |
| Unparsable price | 0 lines | No |
| Non-standard price format | 6+ values | Yes — locale-aware parsing |
| Zero price lines | 18 / 80 | Investigate |
| Negative revenue | 0 lines | No |
| Line total > 50,000 (local currency) | 2 lines | Investigate |
| Currencies | 30 distinct: €, £, $, kr, CAD $, CHF, AU $, CLP… | Yes — need FX conversion (Project 07) |
| NULL ip rate | 0.00% | No |
| IP not public / invalid | 10 rows (IPv6: 12) | Minor — skip khi geolocate |

## Key Findings

- **Giá lưu dạng chuỗi, 3 kiểu viết số theo locale**: `1.517,00` (EU), `2,771.00` (UK/US), `1'075.00` (Thụy Sĩ). Parse sai sẽ làm doanh thu lệch ~100 lần → dùng quy tắc: dấu cuối + đúng 2 chữ số là thập phân, các dấu `. , '` còn lại là phân cách nghìn.
- **22,5% dòng sản phẩm (18/80) có giá 0** → cần điều tra theo `product_id`: quà tặng / phụ kiện miễn phí hay lỗi tracking.
- **30 loại tiền tệ**, có ký hiệu mơ hồ (`$`, `kr`) và nhiều cách viết cho cùng một loại (`PEN S/` / `PEN S/.`, `CHF` / `CHF '`) → cần bảng chuẩn hoá ký hiệu → mã ISO theo shop trước khi quy đổi (Project 07).
- **Giá trị > 50.000 không phải outlier thật**: là tiền mệnh giá nhỏ (vd. `80.965,00` CLP ≈ 90 €). Ngưỡng bất thường chỉ có nghĩa sau khi quy đổi.
- **IP luôn có giá trị** (0% NULL), 99,98% là IP public; có IPv6 → cần IP2Location bản DB5.IPV6.
- Trùng `(ip, time_stamp)`: 1,19% trên sample liên tục, gần 0 trên sample random → chưa kết luận là lỗi (có thể nhiều hành động trong cùng 1 giây).

## Risks for Full Dataset (41M rows)

- **Trùng lặp bị che khuất**: sample random không bắt được bản ghi trùng (`order_id`, `(ip, time_stamp)`) → phải kiểm tra lại trên full data sau khi load MongoDB.
- **Event doanh thu rất hiếm** (`checkout_success` 0,06%): định dạng giá / loại tiền mới có thể chỉ xuất hiện ở full data → chạy lại check định dạng giá trên toàn bộ đơn hàng.
- **Schema linh hoạt**: field mới hoặc kiểu dữ liệu khác (vd. `option` dạng mảng vs object) có thể xuất hiện ở document không nằm trong sample.
- **Dữ liệu cá nhân** (email, IP) ở quy mô 41M dòng: không được export/commit; bucket GCS và MongoDB phải private, có xác thực.
- **Chi phí & thời gian**: đọc 33,5 GB mất vài phút mỗi lượt; VM chạy MongoDB phải tắt ngay sau khi dùng.

## Appendix — Non-standard price formats

`1.517,00`, `2,771.00`, `1'075.00`, `1.606,00`, `80.965,00`, `1.311,00`

## Appendix — Currencies

| currency   |   count |
|:-----------|--------:|
| €          |     263 |
| £          |      54 |
| $          |      47 |
| kr         |      39 |
| CAD $      |      23 |
| CHF        |      19 |
| AU $       |      15 |
| CLP        |       9 |
| MXN $      |       9 |
| Kč         |       8 |
| zł         |       7 |
| Ft         |       7 |
| SGD $      |       6 |
| RON        |       6 |
| ₺          |       6 |
| AED        |       5 |
| CHF '      |       4 |
| PEN S/     |       3 |
| NZD $      |       3 |
| PEN S/.    |       1 |
| R$         |       1 |
| ￥         |       1 |
| ZAR        |       1 |
| kn         |       1 |
| UYU        |       1 |
| COP $      |       1 |
| лв         |       1 |
| ₫          |       1 |
| NT$        |       1 |
| HKD $      |       1 |
