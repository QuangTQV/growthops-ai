import pytest

from growthops import ai, backup, importer, security, seed
from growthops.db import rows

ORDERS = "code,name,phone,day,amount,channel,status\nAB123,Lan,0901234567,2026-12-20,100000,Shopee,Đang giao\n"


@pytest.fixture(autouse=True)
def fresh(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "p.db"))
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("FAQ_PATH", str(tmp_path / "faq.json"))
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("LLM_CHAIN", "")


def test_no_policy_file_means_handoff():
    assert ai.chat("giao hàng bao lâu?")["handoff"]
    assert "Chưa có số liệu" in ai.report()["text"]


def test_real_orders_replace_demo_and_lookup_is_rate_limited(monkeypatch):
    monkeypatch.setenv("ORDER_CODE_PATTERN", r"AB\d{3}")
    seed.seed()
    importer.import_csv("orders", ORDERS)
    assert rows("SELECT code FROM orders") == [{"code": "AB123"}]
    assert "Đang giao" in ai.chat("đơn ab123 4567")["reply"]
    for guess in range(5):
        ai.chat(f"AB123 {1000 + guess}")
    assert ai.chat("AB123 4567")["handoff"]


def test_koc_and_booking_import():
    importer.import_csv("kocs", "handle,platform,niche,followers,engagement,fee\n@a,TikTok,Nhà,1000,0.05,500000\n")
    booking = "handle,day,fee,views,orders,revenue\n{},2026-12-01,500000,100,2,900000\n"
    importer.import_csv("bookings", booking.format("@a"))
    importer.import_csv("bookings", booking.format("@a"))
    assert rows("SELECT COUNT(*) n FROM bookings") == [{"n": 1}]
    with pytest.raises(ValueError):
        importer.import_csv("bookings", booking.format("@khong-co"))


def test_personal_accounts_and_backup():
    security.set_user("lan", "mat-khau-dai")
    assert security.check_user("lan", "mat-khau-dai") and not security.check_user("lan", "sai-mat-khau")
    assert backup.backup().stat().st_size > 0


def test_raw_export_with_column_mapping(monkeypatch, tmp_path):
    mapping = tmp_path / "columns.json"
    mapping.write_text('{"orders": {"code": "Mã đơn hàng", "name": "Người mua", "phone": "SĐT", "day": "Ngày đặt",'
                       ' "amount": "Tổng tiền", "channel": "Kênh", "status": "Trạng thái"}}', encoding="utf-8")
    monkeypatch.setenv("COLUMNS_PATH", str(mapping))
    importer.import_csv("orders", "\ufeffMã đơn hàng;Người mua;SĐT;Ngày đặt;Tổng tiền;Kênh;Trạng thái\n"
                        "x1;Lan;+84 901 234 567;25/12/2026 10:30;1.200.000 đ;Shopee;Đã giao\n")
    assert rows("SELECT code, day, amount FROM orders") == [{"code": "X1", "day": "2026-12-25", "amount": 1200000}]


def test_chat_understands_unaccented_text_without_ai(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    for question in ("giao hang bao lau vay", "shop cho doi tra khong", "co chuyen khoan duoc ko"):
        assert not ai.chat(question)["handoff"], question
    assert ai.chat("minh doi lau qua")["handoff"]  # "đợi", không phải "đổi"


def test_chat_uses_ai_with_all_policies_and_hides_phone(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    seen = []
    answers = iter([("Dạ 3–5 ngày ạ.", "local"), ("CHUYEN_NHAN_VIEN", "local")])
    monkeypatch.setattr(ai.llm, "complete", lambda system, user: seen.append(user) or next(answers))
    assert ai.chat("e o tinh thi may hom toi, sdt 0901 234 567") == {"reply": "Dạ 3–5 ngày ạ.", "handoff": False}
    assert "COD" in seen[0] and "234" not in seen[0]
    assert ai.chat("cho mình làm đại lý")["handoff"]
