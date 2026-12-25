import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

from . import ai, config, connectors, dashboard, importer, metrics, security, seed
from .db import rows

config.load_env()


@asynccontextmanager
async def lifespan(_: FastAPI):
    empty = not rows("SELECT 1 FROM ad_daily LIMIT 1")  # cũng tạo database để sao lưu chạy được
    if empty and config.demo_mode():
        seed.seed()
    yield


app = FastAPI(title="GrowthOps AI", description="API vận hành marketing cho n8n, chatbot và dashboard.", lifespan=lifespan)


def require_key(x_api_key: str = Header(default="")) -> None:
    expected = config.get("API_KEY")
    if not expected or expected == "change-me":
        raise HTTPException(503, "Chưa đặt API_KEY trong .env")
    if not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(401, "Sai API key")


auth = [Depends(require_key)]
basic = HTTPBasic()


def require_login(credentials: HTTPBasicCredentials = Depends(basic)) -> str:
    """Có tài khoản riêng thì bắt buộc dùng; chưa có thì dùng mật khẩu chung DASHBOARD_PASSWORD."""
    name, password = credentials.username.strip()[:80], credentials.password
    personal = security.has_users()
    shared = config.get("DASHBOARD_PASSWORD")
    if not personal and len(shared) < 8:
        raise HTTPException(503, "Chưa tạo tài khoản hoặc đặt DASHBOARD_PASSWORD (ít nhất 8 ký tự)")
    key = f"login:{name}"
    if security.blocked(key):
        raise HTTPException(429, "Sai quá nhiều lần, thử lại sau 15 phút")
    ok = security.check_user(name, password) if personal else secrets.compare_digest(password.encode(), shared.encode())
    if not ok or not name:
        security.fail(key)
        raise HTTPException(401, "Sai tên hoặc mật khẩu", headers={"WWW-Authenticate": "Basic"})
    return name


def _same_origin(request: Request) -> None:
    # Trình duyệt tự gửi Basic auth, nên phải chặn form gửi từ trang khác (CSRF).
    if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        raise HTTPException(403, "Yêu cầu từ trang khác bị từ chối")


async def _import(kind: str, raw: bytes) -> dict:
    if kind not in importer.KINDS:
        raise HTTPException(404)
    if len(raw) > 5_000_000:
        raise HTTPException(413, "File quá 5 MB")
    try:
        return {"imported": importer.import_csv(kind, raw.decode("utf-8-sig"))}
    except (UnicodeDecodeError, ValueError) as error:
        raise HTTPException(400, str(error))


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
def home(user: str = Depends(require_login)) -> str:
    return dashboard.render()


@app.post("/upload")
async def upload(request: Request, kind: str = Form(), file: UploadFile = File(), user: str = Depends(require_login)):
    _same_origin(request)
    result = await _import(kind, await file.read(5_000_001))
    return HTMLResponse(f'<meta charset="utf-8"><p>Đã nạp {result["imported"]} dòng. <a href="/">Về dashboard</a>')


@app.post("/review/{content_id}/{decision}")
def review_form(content_id: int, decision: str, request: Request, user: str = Depends(require_login)):
    _same_origin(request)
    if decision not in ("approve", "reject"):
        raise HTTPException(404)
    ai.review_content(content_id, decision == "approve", user)
    return RedirectResponse("/", status_code=303)


@app.post("/api/sync/ads", dependencies=auth)
def sync_ads(days: int = 7) -> dict:
    return connectors.sync(max(1, min(days, 30)))


@app.post("/api/import/{kind}", dependencies=auth)
async def import_csv(kind: str, request: Request) -> dict:
    return await _import(kind, await request.body())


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
def kocs(budget: int | None = None) -> dict:
    budget = int(config.get("KOC_BUDGET", "20000000")) if budget is None else budget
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
