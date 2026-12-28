import asyncio
import hashlib
import hmac
import json
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from config import ALLOWED_ORIGIN, BOT_USERNAME, CONTROL_BOT_TOKEN, APP_URL, SESSION_SECRET
from database import init_db, get_conn, get_settings, update_settings, get_today_stats
from security import (
    verify_password,
    check_login_rate_limit,
    record_failed_login,
    clear_failed_logins,
    create_token,
    require_auth,
)
from agent.scheduler import scheduler
from agent.tg_client import get_account_info

init_db()

_BOT_WEBHOOK_SECRET = (
    hashlib.sha256(f"{CONTROL_BOT_TOKEN}:{SESSION_SECRET}".encode("utf-8")).hexdigest()[:24]
    if CONTROL_BOT_TOKEN
    else ""
)


def _tg_bot_post_sync(method: str, payload: dict):
    if not CONTROL_BOT_TOKEN:
        return
    url = f"https://api.telegram.org/bot{CONTROL_BOT_TOKEN}/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


async def _tg_bot_post(method: str, payload: dict):
    try:
        await asyncio.to_thread(_tg_bot_post_sync, method, payload)
    except Exception:
        pass


async def _setup_control_bot():
    if not CONTROL_BOT_TOKEN or not APP_URL.startswith("https://"):
        return
    webhook_url = f"{APP_URL}/api/tg-webhook/{_BOT_WEBHOOK_SECRET}"
    await _tg_bot_post("setWebhook", {"url": webhook_url, "allowed_updates": ["message"]})
    await _tg_bot_post(
        "setChatMenuButton",
        {
            "menu_button": {
                "type": "web_app",
                "text": "🚀 Запустити",
                "web_app": {"url": APP_URL},
            }
        },
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if CONTROL_BOT_TOKEN:
        asyncio.create_task(_setup_control_bot())
    if get_settings().get("running"):
        scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(
    title="GiftKit Agent Cloud API",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)

origins = [o.strip() for o in ALLOWED_ORIGIN.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


FRONTEND_INDEX = Path(__file__).resolve().parent.parent / "frontend" / "index.html"


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def serve_frontend():
    if FRONTEND_INDEX.is_file():
        return FileResponse(FRONTEND_INDEX, media_type="text/html")
    return {"ok": True}


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/cron-tick")
async def cron_tick(key: str = ""):
    if not key or not hmac.compare_digest(key, SESSION_SECRET):
        raise HTTPException(status_code=403, detail="Forbidden")
    settings = get_settings()
    if not settings.get("running"):
        return {"ok": True, "skipped": "paused"}
    if scheduler._in_sleep_window(settings):
        return {"ok": True, "skipped": "sleep_window"}
    asyncio.create_task(scheduler.run_single_session())
    return {"ok": True, "started": True}


@app.post("/api/tg-webhook/{secret}")
async def tg_webhook(secret: str, request: Request):
    if not CONTROL_BOT_TOKEN or secret != _BOT_WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        upd = await request.json()
    except Exception:
        return {"ok": True}
    msg = upd.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    if chat_id:
        await _tg_bot_post(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": (
                    "👋 <b>Вітаю в GiftKit Agent!</b>\n\n"
                    "Твоя особиста панель керування AI-агентом готова до роботи.\n"
                    "Натисни кнопку нижче, щоб відкрити Mini App 👇"
                ),
                "parse_mode": "HTML",
                "reply_markup": {
                    "inline_keyboard": [[
                        {"text": "🚀 Запустити", "web_app": {"url": APP_URL}}
                    ]]
                },
            },
        )
    return {"ok": True}


class LoginIn(BaseModel):
    password: str


