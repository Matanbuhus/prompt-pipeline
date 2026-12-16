"""Deterministic duplicate reporting for KV records (stdlib only).

- exact duplicates: normalized where|symptom|cause|rule|quote;
- near duplicates: token Jaccard similarity of symptom+cause+rule >= threshold.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Set, Tuple

_WORD = re.compile(r"[0-9a-zа-я]+")
_STOP = {
    "и", "в", "во", "на", "с", "со", "к", "по", "из", "от", "до", "для", "при", "о", "об",
    "не", "ни", "что", "это", "как", "а", "но", "или", "же", "ли", "бы", "то", "все", "всё",
    "если", "то", "так", "его", "её", "их", "мы", "вы", "он", "она", "они", "я", "ты",
}


def _norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "").replace("ё", "е").replace("Ё", "Е")).strip().lower()


def _tokens(text: Any) -> Set[str]:
    return {w for w in _WORD.findall(_norm(text)) if w not in _STOP}


def _key(r: Dict[str, Any]) -> str:
    return "|".join(_norm(r.get(k, "")) for k in ("where", "symptom", "cause", "rule", "quote"))


def _text(r: Dict[str, Any]) -> str:
    return " ".join(str(r.get(k, "") or "") for k in ("symptom", "cause", "rule"))


def _jaccard(ta: Set[str], tb: Set[str]) -> float:
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    if inter == 0:
        return 0.0
    return inter / (len(ta) + len(tb) - inter)


def similarity(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    return _jaccard(_tokens(_text(a)), _tokens(_text(b)))


class _UF:
    def __init__(self, n: int) -> None:
        self.p = list(range(n))

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def duplicate_report(
    records: List[Dict[str, Any]],
    threshold: float = 0.85,
    max_groups: int = 50,
) -> Dict[str, Any]:
    n = len(records)
    exact: Dict[str, List[int]] = {}
    keys: List[str] = []
    for i, r in enumerate(records):
        k = _key(r)
        keys.append(k)
        exact.setdefault(k, []).append(i)
    exact_groups = [g for g in exact.values() if len(g) > 1]

    toks = [_tokens(_text(r)) for r in records]
    inv: Dict[str, List[int]] = {}
    for i, ts in enumerate(toks):
        if len(ts) < 3:
            continue
        for t in ts:
            inv.setdefault(t, []).append(i)

    uf = _UF(n)
    pair_sim: Dict[Tuple[int, int], float] = {}
    seen: Set[Tuple[int, int]] = set()
    for ids in inv.values():
        if len(ids) > 300:
            # extremely common token; pairs would explode and add little signal
            continue
        for x in range(len(ids)):
            for y in range(x + 1, len(ids)):
                a, b = ids[x], ids[y]
                if a > b:
                    a, b = b, a
                if (a, b) in seen:
                    continue
                seen.add((a, b))
                if keys[a] == keys[b]:
                    uf.union(a, b)
                    continue
                if not (toks[a] & toks[b]):
                    continue
                s = _jaccard(toks[a], toks[b])
                if s >= threshold:
                    pair_sim[(a, b)] = s
                    uf.union(a, b)
    for g in exact_groups:
        for x in g[1:]:
            uf.union(g[0], x)

    clusters: Dict[int, List[int]] = {}
    for i in range(n):
        clusters.setdefault(uf.find(i), []).append(i)
    near_groups = [sorted(g) for g in clusters.values() if len(g) > 1]

    def sim_of(g: List[int]) -> float:
        if len(g) < 2:
            return 1.0
        mx = 0.0
        for x in range(min(len(g), 6)):
            for y in range(x + 1, min(len(g), 6)):
                mx = max(mx, _jaccard(toks[g[x]], toks[g[y]]))
        return round(mx, 3)

    groups = []
    for g in sorted(near_groups, key=len, reverse=True)[:max_groups]:
        r = records[g[0]]
        groups.append({
            "size": len(g),
            "indices": g,
            "similarity": sim_of(g),
            "symptom": str(r.get("symptom", ""))[:200],
            "rule": str(r.get("rule", ""))[:240],
            "source": str(r.get("source", "")),
        })

    dup_indices: Set[int] = set()
    for g in near_groups:
        dup_indices.update(g)
    return {
        "records": n,
        "threshold": threshold,
        "exact_duplicate_groups": len(exact_groups),
        "exact_duplicate_records": sum(len(g) for g in exact_groups),
        "near_duplicate_groups": len(near_groups),
        "duplicate_records": len(dup_indices),
        "groups": groups,
    }


def dedupe_records(
    records: List[Dict[str, Any]],
    threshold: float = 0.85,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Keep the first representative of each exact/near cluster.

    Returns (kept_records, dropped) where each dropped item is
    ``{'record': <dropped>, 'duplicate_of': <kept index>, 'reason': 'exact|near'}``.
    """
    if not records:
        return [], []
    rep = duplicate_report(records, threshold=threshold, max_groups=max(1, len(records)))
    groups = rep.get("groups", [])
    # groups from duplicate_report include exact duplicates via union-find
    keep: Set[int] = set(range(len(records)))
    dropped: List[Dict[str, Any]] = []
    for g in groups:
        idxs = g.get("indices", [])
        if len(idxs) < 2:
            continue
        first = idxs[0]
        for x in idxs[1:]:
            if x in keep:
                keep.discard(x)
                reason = "exact" if _key(records[first]) == _key(records[x]) else "near"
                dropped.append({"record": records[x], "duplicate_of": first, "reason": reason})
    kept = [records[i] for i in sorted(keep)]
    return kept, dropped
