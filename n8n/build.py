"""Sinh các workflow n8n: python n8n/build.py"""

import json
import uuid
from pathlib import Path

HERE = Path(__file__).parent
API = "http://app:8000"
CALLER = "={{ $json.headers['x-api-key'] || '' }}"


def node(name, kind, version, x, params, **extra):
    return {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, name)), "name": name, "type": f"n8n-nodes-base.{kind}",
            "typeVersion": version, "position": [x, 300], "parameters": params, **extra}


def http(name, path, x, body=None, caller_key=False):
    params = {"url": f"={API}{path}", "sendHeaders": True,
              "headerParameters": {"parameters": [{"name": "X-API-Key", "value": CALLER if caller_key else "={{ $env.API_KEY }}"}]}, "options": {}}
    if body:
        params.update({"method": "POST", "sendBody": True, "specifyBody": "json", "jsonBody": body})
    if caller_key:
        # Webhook: chuyển tiếp khóa của người gọi để API tự xác thực; trả nguyên mã lỗi về cho họ.
        params["options"] = {"response": {"response": {"fullResponse": True, "neverError": True}}}
        return node(name, "httpRequest", 4.1, x, params)
    return node(name, "httpRequest", 4.1, x, params, retryOnFail=True, maxTries=3, waitBetweenTries=5000)


def schedule(cron):
    return node("Lịch chạy", "scheduleTrigger", 1.1, 0, {"rule": {"interval": [{"field": "cronExpression", "expression": cron}]}})


def telegram(x):
    return node("Gửi Telegram", "telegram", 1.1, x, {"chatId": "={{ $env.TELEGRAM_CHAT_ID }}", "text": "={{ $json.text }}",
                                                    "additionalFields": {"appendAttribution": False}},
                credentials={"telegramApi": {"id": "growthopstelegram", "name": "Telegram"}})


def webhook(path):
    return node("Webhook", "webhook", 1.1, 0, {"httpMethod": "POST", "path": path, "responseMode": "responseNode",
                                              "options": {}}, webhookId=path)


def respond(x):
    return node("Trả kết quả", "respondToWebhook", 1, x, {"respondWith": "json", "responseBody": "={{ JSON.stringify($json.body) }}",
                                              "options": {"responseCode": "={{ $json.statusCode }}"}})


def workflow(file, title, nodes):
    links = {a["name"]: {"main": [[{"node": b["name"], "type": "main", "index": 0}]]} for a, b in zip(nodes, nodes[1:])}
    data = {"id": file.replace("-", "")[:16], "name": title, "nodes": nodes, "connections": links, "active": False,
            "settings": {"timezone": "Asia/Ho_Chi_Minh"}}
    (HERE / "workflows").mkdir(exist_ok=True)
    (HERE / "workflows" / f"{file}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


has_alert = node("Có cảnh báo?", "if", 1, 500, {"conditions": {"number": [{"value1": "={{ $json.count }}", "operation": "larger", "value2": 0}]}})

sync = http("Đồng bộ quảng cáo", "/api/sync/ads?days=7", 250)
sync["parameters"]["method"] = "POST"
sync_failed = node("Có lỗi?", "if", 1, 500, {"conditions": {"string": [{"value1": "={{ $json.text }}", "operation": "isNotEmpty"}]}})
workflow("ads-sync", "Đồng bộ số liệu quảng cáo", [schedule("0 7 * * *"), sync, sync_failed, telegram(750)])
workflow("daily-report", "Báo cáo marketing mỗi sáng", [schedule("0 8 * * *"), http("Lấy báo cáo", "/api/report?days=1", 250), telegram(500)])
workflow("ads-alert", "Cảnh báo quảng cáo bất thường", [schedule("0 9,14 * * *"), http("Kiểm tra ROAS", "/api/alerts", 250), has_alert, telegram(750)])
workflow("koc-weekly", "Gợi ý KOC hằng tuần", [schedule("0 9 * * 1"), http("Chọn KOC", "/api/kocs?budget=20000000", 250), telegram(500)])
workflow("content-draft", "Tạo nháp content", [webhook("content"), http("Viết nháp", "/api/content", 250, "={{ JSON.stringify($json.body) }}", True), respond(500)])
workflow("chatbot", "Chatbot chăm sóc khách", [webhook("chat"), http("Hỏi trợ lý", "/api/chat", 250, "={{ JSON.stringify($json.body) }}", True), respond(500)])
