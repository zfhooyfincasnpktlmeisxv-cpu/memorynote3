#!/usr/bin/env python3
"""One-shot decision without starting the full GUI."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bootstrap import load_engine  # noqa: E402
from decision_engine import decide  # noqa: E402


def main() -> int:
    if len(sys.argv) > 1:
        state = json.loads(sys.argv[1])
    else:
        state = {
            "status": "429",
            "candidates": [
                {"label": "retry_with_backoff", "score": 80},
                {"label": "fail_fast", "score": 20},
            ],
        }

    engine = load_engine()
    result = decide(engine, state)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
