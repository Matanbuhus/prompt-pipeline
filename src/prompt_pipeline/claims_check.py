"""Conservative financial-claims / disclosure triage (stdlib only).

Signals are based on the planned Russian financial-blogger ethics code reported
in December 2026 (guaranteed returns, hidden advice, manipulation, conflict
disclosure). This is a REVIEW AID, not legal advice and not a compliance
certifier.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List

_NEG = re.compile(r"(?:^|[^a-zа-я0-9])(?:не|not|no)\b[^.!?]{0,45}$", re.I)

# (id, severity, pattern, message)
_RULES = [
    ("guaranteed_return", "high", r"гарантированн\w*\s+(?:доход|прибыл|возврат|результат|рост|выплат)",
     "Обещание гарантированной доходности/прибыли запрещено планируемым кодексом"),
    ("guaranteed_return", "high", r"(?:доходность|прибыль|результат)\s+(?:гарантирован\w*|обеспечен\w*|фиксирован\w*)",
     "Гарантия доходности/прибыли"),
    ("guaranteed_return", "high", r"(?:гарантиру\w+|обеща\w+)\s+(?:доход|прибыл|высок\w* доход)",
     "Прямое обещание дохода/прибыли"),
    ("guaranteed_return", "high", r"\bбез\s+риска\b|\b100\s*%\s*(?:годов\w*|доход\w*|прибыл\w*)",
     "«Без риска» / 100% — запрещённое обещание"),
    ("guaranteed_return", "high", r"guaranteed\s+(?:return|profit|income|yield)|risk[- ]free|\b100\s*%\s*(?:return|profit)",
     "Guaranteed return / risk-free claim"),
    ("manipulation", "high", r"\bпамп\b|разгон\s+(?:цены|курса|актива)|успей\w*\s+купить|только\s+сегодня|to\s+the\s+moon",
     "Признак манипуляции аудиторией / FOMO"),
    ("manipulation", "high", r"гарантированно\s+(?:вырастет|взлетит|подорожает)",
     "Гарантированный рост цены"),
    ("hidden_advice", "medium", r"рекомендую\s+(?:купить|продать|инвестировать|шортить|лонговать)|покупайте\s+сейчас|сигнал\s+на\s+покупку|точка\s+входа",
     "Похоже на скрытую инвестиционную рекомендацию — нужен явный дисклеймер/контекст"),
    ("illegal_service", "high", r"обнал\w*\s+(?:средств|денег)|финансов\w*\s+пирамид|доходность\s+без\s+лицензии",
     "Признак нелегальной финансовой услуги"),
]

_FIN = re.compile(
    r"эконом|макро|инфляц|ставк[аиу]|ввп|валют|нефт|золот[оа]\b|сырь[яе]|бирж|торгов|рынк|"
    r"котиров|облигац|акци[ийя]|крипт|трейд|трейдинг|инвест|портфел|депозит|прибыл|фонд|"
    r"доход|биткоин|биржа|trading|invest|stock|bond|forex|econom|flation|market|oil|gold",
    re.I,
)
_DISCLAIMERS = {
    "not_investment_advice": r"не\s+является\s+(?:индивидуальной\s+)?инвестиционной\s+рекомендацией|"
                              r"не\s+инвестиционная\s+рекомендация|not\s+investment\s+advice",
    "risk": r"риск\w*|risk",
    "conflict": r"конфликт\w*\s+интересов|conflict\s+of\s+interest|имею\s+позицию|владею\s+активом",
}


def _norm(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s or "").replace("ё", "е").replace("Ё", "Е")).strip()


def _negated(text: str, start: int) -> bool:
    return bool(_NEG.search(text[max(0, start - 50):start]))


def check_text(text: str) -> Dict[str, Any]:
    t = _norm(text)
    violations: List[Dict[str, str]] = []
    for rid, severity, pat, message in _RULES:
        for m in re.finditer(pat, t, re.I):
            if _negated(t, m.start()):
                continue
            violations.append({
                "id": rid, "severity": severity, "match": m.group(0),
                "message": message,
            })
    is_fin = bool(_FIN.search(t))
    missing: List[str] = []
    if is_fin:
        for key, pat in _DISCLAIMERS.items():
            if not re.search(pat, t, re.I):
                missing.append(key)
    ok = not any(v["severity"] == "high" for v in violations) and not missing
    return {
        "is_financial": is_fin,
        "ok": ok,
        "violations": violations,
        "missing_disclosures": missing,
        "note": "Review aid based on planned Russian financial-blogger ethics rules; not legal advice.",
    }


def check_records(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    rows = []
    violation_counts: Counter = Counter()
    missing_counts: Counter = Counter()
    for i, r in enumerate(records):
        text = "\n".join(str(r.get(k, "") or "") for k in ("rule", "symptom", "cause", "quote", "where"))
        res = check_text(text)
        if res["violations"] or res["missing_disclosures"]:
            rows.append({"index": i, "id": r.get("id", ""), **res})
            violation_counts.update(v["id"] for v in res["violations"])
            missing_counts.update(res["missing_disclosures"])
    return {
        "records": len(records),
        "records_flagged": len(rows),
        "violations": dict(violation_counts.most_common()),
        "missing_disclosures": dict(missing_counts.most_common()),
        "ready": not rows,
        "records_detail": rows,
    }
