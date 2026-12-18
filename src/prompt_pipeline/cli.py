"""CLI: prompt-pipeline prepare|run|status|import-kv."""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
from pathlib import Path

from .duplicates import dedupe_records, duplicate_report
from .kv import import_records, parse_records
from .pipeline import PipelineError, evaluate_budget, prepare_run, run_chunked, run_pipeline, status
from .quality import assess_records
from .pine_api_check import check_records as pine_check_records
from .claims_check import check_text as check_financial_claims

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def _out(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="prompt-pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("prepare", help="create run dir + stage prompts without calling a model")
    p.add_argument("--input", required=True, help="input text file (UTF-8)")
    p.add_argument("--out", required=True, help="run directory")
    p.add_argument("--preset", default="generic", choices=["generic", "kv"])

    r = sub.add_parser("run", help="run all stages through an LLM command")
    r.add_argument("--input", required=True, help="input text file (UTF-8)")
    r.add_argument("--out", required=True, help="run directory")
    r.add_argument("--llm-cmd", required=True, help="shell command: reads prompt from stdin, prints answer to stdout")
    r.add_argument("--preset", default="generic", choices=["generic", "kv"])
    r.add_argument("--timeout", type=int, default=300)
    r.add_argument("--cwd", default="")
    r.add_argument("--journal-root", default="", help="for --preset kv: import records into this agent-reliability journal root")
    r.add_argument("--active", action="store_true", help="imported KV records become active (default: archived candidates)")
    r.add_argument("--strict", action="store_true", help="fail the whole run if any quote is not grounded (default: quarantine bad records)")
    r.add_argument("--chunk-chars", type=int, default=0, help="for kv: split long input into chunks of this size")
    r.add_argument("--resume", action="store_true", help="reuse completed stages/chunks from an earlier run")
    r.add_argument("--price-in-per-1m", type=float, default=0.0, help="USD per 1M uncached prompt tokens")
    r.add_argument("--price-out-per-1m", type=float, default=0.0, help="USD per 1M completion tokens")
    r.add_argument("--price-cache-hit-per-1m", type=float, default=None,
                   help="USD per 1M cached prompt tokens (default: same as --price-in-per-1m)")
    r.add_argument("--max-cost-usd", type=float, default=None, help="hard/soft budget: max USD cost")
    r.add_argument("--max-miss-tokens", type=int, default=None, help="budget: max cache-miss input tokens")
    r.add_argument("--max-total-tokens", type=int, default=None, help="budget: max total tokens")
    r.add_argument("--budget-mode", choices=["stop", "warn"], default="stop",
                   help="stop after the stage/chunk that exceeds the budget, or only warn")
    r.add_argument("--dedupe", action="store_true", help="collapse exact/near duplicates before journal import")

    s = sub.add_parser("status", help="show stage files in a run directory")
    s.add_argument("--out", required=True)

    i = sub.add_parser("import-kv", help="import a records.json into agent-reliability journal")
    i.add_argument("--records", required=True)
    i.add_argument("--root", required=True, help="project root containing .agent_reliability")
    i.add_argument("--active", action="store_true")
    i.add_argument("--dedupe", action="store_true", help="collapse exact/near duplicates before import")
    i.add_argument("--threshold", type=float, default=0.85)

    dup = sub.add_parser("duplicates", help="exact/near duplicate report over records.json files")
    dup.add_argument("--dir", default="", help="recursively scan this directory for records.json")
    dup.add_argument("--records", action="append", default=[], help="records.json file (repeatable)")
    dup.add_argument("--threshold", type=float, default=0.85)
    dup.add_argument("--out", default="", help="optional JSON report path")

    q = sub.add_parser("quality", help="deterministic truth-support/usefulness triage over records.json")
    q.add_argument("--dir", default="")
    q.add_argument("--records", action="append", default=[])
    q.add_argument("--out", default="")
    q.add_argument("--details", action="store_true", help="include per-record assessments")

    dd = sub.add_parser("dedupe", help="collapse exact/near duplicates into a kept records.json")
    dd.add_argument("--dir", default="")
    dd.add_argument("--records", action="append", default=[])
    dd.add_argument("--threshold", type=float, default=0.85)
    dd.add_argument("--out", required=True, help="write kept records JSON here")
    dd.add_argument("--report", default="", help="optional dedupe report JSON path")

    pa = sub.add_parser("pine-api-check", aliases=["pine_api_check"],
                        help="check ta.*/math.* identifiers against Pine v6 reference")
    pa.add_argument("--dir", default="")
    pa.add_argument("--records", action="append", default=[])
    pa.add_argument("--out", default="")
    pa.add_argument("--reference", default="", help="optional JSON reference (namespaces -> names)")
    pa.add_argument("--strict", action="store_true", help="exit 1 if unknown identifiers are found")

    fc = sub.add_parser("claims-check", aliases=["claims_check"],
                        help="financial-claims / disclosure triage (review aid, not legal advice)")
    fc.add_argument("--input", action="append", default=[], help="text/markdown file (repeatable)")
    fc.add_argument("--out", default="")
    fc.add_argument("--strict", action="store_true", help="exit 1 when any high-risk claim or missing disclosure is found")

    b = sub.add_parser("batch", help="run multiple text files with resume and usage/cost summary")
    b.add_argument("--inputs-dir", default="")
    b.add_argument("--inputs", action="append", default=[])
    b.add_argument("--out", required=True)
    b.add_argument("--llm-cmd", required=True)
    b.add_argument("--preset", default="kv", choices=["generic", "kv"])
    b.add_argument("--chunk-chars", type=int, default=0)
    b.add_argument("--workers", type=int, default=1)
    b.add_argument("--resume", action="store_true")
    b.add_argument("--strict", action="store_true")
    b.add_argument("--timeout", type=int, default=300)
    b.add_argument("--cwd", default="")
    b.add_argument("--journal-root", default="")
    b.add_argument("--dedupe", action="store_true")
    b.add_argument("--price-in-per-1m", type=float, default=0.0)
    b.add_argument("--price-out-per-1m", type=float, default=0.0)
    b.add_argument("--price-cache-hit-per-1m", type=float, default=None)
    b.add_argument("--max-cost-usd", type=float, default=None)
    b.add_argument("--max-miss-tokens", type=int, default=None)
    b.add_argument("--max-total-tokens", type=int, default=None)
    b.add_argument("--budget-mode", choices=["stop", "warn"], default="stop")

    a = ap.parse_args(argv)
    try:
        if a.cmd == "prepare":
            text = Path(a.input).read_text(encoding="utf-8")
            _out(prepare_run(text, a.out, a.preset))
        elif a.cmd == "run":
            text = Path(a.input).read_text(encoding="utf-8")
            kwargs = dict(
                preset=a.preset, timeout=a.timeout, cwd=a.cwd or None,
                source=str(Path(a.input).resolve()), quarantine=not a.strict,
                resume=a.resume, price_in_per_1m=a.price_in_per_1m,
                price_out_per_1m=a.price_out_per_1m,
                price_cache_hit_per_1m=a.price_cache_hit_per_1m,
                max_cost_usd=a.max_cost_usd, max_miss_tokens=a.max_miss_tokens,
                max_total_tokens=a.max_total_tokens, budget_mode=a.budget_mode,
            )
            if a.preset == "kv" and a.chunk_chars > 0:
                meta = run_chunked(text, a.out, a.llm_cmd, chunk_chars=a.chunk_chars, **kwargs)
            else:
                meta = run_pipeline(text, a.out, a.llm_cmd, **kwargs)
            records_path = Path(a.out, "records.json")
            if a.preset == "kv" and records_path.exists():
                records = json.loads(records_path.read_text(encoding="utf-8"))
                meta["records"] = len(records)
                if a.journal_root:
                    added = import_records(records, a.journal_root, active=a.active,
                                           dedupe=a.dedupe, threshold=0.85)
                    meta["imported"] = len(added)
            _out(meta)
            if meta.get("status") == "budget_exceeded":
                return 2
        elif a.cmd == "status":
            _out(status(a.out))
        elif a.cmd == "import-kv":
            records = parse_records(Path(a.records).read_text(encoding="utf-8"))
            before = len(records)
            added = import_records(records, a.root, active=a.active,
                                   dedupe=a.dedupe, threshold=a.threshold)
            _out({"records": before, "imported": len(added), "dedupe": a.dedupe, "entries": added})
        elif a.cmd == "duplicates":
            files = []
            if a.dir:
                files += sorted(Path(a.dir).rglob("records.json"))
            files += [Path(f) for f in a.records]
            recs = []
            for f in files:
                data = json.loads(Path(f).read_text(encoding="utf-8"))
                for item in data:
                    rr = dict(item)
                    rr.setdefault("source_file", str(f))
                    recs.append(rr)
            rep = duplicate_report(recs, threshold=a.threshold)
            if a.out:
                Path(a.out).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
            _out(rep)
        elif a.cmd == "quality":
            files = sorted(Path(a.dir).rglob("records.json")) if a.dir else []
            files += [Path(f) for f in a.records]
            recs = []
            for f in files:
                for item in json.loads(Path(f).read_text(encoding="utf-8")):
                    recs.append(dict(item))
            res = assess_records(recs, include_records=a.details)
            if a.out:
                Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            _out(res if a.details else res["summary"])
        elif a.cmd == "dedupe":
            files = sorted(Path(a.dir).rglob("records.json")) if a.dir else []
            files += [Path(f) for f in a.records]
            recs = []
            for f in files:
                for item in json.loads(Path(f).read_text(encoding="utf-8")):
                    recs.append(dict(item))
            kept, dropped = dedupe_records(recs, threshold=a.threshold)
            Path(a.out).write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
            rep = {"input": len(recs), "kept": len(kept), "dropped": len(dropped),
                   "threshold": a.threshold,
                   "dropped_samples": [{"duplicate_of": d["duplicate_of"], "reason": d["reason"],
                                        "symptom": str(d["record"].get("symptom", ""))[:160]} for d in dropped[:30]]}
            if a.report:
                Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
            _out(rep)
        elif a.cmd in ("pine-api-check", "pine_api_check"):
            files = sorted(Path(a.dir).rglob("records.json")) if a.dir else []
            files += [Path(f) for f in a.records]
            recs = []
            for f in files:
                for item in json.loads(Path(f).read_text(encoding="utf-8")):
                    recs.append(dict(item))
            res = pine_check_records(recs, reference_path=a.reference or None)
            if a.out:
                Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            _out(res)
            if a.strict and not res.get("ready", False):
                return 1
        elif a.cmd in ("claims-check", "claims_check"):
            files = [Path(f) for f in a.input]
            results = []
            for f in files:
                res = check_financial_claims(Path(f).read_text(encoding="utf-8"))
                results.append({"file": str(f), **res})
            summary = {
                "files": len(results),
                "ok": all(r["ok"] for r in results),
                "failed": [r["file"] for r in results if not r["ok"]],
                "results": results,
            }
            if a.out:
                Path(a.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
            _out(summary)
            if a.strict and not summary["ok"]:
                return 1
        elif a.cmd == "batch":
            files = sorted(Path(a.inputs_dir).glob("*.txt")) if a.inputs_dir else []
            files += [Path(f) for f in a.inputs]
            if not files:
                raise PipelineError("no input files")
            out_root = Path(a.out)
            out_root.mkdir(parents=True, exist_ok=True)

            def _one(item):
                i, p = item
                rd = out_root / f"{i:03d}_{p.stem}"
                try:
                    text = p.read_text(encoding="utf-8")
                    kw = dict(
                        preset=a.preset, timeout=a.timeout, cwd=a.cwd or None,
                        source=str(p.resolve()), quarantine=not a.strict, resume=a.resume,
                        price_in_per_1m=a.price_in_per_1m, price_out_per_1m=a.price_out_per_1m,
                        price_cache_hit_per_1m=a.price_cache_hit_per_1m,
                    )
                    if a.preset == "kv" and a.chunk_chars > 0:
                        m = run_chunked(text, rd, a.llm_cmd, chunk_chars=a.chunk_chars, **kw)
                    else:
                        m = run_pipeline(text, rd, a.llm_cmd, **kw)
                    return {"index": i, "input": str(p), "run_dir": str(rd), "ok": True,
                            "records": m.get("records"), "quarantined": m.get("quarantined"),
                            "usage": m.get("usage"), "quality": m.get("quality")}
                except Exception as e:
                    return {"index": i, "input": str(p), "run_dir": str(rd), "ok": False, "error": str(e)}

            items = list(enumerate(files, 1))
            budget_active = any(x is not None for x in (
                a.max_cost_usd, a.max_miss_tokens, a.max_total_tokens
            ))
            budget_tot = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
                          "cache_hit_tokens": 0, "cache_miss_tokens": 0,
                          "cache_measured": False, "cost_usd": 0.0}
            batch_budget = None
            budget_stopped = False
            results = []
            if a.workers > 1 and not budget_active:
                with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as ex:
                    results = list(ex.map(_one, items))
            else:
                # Budgets (and workers=1) run sequentially so a hard limit can
                # actually stop before the next input; in-flight parallel work
                # would otherwise overshoot the limit.
                for it in items:
                    r = _one(it)
                    results.append(r)
                    if budget_active:
                        u = r.get("usage") or {}
                        for k in ("prompt_tokens", "completion_tokens", "total_tokens",
                                  "cache_hit_tokens", "cache_miss_tokens"):
                            budget_tot[k] += int(u.get(k, 0) or 0)
                        if u.get("cache_measured") is True:
                            budget_tot["cache_measured"] = True
                        budget_tot["cost_usd"] = round(
                            float(budget_tot["cost_usd"]) + float(u.get("cost_usd") or 0.0), 8
                        )
                        batch_budget = evaluate_budget(
                            budget_tot, a.max_cost_usd, a.max_miss_tokens,
                            a.max_total_tokens, a.budget_mode,
                        )
                        if batch_budget and batch_budget["exceeded"] and a.budget_mode == "stop":
                            budget_stopped = True
                            break
            usage_tot = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "cost_usd": 0.0, "calls": 0, "resumed": 0}
            for r in results:
                u = r.get("usage") or {}
                for k in ("prompt_tokens", "completion_tokens", "total_tokens", "calls", "resumed"):
                    usage_tot[k] += int(u.get(k, 0) or 0)
                usage_tot["cost_usd"] += float(u.get("cost_usd", 0.0) or 0.0)
            if budget_active:
                batch_budget = evaluate_budget(
                    {**budget_tot, "cost_usd": usage_tot["cost_usd"],
                     "total_tokens": usage_tot["total_tokens"]},
                    a.max_cost_usd, a.max_miss_tokens, a.max_total_tokens, a.budget_mode,
                )
            imported = None
            if a.journal_root:
                all_recs = []
                for r in results:
                    if not r.get("ok"):
                        continue
                    rp = Path(r["run_dir"]) / "records.json"
                    if rp.exists():
                        try:
                            all_recs += json.loads(rp.read_text(encoding="utf-8"))
                        except Exception:
                            pass
                if all_recs:
                    added = import_records(all_recs, a.journal_root, active=False,
                                           dedupe=a.dedupe, threshold=0.85)
                    imported = len(added)
            summary = {
                "status": "ok",
                "files": len(results),
                "total_files": len(items),
                "ok": sum(1 for r in results if r.get("ok")),
                "failed": sum(1 for r in results if not r.get("ok")),
                "records": sum(int(r.get("records") or 0) for r in results if r.get("ok")),
                "quarantined": sum(int(r.get("quarantined") or 0) for r in results if r.get("ok")),
                "usage": usage_tot,
                "journal_imported": imported,
                "results": results,
            }
            if budget_active:
                summary["budget"] = batch_budget
                if batch_budget and batch_budget.get("exceeded"):
                    summary["status"] = "budget_exceeded" if a.budget_mode == "stop" else "budget_warning"
            if budget_stopped:
                summary["stopped_early"] = True
            (out_root / "batch_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
            _out(summary)
            if summary.get("status") == "budget_exceeded":
                return 2
    except (PipelineError, OSError, ValueError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
