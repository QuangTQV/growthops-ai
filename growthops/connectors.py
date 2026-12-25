"""Lấy số liệu quảng cáo thật từ Meta Marketing API và TikTok API for Business (chỉ đọc)."""

import json
from datetime import date, timedelta

import httpx

from . import config
from .db import connect
from .seed import CAMPAIGNS

FB_HOST = "https://graph.facebook.com"
TIKTOK_URL = "https://business-api.tiktok.com/open_api/v1.3/report/integrated/get/"


class SyncError(Exception):
    """Thông báo lỗi an toàn để trả ra ngoài (không chứa URL hay token)."""


def _get(client: httpx.Client, url: str, **kwargs) -> dict:
    try:
        response = client.get(url, **kwargs)
        data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise SyncError(f"không kết nối được ({type(error).__name__})") from None
    if response.status_code >= 400:
        raise SyncError(f"HTTP {response.status_code}: {str(data.get('error', {}).get('message', ''))[:200]}")
    return data


def _purchase(actions: list | None) -> float:
    """Lấy một loại duy nhất; cộng các action_type lại sẽ đếm trùng đơn."""
    found = {a["action_type"]: float(a["value"]) for a in actions or []}
    return found.get("omni_purchase", found.get("purchase", 0.0))


def fetch_facebook(client: httpx.Client, since: date, until: date) -> list[tuple]:
    token, account = config.get("FB_ACCESS_TOKEN"), config.get("FB_AD_ACCOUNT_ID").removeprefix("act_")
    url = f"{FB_HOST}/{config.get('FB_API_VERSION', 'v26.0')}/act_{account}/insights"
    params = {"level": "campaign", "time_increment": 1, "limit": 200,
              "fields": "campaign_name,spend,impressions,clicks,actions,action_values",
              "time_range": json.dumps({"since": since.isoformat(), "until": until.isoformat()})}
    out = []
    while url:
        page = _get(client, url, params=params, headers={"Authorization": f"Bearer {token}"})
        for r in page.get("data", []):
            out.append((r["date_start"], "Facebook", f"FB - {r['campaign_name']}", round(float(r.get("spend", 0))),
                        int(r.get("impressions", 0)), int(r.get("clicks", 0)),
                        round(_purchase(r.get("actions"))), round(_purchase(r.get("action_values")))))
        url, params = page.get("paging", {}).get("next"), None
        if url and not url.startswith(FB_HOST + "/"):
            raise SyncError("địa chỉ trang kế tiếp không hợp lệ")
    return out


def fetch_tiktok(client: httpx.Client, since: date, until: date) -> list[tuple]:
    """Chuyển đổi theo pixel website. `total_complete_payment_rate` là tên TikTok đặt cho TỔNG GIÁ TRỊ thanh toán."""
    out, page, pages = [], 1, 1
    while page <= pages:
        data = _get(client, TIKTOK_URL, headers={"Access-Token": config.get("TIKTOK_ACCESS_TOKEN")}, params={
            "advertiser_id": config.get("TIKTOK_ADVERTISER_ID"), "report_type": "BASIC", "data_level": "AUCTION_CAMPAIGN",
            "dimensions": json.dumps(["campaign_id", "stat_time_day"]),
            "metrics": json.dumps(["campaign_name", "spend", "impressions", "clicks", "complete_payment",
                                   "total_complete_payment_rate"]),
            "start_date": since.isoformat(), "end_date": until.isoformat(), "page": page, "page_size": 200})
        if data.get("code") != 0:
            raise SyncError(f"TikTok: {str(data.get('message', ''))[:200]}")
        for r in data["data"].get("list", []):
            m = r["metrics"]
            out.append((r["dimensions"]["stat_time_day"][:10], "TikTok", f"TT - {m['campaign_name']}",
                        round(float(m["spend"])), int(m["impressions"]), int(m["clicks"]),
                        int(float(m.get("complete_payment", 0))), round(float(m.get("total_complete_payment_rate", 0)))))
        pages = data["data"].get("page_info", {}).get("total_page", 1)
        page += 1
    return out


SOURCES = {
    "facebook": (fetch_facebook, ("FB_ACCESS_TOKEN", "FB_AD_ACCOUNT_ID")),
    "tiktok": (fetch_tiktok, ("TIKTOK_ACCESS_TOKEN", "TIKTOK_ADVERTISER_ID")),
}


def drop_demo_ads(con) -> None:
    """Không trộn số mô phỏng với số thật."""
    con.executemany("DELETE FROM ad_daily WHERE campaign = ?", [(name,) for _, name, _, _ in CAMPAIGNS])


def sync(days: int = 7, client: httpx.Client | None = None) -> dict:
    """Kéo lại nhiều ngày vì nền tảng còn cập nhật chuyển đổi muộn. Ngày hôm nay chưa trọn nên bỏ qua."""
    until = date.today() - timedelta(days=1)
    since = until - timedelta(days=days - 1)
    result: dict = {"synced": {}, "errors": {}, "skipped": []}
    records = []
    with client or httpx.Client(timeout=60) as http:
        for name, (fetch, required) in SOURCES.items():
            if not all(config.get(key) for key in required):
                result["skipped"].append(name)
                continue
            try:
                got = fetch(http, since, until)
            except SyncError as error:
                result["errors"][name] = str(error)
            except (KeyError, TypeError, ValueError):
                result["errors"][name] = "phản hồi không đúng định dạng mong đợi"
            else:
                result["synced"][name] = len(got)
                records += got
    if records:
        with connect() as con:
            drop_demo_ads(con)
            con.executemany("INSERT OR REPLACE INTO ad_daily VALUES(?,?,?,?,?,?,?,?)", records)
    result["text"] = ("⚠️ Đồng bộ quảng cáo lỗi: " + "; ".join(f"{k}: {v}" for k, v in result["errors"].items())
                      if result["errors"] else "")
    return result
