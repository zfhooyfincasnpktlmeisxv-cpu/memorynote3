# MemoryNote3

Local structured memory + **explicit rule-based decisions** for scripts and AI tools.

Not a chat bot. Not cloud sync. Your data stays in `data/memories.json`.

## What it does

| Layer | Role |
|-------|------|
| **reference** | Static lookup (terms, configs) — dictionary for tools |
| **personal** | Your notes and decision feedback |
| **derived_rule** | Hand-written or induced IF→THEN rules |
| **decision_engine** | Match rules or score `candidates` — auditable, no black box |

```
External script ──ZMQ/HTTP──► decide(state) ──► action + reason
                                    │
                                    ▼
                          reference / rules / personal
```

## Quick start

**Requirements:** Python 3.10+, Windows / macOS / Linux

```bash
git clone https://github.com/weiguang/memorynote3.git
cd memorynote3
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
```

### Desktop UI

```bash
python main.py
```

First run copies `examples/sample_memories.json` → `data/memories.json`.

### Headless server (for automation)

```bash
python cli.py serve
python examples/zmq_client.py
```

With HTTP API:

```bash
python cli.py serve --http
```

### One-shot decision (no server)

```bash
python examples/decide_once.py
python examples/decide_once.py '{"status":"429"}'
```

## Decision example

**Candidates** (caller supplies scores):

```json
{
  "status": "429",
  "candidates": [
    {"label": "retry_with_backoff", "score": 80},
    {"label": "fail_fast", "score": 20}
  ]
}
```

→ Recommends `retry_with_backoff` with `rule: candidate_score`.

**Stored rule** (`derived_rule` memory):

```json
{
  "conditions": {"status": "429"},
  "recommended_action": "retry_with_backoff"
}
```

→ Matches when `state.status == "429"`.

See [docs/decision-format.md](docs/decision-format.md).

## Integration

| Interface | Default | Docs |
|-----------|---------|------|
| ZeroMQ REP/PUB | `8775` / `8776` | [zmq-protocol.md](docs/zmq-protocol.md) |
| HTTP REST | `8777` (optional) | [http-api.md](docs/http-api.md) |

Env vars:

| Variable | Effect |
|----------|--------|
| `MEMORYNOTE3_ZMQ_REP` | Override REP bind |
| `MEMORYNOTE3_ZMQ_PUB` | Override PUB bind |
| `MEMORYNOTE3_ENABLE_HTTP=1` | HTTP in GUI mode |
| `MEMORYNOTE3_FEEDBACK_STORE=1` | ZMQ feedback → personal memory |
| `MEMORYNOTE3_DISABLE_ZMQ=1` | GUI without ZMQ |

## Architecture

[docs/architecture.md](docs/architecture.md)

## Development

```bash
python -m unittest discover -s tests -v
```

## Project status

**v0.1.0** — first publishable release. Roadmap: packaged CLI (`pip install`), Windows zip, rule editor improvements.

## License

MIT — see [LICENSE](LICENSE).

## Non-goals

- Built-in LLM or “understanding” your domain
- Game / URA / domain-specific bridges (use MemoryNote3 as a generic sidecar)
- Replacing a real scoring or simulation engine with heuristics
