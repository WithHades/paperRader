"""PaperRadar LLM call layer
Provides: summary generation, deep read generation, chat conversation
"""
import json
import os
import urllib.request
from typing import Optional, Iterator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ============ Low-level LLM Calls ============

def _load_config() -> dict:
    config_path = os.path.join(ROOT, "config.yaml")
    try:
        import yaml
        with open(config_path) as f:
            return yaml.safe_load(f)
    except ImportError:
        return {"llm": {"provider": "mock"}}


def llm_chat(messages: list[dict], config: Optional[dict] = None,
             temperature: float = 0.3, max_tokens: int = 0,
             stream: bool = False) -> str:
    """Unified LLM call entry point
    messages: [{"role": "system"/"user"/"assistant", "content": "..."}]
    Returns the complete reply text
    max_tokens: 0 = use config value, fallback 131072
    """
    if config is None:
        config = _load_config()

    # Read max_tokens from config if not specified
    if max_tokens <= 0:
        max_tokens = config.get("llm", {}).get("openai", {}).get("max_tokens", 131072)
        if not max_tokens or max_tokens <= 0:
            max_tokens = 131072

    provider = config.get("llm", {}).get("provider", "mock")

    if provider == "mock":
        return _mock_llm(messages)

    if provider == "openai":
        return _call_openai(messages, config, temperature, max_tokens)
    elif provider == "anthropic":
        return _call_anthropic(messages, config, temperature, max_tokens)

    return _mock_llm(messages)


def _call_openai(messages, config, temperature, max_tokens) -> str:
    oc = config.get("llm", {}).get("openai", {})
    api_key = oc.get("api_key") or os.environ.get("OPENAI_API_KEY", "")
    base_url = oc.get("base_url") or "https://api.openai.com/v1"
    model = oc.get("model", "gpt-4o-mini")
    if not api_key:
        return "[错误] 未配置 OpenAI API Key"

    url = f"{base_url.rstrip('/')}/chat/completions"
    body = json.dumps({
        "model": model, "messages": messages,
        "temperature": temperature, "max_tokens": max_tokens,
    }).encode()
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    })
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read())
            return data["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode()[:200]
        except:
            pass
        return f"[LLM Error] HTTP {e.code}: {body}"
    except Exception as e:
        return f"[LLM Error] {e}"


def _call_local(messages, config, temperature, max_tokens) -> str:
    lc = config.get("llm", {}).get("local", {})
    base_url = lc.get("base_url", "http://localhost:8000/v1")
    model = lc.get("model", "default")
    api_key = lc.get("api_key", "not-needed")

    url = f"{base_url.rstrip('/')}/chat/completions"
    body = json.dumps({
        "model": model, "messages": messages,
        "temperature": temperature, "max_tokens": max_tokens,
    }).encode()
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    })
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            data = json.loads(resp.read())
            return data["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        body = ""
        try: body = e.read().decode()[:200]
        except: pass
        return f"[LLM Error] HTTP {e.code}: {body}"
    except Exception as e:
        return f"[LLM Error] {e}"


def _call_anthropic(messages, config, temperature, max_tokens) -> str:
    ac = config.get("llm", {}).get("anthropic", config.get("llm", {}).get("openai", {}))
    api_key = ac.get("api_key") or os.environ.get("ANTHROPIC_API_KEY", "")
    model = ac.get("model", "claude-3-5-haiku-20241022")
    if not api_key:
        return "[错误] 未配置 Anthropic API Key"

    url = "https://api.anthropic.com/v1/messages"
    # Anthropic's system message is at the top level
    system_msg = ""
    chat_msgs = []
    for m in messages:
        if m["role"] == "system":
            system_msg = m["content"]
        else:
            chat_msgs.append(m)

    body_dict = {
        "model": model, "messages": chat_msgs,
        "max_tokens": max_tokens, "temperature": temperature,
    }
    if system_msg:
        body_dict["system"] = system_msg

    body = json.dumps(body_dict).encode()
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    })
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read())
            return data["content"][0]["text"]
    except urllib.error.HTTPError as e:
        body = ""
        try: body = e.read().decode()[:200]
        except: pass
        return f"[LLM Error] HTTP {e.code}: {body}"
    except Exception as e:
        return f"[LLM Error] {e}"


def _mock_llm(messages) -> str:
    user_msg = messages[-1]["content"] if messages else ""
    return f"[Mock 模式] 收到 {len(messages)} 条消息。最后一条: {user_msg[:100]}...请配置 LLM provider 以获取真实回复。"


# ============ Summary Generation ============

SUMMARY_PROMPT = """你是一个 AI Infra 领域的研究助理。请对以下论文生成中文摘要。

论文标题: {title}
作者: {authors}
摘要: {abstract}

请严格按 JSON 格式返回 (不要有其他文字):
{{
  "summary_zh": "一段 2-3 句话的中文总结",
  "key_contributions": ["贡献1", "贡献2", "贡献3"],
  "relevance_score": 3,
  "tags": "tag1,tag2,tag3"
}}

relevance_score 评分 (针对 AI infra / GPU kernel / DSL):
  1=无关  2=边缘  3=有参考价值  4=高度相关  5=核心论文

tags 可选: megakernel, fusion, DSL, codegen, compiler, GPU, Triton, tile,
auto-tuning, polyhedral, scheduling, memory-optimization, parallel,
operator, CUDA, performance, benchmark, framework, architecture
"""


