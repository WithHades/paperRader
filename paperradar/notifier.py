"""PaperRadar notification module
Supports: Feishu (webhook) / WeCom (webhook) / WeChat personal claw / ServerChan
Supports custom message templates
"""
import json
import os
import urllib.request
from datetime import datetime
from typing import Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Default notification template
DEFAULT_TEMPLATE = """📡 PaperRadar 每日推送 ({time})

共 {count} 篇新论文，其中 {high_count} 篇高度相关 ⭐

{papers}

🔗 查看完整列表: {dashboard}"""

DEFAULT_PAPER_TEMPLATE = """{fire} [{index}] {title}
   相关度: {stars} ({relevance}/5)
   摘要: {summary}
   链接: {link}
   精读: {view}

{deep_read}"""


def _load_config() -> dict:
    config_path = os.path.join(ROOT, "config.yaml")
    try:
        import yaml
        with open(config_path) as f:
            return yaml.safe_load(f)
    except ImportError:
        return {}


def _post_json(url: str, data: dict, headers: dict = None, timeout: int = 30) -> dict:
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    h = {"Content-Type": "application/json"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=body, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except Exception as e:
        return {"error": str(e)}


# ============ Template Rendering ============

def _html_to_text(html: str) -> str:
    """Simple HTML to plain text conversion"""
    if not html:
        return ""
    import re
    text = re.sub(r'<br\s*/?>', '\n', html)
    text = re.sub(r'</(p|div|section|li|h\d)>', '\n', text)
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def render_template(template: str, paper_template: str, papers: list[dict],
                    dashboard_url: str = "", base_url: str = "",
                    deep_reads: dict = None) -> str:
    """Render notification template"""
    now = datetime.now()
    time_str = now.strftime("%Y-%m-%d %H:%M")

    high_count = sum(1 for p in papers if p.get("relevance_score", 0) >= 4)

    # Render each paper
    paper_lines = []
    for i, p in enumerate(papers[:10], 1):
        rel = p.get("relevance_score", 0)
        fire = "🔥" if rel >= 4 else "📄"
        stars = "⭐" * rel
        title = p.get("title", "")
        summary = (p.get("summary_zh", "") or p.get("abstract", ""))[:120]
        arxiv_id = p.get("arxiv_id", "")
        link = p.get("url", "") or f"https://arxiv.org/abs/{arxiv_id}"

        # Deep read page link
        if base_url and arxiv_id:
            view = f"{base_url}/paper/{arxiv_id}"
        else:
            view = link

        # Deep read content (HTML to plain text)
        deep_read_html = (deep_reads or {}).get(arxiv_id, "")
        deep_read = _html_to_text(deep_read_html) if deep_read_html else "(精读未生成)"

        line = paper_template.format(
            index=i, fire=fire, title=title, stars=stars, relevance=rel,
            summary=summary, link=link, view=view, arxiv_id=arxiv_id,
            authors=p.get("authors", ""), tags=p.get("tags", ""),
            deep_read=deep_read,
        )
        paper_lines.append(line)

    papers_text = "\n\n".join(paper_lines)

    return template.format(
        time=time_str,
        count=len(papers),
        high_count=high_count,
        papers=papers_text,
        dashboard=dashboard_url or "(未配置)",
        date=now.strftime("%Y-%m-%d"),
        year=now.strftime("%Y"),
        month=now.strftime("%m"),
        day=now.strftime("%d"),
    )


# ============ Feishu Card ============

def _build_feishu_card(papers: list[dict], dashboard_url: str = "",
                       base_url: str = "", paper_template: str = "") -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    elements = [
        {"tag": "markdown", "content": f"**📊 共 {len(papers)} 篇新论文**"},
        {"tag": "hr"}
    ]

    for i, p in enumerate(papers[:8], 1):
        rel = p.get("relevance_score", 0)
        title = p.get("title", "")
        summary = (p.get("summary_zh", "") or p.get("abstract", ""))[:100]
        arxiv_id = p.get("arxiv_id", "")
        url = p.get("url", "") or f"https://arxiv.org/abs/{arxiv_id}"
        view = f"{base_url}/paper/{arxiv_id}" if base_url else url
        fire = "🔥" if rel >= 4 else "📄"

        md = f"**{fire} [{title}]({url})**\n相关度: {'⭐' * rel} ({rel}/5)"
        if summary:
            md += f"\n{summary}"
        if base_url:
            md += f"\n[📖 精读笔记]({view})"
        elements.append({"tag": "markdown", "content": md})
        if i < min(len(papers), 8):
            elements.append({"tag": "hr"})

    if dashboard_url:
        elements.append({"tag": "hr"})
        elements.append({
            "tag": "action",
            "actions": [{"tag": "button", "text": {"tag": "plain_text", "content": "🔗 查看完整列表"},
                         "type": "primary", "url": dashboard_url}]
        })

    return {
        "msg_type": "interactive",
        "card": {
            "header": {"title": {"tag": "plain_text", "content": f"📡 PaperRadar 每日推送 ({today})"}, "template": "blue"},
            "elements": elements
        }
    }


def _build_wecom_markdown(papers: list[dict], dashboard_url: str = "",
                          base_url: str = "") -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    lines = [f"# 📡 PaperRadar 每日推送 ({today})", f"> 共 **{len(papers)}** 篇新论文\n"]
    for i, p in enumerate(papers[:8], 1):
        rel = p.get("relevance_score", 0)
        title = p.get("title", "")
        summary = (p.get("summary_zh", "") or p.get("abstract", ""))[:80]
        url = p.get("url", "")
        view = f"{base_url}/paper/{p.get('arxiv_id','')}" if base_url else ""
        fire = "🔥" if rel >= 4 else "📄"
        lines.append(f"**{fire} [{title}]({url})**")
        lines.append(f"> 相关度: {'⭐' * rel} ({rel}/5)")
        if summary:
            lines.append(f"> {summary}")
        if view:
            lines.append(f"> [📖 精读笔记]({view})")
        lines.append("")
    if dashboard_url:
        lines.append(f"[🔗 查看完整列表]({dashboard_url})")
    return "\n".join(lines)


# ============ Send Notifications ============

def send_feishu(papers: list[dict], dashboard_url: str = "",
                base_url: str = "", config: dict = None, deep_reads: dict = None) -> dict:
    notif = (config or _load_config()).get("notifications", {}).get("feishu", {})
    webhook = notif.get("webhook", "")
    if not webhook:
        return {"ok": False, "error": "飞书 webhook 未配置"}
    card = _build_feishu_card(papers, dashboard_url, base_url)
    result = _post_json(webhook, card)
    if result.get("code") == 0 or result.get("StatusCode") == 0:
        return {"ok": True, "message": "飞书消息发送成功"}
    return {"ok": False, "error": f"飞书返回: {result}"}


def send_wecom(papers: list[dict], dashboard_url: str = "",
               base_url: str = "", config: dict = None, deep_reads: dict = None) -> dict:
    notif = (config or _load_config()).get("notifications", {}).get("wecom", {})
    webhook = notif.get("webhook", "")
    if not webhook:
        return {"ok": False, "error": "企业微信 webhook 未配置"}
    md = _build_wecom_markdown(papers, dashboard_url, base_url)
    result = _post_json(webhook, {"msgtype": "markdown", "markdown": {"content": md}})
    if result.get("errcode") == 0:
        return {"ok": True, "message": "企业微信消息发送成功"}
    return {"ok": False, "error": f"企业微信返回: {result}"}


def send_claw(papers: list[dict], dashboard_url: str = "",
              base_url: str = "", config: dict = None, deep_reads: dict = None) -> dict:
    notif = (config or _load_config()).get("notifications", {}).get("claw", {})
    api_url = notif.get("api_url", "")
    if not api_url:
        return {"ok": False, "error": "claw API 地址未配置"}
    to = notif.get("to", "")
    if not to:
        return {"ok": False, "error": "claw 接收人未配置"}

    # Use template rendering
    template = notif.get("template", DEFAULT_TEMPLATE)
    paper_template = notif.get("paper_template", DEFAULT_PAPER_TEMPLATE)
    text = render_template(template, paper_template, papers, dashboard_url, base_url, deep_reads)

    payload = {"to": to, "type": "text", "content": text}
    extra_headers = {}
    token = notif.get("token", "")
    if token:
        extra_headers["Authorization"] = f"Bearer {token}"
    result = _post_json(api_url, payload, extra_headers)
    if result.get("error"):
        return {"ok": False, "error": f"claw 返回: {result}"}
    return {"ok": True, "message": "claw 消息发送成功"}


def send_serverchan(papers: list[dict], dashboard_url: str = "",
                    base_url: str = "", config: dict = None, deep_reads: dict = None) -> dict:
    notif = (config or _load_config()).get("notifications", {}).get("serverchan", {})
    sendkey = notif.get("sendkey", "")
    if not sendkey:
        return {"ok": False, "error": "Server酱 SendKey 未配置"}

    today = datetime.now().strftime("%Y-%m-%d")
    title = f"PaperRadar 每日推送 ({today})"

    template = notif.get("template", DEFAULT_TEMPLATE)
    paper_template = notif.get("paper_template", DEFAULT_PAPER_TEMPLATE)
    desp = render_template(template, paper_template, papers, dashboard_url, base_url, deep_reads)
    desp = desp.replace("\n", "\n\n")

    url = f"https://sctapi.ftqq.com/{sendkey}.send"
    result = _post_json(url, {"title": title, "desp": desp})
    if result.get("code") == 0:
        return {"ok": True, "message": "Server酱消息发送成功"}
    return {"ok": False, "error": f"Server酱返回: {result}"}


def send_all(papers: list[dict], dashboard_url: str = "",
             base_url: str = "", config: dict = None) -> dict:
    cfg = config or _load_config()
    notif = cfg.get("notifications", {})

    # Get deep read content
    from paperradar import models as _models
    deep_reads = {}
    for p in papers:
        arxiv_id = p.get("arxiv_id", "")
        if arxiv_id:
            paper = _models.get_paper_by_id(arxiv_id)
            if paper and paper.get("deep_read_html"):
                deep_reads[arxiv_id] = paper["deep_read_html"]

    results = {}
    channels = {
        "feishu": send_feishu,
        "wecom": send_wecom,
        "claw": send_claw,
        "serverchan": send_serverchan,
    }
    for name, fn in channels.items():
        ch_config = notif.get(name, {})
        if ch_config.get("enabled") and (ch_config.get("webhook") or ch_config.get("sendkey") or ch_config.get("api_url")):
            results[name] = fn(papers, dashboard_url, base_url, cfg, deep_reads)
        else:
            results[name] = {"ok": False, "skipped": True, "reason": "未启用或未配置"}
    return results
