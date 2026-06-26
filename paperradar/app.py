"""PaperRadar - AI Infra Paper Tracking System
FastAPI main service: authentication + API + frontend
"""
import os
import sys
import json
import yaml
import asyncio
import threading
from datetime import datetime
from typing import Optional
from contextlib import asynccontextmanager

ROOT = os.path.dirname(os.path.abspath(__file__))  # paperradar/ package dir
sys.path.insert(0, ROOT)

from fastapi import FastAPI, Query, HTTPException, Request, Depends
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from paperradar import models
from paperradar import fetcher
from paperradar import summarizer
from paperradar import notifier
from paperradar import pdf_parser
from paperradar import auth


def load_config() -> dict:
    config_path = os.path.join(ROOT, "config.yaml")
    if os.path.exists(config_path):
        with open(config_path) as f:
            return yaml.safe_load(f)
    return {}


def save_config(config: dict):
    config_path = os.path.join(ROOT, "config.yaml")
    with open(config_path, "w") as f:
        yaml.dump(config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


def get_user_config(user_id: int) -> dict:
    """Get user configuration (fully independent, does not inherit global)
    Only server config (host/port) is read from global
    """
    global_cfg = load_config()
    user_cfg = models.get_all_user_config(user_id)

    server_cfg = global_cfg.get("server", {"host": "0.0.0.0", "port": 8765})
    default_dashboard = f"http://localhost:{server_cfg.get('port', 8765)}"

    # Base structure (empty defaults)
    merged = {
        "llm": {"provider": "openai", "openai": {"api_key": "", "base_url": "", "model": "", "max_tokens": 131072}, "mock": {"enabled": True}},
        "search_queries": [],
        "github_queries": [],
        "hf_queries": [],
        "hn_queries": [],
        "rss_feeds": [],
        "sources": {"arxiv": {"enabled": True}, "github": {"enabled": False}, "huggingface": {"enabled": False}, "hackernews": {"enabled": False}, "rss": {"enabled": False}},
        "notifications": {"feishu": {"enabled": False, "webhook": ""}, "wecom": {"enabled": False, "webhook": ""}, "claw": {"enabled": False, "api_url": "", "to": "", "token": ""}, "serverchan": {"enabled": False, "sendkey": ""}, "schedule_time": "09:00", "dashboard_url": default_dashboard, "template": notifier.DEFAULT_TEMPLATE, "paper_template": notifier.DEFAULT_PAPER_TEMPLATE},
        "deep_read_prompt": DEFAULT_DEEP_READ_PROMPT,
        "chat_system_prompt": DEFAULT_CHAT_PROMPT,
        "summary_language": "zh",
        "max_papers_per_query": 10,
        "min_relevance_score": 2,
        "server": global_cfg.get("server", {"host": "0.0.0.0", "port": 8765}),
    }

    # Override with user-saved configuration
    for key in ["llm", "notifications", "sources"]:
        if key in user_cfg:
            _deep_merge(merged[key], user_cfg[key])
    for key in ["search_queries", "github_queries", "hf_queries", "hn_queries", "rss_feeds",
                 "deep_read_prompt", "chat_system_prompt", "summary_language",
                 "max_papers_per_query", "min_relevance_score"]:
        if key in user_cfg:
            merged[key] = user_cfg[key]
    return merged


DEFAULT_DEEP_READ_PROMPT = """你是一个 AI Infra 领域的资深研究者。请对以下论文生成一份详细的中文精读笔记，用 HTML 格式输出。

论文标题: {title}
作者: {authors}
摘要: {abstract}

请按以下结构生成 (直接输出 HTML，不要用 ```html 包裹):

<section>
<h2>📋 论文概览</h2>
<p>一句话总结这篇论文做了什么，解决什么问题</p>
</section>

<section>
<h2>🎯 核心动机</h2>
<p>为什么要做这个工作？现有方案有什么问题？</p>
</section>

<section>
<h2>🔧 方法详解</h2>
<p>技术方案的核心思路，关键设计决策</p>
<ul>
<li>要点1</li>
<li>要点2</li>
</ul>
</section>

<section>
<h2>📊 实验结果</h2>
<p>关键实验结论，与 baseline 的对比</p>
</section>

<section>
<h2>💡 对我们的启发</h2>
<p>对 AI infra / megakernel / pypto 方向有什么启发？哪些思路可以借鉴？</p>
</section>

<section>
<h2>❓ 值得讨论的问题</h2>
<ul>
<li>问题1</li>
<li>问题2</li>
<li>问题3</li>
</ul>
</section>

<section>
<h2>🔗 相关工作</h2>
<p>与哪些论文/项目相关，建议对比阅读</p>
</section>"""

DEFAULT_CHAT_PROMPT = "你是一个 AI Infra 研究助理，正在帮助研究员阅读论文。你会基于论文的标题、摘要和精读笔记来回答问题。回答要简洁、准确、有深度。如果不确定，坦诚说明。用中文回答。"


def _deep_merge(base: dict, override: dict):
    for k, v in override.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v


# ============ Authentication Dependencies ============

def get_current_user(request: Request) -> Optional[dict]:
    """Get current user from cookie or header"""
    token = request.cookies.get("token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        return None
    payload = auth.verify_token(token)
    if not payload:
        return None
    user = models.get_user_by_id(payload["sub"])
    return user


def require_user(request: Request) -> dict:
    """Require login"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(401, "请先登录")
    if user.get("is_disabled"):
        raise HTTPException(403, "账号已被禁用")
    return user


def require_admin(request: Request) -> dict:
    """Require admin privileges"""
    user = require_user(request)
    if not user.get("is_admin"):
        raise HTTPException(403, "需要管理员权限")
    return user


# ============ Scheduled Push ============

_scheduler_running = False

def _scheduler_loop():
    global _scheduler_running
    _scheduler_running = True
    import time
    last_sent = {}

    while _scheduler_running:
        try:
            # Get all users
            conn = models.get_db()
            users = conn.execute("SELECT id FROM users").fetchall()
            conn.close()

            now = datetime.now()
            current_time = now.strftime("%H:%M")
            today = now.strftime("%Y-%m-%d")

            for u in users:
                uid = u["id"]
                key = f"{uid}-{today}"
                if key in last_sent:
                    continue

                user_cfg = get_user_config(uid)
                schedule_time = user_cfg.get("notifications", {}).get("schedule_time", "09:00")
                if current_time != schedule_time:
                    continue

                print(f"[Scheduler] Sending daily digest to user {uid}")
                papers = models.get_papers(limit=10, sort_by="relevance_score", sort_order="desc", user_id=uid)
                if papers:
                    dashboard_url = user_cfg.get("notifications", {}).get("dashboard_url", "")
                    results = notifier.send_all(papers, dashboard_url)
                    print(f"[Scheduler] Results for user {uid}: {results}")
                last_sent[key] = True

        except Exception as e:
            print(f"[Scheduler] Error: {e}")
        time.sleep(60)


def start_scheduler():
    t = threading.Thread(target=_scheduler_loop, daemon=True)
    t.start()
    print("[Scheduler] Daily notification scheduler started")


@asynccontextmanager
async def lifespan(app: FastAPI):
    models.init_db()
    print(f"[PaperRadar] Database ready at {models.DB_PATH}")
    # Auto-create root admin
    if not models.get_user_by_username("root"):
        password_hash = auth.hash_password("root1234")
        models.create_user("root", password_hash, "管理员")
        # Set is_admin
        conn = models.get_db()
        conn.execute("UPDATE users SET is_admin=1 WHERE username='root'")
        conn.commit()
        conn.close()
        print("[PaperRadar] Root user created (root / root1234)")
    start_scheduler()
    yield


app = FastAPI(title="PaperRadar", version="2.0.0", lifespan=lifespan)
CONFIG = load_config()


# ============ Auth API ============

class RegisterRequest(BaseModel):
    username: str
    password: str
    display_name: str = ""

class LoginRequest(BaseModel):
    username: str
    password: str

@app.post("/api/auth/register")
def api_register(req: RegisterRequest):
    if len(req.username) < 2 or len(req.password) < 4:
        raise HTTPException(400, "用户名至少2字符，密码至少4字符")
    if models.get_user_by_username(req.username):
        raise HTTPException(400, "用户名已存在")
    password_hash = auth.hash_password(req.password)
    user_id = models.create_user(req.username, password_hash, req.display_name)
    token = auth.create_token(user_id, req.username)
    resp = JSONResponse({"ok": True, "user": {"id": user_id, "username": req.username}})
    resp.set_cookie("token", token, max_age=30*86400, httponly=True, samesite="lax")
    return resp


@app.post("/api/auth/login")
def api_login(req: LoginRequest):
    user = models.get_user_by_username(req.username)
    if not user or not auth.verify_password(req.password, user["password_hash"]):
        raise HTTPException(401, "用户名或密码错误")
    if user.get("is_disabled"):
        raise HTTPException(403, "账号已被禁用")
    token = auth.create_token(user["id"], user["username"])
    resp = JSONResponse({"ok": True, "user": {"id": user["id"], "username": user["username"]}})
    resp.set_cookie("token", token, max_age=30*86400, httponly=True, samesite="lax")
    return resp


@app.post("/api/auth/logout")
def api_logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("token")
    return resp


@app.get("/api/auth/me")
def api_me(user=Depends(require_user)):
    return {"id": user["id"], "username": user["username"], "display_name": user["display_name"],
            "is_admin": bool(user.get("is_admin"))}


# ============ Papers API ============

@app.get("/api/papers")
def api_get_papers(
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
    sort_by: str = Query("fetched_at"), sort_order: str = Query("desc"),
    tag: Optional[str] = None, min_relevance: Optional[int] = None,
    search: Optional[str] = None, status: Optional[str] = None,
    user=Depends(require_user),
):
    papers = models.get_papers(
        limit=limit, offset=offset, sort_by=sort_by, sort_order=sort_order,
        tag=tag, min_relevance=min_relevance, search=search, status=status,
        user_id=user["id"],
    )
    return {"papers": papers, "count": len(papers)}


@app.get("/api/papers/{arxiv_id}")
def api_get_paper(arxiv_id: str, user=Depends(require_user)):
    paper = models.get_paper_by_id(arxiv_id, user_id=user["id"])
    if not paper:
        raise HTTPException(404, "Paper not found")
    return paper


@app.put("/api/papers/{arxiv_id}/status")
def api_update_status(arxiv_id: str, status: str = Query(...), notes: Optional[str] = None,
                      user=Depends(require_user)):
    models.update_paper_status(arxiv_id, status, user["id"], notes)
    return {"ok": True}


@app.get("/api/tags")
def api_get_tags(user=Depends(require_user)):
    return {"tags": models.get_all_tags(user_id=user["id"])}


@app.get("/api/stats")
def api_get_stats(user=Depends(require_user)):
    return models.get_stats(user_id=user["id"])


@app.post("/api/scan")
def api_trigger_scan(user=Depends(require_user)):
    config = get_user_config(user["id"])
    items = fetcher.fetch_all(config)
    new_count = 0
    for p in items:
        if models.get_paper_by_id(p["arxiv_id"], user_id=user["id"]):
            continue
        summary = summarizer.generate_summary(p, config)
        p.update(summary)
        models.upsert_paper(p, user_id=user["id"])
        new_count += 1
    return {"fetched": len(items), "new": new_count}


@app.post("/api/upload")
async def api_upload_paper(request: Request, user=Depends(require_user)):
    body = await request.body()
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" not in content_type:
        raise HTTPException(400, "需要 multipart/form-data")

    boundary = content_type.split("boundary=")[-1].strip()
    parts = body.split(f"--{boundary}".encode())
    file_data = None
    filename = "upload.pdf"

    for part in parts:
        if b"Content-Disposition" not in part or b'name="file"' not in part:
            continue
        header_end = part.find(b"\r\n\r\n")
        if header_end < 0:
            continue
        header = part[:header_end].decode(errors="ignore")
        file_data = part[header_end + 4:]
        if file_data.endswith(b"\r\n"):
            file_data = file_data[:-2]
        import re as _re
        m = _re.search(r'filename="([^"]+)"', header)
        if m:
            filename = m.group(1)

    if not file_data or len(file_data) < 100:
        raise HTTPException(400, "未收到有效 PDF 文件")

    import uuid, hashlib
    tmp_path = os.path.join(ROOT, "data", f"upload_{uuid.uuid4().hex[:8]}.pdf")
    os.makedirs(os.path.dirname(tmp_path), exist_ok=True)
    with open(tmp_path, "wb") as f:
        f.write(file_data)

    try:
        config = get_user_config(user["id"])
        metadata = pdf_parser.parse_uploaded_pdf(tmp_path, config)
        file_hash = hashlib.md5(file_data[:1024]).hexdigest()[:12]
        arxiv_id = f"upload-{file_hash}"

        paper = {
            "arxiv_id": arxiv_id, "title": metadata.get("title", filename),
            "authors": metadata.get("authors", ""), "abstract": metadata.get("abstract", ""),
            "published_date": metadata.get("published_date", ""), "url": "", "pdf_url": "",
            "source": "upload", "item_type": "paper", "uploaded_by": user["id"],
        }
        summary = summarizer.generate_summary(paper, config)
        paper.update(summary)
        is_new = models.upsert_paper(paper, user_id=user["id"])
        return {"ok": True, "arxiv_id": arxiv_id, "is_new": is_new, "metadata": metadata}
    except Exception as e:
        raise HTTPException(500, f"解析失败: {str(e)}")


# ============ Deep Read API ============

@app.post("/api/papers/{arxiv_id}/deep-read")
def api_generate_deep_read(arxiv_id: str, user=Depends(require_user)):
    paper = models.get_paper_by_id(arxiv_id, user_id=user["id"])
    if not paper:
        raise HTTPException(404, "Paper not found")
    config = get_user_config(user["id"])
    html = summarizer.generate_deep_read(paper, config)
    models.save_deep_read(arxiv_id, html)
    return {"ok": True, "html": html}


@app.get("/api/papers/{arxiv_id}/deep-read")
def api_get_deep_read(arxiv_id: str, user=Depends(require_user)):
    paper = models.get_paper_by_id(arxiv_id, user_id=user["id"])
    if not paper:
        raise HTTPException(404, "Paper not found")
    return {"html": paper.get("deep_read_html", ""), "generated_at": paper.get("deep_read_generated_at", "")}


# ============ Chat API ============

class ChatRequest(BaseModel):
    message: str

@app.post("/api/papers/{arxiv_id}/chat")
def api_chat(arxiv_id: str, req: ChatRequest, user=Depends(require_user)):
    paper = models.get_paper_by_id(arxiv_id, user_id=user["id"])
    if not paper:
        raise HTTPException(404, "Paper not found")
    models.add_chat_message(arxiv_id, "user", req.message, user["id"])
    history = models.get_chat_history(arxiv_id, user["id"])
    config = get_user_config(user["id"])
    reply = summarizer.chat_about_paper(arxiv_id, req.message, paper, history, config)
    models.add_chat_message(arxiv_id, "assistant", reply, user["id"])
    return {"reply": reply}


@app.get("/api/papers/{arxiv_id}/chat")
def api_get_chat_history(arxiv_id: str, user=Depends(require_user)):
    history = models.get_chat_history(arxiv_id, user["id"])
    return {"messages": history}


# ============ Notification API ============

class NotifyTestRequest(BaseModel):
    channel: str

@app.post("/api/notifications/test")
def api_test_notification(req: NotifyTestRequest, user=Depends(require_user)):
    config = get_user_config(user["id"])
    papers = models.get_papers(limit=5, sort_by="relevance_score", sort_order="desc", user_id=user["id"])
    if not papers:
        return {"ok": False, "error": "没有论文可以推送"}
    dashboard_url = config.get("notifications", {}).get("dashboard_url", "")
    base_url = config.get("notifications", {}).get("dashboard_url", "")
    fn = {"feishu": notifier.send_feishu, "wecom": notifier.send_wecom, "claw": notifier.send_claw, "serverchan": notifier.send_serverchan}
    if req.channel not in fn:
        raise HTTPException(400, f"Unknown channel: {req.channel}")
    return fn[req.channel](papers, dashboard_url, base_url, config)


@app.post("/api/notifications/send")
def api_send_notification(user=Depends(require_user)):
    config = get_user_config(user["id"])
    papers = models.get_papers(limit=10, sort_by="relevance_score", sort_order="desc", user_id=user["id"])
    if not papers:
        return {"ok": False, "error": "没有论文可以推送"}
    dashboard_url = config.get("notifications", {}).get("dashboard_url", "")
    return notifier.send_all(papers, dashboard_url, dashboard_url, config)


@app.get("/api/notifications/status")
def api_notification_status(user=Depends(require_user)):
    config = get_user_config(user["id"])
    notif = config.get("notifications", {})
    return {
        "feishu": {"enabled": notif.get("feishu", {}).get("enabled", False), "configured": bool(notif.get("feishu", {}).get("webhook"))},
        "wecom": {"enabled": notif.get("wecom", {}).get("enabled", False), "configured": bool(notif.get("wecom", {}).get("webhook"))},
        "claw": {"enabled": notif.get("claw", {}).get("enabled", False), "configured": bool(notif.get("claw", {}).get("api_url"))},
        "serverchan": {"enabled": notif.get("serverchan", {}).get("enabled", False), "configured": bool(notif.get("serverchan", {}).get("sendkey"))},
        "schedule_time": notif.get("schedule_time", "09:00"),
        "dashboard_url": notif.get("dashboard_url", ""),
    }


# ============ Config API (per-user) ============

@app.get("/api/config")
def api_get_config(user=Depends(require_user)):
    config = get_user_config(user["id"])
    safe = json.loads(json.dumps(config))
    for provider in safe.get("llm", {}):
        if isinstance(safe["llm"][provider], dict) and "api_key" in safe["llm"][provider]:
            key = safe["llm"][provider]["api_key"]
            if key:
                safe["llm"][provider]["api_key"] = key[:8] + "..." if len(key) > 8 else "***"
    for ch in safe.get("notifications", {}):
        if isinstance(safe["notifications"][ch], dict):
            for k in ["webhook", "sendkey", "api_url", "token"]:
                if k in safe["notifications"][ch] and safe["notifications"][ch][k]:
                    val = safe["notifications"][ch][k]
                    safe["notifications"][ch][k] = val[:12] + "..." if len(val) > 12 else "***"
    return safe


class ConfigUpdate(BaseModel):
    config: dict

@app.put("/api/config")
def api_update_config(req: ConfigUpdate, user=Depends(require_user)):
    # Save user-level configuration
    user_cfg = {}
    new = req.config

    for key in ["llm", "notifications", "sources"]:
        if key in new:
            user_cfg[key] = new[key]
            # Strip whitespace from sensitive fields
            if key == "llm":
                for p in user_cfg[key]:
                    if isinstance(user_cfg[key][p], dict):
                        for k in ["api_key", "base_url", "model"]:
                            if k in user_cfg[key][p] and isinstance(user_cfg[key][p][k], str):
                                user_cfg[key][p][k] = user_cfg[key][p][k].strip()
            # Remove masked API keys
            if key == "llm":
                for p in user_cfg[key]:
                    if isinstance(user_cfg[key][p], dict):
                        for k in ["api_key"]:
                            if k in user_cfg[key][p] and user_cfg[key][p][k] and "..." in user_cfg[key][p][k]:
                                del user_cfg[key][p][k]

    for key in ["search_queries", "github_queries", "hf_queries", "hn_queries", "rss_feeds",
                 "deep_read_prompt", "chat_system_prompt"]:
        if key in new:
            user_cfg[key] = new[key]

    models.set_user_configs(user["id"], user_cfg)
    return {"ok": True}


# ============ Admin API ============

@app.get("/api/admin/users")
def api_admin_list_users(user=Depends(require_admin)):
    return {"users": models.get_all_users()}


class AdminDisableRequest(BaseModel):
    user_id: int
    disabled: bool

@app.post("/api/admin/disable")
def api_admin_disable_user(req: AdminDisableRequest, user=Depends(require_admin)):
    if req.user_id == user["id"]:
        raise HTTPException(400, "不能禁用自己")
    models.set_user_disabled(req.user_id, req.disabled)
    return {"ok": True}


class AdminResetPasswordRequest(BaseModel):
    user_id: int
    new_password: str

@app.post("/api/admin/reset-password")
def api_admin_reset_password(req: AdminResetPasswordRequest, user=Depends(require_admin)):
    if len(req.new_password) < 4:
        raise HTTPException(400, "密码至少4字符")
    password_hash = auth.hash_password(req.new_password)
    models.set_user_password(req.user_id, password_hash)
    return {"ok": True}


class AdminDeleteRequest(BaseModel):
    user_id: int

@app.post("/api/admin/delete")
def api_admin_delete_user(req: AdminDeleteRequest, user=Depends(require_admin)):
    if req.user_id == user["id"]:
        raise HTTPException(400, "不能删除自己")
    models.delete_user(req.user_id)
    return {"ok": True}


@app.get("/admin", response_class=HTMLResponse)
def serve_admin_page():
    return _serve_html("admin.html")


# ============ Frontend Pages ============

@app.get("/", response_class=HTMLResponse)
def serve_index():
    return _serve_html("index.html")

@app.get("/paper/{arxiv_id}", response_class=HTMLResponse)
def serve_paper_page(arxiv_id: str):
    return _serve_html("paper.html")

@app.get("/settings", response_class=HTMLResponse)
def serve_settings_page():
    return _serve_html("settings.html")

@app.get("/login", response_class=HTMLResponse)
def serve_login_page():
    return _serve_html("login.html")

def _serve_html(filename: str) -> str:
    html_path = os.path.join(ROOT, "templates", filename)
    if os.path.exists(html_path):
        with open(html_path) as f:
            return f.read()
    return f"<h1>404</h1><p>{filename} not found</p>"


if __name__ == "__main__":
    import uvicorn
    host = CONFIG.get("server", {}).get("host", "0.0.0.0")
    port = CONFIG.get("server", {}).get("port", 8765)
    print(f"[PaperRadar] Starting at http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)
