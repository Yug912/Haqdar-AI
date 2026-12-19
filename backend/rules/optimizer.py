"""Benefit Stacking Optimizer (F17): the best set of schemes that don't exclude each other.

    optimise(items=[{"slug", "name", "value", "verdict"}], edges={(a, b): {"evidence", "source"}})
      -> {"best_set": [slugs], "total": ₹/year, "conflicts": [{"keep", "drop", "gain", "evidence", ...}], ...}

Maximum-weight independent set on the conflict graph. Schemes with no conflicts are always kept; each connected
component of clashing schemes is solved exactly by branch-and-bound when it has <= EXACT_LIMIT nodes, greedily
(best value first) beyond that. Weight = yearly ₹ (+1) for a confirmed ("eligible") scheme and half that for a
"maybe", so an unconfirmed scheme never knocks out a confirmed one of equal value and nothing is dropped for nothing.
"""
from __future__ import annotations

from typing import Any, Dict, List, Set, Tuple

EXACT_LIMIT = 25


def _weight(item: Dict[str, Any]) -> float:
    """A "maybe" counts half (it may not come through), so it never knocks out a confirmed scheme of equal value."""
    if item.get("verdict") == "eligible":
        return float(item.get("value") or 0) + 1.0
    return 0.5 * float(item.get("value") or 0) + 0.5


def _components(nodes: List[str], adj: Dict[str, Set[str]]) -> List[List[str]]:
    seen: Set[str] = set()
    out = []
    for n in nodes:
        if n in seen:
            continue
        stack, comp = [n], []
        seen.add(n)
        while stack:
            x = stack.pop()
            comp.append(x)
            for y in adj[x]:
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        out.append(sorted(comp))
    return out


def _exact(comp: List[str], adj: Dict[str, Set[str]], w: Dict[str, float]) -> Set[str]:
    """Branch-and-bound max-weight independent set (comp is small)."""
    order = sorted(comp, key=lambda n: -w[n])
    best: List[Any] = [0.0, set()]

    def go(i: int, chosen: Set[str], banned: Set[str], total: float) -> None:
        if total > best[0] + 1e-9:
            best[0], best[1] = total, set(chosen)
        if i == len(order):
            return
        if total + sum(w[n] for n in order[i:] if n not in banned) <= best[0] + 1e-9:
            return                                              # bound: can't beat the best any more
        n = order[i]
        if n not in banned:
            go(i + 1, chosen | {n}, banned | adj[n], total + w[n])  # take n
        go(i + 1, chosen, banned, total)                          # skip n

    go(0, set(), set(), 0.0)
    return best[1]


def _greedy(comp: List[str], adj: Dict[str, Set[str]], w: Dict[str, float]) -> Set[str]:
    chosen: Set[str] = set()
    banned: Set[str] = set()
    for n in sorted(comp, key=lambda n: (-w[n], n)):
        if n not in banned:
            chosen.add(n)
            banned |= adj[n]
    return chosen


def optimise(items: List[Dict[str, Any]], edges: Dict[Tuple[str, str], Dict[str, str]]) -> Dict[str, Any]:
    by_slug = {i["slug"]: i for i in items}
    w = {s: _weight(i) for s, i in by_slug.items()}
    adj: Dict[str, Set[str]] = {s: set() for s in by_slug}
    for (a, b) in edges:
        if a in adj and b in adj:
            adj[a].add(b)
            adj[b].add(a)
    keep: Set[str] = set()
    method = "none"
    for comp in _components(list(by_slug), adj):
        if len(comp) == 1:
            keep |= set(comp)
        elif len(comp) <= EXACT_LIMIT:
            keep |= _exact(comp, adj, w)
            method = "exact" if method in ("none", "exact") else "mixed"
        else:
            keep |= _greedy(comp, adj, w)
            method = "greedy" if method in ("none", "greedy") else "mixed"
    conflicts = []
    for (a, b), e in sorted(edges.items()):
        if a not in by_slug or b not in by_slug:
            continue
        if (a in keep) == (b in keep):
            continue          # both kept can't happen; both dropped = each lost to some other scheme, reported there
        drop, kept = (a, b) if a not in keep else (b, a)
        ki, di = by_slug[kept], by_slug[drop]
        conflicts.append({"keep": kept, "keep_name": ki["name"], "drop": drop, "drop_name": di["name"],
                          "keep_value": ki.get("value") or 0, "drop_value": di.get("value") or 0,
                          "gain": (ki.get("value") or 0) - (di.get("value") or 0),
                          "evidence": e["evidence"], "evidence_from": e.get("source"),
                          "evidence_from_name": by_slug.get(e.get("source"), {}).get("name")})
    best = [i["slug"] for i in items if i["slug"] in keep]
    return {"best_set": best, "total": sum(by_slug[s].get("value") or 0 for s in best),
            "dropped": sorted({c["drop"] for c in conflicts}), "conflicts": conflicts, "method": method}
