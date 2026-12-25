"""Dashboard render phía server: stat tile, biểu đồ SVG một chuỗi (một màu, không trục kép) và bảng."""

from html import escape
from pathlib import Path

from . import config, metrics, security
from .ai import change, money
from .db import rows
from .seed import CAMPAIGNS

CSS = """
:root{--page:#f9f9f7;--card:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;--grid:#e1e0d9;--series:#2a78d6;--border:rgba(11,11,11,.1)}
@media (prefers-color-scheme:dark){:root{--page:#0d0d0d;--card:#1a1a19;--ink:#fff;--ink2:#c3c2b7;--grid:#2c2c2a;--series:#3987e5;--border:rgba(255,255,255,.1)}}
body{margin:0;background:var(--page);color:var(--ink);font:14px system-ui,"Segoe UI",sans-serif}
main{max-width:1100px;margin:auto;padding:20px}
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));margin-bottom:14px}
.two{grid-template-columns:repeat(auto-fit,minmax(min(420px,100%),1fr))}
section{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:16px;overflow-x:auto}
h1{margin:0}h2{font-size:15px;margin:0 0 10px}.sub{color:var(--ink2)}.big{font-size:28px;font-weight:600}
svg{width:100%;height:auto}svg text{fill:var(--muted);font-size:11px}.bar{fill:var(--series)}.hit:hover .bar{opacity:.7}.hit rect.bg{fill:transparent}
.body{white-space:pre-wrap}article{border-top:1px solid var(--grid);padding:10px 0}form{display:inline}button{font:inherit;padding:6px 16px;border:1px solid var(--border);border-radius:8px;background:var(--card);color:var(--ink);cursor:pointer}
table{width:100%;border-collapse:collapse}td,th{padding:6px 8px;text-align:right;border-bottom:1px solid var(--grid)}td:first-child,th:first-child{text-align:left}th{color:var(--ink2)}
"""


def short(v: float) -> str:
    return f"{v / 1e9:.1f} tỷ" if v >= 1e9 else f"{v / 1e6:.0f} tr" if v >= 1e6 else f"{v:,.0f}"


