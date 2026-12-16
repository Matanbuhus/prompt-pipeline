"""Knowledge Vault helpers: parse final JSON records and import them into agent-reliability."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from .pipeline import PipelineError

REQUIRED = ("symptom", "cause", "rule", "quote")


def _norm(text: str) -> str:
    t = (text or "").replace("ё", "е").replace("Ё", "Е")
    return re.sub(r"\s+", " ", t).strip().lower()


def quote_in_source(quote: str, source_text: str) -> bool:
    q = _norm(quote)
    return bool(q) and q in _norm(source_text)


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
        for key in ("symptom", "cause", "rule", "quote", "where", "source"):
            if len(str(item.get(key, ""))) > 4000:
                raise PipelineError(f"record {n} field {key} is too long (>4000 chars)")
        out.append(
            {
                "category": str(item.get("category") or item.get("cat") or "text").strip(),
                "symptom": str(item["symptom"]).strip(),
                "cause": str(item["cause"]).strip(),
                "rule": str(item["rule"]).strip(),
                "quote": str(item["quote"]).strip(),
                "where": str(item.get("where", "")).strip(),
                "source": str(item.get("source", "")).strip(),
            }
        )
    return out


def ground_records(
    records: List[Dict[str, str]],
    source_text: str,
    source_name: str = "",
) -> List[Dict[str, str]]:
    """Verify each quote occurs in source_text; attach source and quote_verified."""
    out: List[Dict[str, str]] = []
    for n, r in enumerate(records, 1):
        if not quote_in_source(r.get("quote", ""), source_text):
            raise PipelineError(
                f"record {n}: quote not found in source ({r.get('quote', '')[:80]!r})"
            )
        rr = dict(r)
        if source_name:
            rr["source"] = source_name
        rr["quote_verified"] = "true"
        out.append(rr)
    return out


def ground_records_partial(
    records: List[Dict[str, str]],
    source_text: str,
    source_name: str = "",
) -> tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Split records into verified and quarantined (bad quote) lists.

    Unlike ground_records, one hallucinated quote does not discard the whole run:
    invalids go to a quarantine list with quote_verified='false' and a reason.
    """
    valid: List[Dict[str, str]] = []
    invalid: List[Dict[str, str]] = []
    for n, r in enumerate(records, 1):
        rr = dict(r)
        if source_name:
            rr["source"] = source_name
        if quote_in_source(r.get("quote", ""), source_text):
            rr["quote_verified"] = "true"
            valid.append(rr)
        else:
            rr["quote_verified"] = "false"
            rr["quarantine_reason"] = "quote not found in source"
            rr["record_index"] = str(n)
            invalid.append(rr)
    return valid, invalid


def import_records(
    records: List[Dict[str, str]],
    journal_root: str | Path,
    active: bool = False,
    dedupe: bool = False,
    threshold: float = 0.85,
) -> List[Dict[str, Any]]:
    """Add parsed records to an agent-reliability ErrorJournal as proposed candidates.

    Records are always imported as proposed/archived; promotion to active requires
    an explicit ``journal confirm --confirm`` after human review. With dedupe=True
    exact and near-duplicate records are collapsed before import.
    """
    if active:
        raise PipelineError(
            "imports are proposed candidates; confirm them after review via journal confirm --confirm"
        )
    if dedupe:
        from .duplicates import dedupe_records

        records, _dropped = dedupe_records(records, threshold=threshold)
    try:
        from agent_reliability import ErrorJournal  # type: ignore
    except Exception as e:
        raise PipelineError(
            "agent_reliability is not importable; install it or add its src to PYTHONPATH"
        ) from e
    jr = ErrorJournal(journal_root)

    def _key(r: Dict[str, str]) -> str:
        return "|".join(str(r.get(k, "")) for k in ("where", "symptom", "cause", "rule", "quote"))

    existing = {_key(x) for x in jr.load(all=True)}
    to_add: List[Dict[str, str]] = []
    for r in records:
        key = _key(r)
        if key in existing:
            continue
        to_add.append(r)
        existing.add(key)
    if hasattr(jr, "add_many"):
        return jr.add_many(to_add, active=False, status="proposed")
    added: List[Dict[str, Any]] = []
    for r in to_add:
        rec = jr.add(
            r["category"], r["symptom"], r["cause"], r["rule"], r.get("where", ""),
            active=False, quote=r.get("quote", ""), source=r.get("source", ""),
            status="proposed",
        )
        added.append(rec)
    return added
