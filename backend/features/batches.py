"""Saved helper-mode batches (CSC / NGO workers): results, ₹ totals per group, and a printable PDF.

    create(store, rows=[{"ref": "12", "group": "Ward 3", "profile": {...}}], label="Camp 14 Dec") -> {id, totals}
    get(store, id) -> {id, label, created_at, results, totals}
    pdf(batch) -> bytes: one page per beneficiary (eligible schemes, documents, official link as a QR code)

Rows keep the worker's own reference and group only, never a name. Batches are deleted after 30 days.
"""
from __future__ import annotations

import io
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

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
        clean.append({"ref": ref, "group": group, "profile": profile})
        results.append({"ref": ref, "group": group, "profile": profile, "counts": res["counts"],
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


def _qr_png(url: str) -> bytes:
    import segno
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="png", scale=4, border=1)
    return buf.getvalue()


def pdf(batch: Dict[str, Any]) -> bytes:
    from fpdf import FPDF

    class Doc(FPDF):
        def footer(self):
            self.set_y(-16)
            self.set_font("Helvetica", "I", 7.5)
            self.set_text_color(110, 110, 110)
            self.multi_cell(0, 3.6, _latin("Unofficial assistant. Final eligibility is decided by the department; "
                                           "apply via the official link. Data: myScheme.gov.in, Govt. of India."))
            self.set_text_color(0, 0, 0)

    doc = Doc(format="A4", unit="mm")
    doc.set_auto_page_break(auto=True, margin=22)
    doc.set_title(_latin(f"Haqdar AI - {batch.get('label') or 'batch'}"))
    title = _latin(batch.get("label") or "Helper batch")
    for r in batch["results"] or [{"ref": "-", "group": None, "eligible": [], "money": {"eligible_total": 0},
                                   "counts": {"eligible": 0, "maybe": 0}, "maybe": []}]:
        doc.add_page()
        doc.set_font("Helvetica", "B", 15)
        head = f"Beneficiary {r['ref']}" + (f"  ({r['group']})" if r.get("group") else "")
        doc.cell(0, 9, _latin(head), new_x="LMARGIN", new_y="NEXT")
        doc.set_font("Helvetica", "", 9)
        doc.set_text_color(90, 90, 90)
        made = str(batch.get("created_at") or "")[:10]
        doc.cell(0, 5, _latin(f"{title} - {made} - Eligible: {r['counts']['eligible']}, maybe: {r['counts']['maybe']}"
                              f" - Estimated yearly benefit: Rs {r['money']['eligible_total']:,}"),
                 new_x="LMARGIN", new_y="NEXT")
        doc.set_text_color(0, 0, 0)
        doc.ln(3)
        if not r["eligible"]:
            doc.set_font("Helvetica", "", 11)
            doc.multi_cell(0, 6, _latin("No scheme confirmed yet. Add more details (income, category, BPL, work) "
                                        "and check again."), new_x="LMARGIN", new_y="NEXT")
        for s in r["eligible"][:8]:
            if doc.get_y() > 250:
                doc.add_page()
            y0 = doc.get_y()
            if s.get("source_url"):
                doc.image(io.BytesIO(_qr_png(s["source_url"])), x=doc.w - doc.r_margin - 24, y=y0, w=24, h=24)
            doc.set_font("Helvetica", "B", 11)
            amt = f"  (about Rs {int(s['benefit_amount']):,}/year)" if s.get("benefit_amount") else ""
            doc.multi_cell(doc.w - doc.l_margin - doc.r_margin - 28, 6, _latin(f"{s['name']}{amt}"),
                           new_x="LMARGIN", new_y="NEXT")
            doc.set_font("Helvetica", "", 9)
            if s.get("closes_on"):
                doc.cell(0, 5, _latin(f"Apply before {s['closes_on']}"), new_x="LMARGIN", new_y="NEXT")
            docs = ", ".join((s.get("documents_required") or [])[:8]) or "see the official page"
            doc.multi_cell(doc.w - doc.l_margin - doc.r_margin - 28, 5, _latin(f"Documents: {docs}"),
                           new_x="LMARGIN", new_y="NEXT")
            doc.set_text_color(40, 70, 160)
            doc.cell(0, 5, _latin(s.get("source_url") or ""), new_x="LMARGIN", new_y="NEXT")
            doc.set_text_color(0, 0, 0)
            doc.set_y(max(doc.get_y(), y0 + 26))
    return bytes(doc.output())
