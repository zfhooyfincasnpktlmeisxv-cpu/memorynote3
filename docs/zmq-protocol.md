# ZeroMQ protocol

Default addresses:

| Socket | Address |
|--------|---------|
| REP (request/reply) | `tcp://127.0.0.1:8775` |
| PUB (events) | `tcp://127.0.0.1:8776` |

Override with env `MEMORYNOTE3_ZMQ_REP` / `MEMORYNOTE3_ZMQ_PUB`.

## Envelope

**Request** (JSON):

```json
{"action": "health", "params": {}}
```

**Response**:

```json
{"status": "ok", "data": {...}}
```

```json
{"status": "error", "error": "message"}
```

## Actions (v1)

| Action | Params | Description |
|--------|--------|-------------|
| `ping` | — | `{pong: true}` |
| `health` | — | Service info |
| `memory_list` | `page`, `page_size`, `type`, `tag`, `source` | Paginated list |
| `memory_get` | `id` | Single memory |
| `memory_create` / `create` | `description`, `type`, `source`, `tags`, `structured` | Create |
| `memory_update` / `update` | `id`, fields… | Update |
| `memory_delete` / `delete` | `id` | Delete |
| `search` | `query`, filters… | Full-text search |
| `tags` / `types` / `sources` | — | Index lists |
| `source_stats` | — | Counts by source |
| `total_count` | — | Total memories |
| `context_get` | — | Current context |
| `context_set` | `state`, `merge` | Replace/merge context |
| `context_push` | `state` | Merge patch into context |
| `context_clear` | — | Clear context |
| `context_summary` | — | Text summary |
| `decide` | `state`, `use_live_context`, `publish` | Run decision |
| `feedback` | `decision_id`, `result`, `score`, `store` | Outcome feedback |
| `induce_rules` | — | Trigger rule induction |
| `cleanup` | — | Remove dead links |

## PUB events

| Event | Payload |
|-------|---------|
| `context_updated` | context dict |
| `decision` | decision result |
| `memory_created` / `memory_deleted` | memory detail |

## Example (Python)

```bash
python cli.py serve
python examples/zmq_client.py
```

```python
from zmq_server import MemoryZMQClient

c = MemoryZMQClient()
c.connect()
print(c.request("decide", {"state": {"status": "429"}}))
c.disconnect()
```
