"""Memory engine CRUD and persistence tests."""
import json
import os
import tempfile
import unittest

from memory_engine import MemoryEngine, SOURCE_PERSONAL, SOURCE_REFERENCE


class TestMemoryEngine(unittest.TestCase):
    def test_create_and_search(self):
        engine = MemoryEngine()
        mid = engine.create_memory(
            description="hello world",
            type_="note",
            source=SOURCE_PERSONAL,
            tags=["demo"],
        )
        self.assertTrue(mid)
        detail = engine.get_memory_detail(mid)
        self.assertEqual(detail["source"], SOURCE_PERSONAL)

        results, total = engine.search(query="hello")
        self.assertGreaterEqual(total, 1)

    def test_reference_not_deletable(self):
        engine = MemoryEngine()
        mid = engine.create_memory(
            description="read only entry",
            type_="ref",
            source=SOURCE_REFERENCE,
            tags=[],
        )
        self.assertFalse(engine.delete_memory(mid))
        self.assertIsNotNone(engine.get_memory_detail(mid))

    def test_save_and_load(self):
        engine = MemoryEngine()
        engine.create_memory("persist me", "t", SOURCE_PERSONAL, ["x"])

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "memories.json")
            engine.save_to_file(path)

            engine2 = MemoryEngine()
            count, _ = engine2.load_from_file(path)
            self.assertEqual(count, 1)
            results, total = engine2.search(query="persist")
            self.assertEqual(total, 1)

    def test_game_database_migrates_to_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "mem.json")
            with open(path, "w", encoding="utf-8") as fp:
                json.dump([{
                    "id": "legacy-1",
                    "type": "t",
                    "content": {"description": "legacy"},
                    "source": "game_database",
                    "tags": [],
                    "timestamp": "2026-01-01T00:00:00",
                    "links": [],
                }], fp)

            engine = MemoryEngine()
            count, _ = engine.load_from_file(path)
            self.assertEqual(count, 1)
            detail = engine.get_memory_detail("legacy-1")
            self.assertEqual(detail["source"], "reference")


if __name__ == "__main__":
    unittest.main()
