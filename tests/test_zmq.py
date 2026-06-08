"""ZeroMQ server integration tests (ephemeral ports)."""
import os
import unittest

from memory_engine import MemoryEngine
from context_store import ContextStore
from zmq_server import MemoryZMQServer, MemoryZMQClient


def _free_port(base: int) -> str:
    return f"tcp://127.0.0.1:{base}"


class TestZMQServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._port_seq = 19000 + (os.getpid() % 1000)

    def setUp(self):
        self._port_seq = type(self)._port_seq
        type(self)._port_seq += 2
        rep = _free_port(self._port_seq)
        pub = _free_port(self._port_seq + 1)

        self.engine = MemoryEngine()
        self.ctx = ContextStore()
        self.server = MemoryZMQServer(
            engine=self.engine,
            context_store=self.ctx,
            rep_addr=rep,
            pub_addr=pub,
        )
        self.server.start()
        self.client = MemoryZMQClient(rep_addr=rep, pub_addr=pub)
        self.client.connect()

    def tearDown(self):
        self.client.disconnect()
        self.server.stop()

    def test_ping_and_health(self):
        self.assertTrue(self.client.ping())
        health = self.client.request("health")
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["data"]["service"], "MemoryNote3")

    def test_memory_crud(self):
        created = self.client.request("create", {
            "description": "zmq test entry",
            "type": "note",
            "source": "personal",
            "tags": ["test"],
        })
        self.assertEqual(created["status"], "ok")
        mid = created["data"]["id"]

        got = self.client.request("memory_get", {"id": mid})
        self.assertEqual(got["data"]["id"], mid)

        deleted = self.client.request("delete", {"id": mid})
        self.assertTrue(deleted["data"]["success"])

    def test_decide_candidates(self):
        resp = self.client.request("decide", {
            "state": {
                "candidates": [
                    {"label": "a", "score": 1},
                    {"label": "b", "score": 99},
                ]
            }
        })
        self.assertEqual(resp["status"], "ok")
        self.assertEqual(resp["data"]["action"], "b")

    def test_context_push_and_live_decide(self):
        self.client.request("context_push", {"state": {"status": "429"}})
        resp = self.client.request("decide", {"use_live_context": True})
        self.assertEqual(resp["status"], "ok")


if __name__ == "__main__":
    unittest.main()
