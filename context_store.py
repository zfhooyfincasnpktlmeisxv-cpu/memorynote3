"""
MemoryNote3 外部上下文存储

供 ZMQ / HTTP 推送当前业务状态（非游戏专用）。
"""
from __future__ import annotations

import json
import threading
from typing import Any, Callable, Optional


class ContextStore:
    """线程安全的键值上下文 + 可选变更回调。"""

    def __init__(self):
        self._lock = threading.RLock()
        self._state: dict = {}
        self._version: int = 0
        self._on_updated: Optional[Callable[[dict], None]] = None

    @property
    def current_state(self) -> dict:
        with self._lock:
            return dict(self._state)

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def set_on_updated(self, callback: Optional[Callable[[dict], None]]) -> None:
        self._on_updated = callback

    def update(self, patch: dict, merge: bool = True) -> dict:
        if not isinstance(patch, dict):
            patch = {}
        with self._lock:
            if merge and self._state:
                merged = dict(self._state)
                merged.update(patch)
                self._state = merged
            else:
                self._state = dict(patch)
            self._version += 1
            state = dict(self._state)

        if self._on_updated:
            try:
                self._on_updated(state)
            except Exception:
                pass
        return state

    def replace(self, state: dict) -> dict:
        return self.update(state, merge=False)

    def clear(self) -> None:
        self.replace({})

    def get_flat_state(self) -> dict:
        with self._lock:
            return {
                'version': self._version,
                'keys': sorted(self._state.keys()),
                'state': dict(self._state),
            }

    def get_summary(self, max_len: int = 500) -> str:
        with self._lock:
            if not self._state:
                return '无上下文数据'
            text = json.dumps(self._state, ensure_ascii=False, indent=0)
            if len(text) > max_len:
                return text[:max_len] + '…'
            return text
