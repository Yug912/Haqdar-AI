"""Saved helper-mode batches (CSC / NGO workers): results, ₹ totals per group, and a printable PDF.

    create(store, rows=[{"ref": "12", "group": "Ward 3", "profile": {...}}], label="Camp 14 Dec") -> {id, totals}
    get(store, id) -> {id, label, created_at, results, totals}
    pdf(batch) -> bytes: one page per beneficiary (eligible schemes, documents, official link as a QR code)

Rows keep the worker's own reference and group only, never a name. Batches are deleted after 30 days.
"""
from __future__ import annotations

import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from backend.features.doc_unlock import clean_have
from backend.features.household import _summary
from backend.rag.store import Store

KEEP_DAYS = 30
MAX_ROWS = 200


def _totals(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    def blank():
        return {"beneficiaries": 0, "with_eligible": 0, "eligible_total": 0}
    overall, groups = blank(), defaultdict(blank)
    top: Counter = Counter()
    names: Dict[str, str] = {}
    for r in results:
        for bucket in (overall, groups[r.get("group") or "—"]):
            bucket["beneficiaries"] += 1
            bucket["with_eligible"] += 1 if r["eligible"] else 0
            bucket["eligible_total"] += r["money"]["eligible_total"]
        for s in r["eligible"]:
            top[s["slug"]] += 1
            names[s["slug"]] = s["name"]
    return {**overall, "by_group": dict(groups), "currency": "INR",
            "top_schemes": [{"slug": k, "name": names[k], "beneficiaries": n} for k, n in top.most_common(10)]}


def create(store: Store, rows: List[Dict[str, Any]], label: str = "", lang: str = "en") -> Dict[str, Any]:
    cache: Dict[Optional[str], List[Dict[str, Any]]] = {}
    clean, results = [], []
    for i, row in enumerate(rows[:MAX_ROWS]):
        ref = str(row.get("ref") or i + 1)[:40]
        group = str(row.get("group") or "")[:60] or None
        profile = {k: v for k, v in (row.get("profile") or {}).items() if v is not None}
        st = profile.get("state")
        if st not in cache:
            cache[st] = store.list_schemes(state=st)
        res = _summary(profile, cache[st], lang, top=15)
        applied = [str(a)[:200] for a in (row.get("applied") or [])][:30]
        have = clean_have(row.get("documents") or [])
        clean.append({"ref": ref, "group": group, "profile": profile, "applied": applied, "documents": have})
        results.append({"ref": ref, "group": group, "profile": profile, "counts": res["counts"],
                        "applied": applied, "documents": have,
                        "money": res["money"], "maybe": [{"slug": s["slug"], "name": s["name"]} for s in res["maybe"]],
                        "eligible": [{k: s.get(k) for k in ("slug", "name", "benefit_amount", "documents_required",
                                                             "source_url", "closes_on")} for s in res["eligible"]]})
    totals = _totals(results)
    bid = store.add_record("batches", {"label": (label or "")[:100], "rows": clean, "results": results,
                                       "totals": totals})
    return {"id": bid, "totals": totals}


def get(store: Store, bid: str) -> Optional[Dict[str, Any]]:
    b = store.get_record("batches", bid)
    if not b:
        return None
    try:
        made = datetime.fromisoformat(str(b["created_at"]).replace("Z", "+00:00"))
        if made.tzinfo is None:
            made = made.replace(tzinfo=timezone.utc)
        if made < datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS):
            store.delete_record("batches", bid)
            return None
    except ValueError:
        pass
    return {k: b.get(k) for k in ("id", "label", "created_at", "results", "totals")}


def _latin(text: Any) -> str:
    """The PDF's built-in font is Latin-1: approximate everything else (₹ -> Rs, – -> -, accents dropped)."""
    t = str(text or "").replace("₹", "Rs ").replace("–", "-").replace("—", "-").replace("’", "'").replace("“", '"') \
        .replace("”", '"').replace("•", "-")
    t = unicodedata.normalize("NFKD", t)
    return t.encode("latin-1", "ignore").decode("latin-1")


def pdf(batch: Dict[str, Any]) -> bytes:
    """One A4 page per beneficiary (more if the list is long): schemes, amounts, documents, deadline, QR + link."""
    from backend.features.pdfdoc import Document, wrap

    left, right, bottom = 45.0, 550.0, 790.0
    qr_size, text_w = 66.0, 550.0 - 45.0 - 76.0
    doc = Document(_latin(f"Haqdar AI - {batch.get('label') or 'batch'}"))
    title = _latin(batch.get("label") or "Helper batch")
    made = str(batch.get("created_at") or "")[:10]
    footer = _latin("Unofficial assistant. Final eligibility is decided by the department; apply via the official "
                    "link. Data: myScheme.gov.in, Govt. of India.")

    def new_page():
        p = doc.page()
        p.text(left, 815, footer, 7.5, "F3", (0.43, 0.43, 0.43))
        return p
    empty = {"ref": "-", "group": None, "eligible": [], "money": {"eligible_total": 0},
             "counts": {"eligible": 0, "maybe": 0}}
    for r in batch["results"] or [empty]:
        page = new_page()
        head = f"Beneficiary {r['ref']}" + (f"  ({r['group']})" if r.get("group") else "")
        page.text(left, 60, _latin(head), 16, "F2")
        page.text(left, 78, _latin(f"{title} - {made} - Eligible: {r['counts']['eligible']}, maybe: "
                                   f"{r['counts']['maybe']} - Estimated yearly benefit: Rs {r['money']['eligible_total']:,}"),
                  9, "F1", (0.35, 0.35, 0.35))
        y = 104.0
        if not r["eligible"]:
            page.text(left, y, _latin("No scheme confirmed yet. Add more details (income, category, BPL, work) and "
                                      "check again."), 11)
        for s in r["eligible"][:12]:
            amt = f"  (about Rs {int(s['benefit_amount']):,}/year)" if s.get("benefit_amount") else ""
            name_lines = wrap(_latin(f"{s['name']}{amt}"), 11, text_w, bold=True)
            docs = ", ".join((s.get("documents_required") or [])[:8]) or "see the official page"
            doc_lines = wrap(_latin(f"Documents: {docs}"), 9, text_w)
            extra = [_latin(f"Apply before {s['closes_on']}")] if s.get("closes_on") else []
            height = max(qr_size + 8, 14 * len(name_lines) + 12 * (len(doc_lines) + len(extra) + 1) + 10)
            if y + height > bottom:
                page = new_page()
                y = 60.0
            if s.get("source_url"):
                page.qr(right - qr_size, y - 10, qr_size, s["source_url"])
            ty = y
            for line in name_lines:
                page.text(left, ty, line, 11, "F2")
                ty += 14
            for line in extra + doc_lines:
                page.text(left, ty, line, 9)
                ty += 12
            if s.get("source_url"):
                url = _latin(s["source_url"])
                page.text(left, ty, url, 9, "F1", (0.16, 0.27, 0.63))
                page.link(left, ty - 9, min(text_w, 4.6 * len(url)), 11, url)
            y += height
    return doc.output()
