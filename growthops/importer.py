"""Nhập số liệu quảng cáo thật từ CSV (xuất từ Facebook/TikTok/Google/Shopee rồi đổi tên cột)."""

import csv
import io
import sys
from datetime import date
from pathlib import Path

from .connectors import drop_demo_ads
from .db import connect

TEXT = ("day", "channel", "campaign")
NUMBERS = ("spend", "impressions", "clicks", "orders", "revenue")


def import_ads(text: str) -> int:
    """Kiểm tra toàn bộ file trước khi ghi; dòng trùng (ngày, chiến dịch) được cập nhật."""
    reader = csv.DictReader(io.StringIO(text))
    missing = set(TEXT + NUMBERS) - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"Thiếu cột: {', '.join(sorted(missing))}")
    records = []
    for line, row in enumerate(reader, start=2):
        try:
            day = date.fromisoformat(row["day"].strip()).isoformat()
            channel, campaign = row["channel"].strip()[:40], row["campaign"].strip()[:120]
            values = [int(row[name]) for name in NUMBERS]
            if not channel or not campaign or min(values) < 0:
                raise ValueError
        except (ValueError, TypeError, AttributeError):
            raise ValueError(f"Dòng {line} không hợp lệ") from None
        records.append((day, channel, campaign, *values))
    if not records:
        raise ValueError("File không có dữ liệu")
    with connect() as con:
        drop_demo_ads(con)
        con.executemany("INSERT OR REPLACE INTO ad_daily VALUES(?,?,?,?,?,?,?,?)", records)
    return len(records)


def clear_demo() -> None:
    """Xóa số liệu quảng cáo mô phỏng trước khi nạp dữ liệu thật."""
    with connect() as con:
        con.execute("DELETE FROM ad_daily")


if __name__ == "__main__":
    if "--clear" in sys.argv:
        clear_demo()
    for name in (a for a in sys.argv[1:] if a != "--clear"):
        print(name, import_ads(Path(name).read_text(encoding="utf-8-sig")), "dòng")
