"""MemoryNote3 - 通用记忆笔记本
PyQt6 + QML · 分层记忆 · 决策反馈 · ZMQ/HTTP
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys

from PyQt6.QtCore import QThread, QTimer, QUrl, QObject, pyqtSignal, pyqtSlot
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtWidgets import QApplication

from memory_engine import (
    MemoryEngine,
    SOURCE_DERIVED_RULE,
    SOURCE_PERSONAL,
    SOURCE_REFERENCE,
)

try:
    from zmq_server import MemoryZMQServer
    ZMQ_AVAILABLE = True
except ImportError:
    ZMQ_AVAILABLE = False

try:
    from api_server import MemoryAPIServer
    HTTP_AVAILABLE = True
except ImportError:
    HTTP_AVAILABLE = False

from bootstrap import ensure_memories_file
from context_store import ContextStore
from decision_engine import decide as run_decide
from version import __version__


class SaveWorker(QThread):
    finished = pyqtSignal(float)
    error = pyqtSignal(str)

    def __init__(self, engine: MemoryEngine, filepath: str):
        super().__init__()
        self.engine = engine
        self.filepath = filepath

    def run(self):
        try:
            self.finished.emit(self.engine.save_to_file(self.filepath))
        except Exception as e:
            self.error.emit(str(e))


class LoadWorker(QThread):
    finished = pyqtSignal(int, float)
    error = pyqtSignal(str)

    def __init__(self, filepath: str):
        super().__init__()
        self.filepath = filepath
        self.engine = MemoryEngine()

    def run(self):
        try:
            count, elapsed = self.engine.load_from_file(self.filepath)
            self.finished.emit(count, elapsed)
        except Exception as e:
            self.error.emit(str(e))


class MemoryBridge(QObject):
    loadingChanged = pyqtSignal(bool)
    memoriesLoaded = pyqtSignal(int, float)
    memoryCreated = pyqtSignal(str)
    errorOccurred = pyqtSignal(str)
    saved = pyqtSignal(float)
    similarFound = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.filepath = ensure_memories_file()
        self._save_timer = QTimer()
        self._save_timer.timeout.connect(self._do_save)
        self._load_worker = None
        self._save_worker = None
        self._pending_decision: dict = {}

        self.engine = MemoryEngine()
        try:
            self.engine.load_from_file(self.filepath)
        except Exception:
            pass
        self.engine.set_save_callback(self._on_dirty_changed)

    def _on_dirty_changed(self):
        self._save_timer.start(5000)

    def _do_save(self):
        self._save_timer.stop()
        if self.engine.is_dirty:
            self._save_worker = SaveWorker(self.engine, self.filepath)
            self._save_worker.finished.connect(self.saved)
            self._save_worker.error.connect(self.errorOccurred)
            self._save_worker.start()

    @pyqtSlot()
    def loadMemories(self):
        self.loadingChanged.emit(True)
        self._load_worker = LoadWorker(self.filepath)
        self._load_worker.finished.connect(self._on_load_finished)
        self._load_worker.error.connect(self._on_load_error)
        self._load_worker.start()

    def _on_load_finished(self, count: int, elapsed: float):
        self.engine = self._load_worker.engine
        self.engine.set_save_callback(self._on_dirty_changed)
        self.loadingChanged.emit(False)
        self.memoriesLoaded.emit(count, elapsed)

    def _on_load_error(self, error: str):
        self.loadingChanged.emit(False)
        self.errorOccurred.emit(error)

    @pyqtSlot(str, str, str, list, result=str)
    def createMemory(self, description: str, type_: str, source: str, tags: list) -> str:
        try:
            src = source if source else SOURCE_PERSONAL
            mem_id = self.engine.create_memory(description=description, type_=type_, source=src, tags=tags)
            if src == SOURCE_PERSONAL:
                similar = self.engine.check_similarity(description, 0.9)
                if similar:
                    self.similarFound.emit(json.dumps([
                        {"id": sid, "similarity": round(s, 2)} for sid, s in similar[:5]
                    ], ensure_ascii=False))
            detail = self.engine.get_memory_detail(mem_id)
            return json.dumps(detail, ensure_ascii=False)
        except Exception as e:
            self.errorOccurred.emit(str(e))
            return "{}"

    @pyqtSlot(str, str, str, str, list, result=bool)
    def updateMemory(self, memory_id: str, description: str, type_: str, source: str, tags: list) -> bool:
        try:
            return self.engine.update_memory(memory_id, description=description, type_=type_, tags=tags)
        except Exception as e:
            self.errorOccurred.emit(str(e))
            return False

    @pyqtSlot(str, result=str)
    def deleteMemory(self, memory_id: str) -> str:
        try:
            return "success" if self.engine.delete_memory(memory_id) else "error:不可删除"
        except Exception as e:
            return f"error:{e}"

    @pyqtSlot(str, result=str)
    def getMemory(self, memory_id: str) -> str:
        detail = self.engine.get_memory_detail(memory_id)
        return json.dumps(detail if detail else {}, ensure_ascii=False)

    @pyqtSlot(str, str, str, str, str, str, int, int, result=str)
    def searchMemories(
        self, query: str, type_filter: str, tag_filter: str,
        source_filter: str, time_start: str, time_end: str,
        page: int, page_size: int,
    ) -> str:
        try:
            q = query.strip() if query else None
            memories, _ = self.engine.search(
                query=q,
                type_filter=type_filter or None,
                tag_filter=tag_filter or None,
                source_filter=source_filter or None,
                page=page,
                page_size=page_size,
            )
            return json.dumps(memories, ensure_ascii=False)
        except Exception as e:
            self.errorOccurred.emit(str(e))
            return "[]"

    @pyqtSlot(result=str)
    def getAllTypes(self) -> str:
        return json.dumps(self.engine.get_all_types(), ensure_ascii=False)

    @pyqtSlot(result=str)
    def getAllTags(self) -> str:
        return json.dumps(self.engine.get_all_tags(), ensure_ascii=False)

    @pyqtSlot(result=str)
    def getAllSources(self) -> str:
        return json.dumps(self.engine.get_all_sources(), ensure_ascii=False)

    @pyqtSlot(result=str)
    def getSourceStats(self) -> str:
        return json.dumps(self.engine.get_source_stats(), ensure_ascii=False)

    @pyqtSlot(int, int, result=str)
    def listMemories(self, page: int, page_size: int) -> str:
        try:
            memories, _ = self.engine.list_memories_paginated(page=page, page_size=page_size)
            return json.dumps(memories, ensure_ascii=False)
        except Exception as e:
            self.errorOccurred.emit(str(e))
            return "[]"

    @pyqtSlot(result=int)
    def getTotalCount(self) -> int:
        return self.engine.total_count

    @pyqtSlot(result=int)
    def cleanupDeadLinks(self) -> int:
        return self.engine.cleanup_dead_links()

    @pyqtSlot(str, result=str)
    def decide(self, state_json: str) -> str:
        try:
            state = json.loads(state_json) if state_json.strip() else {}
            result = run_decide(self.engine, state)
            self._pending_decision[result.decision_id] = {
                "action": result.action_label,
                "state": state,
            }
            return json.dumps(result.to_dict(), ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @pyqtSlot(str, str, str, result=str)
    def feedback(self, decision_id: str, result: str, score: str) -> str:
        try:
            pending = self._pending_decision.pop(decision_id, {})
            mem_id = self.engine.feedback(
                decision_id,
                pending.get("action", ""),
                pending.get("state", {}),
                result,
                score or None,
            )
            detail = self.engine.get_memory_detail(mem_id)
            return json.dumps(detail if detail else {}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @pyqtSlot(result=int)
    def triggerRuleInduction(self) -> int:
        return self.engine.trigger_rule_induction()

    @pyqtSlot(str, str, bool, result=str)
    def importFromJson(self, json_text: str, source: str, skip_dup: bool) -> str:
        success = skipped = 0
        try:
            items = json.loads(json_text)
            if not isinstance(items, list):
                return json.dumps({"success": 0, "skipped": 0, "error": "需要 JSON 数组"})
            for item in items:
                if not isinstance(item, dict):
                    skipped += 1
                    continue
                desc = item.get("description") or (
                    item.get("content", {}).get("description") if isinstance(item.get("content"), dict) else ""
                )
                if not desc:
                    skipped += 1
                    continue
                if skip_dup:
                    if self.engine.check_similarity(desc, 0.95):
                        skipped += 1
                        continue
                self.engine.create_memory(
                    description=desc,
                    type_=item.get("type", ""),
                    source=source or item.get("source", SOURCE_PERSONAL),
                    tags=item.get("tags", []),
                    structured=item.get("structured") or (
                        item.get("content", {}).get("structured") if isinstance(item.get("content"), dict) else None
                    ),
                )
                success += 1
            return json.dumps({"success": success, "skipped": skipped})
        except Exception as e:
            return json.dumps({"success": success, "skipped": skipped, "error": str(e)})

    @pyqtSlot(str, str, bool, result=str)
    def importFromCsv(self, csv_text: str, source: str, skip_dup: bool) -> str:
        success = skipped = 0
        try:
            reader = csv.DictReader(io.StringIO(csv_text))
            for row in reader:
                desc = (row.get("description") or row.get("content") or "").strip()
                if not desc:
                    skipped += 1
                    continue
                if skip_dup and self.engine.check_similarity(desc, 0.95):
                    skipped += 1
                    continue
                tags = [t.strip() for t in (row.get("tags") or "").split(",") if t.strip()]
                self.engine.create_memory(
                    description=desc,
                    type_=row.get("type", ""),
                    source=source or row.get("source", SOURCE_PERSONAL),
                    tags=tags,
                )
                success += 1
            return json.dumps({"success": success, "skipped": skipped})
        except Exception as e:
            return json.dumps({"success": success, "skipped": skipped, "error": str(e)})

    @pyqtSlot()
    def forceSave(self):
        self._do_save()

    @pyqtSlot(result=str)
    def getDataPath(self) -> str:
        return self.filepath

    @pyqtSlot(result=str)
    def getSourceConstants(self) -> str:
        return json.dumps({
            "REFERENCE": SOURCE_REFERENCE,
            "PERSONAL": SOURCE_PERSONAL,
            "DERIVED_RULE": SOURCE_DERIVED_RULE,
        })


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("MemoryNote3")
    app.setApplicationVersion(__version__)

    engine_qml = QQmlApplicationEngine()
    bridge = MemoryBridge()
    context_store = ContextStore()
    engine_qml.rootContext().setContextProperty("bridge", bridge)

    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)
        qml_file = os.path.join(base_dir, "main.qml")
        if not os.path.exists(qml_file):
            qml_file = os.path.join(base_dir, "_internal", "main.qml")
    else:
        qml_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.qml")

    engine_qml.load(QUrl.fromLocalFile(qml_file))
    if not engine_qml.rootObjects():
        return 1

    zmq_server = None
    http_server = None

    if os.environ.get("MEMORYNOTE3_DISABLE_ZMQ", "0") != "1" and ZMQ_AVAILABLE:
        try:
            zmq_server = MemoryZMQServer(engine=bridge.engine, context_store=context_store)
            zmq_server.start()
            print(f"MemoryNote3 v{__version__}")
            print(f"ZMQ: REP={zmq_server.rep_addr} PUB={zmq_server.pub_addr}")
        except Exception as e:
            print(f"ZMQ 启动失败: {e}")

    if os.environ.get("MEMORYNOTE3_ENABLE_HTTP", "0") == "1" and HTTP_AVAILABLE:
        try:
            port = int(os.environ.get("MEMORYNOTE3_HTTP_PORT", "8777"))
            http_server = MemoryAPIServer(engine=bridge.engine, context_store=context_store, port=port)
            http_server.start()
            print(f"HTTP API: {http_server.url}")
        except Exception as e:
            print(f"HTTP 启动失败: {e}")

    QTimer.singleShot(100, bridge.loadMemories)

    try:
        return app.exec()
    finally:
        if zmq_server:
            zmq_server.stop()
        if http_server:
            http_server.stop()


if __name__ == "__main__":
    sys.exit(main())
