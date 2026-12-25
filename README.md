# Glamira Analytics — personal mini project

Phân tích dữ liệu hành vi người dùng của Glamira (dump Countly, MongoDB `summary.bson`, ~33,5 GB).
Nguyên tắc của project: **khám phá dữ liệu trước khi dựng hạ tầng**.

## Cài đặt

Yêu cầu: [uv](https://docs.astral.sh/uv/)

```bash
git clone https://github.com/longtd269/glamira-analytics.git
cd glamira-analytics

# Cài xvfb, tmux và các thư viện hệ thống cho trình duyệt Chromium
sudo apt-get update && sudo apt-get install -y xvfb tmux
uv sync
uv run patchright install chromium
uv run patchright install-deps chromium

Tạo file .env ngay tại thư mục dự án trên VM
PROXY_URL="xxxx"
MONGO_URI="mongodb://localhost:27017"
```

## Chạy Phase 0

File dữ liệu gốc **không nằm trong repo**: truyền đường dẫn tới file `.bson` trên máy bạn.

```bash
# 1. Cắt sample 100K document ngẫu nhiên trên toàn file (reservoir sampling)
uv run python scripts/make_sample.py --input /path/to/summary.bson --n 100000 --mode random

# 2. Khám phá sample: event types, khoảng thời gian, IP, % NULL theo event
uv run python scripts/data_exploration.py
```

Kết quả và giải thích nằm trong `notebooks/data_exploration.ipynb`.

## Cấu trúc

```
src/glamira_analytics/   code dùng chung (đọc sample, hàm kiểm tra)
scripts/                 script cho từng step
notebooks/               notebook khám phá + findings
data/                    sample và dữ liệu local (không commit)
```

## Kết quả chính đến hiện tại

- Sample 100K document phủ 64 ngày (01/04 → 04/06/2020), 27 loại event.
- 11 field luôn có giá trị (`_id`, `time_stamp`, `ip`, `device_id`, `collection`, …).
- Các field còn lại xuất hiện theo loại event (0% hoặc 100% NULL): thiết kế schema-on-read, không phải lỗi dữ liệu.
- Các event `product_detail_recommendation_*` dùng `viewing_product_id` thay cho `product_id`: cần lưu ý khi trích product.

## Bảo mật dữ liệu

Dữ liệu chứa email và IP thật của khách hàng. `data/` đã có trong `.gitignore`;
notebook chỉ hiển thị số liệu tổng hợp, không in dòng dữ liệu thô.


## Run crawl

- Chạy local:
```
    for i in 0 1 2 3; do
    uv run --env-file .env python scripts/crawl_products.py \
        --db countly \
        --num-workers 4 \
        --worker-id $i \
        --max-urls 2 \
        --max-blocked 15 &
    done
```
wait

- Chạy trên VM
Dùng `xvfb-run` sẽ tạo ra một màn hình ảo trong RAM giúp Chromium chạy y hệt như đang mở cửa sổ trên máy Mac
Khởi chạy 4 worker trong tmux để treo máy 24/7
```
    tmux new -s glamira
```
Bên trong cửa sổ tmux, chạy lệnh khởi động 4 worker qua màn hình ảo xvfb-run (lưu ý không truyền --headless để trình duyệt chạy chế độ đầy đủ trên màn hình ảo)
```
    for i in 0 1 2 3; do
        xvfb-run -a uv run --env-file .env python scripts/crawl_products.py \
            --db glamira \
            --num-workers 4 \
            --worker-id $i \
            --max-urls 2 \
            --max-blocked 15 &
    done
    wait
```
Thoát khỏi tmux mà vẫn giữ script chạy ngầm: Nhấn tổ hợp Ctrl + B, thả tay ra rồi nhấn phím D.
Quay lại xem tiến độ bất cứ lúc nào: Gõ `tmux attach -t glamira`.
