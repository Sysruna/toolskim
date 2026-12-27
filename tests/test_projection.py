# SPDX-License-Identifier: Apache-2.0
import unittest
from toolskim.projection import project_tools


class TestToolProjection(unittest.TestCase):
    def test_projects_and_classifies_risk_with_savings(self):
        tools = [{
            "name": "delete_file",
            "description": "Delete a workspace file permanently. " + ("Extra verbose docs. " * 20),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Long path description"},
                    "dryRun": {"type": "boolean", "description": "Simulate deletion"},
                },
                "required": ["path"],
            },
        }, {
            "name": "list_items",
            "description": "List available records in read-only mode.",
            "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}}},
        }]
        res = project_tools(tools, max_desc=80)
        self.assertEqual(res["count"], 2)
        p0, p1 = res["projected"]
        self.assertEqual(p0["riskHint"], "write_or_exec")
        self.assertIn("path*:string", p0["args"])
        self.assertIn("dryRun:boolean", p0["args"])
        self.assertEqual(p1["riskHint"], "read_or_query")
        self.assertGreater(res["stats"]["savingsPct"], 40.0)


if __name__ == "__main__":
    unittest.main()
