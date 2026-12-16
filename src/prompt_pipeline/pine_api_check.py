"""Check Pine Script v6 `ta.*` / `math.*` identifiers against a bundled reference list.

This catches the classic LLM failure where a chat claims a function is missing and
suggests a non-existent replacement (or vice versa). The bundled list contains
only names extracted from the Pine Script v6 reference (ta: 67, math: 28).
It is an API-existence check, not a full Pine compiler.
"""
from __future__ import annotations

import functools
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

_DATA = Path(__file__).with_name("data") / "pine_v6_functions.json"
_IDENT = re.compile(r"\b(ta|math)\.([A-Za-z_][A-Za-z0-9_]*)")
_STR = re.compile(r'"(?:\\.|[^"\\])*"', re.S)
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def _strip_noise(text: str) -> str:
    # comments and string literals must not produce identifiers
    t = _COMMENT.sub(" ", text or "")
    t = _STR.sub(" ", t)
    return t


@functools.lru_cache(maxsize=8)
def _load_ref(path: str) -> Dict[str, frozenset]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    ns = data.get("namespaces", data) if isinstance(data, dict) else {}
    return {str(k): frozenset(str(x) for x in (v or [])) for k, v in ns.items() if isinstance(v, (list, tuple, set))}


def load_reference(reference_path: Optional[str] = None) -> Dict[str, frozenset]:
    p = Path(reference_path) if reference_path else _DATA
    return _load_ref(str(p))


def check_text(text: str, reference: Optional[Dict[str, frozenset]] = None) -> Dict[str, Any]:
    ref = reference or load_reference()
    clean = _strip_noise(text)
    found = sorted({f"{m.group(1)}.{m.group(2)}" for m in _IDENT.finditer(clean)})
    known: List[str] = []
    unknown: List[str] = []
    for ident in found:
        ns, name = ident.split(".", 1)
        (known if name in ref.get(ns, frozenset()) else unknown).append(ident)
    return {"identifiers": found, "known": known, "unknown": unknown, "ok": not unknown}


def check_records(records: List[Dict[str, Any]], reference_path: Optional[str] = None) -> Dict[str, Any]:
    ref = load_reference(reference_path)
    rows = []
    unknown_counter: Counter = Counter()
    with_api = 0
    with_unknown = 0
    for i, r in enumerate(records):
        parts = [str(r.get(k, "") or "") for k in ("rule", "symptom", "cause", "quote", "where", "code")]
        res = check_text("\n".join(p for p in parts if p), reference=ref)
        if not res["identifiers"]:
            continue
        with_api += 1
        if res["unknown"]:
            with_unknown += 1
            unknown_counter.update(res["unknown"])
        rows.append({"index": i, "id": r.get("id", ""), **res})
    return {
        "records": len(records),
        "records_with_pine_api": with_api,
        "records_with_unknown": with_unknown,
        "unknown": dict(unknown_counter.most_common()),
        "ready": with_unknown == 0,
        "reference": {k: len(v) for k, v in ref.items()},
        "disclaimer": "API existence check against the bundled Pine v6 reference; not a compiler.",
        "records_detail": rows,
    }
