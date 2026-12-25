import httpx

from growthops import connectors, seed
from growthops.db import rows


def test_sync_reads_both_platforms_and_replaces_demo_ads(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "c.db"))
    for key in ("FB_ACCESS_TOKEN", "FB_AD_ACCOUNT_ID", "TIKTOK_ACCESS_TOKEN", "TIKTOK_ADVERTISER_ID"):
        monkeypatch.setenv(key, "x")
    seed.seed()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "graph.facebook.com":
            assert request.headers["authorization"] == "Bearer x" and "access_token" not in str(request.url)
            row = {"date_start": "2026-12-20", "campaign_name": "A", "spend": "1000.4", "impressions": "10", "clicks": "2",
                   "actions": [{"action_type": "purchase", "value": "3"}, {"action_type": "omni_purchase", "value": "3"}],
                   "action_values": [{"action_type": "omni_purchase", "value": "5000"}]}
            if "after" in request.url.params:
                return httpx.Response(200, json={"data": [dict(row, date_start="2026-12-21")]})
            return httpx.Response(200, json={"data": [row], "paging": {"next": str(request.url) + "&after=1"}})
        item = {"dimensions": {"campaign_id": "1", "stat_time_day": "2026-12-20 00:00:00"},
                "metrics": {"campaign_name": "B", "spend": "200", "impressions": "5", "clicks": "1",
                            "complete_payment": "1", "total_complete_payment_rate": "900"}}
        return httpx.Response(200, json={"code": 0, "data": {"list": [item], "page_info": {"total_page": 1}}})

    result = connectors.sync(client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert result["synced"] == {"facebook": 2, "tiktok": 1} and not result["errors"]
    saved = rows("SELECT campaign, orders, revenue FROM ad_daily WHERE channel IN ('Facebook','TikTok') ORDER BY campaign, day")
    assert saved == [{"campaign": "FB - A", "orders": 3, "revenue": 5000}] * 2 + [{"campaign": "TT - B", "orders": 1, "revenue": 900}]


def test_failed_sync_keeps_data_and_hides_token(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "c.db"))
    monkeypatch.setenv("FB_ACCESS_TOKEN", "secret-token")
    monkeypatch.setenv("FB_AD_ACCOUNT_ID", "act_1")
    monkeypatch.delenv("TIKTOK_ACCESS_TOKEN", raising=False)
    seed.seed()
    before = rows("SELECT COUNT(*) n FROM ad_daily")
    transport = httpx.MockTransport(lambda r: httpx.Response(400, json={"error": {"message": "Invalid OAuth token"}}))
    result = connectors.sync(client=httpx.Client(transport=transport))
    assert "Invalid OAuth" in result["errors"]["facebook"] and "secret-token" not in str(result)
    assert result["skipped"] == ["tiktok"] and rows("SELECT COUNT(*) n FROM ad_daily") == before
