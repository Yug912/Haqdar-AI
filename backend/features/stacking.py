"""Benefit stacking for one person (F17): their schemes + stored conflicts -> the best non-clashing set.

    stack(cands, lang) -> optimiser result + "messages": ["⚠ You can't take both A and B. Choose A: ₹12,000 more per year."]
"""
from __future__ import annotations

import re

from typing import Any, Dict, List, Tuple

from backend.features.journey import Candidate, candidates
from backend.rag.store import Store
from backend.rules.conflicts import conflict_edges
from backend.rules.optimizer import optimise

MSG = {
    "en": ("You can't take both {a} and {b}.", "Choose {a}: {gain} more per year.", "Choose {a}."),
    "hi": ("{a} और {b} दोनों नहीं मिल सकतीं।", "{a} चुनें: हर साल {gain} ज़्यादा।", "{a} चुनें।"),
    "hinglish": ("{a} aur {b} dono nahi mil sakti.", "{a} chunein: har saal {gain} zyada.", "{a} chunein."),
}


def _inr(n: int) -> str:
    return "₹" + f"{n:,}"


_ONE_PENSION = re.compile(r"not (be )?(receiving|drawing|getting|availing) .{0,30}pension|any other pension|"
                          r"other pension scheme", re.I)


def pension_edges(cands: List[Candidate]) -> Dict[Tuple[str, str], Dict[str, str]]:
    """Two pensions for the same group (a state widow pension and the central IGNWPS) are one payment for a person.
    The evidence is the scheme's own official line ("should not be receiving pension from any other scheme") when it
    has one."""
    from backend.features.ranking import pension_group
    groups: Dict[str, List[Candidate]] = {}
    for c in cands:
        g = pension_group(c.scheme)
        if g:
            groups.setdefault(g, []).append(c)
    edges: Dict[Tuple[str, str], Dict[str, str]] = {}
    for members in groups.values():
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                line, source = None, a.slug
                for c in (a, b):
                    line = next((str(x) for x in ((c.scheme.get("criteria") or {}).get("_not_expressible") or [])
                                 if _ONE_PENSION.search(str(x))), None)
                    if line:
                        source = c.slug
                        break
                edges[tuple(sorted((a.slug, b.slug)))] = {
                    "evidence": line or "A person receives one pension of this kind (states pay the central share "
                                        "as part of their own pension).", "source": source}
    return edges


def stack(cands: List[Candidate], lang: str = "en") -> Dict[str, Any]:
    items = [{"slug": c.slug, "name": c.name, "value": c.value, "verdict": c.verdict} for c in cands]
    edges = conflict_edges([c.scheme for c in cands])
    edges.update({k: v for k, v in pension_edges(cands).items() if k not in edges})
    res = optimise(items, edges)
    t = MSG.get(lang, MSG["en"])
    for c in res["conflicts"]:
        head = t[0].format(a=c["keep_name"], b=c["drop_name"])
        tail = t[1].format(a=c["keep_name"], gain=_inr(c["gain"])) if c["gain"] > 0 else t[2].format(a=c["keep_name"])
        c["message"] = f"⚠ {head} {tail}"
    # biggest money first; the full list stays available, the UI shows the top few
    res["conflicts"].sort(key=lambda c: (-max(c["keep_value"], c["drop_value"]), c["keep_name"], c["drop_name"]))
    return res


def stack_for(store: Store, profile: Dict[str, Any], lang: str = "en") -> Dict[str, Any]:
    return stack(candidates(store, profile, lang), lang)
