"""Mọi con số trên dashboard, báo cáo và cảnh báo đều tính ở đây (không để AI tự tính)."""

from datetime import date, timedelta

from .db import rows


def _ratio(a, b) -> float:
    return round(a / b, 2) if b else 0.0


def latest_day() -> str:
    return rows("SELECT MAX(day) d FROM ad_daily")[0]["d"] or date.today().isoformat()


def totals(start: str, end: str) -> dict:
    r = rows("""SELECT COALESCE(SUM(spend),0) spend, COALESCE(SUM(revenue),0) revenue, COALESCE(SUM(orders),0) orders,
                COALESCE(SUM(clicks),0) clicks, COALESCE(SUM(impressions),0) impressions
                FROM ad_daily WHERE day BETWEEN ? AND ?""", start, end)[0]
    r["roas"] = _ratio(r["revenue"], r["spend"])
    r["cpa"] = round(r["spend"] / r["orders"]) if r["orders"] else 0
    r["ctr"] = _ratio(r["clicks"] * 100, r["impressions"])
    return r


def overview(days: int = 7) -> dict:
    end = date.fromisoformat(latest_day())
    start = end - timedelta(days=days - 1)
    previous = totals((start - timedelta(days=days)).isoformat(), (start - timedelta(days=1)).isoformat())
    return {"from": start.isoformat(), "to": end.isoformat(), "current": totals(start.isoformat(), end.isoformat()),
            "previous": previous}


def daily(days: int = 30) -> list[dict]:
    data = rows("""SELECT day, SUM(spend) spend, SUM(revenue) revenue FROM ad_daily
                   GROUP BY day ORDER BY day DESC LIMIT ?""", days)
    return data[::-1]


def channels(days: int = 7) -> list[dict]:
    o = overview(days)
    data = rows("""SELECT channel, SUM(spend) spend, SUM(revenue) revenue, SUM(orders) orders FROM ad_daily
                   WHERE day BETWEEN ? AND ? GROUP BY channel""", o["from"], o["to"])
    for r in data:
        r["roas"] = _ratio(r["revenue"], r["spend"])
    return sorted(data, key=lambda r: -r["roas"])


def anomalies(drop: float = 0.35) -> list[dict]:
    """Chiến dịch có ROAS ngày mới nhất thấp hơn trung bình 7 ngày trước đó quá ngưỡng `drop`."""
    day = date.fromisoformat(latest_day())
    base = {r["campaign"]: r for r in rows(
        """SELECT campaign, SUM(spend) spend, SUM(revenue) revenue FROM ad_daily
           WHERE day BETWEEN ? AND ? GROUP BY campaign""",
        (day - timedelta(days=7)).isoformat(), (day - timedelta(days=1)).isoformat())}
    found = []
    for r in rows("SELECT campaign, channel, spend, revenue FROM ad_daily WHERE day = ?", day.isoformat()):
        b = base.get(r["campaign"])
        if not b:
            continue
        now, before = _ratio(r["revenue"], r["spend"]), _ratio(b["revenue"], b["spend"])
        if before and now < before * (1 - drop):
            found.append({"day": day.isoformat(), "campaign": r["campaign"], "channel": r["channel"], "roas": now,
                          "baseline_roas": before, "change_pct": round((now / before - 1) * 100),
                          "spend": r["spend"]})
    return found


def segments() -> list[dict]:
    """Phân nhóm RFM đơn giản: mới mua (R), số đơn (F), tổng chi (M)."""
    today = date.today()
    out: dict[str, dict] = {}
    for c in rows("SELECT customer_id, COUNT(*) f, SUM(amount) m, MAX(day) last FROM orders GROUP BY customer_id"):
        recency = (today - date.fromisoformat(c["last"])).days
        if recency <= 30 and c["f"] >= 5:
            name, action = "VIP", "Ưu đãi riêng, mời dùng thử sản phẩm mới"
        elif recency <= 30 and c["f"] >= 2:
            name, action = "Trung thành", "Gợi ý combo, tích điểm"
        elif recency <= 30:
            name, action = "Mới", "Chuỗi chăm sóc 7 ngày đầu"
        elif recency <= 90:
            name, action = "Có nguy cơ rời", "Nhắc mua lại kèm mã giảm giá"
        else:
            name, action = "Ngủ đông", "Chiến dịch kích hoạt lại, chi phí thấp"
        s = out.setdefault(name, {"segment": name, "customers": 0, "revenue": 0, "action": action})
        s["customers"] += 1
        s["revenue"] += c["m"]
    return sorted(out.values(), key=lambda s: -s["revenue"])


def koc_ranking(budget: int = 0) -> list[dict]:
    """Chấm điểm KOC: ROI thật nếu đã từng booking, nếu chưa thì ước theo tương tác trên mỗi đồng phí."""
    data = rows("""SELECT k.*, COALESCE(SUM(b.revenue),0) revenue, COALESCE(SUM(b.fee),0) paid,
                   COUNT(b.id) bookings FROM kocs k LEFT JOIN bookings b ON b.koc_id = k.id GROUP BY k.id""")
    reach = [k["followers"] * k["engagement"] / k["fee"] for k in data]
    top_reach = max(reach, default=1)
    for k, value in zip(data, reach):
        k["roi"] = _ratio(k["revenue"], k["paid"]) if k["bookings"] else None
        potential = value / top_reach * 100
        k["score"] = round(potential if k["roi"] is None else 0.4 * potential + 0.6 * min(k["roi"] / 4, 1) * 100)
    ranked = sorted(data, key=lambda k: -k["score"])
    if budget:
        picked, left = [], budget
        for k in ranked:
            if k["fee"] <= left:
                picked.append(k)
                left -= k["fee"]
        return picked
    return ranked
