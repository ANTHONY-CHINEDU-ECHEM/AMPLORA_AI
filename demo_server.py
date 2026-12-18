"""Seed demo data and serve the dashboard with the scripted demo provider.

Usage: python scripts/demo_server.py [PORT] [DATA_DIR]
"""

from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).parent))

from seed_demo import demo_runtime, seed

from amplora.api.app import create_app

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    data_dir = Path(sys.argv[2] if len(sys.argv) > 2 else ".amplora_demo")
    shutil.rmtree(data_dir, ignore_errors=True)
    asyncio.run(seed(data_dir))
    uvicorn.run(create_app(demo_runtime(data_dir)), host="127.0.0.1", port=port, log_level="warning")
