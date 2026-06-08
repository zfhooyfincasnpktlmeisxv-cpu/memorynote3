"""MemoryNote3 HTTP API — 通用记忆库 REST 接口。"""
from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

logger = logging.getLogger("MemoryNote3.API")


class MemoryAPIHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        logger.debug("API: %s", format % args)

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, message, status=400):
        self._send_json({"error": message}, status)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        try:
            if path == "/api/health":
                ctx = self.server.context_store
                self._send_json({
                    "status": "ok",
                    "service": "MemoryNote3",
                    "memories": self.server.engine.total_count if self.server.engine else 0,
                    "context_version": ctx.version if ctx else 0,
                })
            elif path == "/api/memories":
                qs = parse_qs(parsed.query)
                page = int(qs.get("page", ["1"])[0])
                page_size = int(qs.get("page_size", ["50"])[0])
                memories, total = self.server.engine.list_memories_paginated(page, page_size)
                self._send_json({"memories": memories, "total": total, "page": page, "page_size": page_size})
            elif path == "/api/memory":
                mem_id = parse_qs(parsed.query).get("id", [None])[0]
                if not mem_id:
                    self._send_error_json("缺少 id")
                    return
                detail = self.server.engine.get_memory_detail(mem_id)
                self._send_json(detail if detail else {}, 404 if not detail else 200)
            elif path == "/api/search":
                qs = parse_qs(parsed.query)
                query = qs.get("q", [""])[0]
                memories, total = self.server.engine.search(query=query or None)
                self._send_json({"memories": memories, "total": total})
            elif path == "/api/tags":
                self._send_json({"tags": self.server.engine.get_all_tags()})
            elif path == "/api/types":
                self._send_json({"types": self.server.engine.get_all_types()})
            elif path == "/api/sources":
                self._send_json({"sources": self.server.engine.get_all_sources()})
            elif path == "/api/context":
                store = self.server.context_store
                self._send_json(store.current_state if store else {})
            elif path == "/api/context/summary":
                store = self.server.context_store
                summary = store.get_summary() if store else "无上下文"
                self._send_json({"summary": summary})
            else:
                self._send_error_json("未找到接口", 404)
        except Exception as e:
            logger.exception("GET %s", path)
            self._send_error_json(str(e), 500)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self._send_error_json("JSON 解析失败")
            return

        path = urlparse(self.path).path.rstrip("/")
        try:
            if path == "/api/memory":
                mem_id = self.server.engine.create_memory(
                    description=data.get("description", ""),
                    type_=data.get("type", ""),
                    source=data.get("source", "personal"),
                    tags=data.get("tags", []),
                    structured=data.get("structured"),
                )
                detail = self.server.engine.get_memory_detail(mem_id)
                self._send_json(detail, 201)
            elif path == "/api/memory/update":
                mem_id = data.get("id")
                if not mem_id:
                    self._send_error_json("缺少 id")
                    return
                ok = self.server.engine.update_memory(
                    mem_id,
                    description=data.get("description"),
                    type_=data.get("type"),
                    tags=data.get("tags"),
                    structured=data.get("structured"),
                )
                self._send_json({"success": ok})
            elif path == "/api/memory/delete":
                mem_id = data.get("id")
                if not mem_id:
                    self._send_error_json("缺少 id")
                    return
                self._send_json({"success": self.server.engine.delete_memory(mem_id)})
            elif path == "/api/decide":
                from decision_engine import decide

                state = data.get("state") or {}
                store = self.server.context_store
                if not state and store:
                    state = store.current_state
                result = decide(self.server.engine, state)
                payload = result.to_dict()
                self.server.pending_decisions[payload["decision_id"]] = {
                    "action": payload["action_label"],
                    "state": state,
                }
                self._send_json(payload)
            elif path == "/api/feedback":
                decision_id = data.get("decision_id", "")
                pending = self.server.pending_decisions.pop(decision_id, {})
                mem_id = self.server.engine.feedback(
                    decision_id,
                    data.get("action") or pending.get("action", ""),
                    data.get("state") or pending.get("state", {}),
                    data.get("result", ""),
                    data.get("score"),
                )
                detail = self.server.engine.get_memory_detail(mem_id)
                self._send_json(detail or {"id": mem_id})
            elif path == "/api/context":
                store = self.server.context_store
                if not store:
                    self._send_error_json("上下文未启用")
                    return
                state = store.update(data.get("state") or data, merge=data.get("merge", True))
                self._send_json(state)
            elif path == "/api/induce_rules":
                count = self.server.engine.trigger_rule_induction()
                self._send_json({"new_rules": count})
            else:
                self._send_error_json("未找到接口", 404)
        except Exception as e:
            logger.exception("POST %s", path)
            self._send_error_json(str(e), 500)


class MemoryAPIServer:
    def __init__(self, engine=None, context_store=None, host="127.0.0.1", port=8777):
        self.engine = engine
        self.context_store = context_store
        self.host = host
        self.port = port
        self.pending_decisions = {}
        self._server: HTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._running = False

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self):
        if self._running:
            return
        self._server = HTTPServer((self.host, self.port), MemoryAPIHandler)
        self._server.engine = self.engine
        self._server.context_store = self.context_store
        self._server.pending_decisions = self.pending_decisions
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        self._running = True
        logger.info("HTTP API: %s", self.url)

    def stop(self):
        if not self._running:
            return
        try:
            self._server.shutdown()
        except Exception:
            pass
        self._running = False
