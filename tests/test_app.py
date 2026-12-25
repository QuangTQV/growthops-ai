import os
import tempfile

import pytest

os.environ.update(DB_PATH=os.path.join(tempfile.mkdtemp(), "t.db"), API_KEY="test-key", LLM_CHAIN="",
                  DASHBOARD_PASSWORD="test-password",
                  DEMO_MODE="1")

from fastapi.testclient import TestClient  # noqa: E402

from growthops import llm, metrics  # noqa: E402
from growthops.db import rows  # noqa: E402
from growthops.main import app  # noqa: E402

KEY = {"X-API-Key": "test-key"}
LOGIN = ("Lan", "test-password")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_requires_api_key(client):
    assert client.get("/api/report").status_code == 401
    assert client.get("/api/report", headers={"X-API-Key": "wrong"}).status_code == 401


def test_dashboard_is_labelled_demo(client):
    assert client.get("/").status_code == 401
    assert client.get("/", auth=("Lan", "sai")).status_code == 401
    html = client.get("/", auth=LOGIN).text
    assert "Dữ liệu mô phỏng" in html and "<svg" in html
    assert rows("SELECT phone FROM customers LIMIT 1")[0]["phone"] not in html


def test_planted_anomaly_is_detected(client):
    alerts = client.get("/api/alerts", headers=KEY).json()
    assert [a["channel"] for a in alerts["alerts"]] == ["TikTok"]


def test_report_works_without_ai(client):
    report = client.get("/api/report", headers=KEY).json()
    assert report["source"] == "template" and "ROAS" in report["text"]


def test_koc_budget_is_respected(client):
    picked = metrics.koc_ranking(20_000_000)
    assert picked and sum(k["fee"] for k in picked) <= 20_000_000


def test_content_needs_human_review_once(client):
    draft = client.post("/api/content", headers=KEY, json={"product": "Nước giặt demo"}).json()
    assert draft["status"] == "draft"
    url = f"/api/content/{draft['id']}/review"
    assert client.post(url, headers=KEY, json={"approve": True, "reviewer": "Lan"}).json()["status"] == "approved"
    assert client.post(url, headers=KEY, json={"approve": False, "reviewer": "Lan"}).status_code == 409


def test_order_lookup_requires_matching_phone(client):
    order = rows("SELECT o.code, c.phone FROM orders o JOIN customers c ON c.id=o.customer_id LIMIT 1")[0]
    ask = lambda m: client.post("/api/chat", headers=KEY, json={"message": m}).json()
    assert "4 số cuối" in ask(f"đơn {order['code']} đâu rồi")["reply"]
    wrong = f"{(int(order['phone'][-4:]) + 1) % 10000:04d}"
    assert ask(f"{order['code']} {wrong}")["handoff"]
    assert order["code"] in ask(f"{order['code']} {order['phone'][-4:]}")["reply"]


def test_chat_faq_and_handoff(client):
    ask = lambda m: client.post("/api/chat", headers=KEY, json={"message": m}).json()
    assert not ask("giao hàng bao lâu?")["handoff"]
    assert ask("cho mình hỏi về tuyển đại lý")["handoff"]


def test_llm_falls_back_to_next_provider(monkeypatch):
    def broken(system, user):
        raise RuntimeError("down")

    monkeypatch.setenv("LLM_CHAIN", "anthropic,local")
    monkeypatch.setitem(llm.PROVIDERS, "anthropic", broken)
    monkeypatch.setitem(llm.PROVIDERS, "local", lambda s, u: "ok")
    assert llm.complete("s", "u") == ("ok", "local")


def test_review_from_dashboard_blocks_cross_site(client):
    draft = client.post("/api/content", headers=KEY, json={"product": "<script>x</script>"}).json()
    assert "<script>x" not in client.get("/", auth=LOGIN).text
    url = f"/review/{draft['id']}/approve"
    assert client.post(url, auth=LOGIN, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.post(url, auth=LOGIN, follow_redirects=False).status_code == 303
    assert rows("SELECT status, reviewed_by FROM content WHERE id = ?", draft["id"]) == [{"status": "approved", "reviewed_by": "Lan"}]


def test_csv_import_is_all_or_nothing(client):
    head = "day,channel,campaign,spend,impressions,clicks,orders,revenue\n"
    good = "2020-01-01,Facebook,Thu nghiem,100,10,1,1,500\n"
    count = lambda: rows("SELECT COUNT(*) n FROM ad_daily WHERE campaign = 'Thu nghiem'")[0]["n"]
    post = lambda body: client.post("/api/import/ads", headers=KEY, content=body.encode())
    assert post(head + good + "sai,Facebook,x,1,1,1,1,1\n").status_code == 400 and count() == 0
    assert post("day,spend\n").status_code == 400
    assert post(head + good).json() == {"imported": 1} and post(head + good).status_code == 200 and count() == 1
    assert client.post("/api/import/ads", content=b"x").status_code == 401


def test_upload_from_dashboard(client):
    csv = b"day,channel,campaign,spend,impressions,clicks,orders,revenue\n2020-02-01,Web,Tai len,1,1,1,1,1\n"
    send = lambda **kw: client.post("/upload", data={"kind": "ads"}, files={"file": ("a.csv", csv)}, **kw)
    assert send().status_code == 401
    assert send(auth=LOGIN, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert "1 dòng" in send(auth=LOGIN).text