def generate_summary(paper: dict, config: Optional[dict] = None) -> dict:
    if config is None:
        config = _load_config()

    if config.get("llm", {}).get("provider") == "mock":
        return _mock_summary(paper)

    prompt = SUMMARY_PROMPT.format(
        title=paper.get("title", ""),
        authors=paper.get("authors", ""),
        abstract=paper.get("abstract", ""),
    )
    raw = llm_chat([{"role": "user", "content": prompt}], config)
    result = _parse_json(raw)

    if result is None:
        return _mock_summary(paper)

    if isinstance(result.get("tags"), list):
        result["tags"] = ", ".join(result["tags"])
    if isinstance(result.get("key_contributions"), list):
        result["key_contributions"] = json.dumps(result["key_contributions"], ensure_ascii=False)

    return {
        "summary_zh": result.get("summary_zh", ""),
        "summary_en": result.get("summary_en", ""),
        "key_contributions": result.get("key_contributions", "[]"),
        "relevance_score": result.get("relevance_score", 3),
        "tags": result.get("tags", ""),
    }


def _mock_summary(paper: dict) -> dict:
    abstract = paper.get("abstract", "")
    title = paper.get("title", "")
    text = (title + " " + abstract).lower()
    tags = []
    tag_keywords = {
        "megakernel": ["mega kernel", "megakernel"],
        "fusion": ["fusion", "fuse", "merging kernel"],
        "DSL": ["dsl", "domain specific"],
        "codegen": ["code gen", "codegen", "code generation"],
        "compiler": ["compiler", "compilation"],
        "GPU": ["gpu", "cuda", "rocm"],
        "Triton": ["triton"],
        "tile": ["tile", "tiling", "tilelang"],
        "auto-tuning": ["auto-tun", "autotun"],
        "polyhedral": ["polyhedral"],
        "scheduling": ["schedul"],
        "memory-optimization": ["memory", "shared memory"],
        "parallel": ["parallel", "concurrent"],
        "performance": ["performance", "throughput", "speedup"],
    }
    for tag, kws in tag_keywords.items():
        for kw in kws:
            if kw in text:
                tags.append(tag)
                break

    relevance = 1
    for kw in ["gpu kernel", "kernel fusion", "dsl", "code generation", "compiler", "triton", "tile", "megakernel"]:
        if kw in text:
            relevance = max(relevance, 4)
            break
    for kw in ["gpu", "parallel", "performance", "scheduling"]:
        if kw in text:
            relevance = max(relevance, 3)
            break

    zh = abstract[:200] + "..." if len(abstract) > 200 else abstract
    return {
        "summary_zh": f"[自动提取] {zh}",
        "summary_en": f"[Auto-extracted] {zh}",
        "key_contributions": json.dumps(["详见论文原文"], ensure_ascii=False),
        "relevance_score": relevance,
        "tags": ", ".join(tags[:5]) if tags else "general",
    }


# ============ Deep Read Generation ============

def generate_deep_read(paper: dict, config: Optional[dict] = None) -> str:
    """Generate deep read HTML"""
    if config is None:
        config = _load_config()

    if config.get("llm", {}).get("provider") == "mock":
        return _mock_deep_read(paper)

    prompt_template = config.get("deep_read_prompt", "")
    prompt = prompt_template.format(
        title=paper.get("title", ""),
        authors=paper.get("authors", ""),
        abstract=paper.get("abstract", ""),
    )

    html = llm_chat([{"role": "user", "content": prompt}], config)

    # If LLM returned an error message, wrap it nicely
    if html.startswith("[LLM") or html.startswith("[Error"):
        return f'<section><h2>Error</h2><p style="color:#f85149">{html}</p></section>'

    # Clean up possible markdown code block wrapping
    html = html.strip()
    if html.startswith("```html"):
        html = html[7:]
    if html.startswith("```"):
        html = html[3:]
    if html.endswith("```"):
        html = html[:-3]

    return html.strip()


def _mock_deep_read(paper: dict) -> str:
    title = paper.get("title", "")
    abstract = paper.get("abstract", "")
    authors = paper.get("authors", "")
    contributions = paper.get("key_contributions", "[]")
    try:
        contribs = json.loads(contributions)
    except:
        contribs = [contributions]

    return f"""
<section>
<h2>📋 论文概览</h2>
<p><strong>{title}</strong></p>
<p>作者: {authors}</p>
<p>[Mock 模式] 请配置 LLM provider 以生成详细精读内容。</p>
</section>

<section>
<h2>📝 摘要</h2>
<p>{abstract}</p>
</section>

<section>
<h2>💡 核心贡献</h2>
<ul>
{''.join(f'<li>{c}</li>' for c in contribs)}
</ul>
</section>
"""


# ============ Chat ============

def chat_about_paper(arxiv_id: str, user_message: str, paper: dict,
                     chat_history: list[dict], config: Optional[dict] = None) -> str:
    """Chat based on paper context"""
    if config is None:
        config = _load_config()

    system_prompt = config.get("chat_system_prompt", "你是一个 AI 研究助理。")
    system_prompt += f"\n\n当前论文信息:\n标题: {paper.get('title','')}\n摘要: {paper.get('abstract','')}"

    if paper.get("deep_read_html"):
        system_prompt += f"\n\n精读笔记:\n{paper.get('deep_read_html','')[:3000]}"

    messages = [{"role": "system", "content": system_prompt}]
    for h in chat_history[-10:]:  # Last 10 rounds
        messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": user_message})

    return llm_chat(messages, config, max_tokens=2048)


# ============ Utility Functions ============

def _parse_json(text: str) -> Optional[dict]:
    import re
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1:
        try:
            return json.loads(text[start:end+1])
        except:
            pass
    return None
