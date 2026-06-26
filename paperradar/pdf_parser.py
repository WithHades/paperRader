"""PaperRadar PDF paper parser
Extract text from PDF, use LLM to extract structured metadata
"""
import os
import json
import re
from typing import Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def extract_text_from_pdf(pdf_path: str, max_pages: int = 5) -> str:
    """Extract text from PDF (first N pages)"""
    try:
        import fitz  # pymupdf
        doc = fitz.open(pdf_path)
        text_parts = []
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            text_parts.append(page.get_text())
        doc.close()
        return "\n".join(text_parts)
    except ImportError:
        pass

    # fallback: try pdftotext command
    try:
        import subprocess
        r = subprocess.run(
            ["pdftotext", "-l", str(max_pages), pdf_path, "-"],
            capture_output=True, text=True, timeout=30
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout
    except:
        pass

    return ""


def extract_metadata_with_llm(text: str, config: dict) -> dict:
    """Use LLM to extract metadata from paper text"""
    from paperradar.summarizer import llm_chat

    # Take first 3000 characters as context
    snippet = text[:3000]

    prompt = f"""从以下论文文本中提取元信息。严格按 JSON 返回 (不要其他文字):

{snippet}

{{
  "title": "论文完整标题",
  "authors": "作者1, 作者2, 作者3",
  "published_date": "YYYY-MM-DD 或 空字符串",
  "abstract": "摘要 (200字以内)",
  "key_contributions": ["贡献1", "贡献2"],
  "tags": "tag1,tag2,tag3",
  "relevance_score": 3
}}

relevance_score (AI infra / GPU kernel / DSL 方向): 1=无关 2=边缘 3=有参考 4=高度相关 5=核心
tags 可选: megakernel, fusion, DSL, codegen, compiler, GPU, Triton, tile, auto-tuning, polyhedral, scheduling, memory-optimization, parallel, operator, CUDA, performance, benchmark, framework, architecture
"""

    raw = llm_chat([{"role": "user", "content": prompt}], config, max_tokens=1000)

    # Parse JSON
    try:
        result = json.loads(raw)
    except:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:
                result = json.loads(m.group())
            except:
                result = {}
        else:
            result = {}

    if not result.get("title"):
        # Guess title from text (usually in the first few lines)
        lines = [l.strip() for l in text[:500].split("\n") if l.strip()]
        result["title"] = lines[0][:150] if lines else "Untitled"

    if isinstance(result.get("tags"), list):
        result["tags"] = ", ".join(result["tags"])
    if isinstance(result.get("key_contributions"), list):
        result["key_contributions"] = json.dumps(result["key_contributions"], ensure_ascii=False)

    return result


def extract_metadata_simple(text: str) -> dict:
    """Simple extraction (without LLM call)"""
    lines = [l.strip() for l in text[:1000].split("\n") if l.strip()]
    title = lines[0][:150] if lines else "Untitled"

    # Guess authors (usually a few lines after the title)
    authors = ""
    for line in lines[1:6]:
        # Author lines usually contain comma-separated names and few uppercase technical words
        if "," in line and len(line) < 200 and not any(w in line.lower() for w in ["abstract", "introduction", "http"]):
            authors = line
            break

    # Guess abstract
    abstract = ""
    abs_start = -1
    for i, line in enumerate(lines):
        if line.lower().startswith("abstract"):
            abs_start = i
            break
    if abs_start >= 0:
        abs_lines = []
        for line in lines[abs_start:abs_start + 10]:
            if line.lower().startswith("abstract"):
                line = line[8:].strip()
            if line:
                abs_lines.append(line)
            if len(" ".join(abs_lines)) > 300:
                break
        abstract = " ".join(abs_lines)[:300]

    # Guess tags
    text_lower = text.lower()
    tags = []
    tag_keywords = {
        "compiler": ["compiler", "compilation"],
        "GPU": ["gpu", "cuda", "rocm"],
        "fusion": ["fusion", "fuse"],
        "DSL": ["dsl", "domain specific"],
        "codegen": ["code gen", "codegen"],
        "Triton": ["triton"],
        "tile": ["tile", "tiling"],
        "performance": ["performance", "throughput", "speedup"],
        "parallel": ["parallel", "concurrent"],
    }
    for tag, kws in tag_keywords.items():
        for kw in kws:
            if kw in text_lower:
                tags.append(tag)
                break

    return {
        "title": title,
        "authors": authors,
        "published_date": "",
        "abstract": abstract,
        "key_contributions": json.dumps(["详见论文原文"], ensure_ascii=False),
        "tags": ", ".join(tags[:5]) if tags else "general",
        "relevance_score": 3,
    }


def parse_uploaded_pdf(pdf_path: str, config: dict = None) -> dict:
    """Parse uploaded PDF and return structured metadata"""
    text = extract_text_from_pdf(pdf_path)
    if not text:
        return {"title": "Untitled", "error": "无法提取 PDF 文本"}

    # Try LLM extraction
    if config and config.get("llm", {}).get("provider") != "mock":
        try:
            return extract_metadata_with_llm(text, config)
        except Exception as e:
            print(f"[PDF] LLM extraction failed: {e}, falling back to simple")

    return extract_metadata_simple(text)
