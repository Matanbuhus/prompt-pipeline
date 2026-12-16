"""Knowledge Vault helpers: parse final JSON records and import them into agent-reliability."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from .pipeline import PipelineError

REQUIRED = ("symptom", "cause", "rule")


def parse_records(text: str) -> List[Dict[str, str]]:
    """Extract a JSON array from the final stage text and validate records."""
    t = (text or "").strip()
    if not t:
        raise PipelineError("final stage output is empty")
    data = None
    try:
        data = json.loads(t)
    except Exception:
        pass
    if data is None:
        fenced = re.search(r"```(?:json)?\s*(.*?)```", t, re.S | re.I)
        candidate = fenced.group(1).strip() if fenced else ""
        if not candidate:
            a, b = t.find("["), t.rfind("]")
            candidate = t[a:b + 1] if a >= 0 and b > a else ""
        try:
            data = json.loads(candidate)
        except Exception as e:
            raise PipelineError(f"could not parse JSON records: {e}") from e
    if not isinstance(data, list):
        raise PipelineError("final stage must return a JSON array")
    out: List[Dict[str, str]] = []
    for n, item in enumerate(data, 1):
        if not isinstance(item, dict):
            raise PipelineError(f"record {n} is not an object")
        for key in REQUIRED:
            if not str(item.get(key, "")).strip():
                raise PipelineError(f"record {n} has empty {key}")
        out.append(
            {
                "category": str(item.get("category") or item.get("cat") or "text").strip(),
                "symptom": str(item["symptom"]).strip(),
                "cause": str(item["cause"]).strip(),
                "rule": str(item["rule"]).strip(),
                "where": str(item.get("where", "")).strip(),
            }
        )
    return out


def import_records(
    records: List[Dict[str, str]],
    journal_root: str | Path,
    active: bool = False,
) -> List[Dict[str, Any]]:
    """Add parsed records to an agent-reliability ErrorJournal.

    Requires the ``agent_reliability`` package to be importable (installed or
    PYTHONPATH including its src directory).
    """
    try:
        from agent_reliability import ErrorJournal  # type: ignore
    except Exception as e:
        raise PipelineError(
            "agent_reliability is not importable; install it or add its src to PYTHONPATH"
        ) from e
    jr = ErrorJournal(journal_root)

    def _key(r: Dict[str, str]) -> str:
        return "|".join(str(r.get(k, "")) for k in ("where", "symptom", "cause", "rule"))

    existing = {_key(x) for x in jr.load(all=True)}
    added: List[Dict[str, Any]] = []
    for r in records:
        key = _key(r)
        if key in existing:
            continue
        rec = jr.add(r["category"], r["symptom"], r["cause"], r["rule"], r.get("where", ""), active=active)
        added.append(rec)
        existing.add(key)
    return added
