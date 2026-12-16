"""CLI: prompt-pipeline prepare|run|status|import-kv."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .duplicates import duplicate_report
from .kv import import_records, parse_records
from .pipeline import PipelineError, prepare_run, run_pipeline, status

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

    s = sub.add_parser("status", help="show stage files in a run directory")
    s.add_argument("--out", required=True)

    i = sub.add_parser("import-kv", help="import a records.json into agent-reliability journal")
    i.add_argument("--records", required=True)
    i.add_argument("--root", required=True, help="project root containing .agent_reliability")
    i.add_argument("--active", action="store_true")

    dup = sub.add_parser("duplicates", help="exact/near duplicate report over records.json files")
    dup.add_argument("--dir", default="", help="recursively scan this directory for records.json")
    dup.add_argument("--records", action="append", default=[], help="records.json file (repeatable)")
    dup.add_argument("--threshold", type=float, default=0.85)
    dup.add_argument("--out", default="", help="optional JSON report path")

    a = ap.parse_args(argv)
    try:
        if a.cmd == "prepare":
            text = Path(a.input).read_text(encoding="utf-8")
            _out(prepare_run(text, a.out, a.preset))
        elif a.cmd == "run":
            text = Path(a.input).read_text(encoding="utf-8")
            meta = run_pipeline(
                text, a.out, a.llm_cmd, preset=a.preset, timeout=a.timeout,
                cwd=a.cwd or None, source=str(Path(a.input).resolve()),
                quarantine=not a.strict,
            )
            if a.preset == "kv":
                records = json.loads(Path(a.out, "records.json").read_text(encoding="utf-8"))
                meta["records"] = len(records)
                if a.journal_root:
                    added = import_records(records, a.journal_root, active=a.active)
                    meta["imported"] = len(added)
            _out(meta)
        elif a.cmd == "status":
            _out(status(a.out))
        elif a.cmd == "import-kv":
            records = parse_records(Path(a.records).read_text(encoding="utf-8"))
            added = import_records(records, a.root, active=a.active)
            _out({"records": len(records), "imported": len(added), "entries": added})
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
    except (PipelineError, OSError, ValueError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
