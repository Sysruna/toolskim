import unittest
from toolskim.kv_cache import mask_turn_observations, pin_tool_prefix

class KvCacheTests(unittest.TestCase):
    def test_prefix_pin_keeps_base_order(self):
        base = [{"name": f"t{i}"} for i in range(5)]
        dyn = [{"name": "t2"}, {"name": "ext1"}]
        res = pin_tool_prefix(base, dyn)
        self.assertEqual([t["name"] for t in res["tools"]], ["t0", "t1", "t2", "t3", "t4", "ext1"])
    def test_mask_older_observations_only(self):
        msgs = [{"role": "tool", "content": "x" * 600} for _ in range(12)]
        res = mask_turn_observations(msgs, mask_after=10, mask_min_chars=500)
        self.assertTrue(res[0].get("masked"))
        self.assertTrue(res[1].get("masked"))
        self.assertFalse(res[2].get("masked"))
