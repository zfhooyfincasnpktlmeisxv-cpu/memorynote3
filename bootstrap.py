"""Bootstrap helpers: data path, first-run sample copy."""
from __future__ import annotations

import os
import shutil
import sys


def project_root() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def get_data_dir() -> str:
    data_dir = os.path.join(project_root(), "data")
    os.makedirs(data_dir, exist_ok=True)
    return data_dir


def get_memories_path() -> str:
    return os.path.join(get_data_dir(), "memories.json")


def ensure_memories_file() -> str:
    """Create data/memories.json from examples/sample on first run."""
    path = get_memories_path()
    if os.path.exists(path):
        return path

    sample = os.path.join(project_root(), "examples", "sample_memories.json")
    if os.path.isfile(sample):
        shutil.copy(sample, path)
    else:
        with open(path, "w", encoding="utf-8") as fp:
            fp.write("[]\n")
    return path


def load_engine():
    from memory_engine import MemoryEngine

    engine = MemoryEngine()
    path = ensure_memories_file()
    if os.path.exists(path):
        engine.load_from_file(path)
    return engine
