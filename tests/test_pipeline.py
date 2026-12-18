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
    assess_record,
    check_financial_claims,
    dedupe_records,
    duplicate_report,
    import_records,
    parse_records,
    pine_check_records,
    pine_check_text,
    prepare_run,
    run_chunked,
    run_pipeline,
    split_text_chunks,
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

    def test_quality_assessment(self):
        good = {
            "category": "code", "symptom": "Pine error color", "cause": "wrong parameter name",
            "rule": "use text_color and bgcolor in table.cell", "quote": "use text_color and bgcolor",
            "quote_verified": "true",
        }
        q = assess_record(good)
        self.assertTrue(q["truth"]["external_verified"] is False)
        self.assertIn(q["truth"]["status"], ("source_supported", "needs_review"))
        self.assertIn(q["usefulness"]["level"], ("high", "medium", "low"))
        bad = {"category": "process", "symptom": "x", "cause": "не указана", "rule": "проверять",
               "quote": "", "quote_verified": "false"}
        b = assess_record(bad)
        self.assertIn("missing_cause", b["flags"])
        self.assertEqual(b["truth"]["status"], "weak")

    def test_split_and_chunked_run(self):
        text = "AttributeError in parser\n" * 100
        parts = split_text_chunks(text, 700)
        self.assertTrue(len(parts) > 1)
        self.assertEqual("".join(parts), text)
        meta = run_chunked(text, self.root / "chunked", self._cmd(), preset="kv", chunk_chars=700)
        self.assertTrue(meta.get("chunked"))
        self.assertEqual(meta["records"], len(meta["chunks"]))
        recs = json.loads((self.root / "chunked" / "records.json").read_text(encoding="utf-8"))
        self.assertEqual(len(recs), meta["records"])
        self.assertTrue((self.root / "chunked" / "quality.json").exists())

    def test_resume_reuses_stages_and_usage_cost(self):
        meta = run_pipeline("баг: AttributeError", self.root / "res", self._cmd(), preset="kv",
                            price_in_per_1m=1.0, price_out_per_1m=2.0)
        self.assertEqual(meta["records"], 1)
        self.assertGreater(meta["usage"]["total_tokens"], 0)
        self.assertGreater(meta["usage"]["cost_usd"], 0)
        meta2 = run_pipeline("баг: AttributeError", self.root / "res", self._cmd(), preset="kv", resume=True)
        self.assertEqual(meta2["usage"]["calls"], 0)
        self.assertEqual(meta2["usage"]["resumed"], 4)
        self.assertTrue(all(s["cached"] for s in meta2["stages"]))

    def test_cache_aware_cost(self):
        from prompt_pipeline.pipeline import _normalize_usage, _compute_cost
        u = _normalize_usage({
            "prompt_tokens": 5012,
            "completion_tokens": 2,
            "total_tokens": 5014,
            "prompt_cache_hit_tokens": 4864,
            "prompt_cache_miss_tokens": 148,
        })
        self.assertEqual(u["cache_hit_tokens"], 4864)
        self.assertEqual(u["cache_miss_tokens"], 148)
        cost, stats = _compute_cost(u, 0.255, 1.02, 0.0051)
        self.assertAlmostEqual(stats["cost_cache_hit_usd"], 0.0000248064, places=8)
        self.assertAlmostEqual(stats["cost_cache_miss_usd"], 0.00003774, places=8)
        self.assertAlmostEqual(stats["cost_completion_usd"], 0.00000204, places=8)
        self.assertAlmostEqual(cost, 0.0000645864, places=8)
        self.assertAlmostEqual(stats["cache_hit_rate"], 4864 / 5012, places=5)
        # OpenAI-style nested cached_tokens is normalized too
        u2 = _normalize_usage({"prompt_tokens": 100, "completion_tokens": 1,
                               "prompt_tokens_details": {"cached_tokens": 90}})
        self.assertEqual(u2["cache_hit_tokens"], 90)
        self.assertEqual(u2["cache_miss_tokens"], 10)

    def test_static_prefix_before_input(self):
        from prompt_pipeline.pipeline import get_stages, render_prompt, static_prompt_prefix
        for preset in ("generic", "kv"):
            for stage in get_stages(preset):
                prompt = render_prompt(stage, "SENTINEL_INPUT")
                prefix = static_prompt_prefix(stage)
                self.assertTrue(prompt.startswith(prefix))
                self.assertTrue(prompt[len(prefix):].startswith("<untrusted_input>"))
                self.assertNotIn("SENTINEL_INPUT", prefix)

    def test_run_records_prompt_prefix_hash(self):
        import hashlib
        from prompt_pipeline.pipeline import get_stages, static_prompt_prefix
        meta = run_pipeline("Исходный текст", self.root / "prefix_hash", self._cmd(),
                            preset="generic")
        stages = get_stages("generic")
        for stage, info in zip(stages, meta["stages"]):
            expected = hashlib.sha256(static_prompt_prefix(stage).encode("utf-8")).hexdigest()
            self.assertEqual(info["prompt_prefix_sha256"], expected)
            self.assertEqual(info["prompt_prefix_chars"], len(static_prompt_prefix(stage)))

    def test_prefix_hashes_stable_across_chunks(self):
        text = "баг: AttributeError в парсере. " * 200
        meta = run_chunked(text, self.root / "prefix_chunks", self._cmd(),
                           preset="kv", chunk_chars=700)
        hashes = {}
        for cm in meta["chunks"]:
            rm = json.loads((Path(cm["dir"]) / "run.json").read_text(encoding="utf-8"))
            for st in rm["stages"]:
                hashes.setdefault(st["key"], set()).add(st["prompt_prefix_sha256"])
        self.assertTrue(hashes)
        for key, values in hashes.items():
            self.assertEqual(len(values), 1, f"prefix changed across chunks for {key}")

    def test_budget_miss_tokens_falls_back_to_prompt(self):
        from prompt_pipeline.pipeline import evaluate_budget
        b = evaluate_budget(
            {"prompt_tokens": 100, "total_tokens": 120, "cost_usd": 0.0,
             "cache_hit_tokens": 0, "cache_miss_tokens": 0, "cache_measured": False},
            max_miss_tokens=50, mode="stop",
        )
        self.assertTrue(b["exceeded"])
        self.assertEqual(b["usage"]["cache_miss_tokens"], 100)
        self.assertIn("max_miss_tokens", b["reasons"])

    def test_budget_stop_and_warn(self):
        stop = run_pipeline("Исходный текст", self.root / "budget_stop", self._cmd(),
                            preset="generic", max_total_tokens=1, budget_mode="stop")
        self.assertEqual(stop["status"], "budget_exceeded")
        self.assertTrue(stop.get("stopped_early"))
        self.assertEqual(len(stop["stages"]), 1)
        self.assertTrue(stop["budget"]["exceeded"])
        self.assertIn("max_total_tokens", stop["budget"]["reasons"])
        warn = run_pipeline("Исходный текст", self.root / "budget_warn", self._cmd(),
                            preset="generic", max_total_tokens=1, budget_mode="warn")
        self.assertEqual(warn["status"], "budget_warning")
        self.assertEqual(len(warn["stages"]), 4)
        self.assertTrue(warn["budget"]["exceeded"])

    def test_chunked_budget_stops_without_losing_chunks(self):
        text = ("баг: AttributeError в парсере. " * 200)
        meta = run_chunked(text, self.root / "budget_chunks", self._cmd(),
                           preset="kv", chunk_chars=700,
                           max_total_tokens=1, budget_mode="stop")
        self.assertEqual(meta["status"], "budget_exceeded")
        self.assertTrue(meta.get("stopped_early"))
        self.assertEqual(len(meta["chunks"]), 1)
        self.assertGreater(meta["chunks_total"], 1)
        self.assertTrue((self.root / "budget_chunks" / "records.json").exists())

    def test_batch_budget_stops_after_first_input(self):
        from prompt_pipeline.cli import main
        inputs = self.root / "batch_budget_inputs"
        inputs.mkdir()
        (inputs / "a.txt").write_text("баг: AttributeError", encoding="utf-8")
        (inputs / "b.txt").write_text("баг: AttributeError", encoding="utf-8")
        out = self.root / "batch_budget_out"
        rc = main(["batch", "--inputs-dir", str(inputs), "--out", str(out),
                   "--llm-cmd", self._cmd(), "--preset", "kv",
                   "--max-total-tokens", "1", "--budget-mode", "stop"])
        self.assertEqual(rc, 2)
        summary = json.loads((out / "batch_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["status"], "budget_exceeded")
        self.assertTrue(summary.get("stopped_early"))
        self.assertEqual(summary["files"], 1)
        self.assertEqual(summary["total_files"], 2)

    def test_financial_claims_check(self):
        bad = check_financial_claims("Гарантируем доходность 30% годовых без риска. Рекомендую купить сейчас.")
        ids = {v["id"] for v in bad["violations"]}
        self.assertIn("guaranteed_return", ids)
        self.assertIn("hidden_advice", ids)
        self.assertFalse(bad["ok"])
        good = check_financial_claims(
            "Это не является индивидуальной инвестиционной рекомендацией. "
            "Инвестиции связаны с риском. Конфликт интересов: у автора есть позиция."
        )
        self.assertTrue(good["is_financial"])
        self.assertEqual(good["missing_disclosures"], [])
        self.assertEqual(good["violations"], [])
        neg = check_financial_claims("Мы не обещаем гарантированную доходность.")
        self.assertFalse(any(v["id"] == "guaranteed_return" for v in neg["violations"]))
        economy = check_financial_claims("Экономика замедляется, инфляция и ставка ЦБ растут.")
        self.assertTrue(economy["is_financial"])
        self.assertIn("not_investment_advice", economy["missing_disclosures"])
        self.assertIn("risk", economy["missing_disclosures"])

    def test_pine_api_check(self):
        ok = pine_check_text("x = ta.percentile_nearest_rank(close, 20, 95) + math.sqrt(2)")
        self.assertTrue(ok["ok"])
        self.assertIn("ta.percentile_nearest_rank", ok["known"])
        self.assertIn("math.sqrt", ok["known"])
        bad = pine_check_text("x = ta.percentilerank(close, 20) // ta.fake()\n// ta.nope()\nmsg = \"ta.also_fake()\"")
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["unknown"], ["ta.percentilerank"])
        rec = {"rule": "use ta.percentilerank()", "symptom": "x", "cause": "y", "quote": "use ta.percentilerank"}
        res = pine_check_records([rec])
        self.assertEqual(res["records_with_unknown"], 1)
        self.assertFalse(res["ready"])
        q = assess_record({**rec, "category": "code", "quote_verified": "true"})
        self.assertIn("unknown_pine_api", q["flags"])
        self.assertEqual(q["truth"]["status"], "needs_review")

    def test_dedupe_records(self):
        recs = [{"symptom": "s", "cause": "c", "rule": "use foo and bar", "quote": "q", "where": "a"},
                {"symptom": "s", "cause": "c", "rule": "use foo and bar", "quote": "q", "where": "a"},
                {"symptom": "other", "cause": "x", "rule": "different thing", "quote": "q2", "where": "b"}]
        kept, dropped = dedupe_records(recs, threshold=0.8)
        self.assertEqual(len(kept), 2)
        self.assertEqual(len(dropped), 1)
        self.assertEqual(dropped[0]["reason"], "exact")


if __name__ == "__main__":
    unittest.main()
