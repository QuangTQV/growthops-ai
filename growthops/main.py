import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from . import ai, config, dashboard, metrics, seed
from .db import rows

config.load_env()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not rows("SELECT 1 FROM ad_daily LIMIT 1"):
        seed.seed()
    yield


app = FastAPI(title="GrowthOps AI", description="API vận hành marketing cho n8n, chatbot và dashboard (dữ liệu mô phỏng).", lifespan=lifespan)


def require_key(x_api_key: str = Header(default="")) -> None:
    expected = config.get("API_KEY")
    if not expected or expected == "change-me":
        raise HTTPException(503, "Chưa đặt API_KEY trong .env")
    if not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(401, "Sai API key")


auth = [Depends(require_key)]


class ContentIn(BaseModel):
    product: str = Field(min_length=2, max_length=120)
    channel: str = Field(default="Facebook", max_length=30)
    notes: str = Field(default="", max_length=1000)


class ReviewIn(BaseModel):
    approve: bool
    reviewer: str = Field(min_length=2, max_length=80)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return dashboard.render()


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/report", dependencies=auth)
def report(days: int = 1) -> dict:
    return ai.report(max(1, min(days, 30)))


@app.get("/api/alerts", dependencies=auth)
def alerts() -> dict:
    found = metrics.anomalies()
    text = "\n".join(f"⚠️ {a['campaign']}: ROAS {a['roas']} (thường {a['baseline_roas']}, {a['change_pct']}%)" for a in found)
    return {"count": len(found), "text": text, "alerts": found}


@app.get("/api/kocs", dependencies=auth)
def kocs(budget: int = 0) -> dict:
    picked = metrics.koc_ranking(max(0, budget))[:10]
    return {"kocs": picked, "text": "\n".join(f"{k['handle']} · {k['platform']} · {ai.money(k['fee'])} · điểm {k['score']}" for k in picked)}


@app.post("/api/content", dependencies=auth)
def content(body: ContentIn) -> dict:
    return ai.draft_content(body.product, body.channel, body.notes)


@app.post("/api/content/{content_id}/review", dependencies=auth)
def review(content_id: int, body: ReviewIn) -> dict:
    result = ai.review_content(content_id, body.approve, body.reviewer)
    if not result:
        raise HTTPException(409, "Bản nháp không tồn tại hoặc đã được duyệt")
    return result


@app.post("/api/chat", dependencies=auth)
def chat(body: ChatIn) -> dict:
    return ai.chat(body.message)
