# Decision format

## Input `state`

Plain JSON object. Two optional mechanisms:

### 1. Candidates (numeric scoring)

Use when your caller already computed scores.

```json
{
  "status": "429",
  "candidates": [
    {"label": "retry_with_backoff", "score": 80, "reason": "rate limited"},
    {"label": "fail_fast", "score": 20}
  ]
}
```

Fields:

| Field | Required | Description |
|-------|----------|-------------|
| `label` or `id` | yes | Action name returned to caller |
| `score` | no | Higher wins (default 0) |
| `enabled` | no | `false` skips candidate |
| `reason` | no | Shown in response |

### 2. Derived rules (condition matching)

Store in memory as `derived_rule` / type `决策规则`:

```json
{
  "conditions": {"status": "429"},
  "recommended_action": "retry_with_backoff",
  "confidence": 0.9
}
```

All listed conditions must match `state` (string equality).

Cluster rules (from induction) use `"conditions": {"cluster": "status:429,..."}`.

## Output

```json
{
  "action": "retry_with_backoff",
  "action_label": "retry_with_backoff",
  "command_id": "retry_with_backoff",
  "confidence": 0.8,
  "reason": "score=80",
  "decision_id": "uuid",
  "rule": "candidate_score",
  "turn": -1,
  "alternatives": []
}
```

| `rule` value | Meaning |
|--------------|---------|
| `candidate_score` | From `candidates` |
| `derived_rule` | Matched stored rule |
| `none` | No match |

## Feedback

After a decision, send feedback with the same `decision_id`:

```json
{
  "decision_id": "...",
  "result": "win",
  "score": "A"
}
```

Set env `MEMORYNOTE3_FEEDBACK_STORE=1` (ZMQ) or use HTTP `/api/feedback` to persist as `personal` / type `决策记录`.

## Rule induction

GUI button **归纳规则** or ZMQ `induce_rules`:

- Requires ≥5 `personal` decision records of type `决策记录`
- Groups by state cluster signature
- Creates `derived_rule` when an action has ≥70% `win` rate and ≥5 samples
