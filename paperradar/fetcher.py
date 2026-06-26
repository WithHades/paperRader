"""PaperRadar multi-source content fetcher
Supports: arXiv papers / GitHub repos / HuggingFace models & datasets / HackerNews / RSS
"""
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import json
import time
import re
from typing import Optional
from datetime import datetime, timedelta


# ============ Common Utilities ============

def _fetch_url(url: str, headers: dict = None, timeout: int = 30) -> bytes:
    h = {"User-Agent": "PaperRadar/1.0"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# ============ arXiv ============

ARXIV_API = "https://export.arxiv.org/api/query"
S2_API = "https://api.semanticscholar.org/graph/v1"
NS = {"a": "http://www.w3.org/2005/Atom"}


def search_arxiv(query: str, max_results: int = 10) -> list[dict]:
    """Search arXiv papers"""
    params = urllib.parse.urlencode({
        "search_query": f"all:{query}",
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    })
    try:
        data = _fetch_url(f"{ARXIV_API}?{params}")
    except Exception as e:
        print(f"[arXiv] Search error for '{query}': {e}")
        return []

    root = ET.fromstring(data)
    papers = []
    for entry in root.findall("a:entry", NS):
        raw_id = entry.find("a:id", NS).text.strip()
        arxiv_id = re.sub(r"v\d+$", "", raw_id.split("/abs/")[-1])
        title = entry.find("a:title", NS).text.strip().replace("\n", " ").replace("  ", " ")
        abstract = entry.find("a:summary", NS).text.strip().replace("\n", " ").replace("  ", " ")
        authors = ", ".join(a.find("a:name", NS).text.strip() for a in entry.findall("a:author", NS))
        published = entry.find("a:published", NS).text[:10]

        papers.append({
            "item_type": "paper",
            "source": "arxiv",
            "arxiv_id": arxiv_id,
            "title": title,
            "authors": authors,
            "abstract": abstract,
            "published_date": published,
            "url": f"https://arxiv.org/abs/{arxiv_id}",
            "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}",
        })
    return papers


def fetch_arxiv(queries: list[str], max_per_query: int = 10) -> list[dict]:
    """Batch search arXiv"""
    seen = set()
    all_items = []
    for i, q in enumerate(queries):
        print(f"[arXiv] ({i+1}/{len(queries)}) {q}")
        for p in search_arxiv(q, max_per_query):
            if p["arxiv_id"] not in seen:
                seen.add(p["arxiv_id"])
                all_items.append(p)
        if i < len(queries) - 1:
            time.sleep(3)
    print(f"[arXiv] Total: {len(all_items)} unique papers")
    return all_items


# ============ GitHub ============

GITHUB_API = "https://api.github.com"


def search_github_repos(query: str, max_results: int = 10, sort: str = "updated",
                         language: str = "", created_after: str = "") -> list[dict]:
    """Search GitHub repositories"""
    q_parts = [query]
    if language:
        q_parts.append(f"language:{language}")
    if created_after:
        q_parts.append(f"created:>{created_after}")
    q = " ".join(q_parts)

    params = urllib.parse.urlencode({"q": q, "sort": sort, "order": "desc", "per_page": max_results})
    url = f"{GITHUB_API}/search/repositories?{params}"

    try:
        data = _fetch_url(url, headers={"Accept": "application/vnd.github.v3+json"})
        result = json.loads(data)
    except Exception as e:
        print(f"[GitHub] Search error for '{query}': {e}")
        return []

    items = []
    for repo in result.get("items", []):
        items.append({
            "item_type": "repo",
            "source": "github",
            "arxiv_id": f"github-{repo['full_name'].replace('/', '-')}",
            "title": f"{repo['full_name']}: {repo.get('description', '')[:100]}",
            "authors": repo.get("owner", {}).get("login", ""),
            "abstract": repo.get("description", "") or "",
            "published_date": repo.get("updated_at", "")[:10],
            "url": repo["html_url"],
            "pdf_url": "",
            "extra": json.dumps({
                "stars": repo.get("stargazers_count", 0),
                "forks": repo.get("forks_count", 0),
                "language": repo.get("language", ""),
                "topics": repo.get("topics", []),
            }),
        })
    return items


def fetch_github(config: dict) -> list[dict]:
    """Batch search GitHub repositories"""
    queries = config.get("github_queries", [])
    if not queries:
        return []

    seen = set()
    all_items = []
    max_per = config.get("max_per_query", 10)
    # GitHub rate limit: authenticated 30req/min, unauthenticated 10req/min
    delay = 7 if not config.get("github_token") else 2

    for i, q_cfg in enumerate(queries):
        if isinstance(q_cfg, str):
            q, lang, created_after = q_cfg, "", ""
        elif isinstance(q_cfg, dict):
            q = q_cfg.get("query", "")
            lang = q_cfg.get("language", "")
            created_after = q_cfg.get("created_after", "")
        else:
            continue

        print(f"[GitHub] ({i+1}/{len(queries)}) {q}")
        items = search_github_repos(q, max_per, language=lang, created_after=created_after)
        for item in items:
            if item["arxiv_id"] not in seen:
                seen.add(item["arxiv_id"])
                all_items.append(item)
        if i < len(queries) - 1:
            time.sleep(delay)

    print(f"[GitHub] Total: {len(all_items)} unique repos")
    return all_items


# ============ HuggingFace ============

HF_API = "https://huggingface.co/api"


def search_hf_models(query: str, max_results: int = 10, sort: str = "lastModified",
                      tag: str = "") -> list[dict]:
    """Search HuggingFace models"""
    params = {"search": query, "sort": sort, "direction": "-1", "limit": max_results}
    if tag:
        params["filter"] = tag
    url = f"{HF_API}/models?{urllib.parse.urlencode(params)}"

    try:
        data = _fetch_url(url, timeout=20)
        models = json.loads(data)
    except Exception as e:
        print(f"[HF] Models search error for '{query}': {e}")
        return []

    items = []
    for m in models:
        model_id = m.get("id", "")
        items.append({
            "item_type": "model",
            "source": "huggingface",
            "arxiv_id": f"hf-{model_id.replace('/', '-')}",
            "title": f"{model_id}: {m.get('pipeline_tag', '')}",
            "authors": m.get("author", ""),
            "abstract": f"Downloads: {m.get('downloads', 0)} | Likes: {m.get('likes', 0)} | Tags: {', '.join(m.get('tags', [])[:5])}",
            "published_date": m.get("lastModified", "")[:10],
            "url": f"https://huggingface.co/{model_id}",
            "pdf_url": "",
            "extra": json.dumps({
                "downloads": m.get("downloads", 0),
                "likes": m.get("likes", 0),
                "pipeline_tag": m.get("pipeline_tag", ""),
                "tags": m.get("tags", []),
            }),
        })
    return items


def search_hf_papers(query: str, max_results: str = 10) -> list[dict]:
    """Search HuggingFace Daily Papers"""
    url = f"https://huggingface.co/api/daily_papers?search={urllib.parse.quote(query)}"
    try:
        data = _fetch_url(url, timeout=20)
        papers = json.loads(data)
    except Exception as e:
        print(f"[HF] Papers search error for '{query}': {e}")
        return []

    items = []
    for p in papers[:max_results]:
        paper = p.get("paper", {})
        arxiv_id = paper.get("id", "")
        items.append({
            "item_type": "paper",
            "source": "huggingface",
            "arxiv_id": arxiv_id,
            "title": paper.get("title", ""),
            "authors": ", ".join(a.get("name", "") for a in paper.get("authors", [])[:5]),
            "abstract": paper.get("summary", "")[:300],
            "published_date": paper.get("publishedAt", "")[:10],
            "url": f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else "",
            "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}" if arxiv_id else "",
        })
    return items


def fetch_huggingface(config: dict) -> list[dict]:
    """Batch search HuggingFace"""
    queries = config.get("hf_queries", [])
    if not queries:
        return []

    seen = set()
    all_items = []
    max_per = config.get("max_per_query", 10)

    for i, q_cfg in enumerate(queries):
        if isinstance(q_cfg, str):
            q, source_type, tag = q_cfg, "models", ""
        elif isinstance(q_cfg, dict):
            q = q_cfg.get("query", "")
            source_type = q_cfg.get("type", "models")
            tag = q_cfg.get("tag", "")
        else:
            continue

        print(f"[HF] ({i+1}/{len(queries)}) {q} (type={source_type})")

        if source_type == "papers":
            items = search_hf_papers(q, max_per)
        else:
            items = search_hf_models(q, max_per, tag=tag)

        for item in items:
            if item["arxiv_id"] not in seen:
                seen.add(item["arxiv_id"])
                all_items.append(item)
        if i < len(queries) - 1:
            time.sleep(2)

    print(f"[HF] Total: {len(all_items)} unique items")
    return all_items


# ============ HackerNews ============

HN_API = "https://hn.algolia.com/api/v1"


def search_hackernews(query: str, max_results: int = 10, tags: str = "story") -> list[dict]:
    """Search HackerNews (via Algolia API)
    tags: "story", "comment", "show_hn", "ask_hn", "front_page"
    """
    params = urllib.parse.urlencode({
        "query": query,
        "tags": tags,
        "hitsPerPage": max_results,
        "numericFilters": "created_at_i>0",
    })
    url = f"{HN_API}/search?{params}"

    try:
        data = _fetch_url(url, timeout=15)
        result = json.loads(data)
    except Exception as e:
        print(f"[HN] Search error for '{query}': {e}")
        return []

    items = []
    for hit in result.get("hits", []):
        story_id = hit.get("objectID", "")
        title = hit.get("title", "") or ""
        url_val = hit.get("url", "") or f"https://news.ycombinator.com/item?id={story_id}"
        author = hit.get("author", "")
        points = hit.get("points", 0)
        num_comments = hit.get("num_comments", 0)
        created = hit.get("created_at", "")[:10]

        items.append({
            "item_type": "post",
            "source": "hackernews",
            "arxiv_id": f"hn-{story_id}",
            "title": title,
            "authors": author,
            "abstract": f"Points: {points} | Comments: {num_comments}",
            "published_date": created,
            "url": url_val,
            "pdf_url": "",
            "extra": json.dumps({
                "points": points,
                "num_comments": num_comments,
                "hn_url": f"https://news.ycombinator.com/item?id={story_id}",
            }),
        })
    return items


def fetch_hackernews(config: dict) -> list[dict]:
    """Batch search HackerNews"""
    queries = config.get("hn_queries", [])
    if not queries:
        return []

    seen = set()
    all_items = []
    max_per = config.get("max_per_query", 10)

    for i, q in enumerate(queries):
        print(f"[HN] ({i+1}/{len(queries)}) {q}")
        items = search_hackernews(q, max_per)
        for item in items:
            if item["arxiv_id"] not in seen:
                seen.add(item["arxiv_id"])
                all_items.append(item)
        if i < len(queries) - 1:
            time.sleep(1)  # Algolia: 10 req/sec free

    print(f"[HN] Total: {len(all_items)} unique posts")
    return all_items


# ============ RSS/Atom ============

def _parse_rss_date(date_str: str) -> str:
    """Try to extract YYYY-MM-DD from RSS date string"""
    if not date_str:
        return ""
    import email.utils
    try:
        parsed = email.utils.parsedate_tz(date_str)
        if parsed:
            return f"{parsed[0]:04d}-{parsed[1]:02d}-{parsed[2]:02d}"
    except:
        pass
    # Try common formats
    for fmt in ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%a, %d %b %Y"]:
        try:
            from datetime import datetime
            return datetime.strptime(date_str[:19], fmt).strftime("%Y-%m-%d")
        except:
            continue
    return date_str[:10]


def parse_rss_feed(xml_bytes: bytes, feed_url: str) -> list[dict]:
    """Parse RSS/Atom XML"""
    root = ET.fromstring(xml_bytes)
    items = []

    # Detect RSS vs Atom
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    tag = root.tag.lower()

    if "feed" in tag:
        # Atom format
        for entry in root.findall("atom:entry", ns):
            title_el = entry.find("atom:title", ns)
            title = title_el.text.strip() if title_el is not None and title_el.text else ""

            link_el = entry.find("atom:link", ns)
            link = link_el.get("href", "") if link_el is not None else ""

            summary_el = entry.find("atom:summary", ns) or entry.find("atom:content", ns)
            summary = summary_el.text.strip()[:300] if summary_el is not None and summary_el.text else ""

            pub_el = entry.find("atom:published", ns) or entry.find("atom:updated", ns)
            pub_date = _parse_rss_date(pub_el.text.strip() if pub_el is not None and pub_el.text else "")

            author_el = entry.find("atom:author/atom:name", ns)
            author = author_el.text.strip() if author_el is not None and author_el.text else ""

            id_el = entry.find("atom:id", ns)
            item_id = id_el.text.strip() if id_el is not None and id_el.text else link

            if title:
                items.append({
                    "item_type": "post",
                    "source": "rss",
                    "arxiv_id": f"rss-{hash(item_id) & 0xFFFFFFFF:08x}",
                    "title": title,
                    "authors": author,
                    "abstract": summary,
                    "published_date": pub_date,
                    "url": link,
                    "pdf_url": "",
                    "extra": json.dumps({"feed_url": feed_url}),
                })
    else:
        # RSS 2.0 format
        channel = root.find("channel")
        if channel is None:
            channel = root
        for item in channel.findall("item"):
            title_el = item.find("title")
            title = title_el.text.strip() if title_el is not None and title_el.text else ""

            link_el = item.find("link")
            link = link_el.text.strip() if link_el is not None and link_el.text else ""

            desc_el = item.find("description")
            desc = desc_el.text.strip()[:300] if desc_el is not None and desc_el.text else ""

            pub_el = item.find("pubDate") or item.find("dc:date")
            pub_date = _parse_rss_date(pub_el.text.strip() if pub_el is not None and pub_el.text else "")

            author_el = item.find("author") or item.find("dc:creator")
            author = author_el.text.strip() if author_el is not None and author_el.text else ""

            guid_el = item.find("guid")
            item_id = guid_el.text.strip() if guid_el is not None and guid_el.text else link

            if title:
                items.append({
                    "item_type": "post",
                    "source": "rss",
                    "arxiv_id": f"rss-{hash(item_id) & 0xFFFFFFFF:08x}",
                    "title": title,
                    "authors": author,
                    "abstract": desc,
                    "published_date": pub_date,
                    "url": link,
                    "pdf_url": "",
                    "extra": json.dumps({"feed_url": feed_url}),
                })

    return items


def fetch_rss(config: dict) -> list[dict]:
    """Fetch all configured RSS feeds"""
    feeds = config.get("rss_feeds", [])
    if not feeds:
        return []

    all_items = []
    seen = set()

    for feed in feeds:
        url = feed.get("url", "") if isinstance(feed, dict) else feed
        name = feed.get("name", url) if isinstance(feed, dict) else url
        if not url:
            continue

        print(f"[RSS] Fetching: {name}")
        try:
            data = _fetch_url(url, timeout=15)
            items = parse_rss_feed(data, url)
            for item in items:
                if item["arxiv_id"] not in seen:
                    seen.add(item["arxiv_id"])
                    all_items.append(item)
            print(f"  -> {len(items)} entries")
        except Exception as e:
            print(f"  -> Error: {e}")

    print(f"[RSS] Total: {len(all_items)} unique entries")
    return all_items


# ============ Unified Entry Point ============

def fetch_all(config: dict) -> list[dict]:
    """Fetch all sources based on configuration"""
    sources = config.get("sources", {})
    all_items = []

    # arXiv (enabled by default)
    if sources.get("arxiv", {}).get("enabled", True):
        queries = config.get("search_queries", [])
        max_per = config.get("max_papers_per_query", 10)
        all_items.extend(fetch_arxiv(queries, max_per))

    # GitHub
    if sources.get("github", {}).get("enabled", False):
        all_items.extend(fetch_github(config))

    # HuggingFace
    if sources.get("huggingface", {}).get("enabled", False):
        all_items.extend(fetch_huggingface(config))

    # HackerNews
    if sources.get("hackernews", {}).get("enabled", False):
        all_items.extend(fetch_hackernews(config))

    # RSS
    if sources.get("rss", {}).get("enabled", False):
        all_items.extend(fetch_rss(config))

    return all_items


if __name__ == "__main__":
    # Test
    print("=== arXiv ===")
    for p in search_arxiv("Triton+GPU+compiler", 3):
        print(f"  [{p['arxiv_id']}] {p['title'][:60]}")

    print("\n=== GitHub ===")
    for r in search_github_repos("triton compiler gpu", 3):
        print(f"  [{r['arxiv_id']}] {r['title'][:60]}")

    print("\n=== HuggingFace ===")
    for m in search_hf_models("kernel", 3):
        print(f"  [{m['arxiv_id']}] {m['title'][:60]}")

    print("\n=== HackerNews ===")
    for h in search_hackernews("GPU compiler", 3):
        print(f"  [{h['arxiv_id']}] {h['title'][:60]}")
