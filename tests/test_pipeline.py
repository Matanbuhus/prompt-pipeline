import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
# sibling agent-reliability core for import_records test
CORE_SRC = Path(__file__).resolve().parents[2] / "agent-reliability" / "src"
if CORE_SRC.exists():
    sys.path.insert(0, str(CORE_SRC))

from prompt_pipeline import (
    PipelineError,
    duplicate_report,
    import_records,
    parse_records,
    prepare_run,
    run_pipeline,
    status,
)

MOCK_SCRIPT = r'''
import sys
p = sys.stdin.read()
if "Этап 4" in p:
    if "Knowledge Vault" in p or "Валидатор" in p or "валидный JSON" in p:
        print('[{"category": "code", "symptom": "AttributeError in parser", "cause": "renamed field", "rule": "grep references after rename", "quote": "AttributeError", "where": "parser.py"}]')
    else:
        print("ФИНАЛЬНЫЙ ТЕКСТ")
elif "Этап 3" in p:
    print("## Предлагаемая структура\\n1. parser")
elif "Этап 2" in p:
    print("## Граф связей\\n- parser -> AttributeError: причина")
elif "Этап 1" in p:
    print("## Ядро\\n- parser — 10 — центральное понятие")
else:
    print("UNEXPECTED")
'''


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.mock = self.root / "mock_llm.py"
        self.mock.write_text(MOCK_SCRIPT, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _cmd(self):
        return f'"{sys.executable}" "{self.mock}"'

    def test_prepare(self):
        meta = prepare_run("Исходный текст", self.root / "run", preset="generic")
        self.assertEqual(len(meta["stages"]), 4)
        self.assertTrue((self.root / "run" / "prompts" / "01_keywords.prompt.md").exists())
        self.assertTrue((self.root / "run" / "prompts" / "04_output.prompt.template.md").exists())

    def test_generic_run(self):
        meta = run_pipeline("Исходный текст", self.root / "run", self._cmd(), preset="generic")
        self.assertEqual([s["key"] for s in meta["stages"]], ["keywords", "relations", "structure", "output"])
        for name in ("01_keywords.md", "02_relations.md", "03_structure.md", "04_output.md"):
            self.assertTrue((self.root / "run" / name).exists(), name)
        out4 = (self.root / "run" / "04_output.md").read_text(encoding="utf-8")
        self.assertIn("ФИНАЛЬНЫЙ ТЕКСТ", out4)
        prompt4 = (self.root / "run" / "prompts" / "04_output.prompt.md").read_text(encoding="utf-8")
        self.assertIn("Исходный текст", prompt4)
        self.assertIn("Предлагаемая структура", prompt4)
        self.assertIn("output", status(self.root / "run")["meta"]["stages"][-1]["key"])

    def test_kv_run_and_import(self):
        meta = run_pipeline("баг: AttributeError ...", self.root / "kv", self._cmd(), preset="kv")
        self.assertEqual(meta["records"], 1)
        recs = json.loads((self.root / "kv" / "records.json").read_text(encoding="utf-8"))
        self.assertEqual(recs[0]["symptom"], "AttributeError in parser")
        if CORE_SRC.exists():
            added = import_records(recs, self.root / "project")
            self.assertEqual(len(added), 1)
            self.assertEqual(added[0]["rule"], "grep references after rename")
            # duplicate import is skipped
            self.assertEqual(import_records(recs, self.root / "project"), [])

    def test_parse_records_rejects_missing_fields(self):
        with self.assertRaises(PipelineError):
            parse_records('[{"category": "code", "symptom": "x"}]')
        self.assertEqual(
            parse_records('```json\n[{"symptom":"s","cause":"c","rule":"r","quote":"q"}]\n```')[0]["category"],
            "text",
        )

    def test_ungrounded_quote_rejected(self):
        bad = self.root / "bad_mock.py"
        bad.write_text(
            'import sys, json\nsys.stdin.read()\n'
            'print(json.dumps([{"category":"code","symptom":"s","cause":"c",'
            '"rule":"r","quote":"THERE IS NO SUCH QUOTE IN INPUT"}]))\n',
            encoding="utf-8",
        )
        cmd = f'"{sys.executable}" "{bad}"'
        with self.assertRaises(PipelineError):
            run_pipeline("реальный текст без такой цитаты", self.root / "bad", cmd, preset="kv", quarantine=False)

    def test_quarantine_keeps_valid_records(self):
        mock = self.root / "mixed_mock.py"
        mock.write_text(
            'import sys, json\nsys.stdin.read()\n'
            'print(json.dumps(['
            '{"category":"code","symptom":"s1","cause":"c1","rule":"r1","quote":"AttributeError"},'
            '{"category":"code","symptom":"s2","cause":"c2","rule":"r2","quote":"NO SUCH QUOTE"}]))\n',
            encoding="utf-8",
        )
        cmd = f'"{sys.executable}" "{mock}"'
        meta = run_pipeline("баг: AttributeError в парсере", self.root / "mixed", cmd, preset="kv")
        self.assertEqual(meta["records"], 1)
        self.assertEqual(meta["quarantined"], 1)
        recs = json.loads((self.root / "mixed" / "records.json").read_text(encoding="utf-8"))
        self.assertEqual(recs[0]["quote_verified"], "true")
        q = json.loads((self.root / "mixed" / "quarantine.json").read_text(encoding="utf-8"))
        self.assertEqual(q[0]["quote_verified"], "false")
        self.assertIn("quote not found", q[0]["quarantine_reason"])

    def test_duplicate_report(self):
        recs = [
            {"symptom": "Pine error color", "cause": "wrong param", "rule": "use text_color and bgcolor", "quote": "q", "where": "a"},
            {"symptom": "Pine error color", "cause": "wrong param", "rule": "use text_color and bgcolor", "quote": "q", "where": "a"},
            {"symptom": "no holdout", "cause": "overfitting risk", "rule": "reserve a holdout set", "quote": "q2", "where": "b"},
        ]
        rep = duplicate_report(recs)
        self.assertEqual(rep["records"], 3)
        self.assertEqual(rep["exact_duplicate_groups"], 1)
        self.assertGreaterEqual(rep["duplicate_records"], 2)

    def test_unknown_preset(self):
        with self.assertRaises(PipelineError):
            prepare_run("x", self.root / "bad", preset="nope")


if __name__ == "__main__":
    unittest.main()
