import json
from pathlib import Path
import unittest

from evaluations.scorecards import sheet

ROOT = Path(__file__).parent


class ScorecardTests(unittest.TestCase):
    def test_examples(self):
        for path in ["evaluations/example.json", "skills/study-design/evals/evals.json",
                     "skills/extract-workflow/tests/cases.json"]:
            data = json.loads((ROOT/path).read_text())
            prompts = sheet(data, "prompts")
            reviews = sheet(data, "review")["reviews"]
            self.assertEqual([p["id"] for p in prompts], [r["id"] for r in reviews])
            for prompt, review in zip(prompts, reviews):
                self.assertEqual(set(prompt), {"id", "prompt", "material", "files"})
                self.assertTrue(all(c["result"] == "unknown" for c in review["criteria"]))
                for name in prompt["files"]:
                    self.assertTrue((ROOT/"skills/study-design"/name).is_file())

    def test_ambiguous_or_empty(self):
        record = {"id": 1, "request": "Test", "checks": ["Review"]}
        for data in [[], [record, record], [{"request": "No criteria"}]]:
            with self.assertRaises(ValueError):
                sheet(data, "review")

    def test_material_preserved_and_answers_hidden(self):
        case = {"request": "How?", "material": "Source", "checks": ["Secret rubric"],
                "expected_output": "Secret answer"}
        data = sheet([case], "prompts")
        self.assertEqual(data[0]["material"], "Source")
        self.assertNotIn("Secret", json.dumps(data))
