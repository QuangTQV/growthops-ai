# GrowthOps AI — tự động hóa vận hành marketing cho shop FMCG

Dự án portfolio: n8n + FastAPI + LLM, giải quyết các việc lặp lại của đội marketing và thương mại điện tử.

> **Dự án demo.** Toàn bộ số liệu, khách hàng và KOC là dữ liệu mô phỏng. Đây không phải hệ thống đã chạy cho doanh nghiệp nào.

![Dashboard](docs/dashboard.png)

## Làm được gì

| Quy trình | Workflow n8n | Kết quả |
| --- | --- | --- |
| Đồng bộ quảng cáo 7h sáng | `ads-sync` | Kéo số liệu Facebook, TikTok; lỗi (ví dụ token hết hạn) thì báo Telegram |
| Báo cáo marketing 8h sáng | `daily-report` | Doanh thu, chi phí, ROAS, CPA, so với kỳ trước, gửi Telegram |
| Cảnh báo quảng cáo (9h, 14h) | `ads-alert` | Chỉ báo khi ROAS một chiến dịch giảm hơn 35% so với 7 ngày trước |
| Gợi ý KOC thứ Hai hằng tuần | `koc-weekly` | Danh sách KOC trong ngân sách, chấm theo ROI và tương tác |
| Viết nháp content | `content-draft` (webhook) | AI viết nháp, người duyệt mới chuyển trạng thái |
| Chatbot chăm sóc khách | `chatbot` (webhook) | Tra đơn, trả lời chính sách, ngoài phạm vi thì chuyển người |

Kèm dashboard tập trung: KPI, xu hướng 30 ngày, ROAS theo kênh, phân nhóm khách RFM, xếp hạng KOC.

## Kiến trúc

```mermaid
flowchart LR
  N[n8n: lịch và webhook] -->|X-API-Key| A[FastAPI]
  A --> M[metrics.py: tính số] --> D[(SQLite)]
  A --> AI[ai.py] --> G[llm.py gateway]
  G --> C[Claude] 
  G -.dự phòng.-> L[Model local / API kiểu OpenAI]
  N --> T[Telegram]
  A --> W[Dashboard]
```

**Quyết định thiết kế**
- Mọi con số do code tính. AI chỉ diễn giải và viết, không tự tính.
- Không có model nào thì quy trình vẫn chạy bằng mẫu có sẵn, kết quả ghi `source: template`.
- Chatbot tra đơn bằng luật và yêu cầu 4 số cuối điện thoại. Câu hỏi chính sách do AI trả lời từ `config/faq.json`; không chắc thì chuyển cho người.
- Content luôn ở trạng thái nháp cho đến khi có người duyệt.
- Cổng chỉ mở trên `127.0.0.1`.

## Chạy

```bash
./setup.ps1     # Windows PowerShell
sh setup.sh     # Linux/macOS
```

Script tạo `.env` với khóa ngẫu nhiên, in mật khẩu dashboard và khởi động. Sau đó điền những gì bạn có vào `.env` rồi chạy `docker compose up -d`:

| Muốn có | Cần làm |
| --- | --- |
| Báo cáo và cảnh báo qua Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |
| Số quảng cáo tự đồng bộ | `FB_*`, `TIKTOK_*` |
| Đơn hàng cho tra đơn và phân nhóm khách | Nạp CSV ngay trên dashboard |
| Nạp thẳng file xuất, không đổi tên cột | Sao chép `config/columns.example.json` thành `config/columns.json`, sửa theo tên cột trong file của bạn |
| Chatbot hiểu câu hỏi tự nhiên | `ANTHROPIC_API_KEY`, hoặc `LOCAL_BASE_URL` và `LOCAL_MODEL` |
| Chatbot trả lời chính sách | Sao chép `config/faq.example.json` thành `config/faq.json`, thay bằng chính sách thật |

Dashboard liệt kê những phần còn thiếu. Workflow n8n được nạp và bật tự động.

- Dashboard: http://127.0.0.1:8010
- n8n (chỉ cần khi muốn sửa workflow): http://127.0.0.1:5678

AI (tùy chọn): `ant auth login` hoặc đặt `ANTHROPIC_API_KEY` (ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart), hoặc đặt `LOCAL_BASE_URL` và `LOCAL_MODEL`. Trong Docker, dùng `ANTHROPIC_API_KEY`.

Thử webhook (sau khi bật workflow):

```bash
curl -X POST http://127.0.0.1:5678/webhook/chat -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" -d '{"message":"giao hàng bao lâu?"}'
```

## Dùng số liệu thật

### Đồng bộ trực tiếp Facebook và TikTok

Điền các biến `FB_*` và `TIKTOK_*` trong `.env`, chạy `docker compose up -d`, rồi bật workflow `ads-sync` (7h sáng) hoặc gọi tay:

```bash
curl -X POST "http://127.0.0.1:8010/api/sync/ads?days=30" -H "X-API-Key: $API_KEY"
```

- **Facebook:** tạo app tại developers.facebook.com, thêm Marketing API, cấp token có quyền `ads_read` (nên dùng system user token trong Business Manager). `FB_AD_ACCOUNT_ID` là số tài khoản quảng cáo.
- **TikTok:** đăng ký app tại business-api.tiktok.com (cần TikTok duyệt), lấy access token và advertiser ID. Chuyển đổi đọc theo pixel website, chưa gồm TikTok Shop.
- Khi có số thật, số quảng cáo mô phỏng tự bị xóa. Doanh thu tính theo đơn vị tiền của tài khoản quảng cáo; dashboard giả định là VND.
- Connector mới kiểm thử bằng phản hồi giả lập, **chưa chạy với tài khoản thật**. Lần đầu hãy đối chiếu với trình quản lý quảng cáo.

### Nhập bằng CSV

Đổi tên cột của file xuất từ nền tảng quảng cáo thành `day,channel,campaign,spend,impressions,clicks,orders,revenue` (ngày dạng `2026-12-24`, số nguyên không dấu phân cách), rồi:

```bash
curl -X POST http://127.0.0.1:8010/api/import/ads -H "X-API-Key: $API_KEY" --data-binary @ads.csv
```

File được kiểm tra toàn bộ trước khi ghi. Dòng trùng ngày và chiến dịch được cập nhật. Để xóa số mô phỏng trước: `docker compose exec app python -m growthops.importer --clear`.

Đơn hàng, KOC và lịch sử booking nhập tương tự qua `/api/import/orders`, `/api/import/kocs`, `/api/import/bookings`:

| Loại | Cột |
| --- | --- |
| `orders` | `code,name,phone,day,amount,channel,status` |
| `kocs` | `handle,platform,niche,followers,engagement,fee` (`engagement` từ 0 đến 1) |
| `bookings` | `handle,day,fee,views,orders,revenue` |

## Kiểm thử

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # Linux/macOS: .venv/bin/pip
.venv/Scripts/python -m pytest -q
```

## Giới hạn hiện tại

- Đơn hàng, khách, KOC chỉ nạp được bằng CSV.
- Chưa nối Shopee (Open Platform yêu cầu đăng ký đối tác). Connector Facebook và TikTok chưa chạy với tài khoản thật.
- Đăng nhập dùng HTTP Basic; chỉ mở ra ngoài qua HTTPS và với tài khoản riêng từng người.
- Chưa đo chất lượng câu trả lời AI trên dữ liệu thật.

Tài liệu: [Hướng dẫn nhân sự](docs/TRAINING.md) · [Bàn giao và bảo trì](docs/HANDOVER.md)