@app.post("/api/login")
def login(body: LoginIn, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    check_login_rate_limit(client_ip)
    if not verify_password(body.password):
        record_failed_login(client_ip)
        raise HTTPException(status_code=401, detail="Невірний пароль")
    clear_failed_logins(client_ip)
    return {"ok": True, "token": create_token()}


@app.get("/api/state")
async def state(request: Request):
    require_auth(request)
    tg_info = await get_account_info()
    with get_conn() as conn:
        chats = [dict(r) for r in conn.execute("SELECT * FROM chats ORDER BY id DESC").fetchall()]
        topics = [dict(r) for r in conn.execute("SELECT * FROM topics ORDER BY id DESC").fetchall()]
        threads = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM threads WHERE active = 1 ORDER BY updated_ts DESC LIMIT 20"
            ).fetchall()
        ]
        logs = [dict(r) for r in conn.execute("SELECT * FROM logs ORDER BY id DESC LIMIT 50").fetchall()]
    return {
        "status": scheduler.status_text,
        "next_run_ts": scheduler.next_run_ts,
        "tg_account": tg_info,
        "bot_username": BOT_USERNAME,
        "today": get_today_stats(),
        "settings": get_settings(),
        "chats": chats,
        "topics": topics,
        "threads": threads,
        "logs": logs,
    }


@app.post("/api/settings")
def save_settings(patch: dict, request: Request):
    require_auth(request)
    update_settings(patch)
    if patch.get("running") is True:
        scheduler.start()
    elif patch.get("running") is False:
        scheduler.stop()
    return {"ok": True}


@app.post("/api/run-now")
async def run_now(request: Request):
    require_auth(request)
    asyncio.create_task(scheduler.run_single_session())
    return {"ok": True}


class ChatIn(BaseModel):
    username: str
    kind: str = "chat"


@app.post("/api/chats")
def add_chat(body: ChatIn, request: Request):
    require_auth(request)
    u = (
        body.username.strip()
        .replace("https://t.me/s/", "")
        .replace("http://t.me/s/", "")
        .replace("https://t.me/", "")
        .replace("http://t.me/", "")
        .replace("t.me/", "")
        .split("?")[0]
        .strip("/")
    )
    if not u:
        raise HTTPException(status_code=400, detail="Empty username")
    if not u.startswith("@") and not u.startswith("+"):
        u = "@" + u
    kind = "channel" if body.kind == "channel" else "chat"
    with get_conn() as conn:
        conn.execute("INSERT OR IGNORE INTO chats (username, kind) VALUES (?, ?)", (u, kind))
    return {"ok": True}


@app.post("/api/chats/{chat_id}/toggle")
def toggle_chat(chat_id: int, request: Request):
    require_auth(request)
    with get_conn() as conn:
        conn.execute("UPDATE chats SET enabled = 1 - enabled WHERE id = ?", (chat_id,))
    return {"ok": True}


@app.delete("/api/chats/{chat_id}")
def delete_chat(chat_id: int, request: Request):
    require_auth(request)
    with get_conn() as conn:
        conn.execute("DELETE FROM chats WHERE id = ?", (chat_id,))
    return {"ok": True}


class TopicIn(BaseModel):
    title: str
    category: str = "evergreen"


@app.post("/api/topics")
def add_topic(body: TopicIn, request: Request):
    require_auth(request)
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Empty topic")
    cat = "dynamic" if body.category == "dynamic" else "evergreen"
    with get_conn() as conn:
        conn.execute("INSERT INTO topics (title, category) VALUES (?, ?)", (title, cat))
    return {"ok": True}


@app.delete("/api/topics/{topic_id}")
def delete_topic(topic_id: int, request: Request):
    require_auth(request)
    with get_conn() as conn:
        conn.execute("DELETE FROM topics WHERE id = ?", (topic_id,))
    return {"ok": True}


@app.post("/api/threads/{thread_id}/close")
def close_thread(thread_id: int, request: Request):
    require_auth(request)
    with get_conn() as conn:
        conn.execute("UPDATE threads SET active = 0 WHERE id = ?", (thread_id,))
    return {"ok": True}
