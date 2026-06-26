#!/usr/bin/env python3
"""PaperRadar daily scan script
Usage: python -m paperradar.scripts.daily_scan
"""
import os
import sys
import json
import yaml
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from paperradar import models
from paperradar import fetcher
from paperradar import summarizer


def load_config():
    config_path = os.path.join(ROOT, "config.yaml")
    if os.path.exists(config_path):
        with open(config_path) as f:
            return yaml.safe_load(f)
    return {}


def run_scan(config: dict, user_id: int = None):
    min_rel = config.get("min_relevance_score", 2)

    print(f"[{datetime.now().isoformat()}] PaperRadar Daily Scan")
    models.init_db()

    items = fetcher.fetch_all(config)
    print(f"\n[Scan] Fetched {len(items)} unique items")

    new_count = 0
    for i, p in enumerate(items):
        if models.get_paper_by_id(p["arxiv_id"], user_id=user_id):
            continue
        summary = summarizer.generate_summary(p, config)
        p.update(summary)
        if p.get("relevance_score", 0) < min_rel:
            continue
        models.upsert_paper(p, user_id=user_id)
        new_count += 1

    print(f"[Scan] Done. New: {new_count}")
    return {"fetched": len(items), "new": new_count}


if __name__ == "__main__":
    config = load_config()
    result = run_scan(config)
    print(json.dumps(result, indent=2))
