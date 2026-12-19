"""Benefit stacking for one person (F17): their schemes + stored conflicts -> the best non-clashing set.

    stack(cands, lang) -> optimiser result + "messages": ["⚠ You can't take both A and B. Choose A: ₹12,000 more per year."]
"""
from __future__ import annotations

from typing import Any, Dict, List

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


def stack(cands: List[Candidate], lang: str = "en") -> Dict[str, Any]:
    items = [{"slug": c.slug, "name": c.name, "value": c.value, "verdict": c.verdict} for c in cands]
    res = optimise(items, conflict_edges([c.scheme for c in cands]))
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
