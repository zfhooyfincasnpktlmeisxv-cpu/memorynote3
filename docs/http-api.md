# HTTP API

Disabled by default in the GUI. Enable with:

```bash
MEMORYNOTE3_ENABLE_HTTP=1 python main.py
# or
python cli.py serve --http
```

Default: `http://127.0.0.1:8777`

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Status |
| GET | `/api/memories` | List (`page`, `page_size`) |
| GET | `/api/memory?id=` | Get one |
| GET | `/api/search?q=` | Search |
| GET | `/api/tags` | All tags |
| GET | `/api/types` | All types |
| GET | `/api/sources` | All sources |
| GET | `/api/context` | Context store |
| GET | `/api/context/summary` | Text summary |
| POST | `/api/memory` | Create body JSON |
| POST | `/api/memory/update` | Update |
| POST | `/api/memory/delete` | Delete |
| POST | `/api/decide` | Body = state JSON |
| POST | `/api/feedback` | Decision feedback |
| POST | `/api/context` | Merge context |
| POST | `/api/induce_rules` | Rule induction |

CORS: `Access-Control-Allow-Origin: *` on responses.

## Example

```bash
curl -s http://127.0.0.1:8777/api/health
curl -s -X POST http://127.0.0.1:8777/api/decide \
  -H "Content-Type: application/json" \
  -d '{"status":"429","candidates":[{"label":"retry","score":90}]}'
```
