"""Nhập dữ liệu thật từ CSV. Toàn bộ file được kiểm tra trước khi ghi.

python -m growthops.importer [ads|orders|kocs|bookings] file.csv ...
"""

import csv
import io
import json
import re
import sys
from datetime import date
from pathlib import Path

from . import config
from .connectors import drop_demo_ads
from .db import connect


def _text(limit: int):
    def parse(value: str) -> str:
        value = value.strip()[:limit]
        if not value:
            raise ValueError
        return value

    return parse


def _int(value: str) -> int:
    """Nhận cả "1.200.000", "1,200,000 đ" kiểu file xuất từ sàn."""
    value = re.sub(r"(?i)\s|₫|đ|vnd", "", value)
    if re.fullmatch(r"\d{1,3}(([.,])\d{3})(\2\d{3})*", value):
        value = re.sub(r"[.,]", "", value)
    return int(value)


def _count(value: str) -> int:
    number = _int(value)
    if number < 0:
        raise ValueError
    return number


def _positive(value: str) -> int:
    number = _int(value)
    if number <= 0:
        raise ValueError
    return number


def _day(value: str) -> str:
    value = value.strip().split(" ")[0]  # bỏ phần giờ
    local = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", value)
    if local:
        day, month, year = map(int, local.groups())
        return date(year, month, day).isoformat()
    return date.fromisoformat(value).isoformat()


def _phone(value: str) -> str:
    digits = "".join(c for c in value if c.isdigit())
    if len(digits) < 9:
        raise ValueError
    return digits


def _rate(value: str) -> float:
    number = float(value)
    if not 0 <= number <= 1:
        raise ValueError
    return number


def _code(value: str) -> str:
    return _text(40)(value).upper()


KINDS = {
    "ads": {"day": _day, "channel": _text(40), "campaign": _text(120), "spend": _count, "impressions": _count,
            "clicks": _count, "orders": _count, "revenue": _count},
    "orders": {"code": _code, "name": _text(120), "phone": _phone, "day": _day, "amount": _count,
               "channel": _text(40), "status": _text(40)},
    "kocs": {"handle": _text(80), "platform": _text(40), "niche": _text(80), "followers": _count,
             "engagement": _rate, "fee": _positive},
    "bookings": {"handle": _text(80), "day": _day, "fee": _positive, "views": _count, "orders": _count,
                 "revenue": _count},
}


def _aliases(kind: str) -> dict[str, str]:
    """config/columns.json: {"orders": {"code": "Mã đơn hàng", ...}} để nạp thẳng file xuất, không phải đổi tên cột."""
    path = Path(config.get("COLUMNS_PATH", str(config.ROOT / "config" / "columns.json")))
    if not path.exists():
        return {}
    mapping = json.loads(path.read_text(encoding="utf-8-sig")).get(kind, {})
    return {source.strip().lower(): field for field, source in mapping.items()}


def _parse(kind: str, text: str) -> list[dict]:
    fields = KINDS[kind]
    text = text.lstrip("\ufeff")
    header = text.split("\n", 1)[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=max(",;\t", key=header.count))
    aliases = _aliases(kind)
    reader.fieldnames = [aliases.get(n.strip().lower(), n.strip().lower()) for n in reader.fieldnames or []]
    missing = set(fields) - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"Thiếu cột: {', '.join(sorted(missing))}")
    records = []
    for line, row in enumerate(reader, start=2):
        try:
            records.append({name: parse(row[name]) for name, parse in fields.items()})
        except (ValueError, TypeError, AttributeError):
            raise ValueError(f"Dòng {line} không hợp lệ") from None
    if not records:
        raise ValueError("File không có dữ liệu")
    return records


def _drop_demo(con, group: str, tables: tuple[str, ...]) -> None:
    """Lần đầu nạp dữ liệu thật thì xóa dữ liệu mô phỏng cùng nhóm."""
    if con.execute("DELETE FROM meta WHERE key = ?", (f"demo:{group}",)).rowcount:
        for table in tables:
            con.execute(f"DELETE FROM {table}")


def _write_ads(con, records):
    drop_demo_ads(con)
    con.executemany("INSERT OR REPLACE INTO ad_daily VALUES(:day,:channel,:campaign,:spend,:impressions,:clicks,:orders,:revenue)", records)


def _write_orders(con, records):
    _drop_demo(con, "orders", ("orders", "customers"))
    ids = {r["phone"]: r["id"] for r in con.execute("SELECT id, phone FROM customers")}
    for r in records:
        if r["phone"] not in ids:
            ids[r["phone"]] = con.execute("INSERT INTO customers(name, phone) VALUES(?,?)", (r["name"], r["phone"])).lastrowid
        con.execute("INSERT OR REPLACE INTO orders VALUES(?,?,?,?,?,?)",
                    (r["code"], ids[r["phone"]], r["day"], r["amount"], r["channel"], r["status"]))


def _write_kocs(con, records):
    _drop_demo(con, "kocs", ("kocs", "bookings"))
    con.executemany("""INSERT INTO kocs(handle, platform, niche, followers, engagement, fee)
        VALUES(:handle,:platform,:niche,:followers,:engagement,:fee) ON CONFLICT(handle) DO UPDATE SET
        platform=excluded.platform, niche=excluded.niche, followers=excluded.followers,
        engagement=excluded.engagement, fee=excluded.fee""", records)


def _write_bookings(con, records):
    ids = {r["handle"]: r["id"] for r in con.execute("SELECT id, handle FROM kocs")}
    unknown = sorted({r["handle"] for r in records} - set(ids))
    if unknown:
        raise ValueError(f"Chưa có KOC: {', '.join(unknown[:5])}")
    for r in records:
        con.execute("DELETE FROM bookings WHERE koc_id = ? AND day = ?", (ids[r["handle"]], r["day"]))
        con.execute("INSERT INTO bookings(koc_id, day, fee, views, orders, revenue) VALUES(?,?,?,?,?,?)",
                    (ids[r["handle"]], r["day"], r["fee"], r["views"], r["orders"], r["revenue"]))


WRITERS = {"ads": _write_ads, "orders": _write_orders, "kocs": _write_kocs, "bookings": _write_bookings}


def import_csv(kind: str, text: str) -> int:
    records = _parse(kind, text)
    with connect() as con:
        WRITERS[kind](con, records)
    return len(records)


def clear_demo() -> None:
    """Xóa số liệu quảng cáo mô phỏng trước khi nạp dữ liệu thật."""
    with connect() as con:
        con.execute("DELETE FROM ad_daily")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--clear"]
    if "--clear" in sys.argv:
        clear_demo()
    kind = args.pop(0) if args and args[0] in KINDS else "ads"
    for name in args:
        print(name, import_csv(kind, Path(name).read_text(encoding="utf-8-sig")), "dòng")
