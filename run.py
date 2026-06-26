#!/usr/bin/env python3
"""PaperRadar startup entry"""
import uvicorn
from paperradar.app import app, load_config

if __name__ == "__main__":
    config = load_config()
    host = config.get("server", {}).get("host", "0.0.0.0")
    port = config.get("server", {}).get("port", 8765)
    print(f"[PaperRadar] Starting at http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)
