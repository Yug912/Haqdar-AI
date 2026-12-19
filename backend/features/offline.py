"""Offline eligibility bundle (F25): everything the browser's TypeScript rule engine (frontend/lib/engine.ts) needs to
give verdicts with no network, for central schemes + one state's.

    bundle(store, state="Uttar Pradesh") -> {"version", "generated", "state", "aliases", "short_codes",
        "occupation_implies", "marital_implies", "schemes": [{id, slug, name, state, category, criteria, verification,
        amount, benefit_amount, source_url, closes_on, closed}]}

`criteria` keeps only the keys the engine reads. `amount` is what the scheme may add to the "₹X/year" total once it is
eligible on 2+ conditions (features.household.countable_amount with the per-person part left to the engine).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.core.states import ALIASES, SHORT_CODES, _DOTTED_CODES, canonical_state
from backend.features.household import CASH_TYPES, MONEY_CAP, closing
from backend.rules.engine import MARITAL_IMPLIES, OCCUPATION_IMPLIES

VERSION = 1
ENGINE_KEYS = ("states", "age", "gender", "occupation", "land_acres", "annual_income", "social_category", "disability",
               "bpl", "marital_status", "residence", "minority", "_extracted_by", "_not_expressible")


def countable_base(scheme: Dict[str, Any]) -> int:
    """countable_amount() minus the verdict part: cash, <= MONEY_CAP, open, nothing the engine can't check."""
    amt = scheme.get("benefit_amount")
    if not amt:
        return 0
    kinds = set((scheme.get("tags") or {}).get("benefitTypes") or [])
    if kinds and not kinds & CASH_TYPES:
        return 0
    if int(amt) > MONEY_CAP or closing(scheme).get("closed") or (scheme.get("criteria") or {}).get("_not_expressible"):
        return 0
    return int(amt)


def slim(scheme: Dict[str, Any]) -> Dict[str, Any]:
    c = scheme.get("criteria") or {}
    return {"id": scheme["id"], "slug": scheme["slug"], "name": scheme["name"], "state": scheme.get("state"),
            "category": scheme.get("category"), "verification": scheme.get("verification"),
            "criteria": {k: c[k] for k in ENGINE_KEYS if c.get(k) not in (None, [], {})},
            "benefit_amount": scheme.get("benefit_amount"), "amount": countable_base(scheme),
            "source_url": scheme.get("source_url"), **closing(scheme)}


def tables() -> Dict[str, Any]:
    return {"aliases": dict(ALIASES), "short_codes": {**SHORT_CODES, **_DOTTED_CODES},
            "occupation_implies": {k: sorted(v) for k, v in OCCUPATION_IMPLIES.items()},
            "marital_implies": {k: sorted(v) for k, v in MARITAL_IMPLIES.items()}}


def bundle(store, state: Optional[str] = None) -> Dict[str, Any]:
    st = canonical_state(state) if state else None
    schemes: List[Dict[str, Any]] = store.list_schemes(state=st) if st else \
        [s for s in store.list_schemes() if s.get("state") in ("ALL", None)]
    return {"version": VERSION, "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "state": st,
            **tables(), "schemes": [slim(s) for s in schemes if s.get("status", "active") != "archived"]}