def columns(data: list[tuple[str, float]], title: str, fmt=short) -> str:
    if not data:
        return ""
    w, h, left, bottom = 520, 200, 46, 20
    top = max(v for _, v in data) or 1
    step = (w - left) / len(data)
    bw = max(2, min(24, step - 2))
    parts = []
    for frac in (0, 0.5, 1):
        y = 8 + (h - bottom - 8) * (1 - frac)
        parts.append(f'<line x1="{left}" x2="{w}" y1="{y}" y2="{y}" stroke="var(--grid)"/>'
                     f'<text x="{left - 6}" y="{y + 4}" text-anchor="end">{fmt(top * frac)}</text>')
    every = max(1, len(data) // 6)
    for i, (label, value) in enumerate(data):
        x = left + i * step + (step - bw) / 2
        bh = (h - bottom - 8) * value / top
        y, r = h - bottom - bh, min(4, bw / 2, bh)
        parts.append(
            f'<g class="hit"><title>{escape(label)}: {fmt(value)}</title><rect class="bg" x="{left + i * step}" y="0" width="{step}" height="{h - bottom}"/>'
            f'<path class="bar" d="M{x},{h - bottom}V{y + r}Q{x},{y} {x + r},{y}H{x + bw - r}Q{x + bw},{y} {x + bw},{y + r}V{h - bottom}Z"/></g>')
        if i % every == 0:
            parts.append(f'<text x="{x + bw / 2}" y="{h - 5}" text-anchor="middle">{escape(label)}</text>')
    return f'<section><h2>{escape(title)}</h2><svg viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">{"".join(parts)}</svg></section>'


def table(title: str, head: list[str], body: list[list]) -> str:
    th = "".join(f"<th>{escape(h)}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in row) + "</tr>" for row in body)
    return f"<section><h2>{escape(title)}</h2><table><tr>{th}</tr>{tr}</table></section>"


def review_queue() -> str:
    drafts = rows("SELECT id, product, channel, body, source FROM content WHERE status = 'draft' ORDER BY id DESC LIMIT 20")
    items = "".join(
        f'<article><b>#{d["id"]} · {escape(d["product"])}</b> <span class="sub">{escape(d["channel"])} · nguồn: {escape(d["source"])}</span>'
        f'<p class="body">{escape(d["body"])}</p>'
        f'<form method="post" action="/review/{d["id"]}/approve"><button>Duyệt</button></form> '
        f'<form method="post" action="/review/{d["id"]}/reject"><button>Từ chối</button></form></article>'
        for d in drafts) or '<p class="sub">Không có bản nháp nào chờ duyệt.</p>'
    return f"<section><h2>Content chờ duyệt ({len(drafts)})</h2>{items}</section>"


def data_label() -> str:
    names = [name for _, name, _, _ in CAMPAIGNS]
    demo = [label for label, found in (
        ("quảng cáo", rows(f"SELECT 1 FROM ad_daily WHERE campaign IN ({','.join('?' * len(names))}) LIMIT 1", *names)),
        ("đơn hàng và khách", rows("SELECT 1 FROM meta WHERE key = 'demo:orders'")),
        ("KOC", rows("SELECT 1 FROM meta WHERE key = 'demo:kocs'"))) if found]
    return f"Dữ liệu mô phỏng: {', '.join(demo)}" if demo else "Số liệu đã nạp"


def upload_form() -> str:
    options = "".join(f'<option value="{k}">{v}</option>' for k, v in
                      (("orders", "Đơn hàng"), ("ads", "Quảng cáo"), ("kocs", "KOC"), ("bookings", "Booking KOC")))
    return ('<section><h2>Nạp file CSV</h2><form method="post" action="/upload" enctype="multipart/form-data">'
            f'<select name="kind">{options}</select> <input type="file" name="file" accept=".csv" required> <button>Nạp</button></form></section>')


def setup_status() -> str:
    """Những việc còn thiếu để dùng thật; đủ cả thì không hiện."""
    faq = Path(config.get("FAQ_PATH", str(config.ROOT / "config" / "faq.json")))
    missing = [text for text, ok in (
        ("Tắt chế độ demo (DEMO_MODE=0)", not config.demo_mode()),
        ("Chính sách thật trong config/faq.json", faq.exists()),
        ("Số liệu quảng cáo (token trong .env hoặc nạp CSV)",
         config.get("FB_ACCESS_TOKEN") or config.get("TIKTOK_ACCESS_TOKEN") or rows("SELECT 1 FROM ad_daily LIMIT 1")),
        ("Đơn hàng (nạp CSV)", rows("SELECT 1 FROM orders LIMIT 1")),
        ("Tài khoản riêng từng người", security.has_users())) if not ok]
    if not missing:
        return ""
    items = "".join(f"<li>{escape(m)}</li>" for m in missing)
    return f'<div class="grid"><section><h2>Còn thiếu để dùng thật</h2><ul>{items}</ul></section></div>'


def render() -> str:
    o = metrics.overview(7)
    cur, prev = o["current"], o["previous"]
    tiles = "".join(
        f'<section><div class="sub">{name}</div><div class="big">{value}</div><div class="sub">{delta} so với 7 ngày trước</div></section>'
        for name, value, delta in (
            ("Doanh thu quảng cáo", short(cur["revenue"]), change(cur["revenue"], prev["revenue"])),
            ("Chi phí quảng cáo", short(cur["spend"]), change(cur["spend"], prev["spend"])),
            ("ROAS", cur["roas"], change(cur["roas"], prev["roas"])),
            ("Chi phí mỗi đơn", money(cur["cpa"]), change(cur["cpa"], prev["cpa"]))))
    alerts = "".join(f"<p>⚠️ <b>Cảnh báo</b> · {escape(a['campaign'])}: ROAS {a['roas']} ngày {a['day']}, thường là {a['baseline_roas']} ({a['change_pct']}%)</p>"
                     for a in metrics.anomalies()) or "<p>✅ Không có bất thường.</p>"
    days = metrics.daily(30)
    segs = metrics.segments()
    charts = (
        columns([(d["day"][5:], d["revenue"]) for d in days], "Doanh thu quảng cáo theo ngày (30 ngày)")
        + columns([(d["day"][5:], d["spend"]) for d in days], "Chi phí quảng cáo theo ngày (30 ngày)")
        + columns([(c["channel"], c["roas"]) for c in metrics.channels()], "ROAS theo kênh (7 ngày)", lambda v: f"{v:.1f}")
        + columns([(s["segment"], s["revenue"]) for s in segs], "Doanh thu theo nhóm khách (RFM)"))
    tables = (
        table("Kênh quảng cáo (7 ngày)", ["Kênh", "Chi phí", "Doanh thu", "Đơn", "ROAS"],
              [[c["channel"], money(c["spend"]), money(c["revenue"]), c["orders"], c["roas"]] for c in metrics.channels()])
        + table("Nhóm khách và việc cần làm", ["Nhóm", "Số khách", "Doanh thu", "Hành động"],
                [[s["segment"], s["customers"], money(s["revenue"]), s["action"]] for s in segs])
        + table("Top 10 KOC", ["KOC", "Nền tảng", "Phí", "ROI", "Điểm"],
                [[k["handle"], k["platform"], money(k["fee"]), k["roi"] if k["roi"] is not None else "chưa booking", k["score"]]
                 for k in metrics.koc_ranking()[:10]]))
    return f"""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GrowthOps AI</title><style>{CSS}</style><main><h1>GrowthOps AI</h1>
<p class="sub">{data_label()} · {o['from']} → {o['to']}</p>
<div class="grid">{tiles}</div><div class="grid"><section>{alerts}</section></div>
{setup_status()}<div class="grid">{upload_form()}</div><div class="grid">{review_queue()}</div><div class="grid two">{charts}</div><div class="grid two">{tables}</div></main></html>"""
