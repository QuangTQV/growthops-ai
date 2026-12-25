# Bàn giao và bảo trì

| Việc | Cách làm |
| --- | --- |
| Xem log | `docker compose logs app n8n --tail 100` |
| Khởi động lại | `docker compose restart` |
| Sao lưu | Volume `growthops-ai_appdata` (dữ liệu) và `growthops-ai_n8ndata` (workflow, credential) |
| Đổi API key | Sửa `.env`, chạy `docker compose up -d` |
| Sửa workflow | Sửa `n8n/build.py`, chạy `python n8n/build.py`, import lại |
| Thêm câu hỏi chatbot | Sửa `FAQ` trong `growthops/ai.py` |
| Đổi ngưỡng cảnh báo | Tham số `drop` của `anomalies()` trong `growthops/metrics.py` |

## Việc cần làm khi đưa vào doanh nghiệp thật
1. Thay `seed.py` bằng connector lấy dữ liệu từ nền tảng quảng cáo và sàn, ghi vào đúng các bảng trong `db.py`.
2. Đặt sau HTTPS; thay mật khẩu chung bằng tài khoản từng người.
3. Rà soát quy định bảo vệ dữ liệu cá nhân trước khi nạp dữ liệu khách.
4. Chạy song song với cách làm cũ 2 tuần để đối chiếu số liệu.
