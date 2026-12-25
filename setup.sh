#!/bin/sh
# Tạo .env (khóa ngẫu nhiên) nếu chưa có rồi khởi động. Chạy lại an toàn.
set -e
cd "$(dirname "$0")"
secret() { LC_ALL=C tr -dc 'a-z0-9' < /dev/urandom | head -c "$1"; }
if [ ! -f .env ]; then
  password=$(secret 12)
  sed -e "s/^API_KEY=change-me/API_KEY=$(secret 32)/" -e "s/^DASHBOARD_PASSWORD=/DASHBOARD_PASSWORD=$password/" .env.example > .env
  echo "Mật khẩu dashboard: $password"
fi
docker compose up -d --build
echo "Dashboard: http://127.0.0.1:8010"
