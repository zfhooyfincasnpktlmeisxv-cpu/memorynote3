"""Decision engine tests."""
import unittest

from memory_engine import MemoryEngine, SOURCE_DERIVED_RULE
from decision_engine import decide, match_derived_rules, state_cluster_key


class TestDecisionEngine(unittest.TestCase):
    def setUp(self):
        self.engine = MemoryEngine()

    def test_candidate_score(self):
        state = {
            "candidates": [
                {"label": "fail_fast", "score": 10},
                {"label": "retry_with_backoff", "score": 42},
            ]
        }
        result = decide(self.engine, state)
        self.assertEqual(result.action, "retry_with_backoff")
        self.assertEqual(result.rule, "candidate_score")

    def test_derived_rule_match(self):
        self.engine.create_memory(
            description="429 → backoff",
            type_="决策规则",
            source=SOURCE_DERIVED_RULE,
            tags=["规则"],
            structured={
                "conditions": {"status": "429"},
                "recommended_action": "retry_with_backoff",
                "confidence": 0.9,
            },
        )
        matches = match_derived_rules(self.engine, {"status": "429"})
        self.assertEqual(len(matches), 1)
        result = decide(self.engine, {"status": "429"})
        self.assertEqual(result.action, "retry_with_backoff")
        self.assertEqual(result.rule, "derived_rule")

    def test_no_match(self):
        result = decide(self.engine, {"foo": "bar"})
        self.assertEqual(result.action, "无匹配规则")

    def test_cluster_key_stable(self):
        k1 = state_cluster_key({"b": 2, "a": 1})
        k2 = state_cluster_key({"a": 1, "b": 2})
        self.assertEqual(k1, k2)


if __name__ == "__main__":
    unittest.main()
