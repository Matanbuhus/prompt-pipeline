"""Deterministic truth/usefulness triage for KV records (stdlib only).

IMPORTANT: this is NOT an oracle of objective truth. It checks whether a record is
*supported by its own quoted source* and whether it looks actionable/specific.
``external_verified`` is always False; a human/domain expert still decides truth.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List

from .pine_api_check import check_text

_WORD = re.compile(r"[0-9a-zа-я_]+")
_MISSING = re.compile(
    r"^(?:не\s+указан\w*|не\s+известн\w*|не\s+придуман\w*|нет\s+данных|не\s+определен\w*|"
    r"none|null|unknown|n/?a|—|-|н/д)\b",
    re.I,
)
_ACTION = re.compile(
    r"(используй|добавь|проверь|включи|замени|обнови|вынеси|убедись|проверяй|учитывай|"
    r"сохраняй|раздели|объяви|инициализир|кэшир|не\s+пытайся|не\s+делай|переходи|"
    r"снижай|увеличь|измеряй|фиксируй|проверяйте|используйте)",
    re.I,
)
_GENERIC_RULE = re.compile(
    r"^(?:проверь|проверять|убедись|убедиться|используй|использовать|будь внимательн\w*|"
    r"не забывай\w*|следи\w*|учитывай\w*)\b.{0,35}$",
    re.I,
)


def _norm(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s or "").replace("ё", "е").replace("Ё", "Е")).strip().lower()


def _tokens(s: Any) -> set:
    return set(_WORD.findall(_norm(s)))


def _missing(s: Any) -> bool:
    return bool(_MISSING.match(_norm(s)))


def assess_record(r: Dict[str, Any]) -> Dict[str, Any]:
    symptom = str(r.get("symptom", "") or "")
    cause = str(r.get("cause", "") or "")
    rule = str(r.get("rule", "") or "")
    quote = str(r.get("quote", "") or "")
    flags: List[str] = []

    truth = 0
    if str(r.get("quote_verified", "")).lower() == "true":
        truth += 30
    else:
        flags.append("quote_unverified")
    if len(quote.strip()) >= 12:
        truth += 10
    else:
        flags.append("short_quote")
    if _missing(cause):
        flags.append("missing_cause")
    else:
        truth += 15
    if _missing(rule):
        flags.append("missing_rule")
    else:
        truth += 15
    if _norm(symptom) == _norm(cause) or _norm(rule) == _norm(symptom):
        flags.append("tautology")
    else:
        truth += 10
    q_tokens = _tokens(quote)
    rc_tokens = _tokens(cause + " " + rule)
    if q_tokens and rc_tokens and (q_tokens & rc_tokens):
        truth += 10
    else:
        flags.append("weak_source_support")
    pine = check_text("\n".join(x for x in (rule, symptom, cause, quote) if x))
    if pine["unknown"]:
        flags.append("unknown_pine_api")
        truth -= 25
    # quoted source can itself be wrong; never claim objective truth
    truth = max(0, min(100, truth))
    if truth >= 75 and "quote_unverified" not in flags and "tautology" not in flags:
        truth_status = "source_supported"
    elif truth >= 45:
        truth_status = "needs_review"
    else:
        truth_status = "weak"

    use = 0
    cat = _norm(r.get("category", ""))
    if cat in ("code", "infra"):
        use += 20
    elif cat == "process":
        use += 15
    elif cat in ("trading", "strategy", "risk", "data", "model", "market"):
        use += 12
    elif cat:
        use += 5
    rl = len(rule.strip())
    if rl >= 20:
        use += 15
    if rl >= 50:
        use += 10
    concrete = len(re.findall(r"`[^`]+`|\b[A-Za-z_][A-Za-z0-9_]{2,}\b|\b\d+(?:\.\d+)?\b|[()\[\]{}]", rule))
    if concrete >= 1:
        use += 15
    if concrete >= 3:
        use += 10
    if _ACTION.search(rule):
        use += 15
    if "tautology" in flags or "missing_rule" in flags:
        use -= 20
    if _GENERIC_RULE.match(rule.strip()):
        flags.append("generic_rule")
        use -= 15
    if truth_status == "weak":
        use -= 10
    if truth_status == "source_supported":
        use += 10
    if pine["unknown"]:
        use -= 25
    use = max(0, min(100, use))
    level = "high" if use >= 70 else "medium" if use >= 45 else "low"

    return {
        "truth": {
            "score": truth,
            "status": truth_status,
            "external_verified": False,
        },
        "usefulness": {"score": use, "level": level},
        "pine_api": {"identifiers": pine["identifiers"], "unknown": pine["unknown"]},
        "flags": sorted(set(flags)),
    }


def assess_records(records: List[Dict[str, Any]], include_records: bool = True) -> Dict[str, Any]:
    scored = []
    truth_counts: Counter = Counter()
    use_counts: Counter = Counter()
    flags: Counter = Counter()
    t_sum = 0
    u_sum = 0
    for i, r in enumerate(records):
        q = assess_record(r)
        truth_counts[q["truth"]["status"]] += 1
        use_counts[q["usefulness"]["level"]] += 1
        flags.update(q["flags"])
        t_sum += q["truth"]["score"]
        u_sum += q["usefulness"]["score"]
        item = {"index": i, "id": r.get("id", ""), "quality": q}
        if include_records:
            scored.append(item)
        else:
            scored.append(item)
    n = len(records)
    summary = {
        "records": n,
        "externally_verified": 0,
        "truth_status": {k: truth_counts.get(k, 0) for k in ("source_supported", "needs_review", "weak")},
        "usefulness": {k: use_counts.get(k, 0) for k in ("high", "medium", "low")},
        "avg_truth_score": round(t_sum / n, 1) if n else 0,
        "avg_usefulness_score": round(u_sum / n, 1) if n else 0,
        "flags": dict(flags.most_common()),
        "disclaimer": "source_supported means supported by the quoted chat text, not objectively true",
    }
    out = {"summary": summary}
    if include_records:
        out["records"] = scored
    return out
