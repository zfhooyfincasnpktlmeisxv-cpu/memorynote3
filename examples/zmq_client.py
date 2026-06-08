#!/usr/bin/env python3
"""Minimal ZeroMQ client for MemoryNote3.

Usage:
  1. Start server:  python cli.py serve
  2. Run client:    python examples/zmq_client.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from zmq_server import MemoryZMQClient  # noqa: E402


def main() -> int:
    rep = sys.argv[1] if len(sys.argv) > 1 else "tcp://127.0.0.1:8775"
    client = MemoryZMQClient(rep_addr=rep)
    client.connect()

    print("=== health ===")
    print(json.dumps(client.request("health"), ensure_ascii=False, indent=2))

    print("\n=== decide (candidates) ===")
    state = {
        "status": "429",
        "candidates": [
            {"label": "fail_fast", "score": 20},
            {"label": "retry_with_backoff", "score": 80},
        ],
    }
    resp = client.request("decide", {"state": state})
    print(json.dumps(resp, ensure_ascii=False, indent=2))

    if resp.get("status") == "ok":
        decision_id = resp["data"]["decision_id"]
        print("\n=== feedback (not stored by default) ===")
        fb = client.request("feedback", {
            "decision_id": decision_id,
            "result": "win",
            "score": "A",
        })
        print(json.dumps(fb, ensure_ascii=False, indent=2))

    print("\n=== search ===")
    print(json.dumps(client.request("search", {"query": "429"}), ensure_ascii=False, indent=2))

    client.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
