"""Sinh dữ liệu MÔ PHỎNG cho một shop FMCG giả định (không phải dữ liệu thật)."""

import random
import sys
from datetime import date, timedelta

from .db import connect

CAMPAIGNS = [
    ("Facebook", "FB - Nước giặt xả", 900_000, 3.6),
    ("Facebook", "FB - Retargeting", 400_000, 5.2),
    ("TikTok", "TikTok - Video review", 1_100_000, 3.0),
    ("Google", "Google - Từ khóa thương hiệu", 300_000, 6.5),
    ("Shopee", "Shopee Ads - Combo", 700_000, 4.1),
]


def seed(today: date | None = None, days: int = 60) -> None:
    today = today or date.today()
    rnd = random.Random(42)
    with connect() as con:
        for table in ("ad_daily", "customers", "orders", "kocs", "bookings", "content"):
            con.execute(f"DELETE FROM {table}")
        con.executemany("INSERT OR IGNORE INTO meta VALUES(?)", [("demo:orders",), ("demo:kocs",)])
        for offset in range(days, 0, -1):
            day = today - timedelta(days=offset)
            for channel, name, budget, roas in CAMPAIGNS:
                spend = int(budget * rnd.uniform(0.8, 1.2))
                real = roas * rnd.uniform(0.85, 1.15)
                # Sự cố cài sẵn để thử cảnh báo: ROAS TikTok sụt mạnh ngày hôm qua.
                if offset == 1 and channel == "TikTok":
                    spend, real = int(spend * 1.3), real * 0.35
                revenue = int(spend * real)
                clicks = int(spend / rnd.uniform(1800, 3200))
                con.execute("INSERT INTO ad_daily VALUES(?,?,?,?,?,?,?,?)",
                            (day.isoformat(), channel, name, spend, clicks * rnd.randint(35, 60), clicks,
                             max(1, revenue // 215_000), revenue))
        for cid in range(1, 401):
            con.execute("INSERT INTO customers VALUES(?,?,?)",
                        (cid, f"Khách {cid:03d}", f"09{rnd.randint(0, 99_999_999):08d}"))
        for n in range(1, 1501):
            # Phân bố lệch: một nhóm nhỏ khách mua rất nhiều, giống thực tế bán lẻ.
            cid = min(400, int(rnd.paretovariate(1.1) * rnd.randint(1, 60)))
            age = int(rnd.triangular(0, 180, 10))
            status = rnd.choice(["Đã giao", "Đang giao", "Đang chuẩn bị"]) if age < 4 else "Đã giao"
            con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?)",
                        (f"DH{n:05d}", cid, (today - timedelta(days=age)).isoformat(),
                         rnd.randrange(89_000, 520_000, 1000), rnd.choice(["Website", "Shopee", "TikTok Shop"]), status))
        for kid in range(1, 25):
            followers = rnd.choice([8_000, 25_000, 60_000, 150_000, 400_000]) + rnd.randint(0, 5000)
            engagement = round(rnd.uniform(0.012, 0.095), 4)
            fee = int(followers * rnd.uniform(25, 70) // 1000 * 1000)
            con.execute("INSERT INTO kocs VALUES(?,?,?,?,?,?,?)",
                        (kid, f"@koc_demo_{kid:02d}", rnd.choice(["TikTok", "Facebook", "YouTube"]),
                         rnd.choice(["Gia đình", "Mẹ và bé", "Review gia dụng", "Làm đẹp"]), followers, engagement, fee))
            if kid <= 14:
                views = int(followers * rnd.uniform(0.3, 1.8))
                orders = int(views * engagement * rnd.uniform(0.02, 0.12))
                con.execute("INSERT INTO bookings(koc_id, day, fee, views, orders, revenue) VALUES(?,?,?,?,?,?)",
                            (kid, (today - timedelta(days=rnd.randint(5, 50))).isoformat(), fee, views, orders,
                             orders * rnd.randint(150_000, 280_000)))


def clear_all() -> None:
    """Xóa toàn bộ dữ liệu nghiệp vụ (dùng khi chuyển từ demo sang thật). Giữ tài khoản đăng nhập."""
    with connect() as con:
        for table in ("ad_daily", "customers", "orders", "kocs", "bookings", "content", "meta", "failures"):
            con.execute(f"DELETE FROM {table}")


if __name__ == "__main__":
    if "--clear" in sys.argv:
        clear_all()
        print("Đã xóa dữ liệu.")
    else:
        seed()
        print("Đã sinh dữ liệu mô phỏng.")
