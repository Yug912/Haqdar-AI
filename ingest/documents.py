"""Offline pass: canonical document ids per scheme (F16 Document Unlock Map), plus a coverage report.

    python -m ingest.documents                 # every active scheme: write criteria._documents, report coverage
    python -m ingest.documents --dry-run       # report only
    python -m ingest.documents --top 300       # coverage over the 300 most popular schemes (the F16 target: >= 85%)

Coverage = share of raw "documents required" strings that map to a canonical document
(backend/rules/documents.py). Scraping leftovers ("Note 1", "any other document as required") are counted
separately as noise and also reported both ways, so the number is never flattered silently.
Writes go through Store.set_derived, which does not touch updated_at (no false "scheme updated" alerts).
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.rag.store import Store, get_store  # noqa: E402
from backend.rules.documents import canonical, is_noise, normalise_all  # noqa: E402


def coverage(schemes: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = mapped = noise = 0
    unmapped: Counter = Counter()
    for s in schemes:
        for raw in s.get("documents_required") or []:
            total += 1
            if normalise_all(raw):
                mapped += 1
            elif is_noise(raw):
                noise += 1
            else:
                unmapped[raw.strip().lower()[:80]] += 1
    return {"schemes": len(schemes), "strings": total, "mapped": mapped, "noise": noise,
            "coverage": round(mapped / total, 4) if total else 0.0,
            "coverage_excl_noise": round(mapped / (total - noise), 4) if total - noise else 0.0,
            "top_unmapped": unmapped.most_common(25)}


def run(store: Optional[Store] = None, top: int = 300, dry_run: bool = False, log=print) -> Dict[str, Any]:
    store = store or get_store()
    schemes = store.list_schemes()
    written = 0
    if not dry_run:
        for s in schemes:
            docs = canonical(s.get("documents_required") or [])
            if (s.get("criteria") or {}).get("_documents") != docs:
                written += bool(store.set_derived(s["slug"], "_documents", docs))
    popular = sorted(schemes, key=lambda s: (-(s.get("popularity") or 0), s["slug"]))[:top]
    report = {"all": coverage(schemes), f"top_{top}": coverage(popular), "written": written}
    for key in ("all", f"top_{top}"):
        r = report[key]
        log(f"{key:>8}: {r['schemes']} schemes, {r['strings']} document strings, mapped {r['coverage']:.1%} "
            f"({r['coverage_excl_noise']:.1%} excluding {r['noise']} noise strings)")
    target = report[f"top_{top}"]["coverage"]
    log(f"target >= 85% on the top {top}: {'met' if target >= 0.85 else 'NOT met'} ({target:.1%})")
    if report[f"top_{top}"]["top_unmapped"]:
        log("most common unmapped strings (add aliases in backend/rules/documents.py):")
        for raw, n in report[f"top_{top}"]["top_unmapped"][:15]:
            log(f"  {n:>4}  {raw}")
    log(f"written: {written} schemes")
    return report


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=300)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    run(top=args.top, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
