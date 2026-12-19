"""Document Unlock Map (F16): which missing document unlocks the most money.

    unlock(store, profile, have=["aadhaar", "bank_passbook"], lang="hi") ->
      {"missing": [{"doc_id": "income_certificate", "label": "आय प्रमाण पत्र", "schemes_unlocked": 6,
                    "rupees_unlocked": 38000, "completes": 3, "schemes": [...], "where_to_get": {...},
                    "typical_days": null}, ...],
       "ready_now": [schemes needing nothing more], "have": [...], "summary": {...}}

* schemes_unlocked: your eligible / maybe schemes that ask for this document (and you don't have it);
* rupees_unlocked:  their yearly ₹ (the conservative estimate used everywhere, see features.journey);
* completes:        how many of them need nothing else once you have it ("one certificate away").
Ranked by ₹, then by schemes. Generic proofs ("identity proof") count as held when a specific document covers
them (an Aadhaar card is an identity proof). Trivial items (photo, the form itself) are never listed.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from backend.features.journey import Candidate, candidates, data_file
from backend.rag.store import Store
from backend.rules.documents import DOCS, label, needed, normalise


def clean_have(have: Iterable[str]) -> List[str]:
    """Accept canonical ids or free text ("aay praman patra") and return known ids only."""
    out: List[str] = []
    for h in have or []:
        d = h if h in DOCS else normalise(str(h))
        if d and d not in out:
            out.append(d)
    return out


def where_to_get(doc_id: str, lang: str = "en") -> Optional[Dict[str, Any]]:
    row = data_file("doc_sources.json").get(doc_id)
    if not row:
        return None
    return {"office": row["office"], "text": row["where_hi" if lang == "hi" else "where_en"],
            "source_url": row["source_url"], "source_name": row["source_name"]}


def unlock_map(cands: List[Candidate], have: Iterable[str], lang: str = "en") -> Dict[str, Any]:
    have = clean_have(have)
    per_doc: Dict[str, Dict[str, Any]] = {}
    ready = []
    for c in cands:
        miss = needed(c.docs, have)
        if not miss:
            ready.append(c.brief())
            continue
        for d in miss:
            row = per_doc.setdefault(d, {"doc_id": d, "schemes": [], "rupees_unlocked": 0, "completes": 0})
            row["schemes"].append({**c.brief(), "also_needs": [x for x in miss if x != d]})
            row["rupees_unlocked"] += c.value
            row["completes"] += len(miss) == 1
    rows = []
    for d, row in per_doc.items():
        src = data_file("doc_sources.json").get(d) or {}
        rows.append({**row, "label": label(d, lang), "schemes_unlocked": len(row["schemes"]),
                     "where_to_get": where_to_get(d, lang), "typical_days": src.get("typical_days")})
    rows.sort(key=lambda r: (-r["rupees_unlocked"], -r["schemes_unlocked"], -r["completes"], r["doc_id"]))
    return {"missing": rows, "ready_now": ready, "have": have,
            "summary": {"schemes": len(cands), "ready": len(ready), "documents_missing": len(rows),
                        "rupees_waiting": sum(c.value for c in cands if needed(c.docs, have))}}


def unlock(store: Store, profile: Dict[str, Any], have: Iterable[str], lang: str = "en") -> Dict[str, Any]:
    return unlock_map(candidates(store, profile, lang), have, lang)
