"""Shared step for everything after "you are eligible": the person's schemes, each with a ₹ value and documents.

    candidates(store, profile, lang) -> [Candidate]   eligible + maybe, one per scheme name, open schemes only

Used by the Document Unlock Map (F16), the Benefit Stacking Optimizer (F17), the Haqdar Plan (F15) and the Future
Benefits Forecast (F18), so all four agree on which schemes count and what they are worth. The ₹ value is the
same conservative estimate as the result page's money banner (features.household.countable_amount).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Dict, List, Optional

from backend.features.household import closing, countable_amount
from backend.rag.store import Store
from backend.rules import evaluate
from backend.rules.documents import scheme_documents

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


@lru_cache(maxsize=None)
def data_file(name: str) -> Dict[str, Any]:
    """A curated JSON file from backend/data/ (shipped with the API)."""
    with open(os.path.join(DATA_DIR, name), encoding="utf-8") as fh:
        return json.load(fh)


class _Probe:
    """What a "maybe" scheme would count once the missing answers are given (same rule as the money banner)."""
    verdict = "eligible"
    reasons = [1, 2]


@dataclass
class Candidate:
    scheme: Dict[str, Any]
    verdict: str                       # eligible | maybe
    reasons: List[str]
    missing: List[str]
    value: int                         # ₹ / year this scheme adds to a total (0 = not a confident cash amount)
    docs: List[str] = field(default_factory=list)   # canonical document ids

    @property
    def slug(self) -> str:
        return self.scheme["slug"]

    @property
    def name(self) -> str:
        return self.scheme["name"]

    def brief(self) -> Dict[str, Any]:
        s = self.scheme
        return {"slug": s["slug"], "name": s["name"], "verdict": self.verdict, "value": self.value,
                "stated_amount": stated_amount(s),
                "benefit_amount": s.get("benefit_amount"), "source_url": s.get("source_url"),
                "category": s.get("category"), "state": s.get("state"), **closing(s)}


def candidates(store: Store, profile: Dict[str, Any], lang: str = "en", include_maybe: bool = True,
               schemes: Optional[List[Dict[str, Any]]] = None) -> List[Candidate]:
    """Eligible (+ maybe) schemes for `profile`, one per name, closed schemes dropped, best value first."""
    schemes = schemes if schemes is not None else store.list_schemes(state=profile.get("state"))
    by_id = {s["id"]: s for s in schemes}
    out: List[Candidate] = []
    seen = set()
    for v in evaluate(profile, schemes, lang):
        if v.verdict == "no" or (v.verdict == "maybe" and not include_maybe):
            continue
        s = by_id[v.scheme_id]
        key = s["name"].strip().lower()
        if key in seen or closing(s).get("closed"):
            continue
        seen.add(key)
        value = countable_amount(s, v if v.verdict == "eligible" else _Probe())
        out.append(Candidate(s, v.verdict, list(v.reasons), list(v.missing), value, scheme_documents(s)))
    # confirmed first, then money, then how specific the match is (more checked conditions = more relevant)
    out.sort(key=lambda c: (c.verdict != "eligible", -c.value, -len(c.reasons), c.name))
    return out


def stated_amount(scheme: Dict[str, Any]) -> Optional[int]:
    """The yearly ₹ the benefit text states, when it is a plausible personal cash amount (for "up to ₹X" hints
    on schemes whose value isn't confident enough to add to a total)."""
    from backend.features.household import CASH_TYPES, MONEY_CAP
    from backend.rules.special import is_grant
    amt = scheme.get("benefit_amount")
    kinds = set((scheme.get("tags") or {}).get("benefitTypes") or [])
    if not amt or int(amt) > MONEY_CAP or (kinds and not kinds & CASH_TYPES) or not is_grant(scheme):
        return None
    return int(amt)
