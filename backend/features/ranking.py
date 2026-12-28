"""Which schemes to apply for first: one ranking shared by chat, the results page, the plan and "Top 3 now".

    rank(items)  items = [(scheme, verdict)] -> [Ranked] best first
    top3(store, profile, lang) -> [{slug, name, verdict, value, why: [...], closes_on, ...}]

Score (deterministic; higher = do this first):
* confirmed ("eligible") before "maybe";
* money you actually get: the conservative ₹/year (features.household.countable_amount), then a stated cash amount;
  in-kind help (gas connection, free travel) next; loans, savings and insurance last (they are not money you get);
* deadline soon (within 45 days) goes up; closed schemes are dropped;
* less effort: fewer documents to collect, online application;
* how specific the match is (a widow pension matched on widowhood beats a scheme matched on age only);
* public services (helplines, forums) last: useful to know, not something to apply for.

Pensions for the same group (a state widow pension and the central IGNWPS, which states pay as part of their own)
are one payment for the person: only the bigger one is kept in totals and the top list (`same_payment`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.features.household import closing, countable_amount
from backend.rules.special import is_grant

SERVICE = re.compile(r"\b(helpline|adalat|one stop cent\w*|awareness)\b", re.I)
PENSION_GROUP = [("widow", r"widow|vidhwa|vidhva|nirashrit mahila"), ("old_age", r"old ?age|vridh|vriddh|senior citizen"),
                 ("disability", r"disab|divyang|viklang")]
TRIVIAL_DOCS = {"aadhaar", "photo", "bank_passbook", "mobile"}
URGENT_DAYS = 45


class _Probe:
    verdict = "eligible"
    reasons = [1, 2]


@dataclass
class Ranked:
    scheme: Dict[str, Any]
    verdict: Any
    score: float
    value: int                      # ₹/year counted in totals (0 = not a confident cash amount)
    why: List[str] = field(default_factory=list)   # short reasons for the order, en
    same_payment: Optional[str] = None             # slug of the scheme this one is paid together with

    @property
    def slug(self) -> str:
        return self.scheme["slug"]


def pension_group(scheme: Dict[str, Any]) -> Optional[str]:
    name = scheme.get("name") or ""
    if not re.search(r"pension|pension scheme|pension yojana|पेंशन", name, re.I):
        return None
    for key, pat in PENSION_GROUP:
        if re.search(pat, name, re.I):
            return key
    return None


def _specific(verdict: Any) -> int:
    """Matched conditions other than age / state."""
    checks = getattr(verdict, "checks", None) or []
    if checks:
        return sum(1 for c in checks if c["status"] == "ok" and c["field"] not in ("age", "state"))
    return max(len(getattr(verdict, "reasons", []) or []) - 2, 0)


def score(scheme: Dict[str, Any], verdict: Any, today: Optional[date] = None, docs: int = 0) -> Tuple[float, int, List[str]]:
    today = today or date.today()
    why: List[str] = []
    v = getattr(verdict, "verdict", "maybe")
    s = 100.0 if v == "eligible" else 0.0
    value = countable_amount(scheme, verdict) if v == "eligible" else 0
    maybe_value = 0 if v == "eligible" else countable_amount(scheme, _Probe())
    kinds = {str(k) for k in ((scheme.get("tags") or {}).get("benefitTypes") or [])}
    grant = is_grant(scheme)
    if value:
        s += 20 + min(value / 1000, 60)
        why.append(f"about ₹{value:,} a year")
    elif maybe_value:
        s += 5 + min(maybe_value / 4000, 15)
        why.append(f"up to ₹{maybe_value:,} if you qualify")
    elif grant and scheme.get("benefit_amount") and kinds & {"Cash", "Composite"}:
        s += 10
        why.append("cash help")
    elif grant and kinds & {"In Kind", "Composite"}:
        s += 8
        why.append("free / in-kind help")
    if not grant:
        s -= 25
        why.append("a loan, savings or insurance scheme (not money you get)")
    if SERVICE.search(scheme.get("name") or ""):
        s -= 20
    c = closing(scheme, today)
    if c.get("closes_on") and not c.get("closed"):
        days = (date.fromisoformat(c["closes_on"]) - today).days
        if days <= URGENT_DAYS:
            s += 15
            why.append(f"closes in {days} days")
    modes = [str(m).lower() for m in ((scheme.get("tags") or {}).get("applicationMode") or [])]
    if any(m.startswith("online") for m in modes):
        s += 3
        why.append("apply online")
    s -= 2 * max(docs - 3, 0)
    s += 4 * _specific(verdict)
    if (scheme.get("criteria") or {}).get("_extracted_by") == "manual-draft" or scheme.get("verification") == "verified":
        s += 6
    return s, value, why


def rank(items: Sequence[Tuple[Dict[str, Any], Any]], today: Optional[date] = None,
         docs_of=None) -> List[Ranked]:
    out: List[Ranked] = []
    seen = set()
    for scheme, verdict in items:
        if getattr(verdict, "verdict", None) == "no" or closing(scheme, today).get("closed"):
            continue
        key = " ".join((scheme.get("name") or "").lower().split())
        if key in seen:
            continue
        seen.add(key)
        n_docs = len([d for d in (docs_of(scheme) if docs_of else []) if d not in TRIVIAL_DOCS])
        sc, value, why = score(scheme, verdict, today, n_docs)
        out.append(Ranked(scheme, verdict, sc, value, why))
    out.sort(key=lambda r: (-r.score, r.scheme.get("name") or ""))
    # one pension per group: keep the best, mark the rest as paid together with it (counted once)
    best: Dict[str, Ranked] = {}
    for r in out:
        g = pension_group(r.scheme)
        if not g:
            continue
        if g in best:
            r.same_payment = best[g].slug
            r.value = 0
            r.score -= 40
        else:
            best[g] = r
    out.sort(key=lambda r: (-r.score, r.scheme.get("name") or ""))
    return out


def brief(r: Ranked) -> Dict[str, Any]:
    s = r.scheme
    return {"slug": s["slug"], "name": s["name"], "verdict": getattr(r.verdict, "verdict", None), "value": r.value,
            "why": r.why, "same_payment": r.same_payment, "source_url": s.get("source_url"),
            "benefit_amount": s.get("benefit_amount"), "documents_required": (s.get("documents_required") or [])[:8],
            "reasons": list(getattr(r.verdict, "reasons", []) or []), **closing(s)}


def top3(schemes: List[Dict[str, Any]], verdicts: List[Any], n: int = 3) -> List[Dict[str, Any]]:
    """The n schemes to apply for now: confirmed ones only, best first (maybe-schemes need answers first)."""
    by_id = {s["id"]: s for s in schemes}
    ranked = rank([(by_id[v.scheme_id], v) for v in verdicts if v.verdict == "eligible" and v.scheme_id in by_id])
    return [brief(r) for r in ranked if not r.same_payment][:n]


def followup_weights(verdicts: List[Any], schemes: List[Dict[str, Any]]) -> Dict[str, float]:
    """How much settling each "maybe" scheme is worth for the next question: 1 + its possible ₹ (capped at +3),
    +0.5 for cash or in-kind help, 0.3 for loans / savings / services (rarely what the person came for)."""
    by_id = {s["id"]: s for s in schemes}
    out: Dict[str, float] = {}
    for v in verdicts:
        if v.verdict != "maybe" or v.scheme_id not in by_id:
            continue
        s = by_id[v.scheme_id]
        if not is_grant(s) or SERVICE.search(s.get("name") or ""):
            out[v.slug] = 0.3
            continue
        amt = countable_amount(s, _Probe())
        kinds = {str(k) for k in ((s.get("tags") or {}).get("benefitTypes") or [])}
        out[v.slug] = 1.0 + min(amt / 10000, 3.0) + (0.5 if kinds & {"Cash", "In Kind", "Composite"} else 0)
    return out
