"""Admin review queue: a person checks criteria against the official guidelines before they count as verified.

    queue(store) -> {"drafts": [...], "changed_since_verification": [...], "feedback": [...], "counts": {...}}
    decide(store, slug, "approve" | "edit" | "reject", criteria=None) -> the scheme's new criteria + verification

* drafts: criteria written by a person (hand drafts, admin edits) not yet marked verified;
* changed since verification: verified schemes whose page changed afterwards (verification = "stale");
* feedback: schemes users reported, most-reported first (features/feedback.py).

approve -> verification "verified"; edit -> the given criteria, verified; reject -> criteria rebuilt from myScheme's
own published tags only (the extracted / drafted conditions are dropped), verification "auto".
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.features.feedback import by_scheme, counts
from backend.rag.store import Store

ACTIONS = ("approve", "edit", "reject")


class ReviewError(ValueError):
    pass


def _brief(s: Dict[str, Any], n_feedback: int = 0) -> Dict[str, Any]:
    crit = s.get("criteria") or {}
    return {"slug": s["slug"], "name": s["name"], "state": s.get("state"), "verification": s.get("verification"),
            "extracted_by": crit.get("_extracted_by"), "criteria": crit, "source_url": s.get("source_url"),
            "updated_at": s.get("updated_at"), "feedback": n_feedback}


def queue(store: Store, limit: int = 100) -> Dict[str, Any]:
    fb = counts(store)
    schemes = store.list_schemes()
    drafts, stale = [], []
    for s in schemes:
        by = str((s.get("criteria") or {}).get("_extracted_by") or "")
        if s.get("verification") == "stale":
            stale.append(_brief(s, fb.get(s["slug"], 0)))
        elif s.get("verification") != "verified" and ("draft" in by or "admin" in by):
            drafts.append(_brief(s, fb.get(s["slug"], 0)))
    key = lambda b: (-b["feedback"], b["name"].lower())   # noqa: E731
    return {"counts": {"drafts": len(drafts), "changed_since_verification": len(stale),
                       "schemes_with_feedback": len(fb), "verified": sum(s.get("verification") == "verified"
                                                                         for s in schemes)},
            "drafts": sorted(drafts, key=key)[:limit],
            "changed_since_verification": sorted(stale, key=key)[:limit],
            "feedback": by_scheme(store, limit)}


def _official_only(scheme: Dict[str, Any]) -> Dict[str, Any]:
    try:
        from ingest.criteria import criteria_from_tags   # Person B's converter of myScheme's published tags
        crit = criteria_from_tags(scheme.get("tags") or {}, None, scheme.get("state") or "ALL")
    except Exception:  # noqa: BLE001 - no tags: no conditions beyond the state
        crit = {}
    crit.setdefault("states", [scheme.get("state") or "ALL"])
    crit["_extracted_by"] = "myscheme_tags"
    return crit


def decide(store: Store, slug: str, action: str, criteria: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    s = store.get_scheme(slug)
    if not s:
        raise ReviewError("Scheme not found")
    if action not in ACTIONS:
        raise ReviewError(f"action must be one of {', '.join(ACTIONS)}")
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if action == "edit":
        if not isinstance(criteria, dict) or not criteria:
            raise ReviewError("edit needs the corrected criteria")
        new = {k: v for k, v in criteria.items() if not k.startswith("_")}
        new.update(_extracted_by="admin-edit", _review="edited")
        verification = "verified"
    elif action == "approve":
        new = dict(s.get("criteria") or {})
        new["_review"] = "approved"
        verification = "verified"
    else:
        new = _official_only(s)
        new["_review"] = "rejected"
        verification = "auto"
    new["_reviewed_at"] = stamp
    store.set_criteria(slug, new)
    store.set_verification(slug, verification)
    return {"slug": slug, "action": action, "verification": verification, "criteria": new}
