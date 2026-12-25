import os
import tempfile

import pytest

os.environ.update(DB_PATH=os.path.join(tempfile.mkdtemp(), "t.db"), API_KEY="test-key", LLM_CHAIN="")

from fastapi.testclient import TestClient  # noqa: E402

from growthops import llm, metrics  # noqa: E402
from growthops.db import rows  # noqa: E402
from growthops.main import app  # noqa: E402

KEY = {"X-API-Key": "test-key"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_requires_api_key(client):
    assert client.get("/api/report").status_code == 401
    assert client.get("/api/report", headers={"X-API-Key": "wrong"}).status_code == 401


def test_dashboard_is_labelled_demo(client):
    html = client.get("/").text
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
