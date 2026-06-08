# Architecture

## Overview

MemoryNote3 is a **local-first** structured memory store with an explicit **rule-based decision** layer. It is designed for scripts, automation, and AI tools that need lookup and auditable recommendations—not a built-in LLM.

```
┌─────────────────────────────────────────────────────────┐
│  Desktop UI (PyQt6)          CLI: memorynote3 serve      │
├─────────────────────────────────────────────────────────┤
│  decision_engine    ← derived_rule + candidates scoring  │
├─────────────────────────────────────────────────────────┤
│  memory_engine      ← reference / personal / derived_rule│
├─────────────────────────────────────────────────────────┤
│  context_store      ← external state (ZMQ/HTTP push)     │
├─────────────────────────────────────────────────────────┤
│  data/memories.json (user data, gitignored)              │
└─────────────────────────────────────────────────────────┘
         ▲                           ▲
         │ ZMQ 8775/8776             │ HTTP 8777 (optional)
         └─────────── clients ─────────┘
```

## Data layers

| Source | Purpose | Editable |
|--------|---------|----------|
| `reference` | Static lookup (terms, configs) | No (treat as read-only) |
| `personal` | Notes, decision feedback records | Yes |
| `derived_rule` | Induced or hand-written decision rules | Yes |

## Decision flow

1. If `state.candidates` is present → pick highest `score` (ties by order).
2. Else match `derived_rule` memories where all `conditions` equal state fields.
3. Else return `无匹配规则` (no match).

Feedback (`win`/`lose`/…) can be stored as `personal` decision records. **Rule induction** clusters similar states from ≥5 records and creates new `derived_rule` entries when win rate ≥70%.

## What this is not

- Not a chat assistant or game bot
- Not cloud sync or multi-user
- Not implicit learning from free text alone (rules are explicit JSON)

See also: [decision-format.md](decision-format.md), [zmq-protocol.md](zmq-protocol.md).
