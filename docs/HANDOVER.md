# Bàn giao và bảo trì

| Việc | Cách làm |
| --- | --- |
| Xem log | `docker compose logs app n8n --tail 100` |
| Khởi động lại | `docker compose restart` |
| Sao lưu | Dịch vụ `backup` ghi mỗi ngày vào `./backups` (giữ 14 bản); chép thư mục này sang máy khác. Volume `growthops-ai_n8ndata` (workflow, credential) sao lưu riêng |
| Khôi phục | `docker compose stop app backup`, rồi `docker compose run --rm backup cp /backups/<tên file> /app/data/growthops.db`, rồi `docker compose up -d` |
| Đổi API key | Sửa `.env`, chạy `docker compose up -d` |
| Sửa workflow | Sửa `n8n/build.py`, chạy `python n8n/build.py`, import lại |
| Thêm câu hỏi chatbot | Sửa `config/faq.json` (có hiệu lực ngay) |
| Đổi ngưỡng cảnh báo | Tham số `drop` của `anomalies()` trong `growthops/metrics.py` |

## Đưa vào dùng thật
1. Trong `.env`: `DEMO_MODE=0`. Nếu trước đó đã chạy demo: `docker compose exec app python -m growthops.seed --clear`.
2. Sao chép `config/faq.example.json` thành `config/faq.json` và **thay bằng chính sách thật**. Không có file này thì chatbot chuyển mọi câu hỏi chính sách cho người.
3. Đặt `ORDER_CODE_PATTERN` theo mã đơn của shop.
4. Tạo tài khoản từng người: `docker compose exec app python -m growthops.security add <tên>`. Khi đã có tài khoản, mật khẩu chung bị vô hiệu.
5. Mở ra ngoài: trỏ tên miền về máy chủ, đặt `DOMAIN`, chạy `docker compose --profile https up -d`.
6. Điền token quảng cáo hoặc nhập CSV, đối chiếu với trình quản lý quảng cáo.
7. Rà soát quy định bảo vệ dữ liệu cá nhân trước khi nạp dữ liệu khách; bản sao lưu cũng chứa dữ liệu này và không được mã hóa.
8. Chạy song song với cách làm cũ 2 tuần.
