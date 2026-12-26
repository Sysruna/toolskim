import unittest

from toolskim.slicer import offload_large_output, safe_grep_documents


class GrepAndOffloadTest(unittest.TestCase):
    def test_four_state_grep_contract(self):
        docs = {"a.md": "alpha 1\nalpha 2\nalpha 3\n", "b.md": "beta only\n"}
        m = safe_grep_documents(docs, "alpha", limit=2)
        self.assertEqual(m["status"], "MATCH_FOUND")
        self.assertEqual(m["exitCode"], 0)
        self.assertTrue(m["hasMore"])
        self.assertEqual(len(m["matches"]), 2)

        pe = safe_grep_documents(docs, "alpha", offset=10, limit=2)
        self.assertEqual(pe["status"], "PAGINATION_END")
        self.assertEqual(pe["exitCode"], 0)

        nm1 = safe_grep_documents(docs, "zzz_missing", consecutive_no_match=0)
        self.assertEqual(nm1["status"], "NO_MATCH")
        self.assertEqual(nm1["exitCode"], 1)
        self.assertFalse(nm1["suggestSemanticFallback"])

        nm2 = safe_grep_documents(docs, "zzz_missing", consecutive_no_match=1)
        self.assertTrue(nm2["suggestSemanticFallback"])

        err = safe_grep_documents(docs, "[unclosed")
        self.assertEqual(err["status"], "SYNTAX_OR_IO_ERROR")
        self.assertEqual(err["exitCode"], 2)

    def test_offload_large_output_over_500_lines(self):
        big = "\n".join(f"line-{i}" for i in range(550))
        res = offload_large_output(big)
        self.assertTrue(res["offloaded"])
        self.assertEqual(res["totalLines"], 550)
        self.assertIn("line-0", res["headSummary"])
        self.assertIn("offloaded: 550 lines", res["preview"])


if __name__ == "__main__":
    unittest.main()
