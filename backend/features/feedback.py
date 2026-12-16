"""User feedback on a verdict ("it said eligible but the office said no"): the queue for hand verification.

    add(store, slug, verdict_shown="eligible", reason="Office said income limit is 1 lakh", profile={...}) -> id
    counts(store) -> {"pm-kisan": 4, ...}       # ingest.verify export lists these schemes first

Only eligibility fields are kept from the profile, and the free-text reason is scrubbed of phone, Aadhaar and other
long numbers and of e-mail addresses before it is stored.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List

from backend.rag.store import Store

_LONG_NUMBER = re.compile(r"(?:\+?\d[\d\s-]{5,}\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def scrub(text: str) -> str:
    """Remove what could identify a person: e-mails, and digit runs of 7+ (phone, Aadhaar, account, ration no.)."""
    text = _EMAIL.sub("[removed]", text or "")
    return _LONG_NUMBER.sub(lambda m: m.group(0) if len(re.sub(r"\D", "", m.group(0))) < 7 else "[removed]", text)


def add(store: Store, slug: str, verdict_shown: str, reason: str, profile: Dict[str, Any]) -> str:
    return store.add_record("feedback", {"slug": slug, "verdict_shown": verdict_shown,
                                         "reason": scrub(reason)[:1000], "profile": profile})


def counts(store: Store) -> Dict[str, int]:
    return dict(Counter(r["slug"] for r in store.find_records("feedback", limit=100_000)))


def by_scheme(store: Store, limit: int = 100) -> List[Dict[str, Any]]:
    """[{slug, count, verdicts: {eligible: n, ...}, latest: [reason, ...]}], most-reported first."""
    groups: Dict[str, Dict[str, Any]] = {}
    for r in store.find_records("feedback", limit=100_000):          # newest first
        g = groups.setdefault(r["slug"], {"slug": r["slug"], "count": 0, "verdicts": Counter(), "latest": []})
        g["count"] += 1
        g["verdicts"][r.get("verdict_shown") or "?"] += 1
        if len(g["latest"]) < 5 and r.get("reason"):
            g["latest"].append({"reason": r["reason"], "verdict_shown": r.get("verdict_shown"),
                                "profile": r.get("profile"), "created_at": r.get("created_at")})
    out = sorted(groups.values(), key=lambda g: -g["count"])[:limit]
    for g in out:
        g["verdicts"] = dict(g["verdicts"])
    return out
