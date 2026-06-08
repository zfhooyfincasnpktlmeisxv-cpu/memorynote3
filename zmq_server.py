"""
MemoryNote3 ZeroMQ 服务节点
============================
REP  (tcp://127.0.0.1:8775)  请求-响应：CRUD、查询、决策、上下文
PUB  (tcp://127.0.0.1:8776)  发布-订阅：上下文/决策/记忆变更

消息协议 (JSON):
  请求: {"action": "health", "params": {...}}
  响应: {"status": "ok", "data": {...}} 或 {"status": "error", "error": "..."}
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from typing import Any, Callable, Dict, Optional

import zmq

logger = logging.getLogger("MemoryNote3.ZMQ")


def make_response(status: str = "ok", data: Any = None, error: str = None) -> bytes:
    msg = {"status": status}
    if data is not None:
        msg["data"] = data
    if error is not None:
        msg["error"] = error
    return json.dumps(msg, ensure_ascii=False).encode("utf-8")


def make_pub_event(event: str, data: Any = None) -> bytes:
    msg = {"event": event}
    if data is not None:
        msg["data"] = data
    return json.dumps(msg, ensure_ascii=False).encode("utf-8")


class MemoryZMQServer:
    DEFAULT_REP_ADDR = "tcp://127.0.0.1:8775"
    DEFAULT_PUB_ADDR = "tcp://127.0.0.1:8776"

    def __init__(
        self,
        engine=None,
        context_store=None,
        rep_addr: str = None,
        pub_addr: str = None,
    ):
        self.engine = engine
        self.context_store = context_store
        self._pending_decisions: Dict[str, dict] = {}

        self.rep_addr = rep_addr or os.environ.get("MEMORYNOTE3_ZMQ_REP") or self.DEFAULT_REP_ADDR
        self.pub_addr = pub_addr or os.environ.get("MEMORYNOTE3_ZMQ_PUB") or self.DEFAULT_PUB_ADDR

        self._ctx: Optional[zmq.Context] = None
        self._rep_socket: Optional[zmq.Socket] = None
        self._pub_socket: Optional[zmq.Socket] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self):
        if self._running:
            return

        self._ctx = zmq.Context()
        self._rep_socket = self._ctx.socket(zmq.REP)
        self._rep_socket.bind(self.rep_addr)
        self._pub_socket = self._ctx.socket(zmq.PUB)
        self._pub_socket.bind(self.pub_addr)

        self._running = True
        self._thread = threading.Thread(target=self._serve, daemon=True, name="MN3-ZMQ")
        self._thread.start()
        time.sleep(0.2)
        logger.info("ZMQ 已启动: REP=%s PUB=%s", self.rep_addr, self.pub_addr)

    def stop(self):
        if not self._running:
            return
        self._running = False
        for sock in (self._rep_socket, self._pub_socket):
            try:
                if sock:
                    sock.close(linger=0)
            except Exception:
                pass
        try:
            if self._ctx:
                self._ctx.term()
        except Exception:
            pass
        self._rep_socket = None
        self._pub_socket = None
        self._ctx = None
        self._thread = None

    def _serve(self):
        while self._running:
            try:
                if self._rep_socket.poll(1000, zmq.POLLIN):
                    raw = self._rep_socket.recv()
                    self._rep_socket.send(self._dispatch(raw))
            except zmq.error.ZMQError:
                if not self._running:
                    break
            except Exception as e:
                logger.exception("ZMQ 异常")
                try:
                    self._rep_socket.send(make_response("error", error=str(e)))
                except Exception:
                    pass

    def _dispatch(self, raw: bytes) -> bytes:
        try:
            msg = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as e:
            return make_response("error", error=f"JSON 解析失败: {e}")

        action = msg.get("action", "")
        params = msg.get("params", {}) if isinstance(msg.get("params"), dict) else {}

        handlers = {
            "health": self._h_health,
            "ping": self._h_ping,
            "memory_list": self._h_memory_list,
            "memory_get": self._h_memory_get,
            "memory_create": self._h_memory_create,
            "create": self._h_memory_create,
            "memory_update": self._h_memory_update,
            "update": self._h_memory_update,
            "memory_delete": self._h_memory_delete,
            "delete": self._h_memory_delete,
            "search": self._h_search,
            "tags": self._h_tags,
            "types": self._h_types,
            "sources": self._h_sources,
            "source_stats": self._h_source_stats,
            "total_count": self._h_total_count,
            "context_get": self._h_context_get,
            "context_set": self._h_context_set,
            "context_clear": self._h_context_clear,
            "context_summary": self._h_context_summary,
            "context_push": self._h_context_push,
            "decide": self._h_decide,
            "feedback": self._h_feedback,
            "induce_rules": self._h_induce_rules,
            "cleanup": self._h_cleanup,
        }

        handler = handlers.get(action)
        if handler is None:
            return make_response("error", error=f"未知操作: {action}")
        try:
            return handler(params)
        except Exception as e:
            logger.exception("处理 %s 失败", action)
            return make_response("error", error=str(e))

    def _h_health(self, params: dict) -> bytes:
        ctx = self.context_store
        return make_response("ok", data={
            "service": "MemoryNote3",
            "protocol": "ZeroMQ",
            "memories": self.engine.total_count if self.engine else 0,
            "rep_addr": self.rep_addr,
            "pub_addr": self.pub_addr,
            "context_version": ctx.version if ctx else 0,
            "context_keys": sorted(ctx.current_state.keys()) if ctx else [],
        })

    def _h_ping(self, params: dict) -> bytes:
        return make_response("ok", data={"pong": True})

    def _h_memory_list(self, params: dict) -> bytes:
        memories, total = self.engine.list_memories_paginated(
            type_filter=params.get("type") or None,
            tag_filter=params.get("tag") or None,
            source_filter=params.get("source") or None,
            page=int(params.get("page", 1)),
            page_size=int(params.get("page_size", 50)),
        )
        return make_response("ok", data={
            "memories": memories,
            "total": total,
            "page": int(params.get("page", 1)),
            "page_size": int(params.get("page_size", 50)),
        })

    def _h_memory_get(self, params: dict) -> bytes:
        mem_id = params.get("id")
        if not mem_id:
            return make_response("error", error="缺少 id")
        detail = self.engine.get_memory_detail(mem_id)
        return make_response("ok", data=detail) if detail else make_response("error", error="未找到")

    def _h_memory_create(self, params: dict) -> bytes:
        mem_id = self.engine.create_memory(
            description=params.get("description", ""),
            type_=params.get("type", ""),
            source=params.get("source", "personal"),
            tags=params.get("tags", []),
            structured=params.get("structured"),
        )
        detail = self.engine.get_memory_detail(mem_id)
        if detail:
            self.publish_memory_event("created", detail)
        return make_response("ok", data=detail)

    def _h_memory_update(self, params: dict) -> bytes:
        mem_id = params.get("id")
        if not mem_id:
            return make_response("error", error="缺少 id")
        kwargs = {k: params[k] for k in ("description", "type", "tags", "structured") if k in params}
        ok = self.engine.update_memory(mem_id, **kwargs)
        return make_response("ok", data={"success": ok})

    def _h_memory_delete(self, params: dict) -> bytes:
        mem_id = params.get("id")
        if not mem_id:
            return make_response("error", error="缺少 id")
        ok = self.engine.delete_memory(mem_id)
        if ok:
            self.publish_memory_event("deleted", {"id": mem_id})
        return make_response("ok", data={"success": ok})

    def _h_search(self, params: dict) -> bytes:
        memories, total = self.engine.search(
            query=params.get("query") or None,
            type_filter=params.get("type") or None,
            tag_filter=params.get("tag") or None,
            source_filter=params.get("source") or None,
            page=int(params.get("page", 1)),
            page_size=int(params.get("page_size", 50)),
        )
        return make_response("ok", data={"memories": memories, "total": total})

    def _h_tags(self, params: dict) -> bytes:
        return make_response("ok", data={"tags": self.engine.get_all_tags()})

    def _h_types(self, params: dict) -> bytes:
        return make_response("ok", data={"types": self.engine.get_all_types()})

    def _h_sources(self, params: dict) -> bytes:
        return make_response("ok", data={"sources": self.engine.get_all_sources()})

    def _h_source_stats(self, params: dict) -> bytes:
        return make_response("ok", data={"stats": self.engine.get_source_stats()})

    def _h_total_count(self, params: dict) -> bytes:
        return make_response("ok", data={"count": self.engine.total_count})

    def _h_context_get(self, params: dict) -> bytes:
        if not self.context_store:
            return make_response("ok", data={})
        return make_response("ok", data=self.context_store.current_state)

    def _h_context_set(self, params: dict) -> bytes:
        if not self.context_store:
            return make_response("error", error="上下文未启用")
        state = self.context_store.update(params.get("state") or params, merge=params.get("merge", True))
        self.publish_context_updated(state)
        return make_response("ok", data=state)

    def _h_context_clear(self, params: dict) -> bytes:
        if self.context_store:
            self.context_store.clear()
        return make_response("ok", data={"cleared": True})

    def _h_context_summary(self, params: dict) -> bytes:
        if not self.context_store:
            return make_response("ok", data={"summary": "无上下文"})
        return make_response("ok", data={"summary": self.context_store.get_summary()})

    def _h_context_push(self, params: dict) -> bytes:
        if not self.context_store:
            return make_response("error", error="上下文未启用")
        patch = params.get("state") if isinstance(params.get("state"), dict) else params
        state = self.context_store.update(patch, merge=True)
        self.publish_context_updated(state)
        return make_response("ok", data={"received": True, "state": state})

    def _h_decide(self, params: dict) -> bytes:
        from decision_engine import decide

        state = params.get("state") or {}
        use_live = params.get("use_live_context", True)
        if use_live and not state and self.context_store:
            state = dict(self.context_store.current_state)

        result = decide(self.engine, state if isinstance(state, dict) else {})
        data = result.to_dict()
        self._pending_decisions[data["decision_id"]] = {
            "action": data["action_label"],
            "state": state,
            "result": data,
        }
        if params.get("publish"):
            self.publish_decision(data)
        return make_response("ok", data=data)

    def _h_feedback(self, params: dict) -> bytes:
        decision_id = params.get("decision_id", "")
        result_text = params.get("result", "")
        score = params.get("score")
        pending = self._pending_decisions.pop(decision_id, {})
        action = params.get("action") or pending.get("action", "")
        state = params.get("state") or pending.get("state", {})

        store = params.get("store", False) or os.environ.get("MEMORYNOTE3_FEEDBACK_STORE") == "1"
        if store and self.engine:
            mem_id = self.engine.feedback(decision_id, action, state, result_text, score)
            detail = self.engine.get_memory_detail(mem_id)
            return make_response("ok", data={"stored": True, "memory": detail or {"id": mem_id}})

        return make_response("ok", data={
            "stored": False,
            "decision_id": decision_id,
            "result": result_text,
            "message": "反馈已记录（设置 MEMORYNOTE3_FEEDBACK_STORE=1 可写入记忆库）",
        })

    def _h_induce_rules(self, params: dict) -> bytes:
        count = self.engine.trigger_rule_induction()
        return make_response("ok", data={"new_rules": count})

    def _h_cleanup(self, params: dict) -> bytes:
        cleaned = self.engine.cleanup_dead_links()
        return make_response("ok", data={"cleaned": cleaned})

    def publish_context_updated(self, state: dict):
        if self._pub_socket and self._running:
            try:
                self._pub_socket.send(make_pub_event("context_updated", state))
            except Exception as e:
                logger.error("PUB context_updated: %s", e)

    def publish_decision(self, data: dict):
        if self._pub_socket and self._running:
            try:
                self._pub_socket.send(make_pub_event("decision", data))
            except Exception as e:
                logger.error("PUB decision: %s", e)

    def publish_memory_event(self, event_type: str, data: dict):
        if self._pub_socket and self._running:
            try:
                self._pub_socket.send(make_pub_event(f"memory_{event_type}", data))
            except Exception as e:
                logger.error("PUB memory_%s: %s", event_type, e)


class MemoryZMQClient:
    def __init__(self, rep_addr: str = None, pub_addr: str = None):
        self.rep_addr = rep_addr or MemoryZMQServer.DEFAULT_REP_ADDR
        self.pub_addr = pub_addr or MemoryZMQServer.DEFAULT_PUB_ADDR
        self._ctx: Optional[zmq.Context] = None
        self._req_socket: Optional[zmq.Socket] = None
        self._sub_socket: Optional[zmq.Socket] = None
        self._connected = False

    def connect(self):
        self._ctx = zmq.Context()
        self._req_socket = self._ctx.socket(zmq.REQ)
        self._req_socket.connect(self.rep_addr)
        self._req_socket.setsockopt(zmq.RCVTIMEO, 5000)
        self._req_socket.setsockopt(zmq.SNDTIMEO, 3000)
        self._connected = True

    def disconnect(self):
        self._connected = False
        for sock in (self._req_socket, self._sub_socket):
            try:
                if sock:
                    sock.close(linger=0)
            except Exception:
                pass
        try:
            if self._ctx:
                self._ctx.term()
        except Exception:
            pass
        self._req_socket = None
        self._sub_socket = None
        self._ctx = None

    def request(self, action: str, params: dict = None) -> dict:
        if not self._connected or not self._req_socket:
            raise RuntimeError("未连接")
        self._req_socket.send_json({"action": action, "params": params or {}})
        return self._req_socket.recv_json()

    def ping(self) -> bool:
        try:
            return self.request("ping").get("status") == "ok"
        except Exception:
            return False
