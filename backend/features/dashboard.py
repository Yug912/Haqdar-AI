"""Unclaimed Benefits Dashboard (F26) for NGOs, CSCs and panchayats, built from saved helper batches.

    dashboard(store, ["<batch id>", ...]) -> {"groups": [{group, people, with_eligible, eligible_not_applied,
        unclaimed_per_year, top_schemes[5], top_missing_documents[5]}], "overall": {...}, "suppressed": {...}}

k-anonymity: a group is shown only when it has at least K people (default 10). Smaller groups are pooled into
"Other groups (combined)" when the pool reaches K, otherwise left out and only counted in `suppressed`. There are
no individual rows anywhere in the output, and no refs.

"Applied" comes from the optional CSV column `applied` (scheme slugs or names); "missing documents" from the optional
column `documents` (what the person already has), mapped with the F16 canonical document list.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List

from backend.features import batches
from backend.rules.documents import DOCS, label, needed, scheme_documents

K = 10
OTHER = {"en": "Other groups (combined)", "hi": "अन्य समूह (मिलाकर)"}
NO_GROUP = "—"


def _applied(row: Dict[str, Any], scheme: Dict[str, Any]) -> bool:
    marks = {a.strip().lower() for a in row.get("applied") or [] if a.strip()}
    return bool(marks & {str(scheme.get("slug", "")).lower(), str(scheme.get("name", "")).lower()})


def _person(row: Dict[str, Any], store, docs_cache: Dict[str, List[str]]) -> Dict[str, Any]:
    open_ = [s for s in row.get("eligible") or [] if not _applied(row, s)]
    applied_amt = sum(int(s.get("benefit_amount") or 0) for s in row.get("eligible") or [] if _applied(row, s))
    total = int((row.get("money") or {}).get("eligible_total") or 0)
    missing: set = set()
    for s in open_:
        slug = s.get("slug")
        if slug not in docs_cache:
            full = store.get_scheme(slug) if slug else None
            docs_cache[slug] = scheme_documents(full) if full else []
        missing |= set(needed(docs_cache[slug], row.get("documents") or []))
    return {"group": row.get("group") or NO_GROUP, "with_eligible": bool(row.get("eligible")),
            "not_applied": bool(open_), "unclaimed": max(0, total - applied_amt),
            "schemes": [(s["slug"], s["name"]) for s in open_], "missing": sorted(missing),
            "has_docs_info": bool(row.get("documents"))}


def _cell(name: str, people: List[Dict[str, Any]], lang: str) -> Dict[str, Any]:
    top: Counter = Counter()
    names: Dict[str, str] = {}
    docs: Counter = Counter()
    for p in people:
        for slug, nm in p["schemes"]:
            top[slug] += 1
            names[slug] = nm
        docs.update(p["missing"])
    return {"group": name, "people": len(people),
            "with_eligible": sum(p["with_eligible"] for p in people),
            "eligible_not_applied": sum(p["not_applied"] for p in people),
            "unclaimed_per_year": sum(p["unclaimed"] for p in people),
            "top_schemes": [{"slug": s, "name": names[s], "people": n} for s, n in top.most_common(5)],
            "top_missing_documents": [{"doc_id": d, "label": label(d, lang), "people": n}
                                      for d, n in docs.most_common(5) if d in DOCS],
            "documents_known_for": sum(p["has_docs_info"] for p in people)}


def aggregate(results: Iterable[Dict[str, Any]], store, lang: str = "en", k: int = K) -> Dict[str, Any]:
    docs_cache: Dict[str, List[str]] = {}
    by_group: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    people = [_person(r, store, docs_cache) for r in results]
    for p in people:
        by_group[p["group"]].append(p)
    shown, pool = [], []
    for name, rows in sorted(by_group.items(), key=lambda kv: -len(kv[1])):
        if len(rows) >= k:
            shown.append(_cell(name, rows, lang))
        else:
            pool.extend(rows)
    suppressed = {"groups": 0, "people": 0}
    if pool and len(pool) >= k:
        shown.append(_cell(OTHER.get(lang, OTHER["en"]), pool, lang))
    elif pool:
        suppressed = {"groups": len({p["group"] for p in pool}), "people": len(pool)}
    overall = _cell("all", people, lang) if len(people) >= k else None
    return {"k": k, "groups": shown, "overall": overall, "suppressed": suppressed, "currency": "INR",
            "note": f"Only groups with at least {k} people are shown; no individual rows."}


def dashboard(store, ids: List[str], lang: str = "en") -> Dict[str, Any]:
    results, found, labels = [], 0, []
    for bid in dict.fromkeys(ids):
        b = batches.get(store, bid)
        if not b:
            continue
        found += 1
        labels.append(b.get("label") or "")
        results.extend(b.get("results") or [])
    return aggregate(results, store, lang) | {"batches": found, "labels": [x for x in labels if x]}


def report_pdf(d: Dict[str, Any]) -> bytes:
    """A4 "village report" a panchayat can act on: per group, unclaimed ₹/year, top schemes and documents to arrange."""
    from backend.features.batches import _latin
    from backend.features.pdfdoc import Document, wrap
    left, width, bottom = 45.0, 505.0, 790.0
    doc = Document("Haqdar AI - unclaimed benefits report")
    page, y = doc.page(), 60.0

    def line(text: str, size: float = 10, font: str = "F1", rgb=(0, 0, 0), indent: float = 0) -> None:
        nonlocal page, y
        for ln in wrap(_latin(text), size, width - indent, bold=font == "F2") or [""]:
            if y > bottom:
                page, y = doc.page(), 60.0
            page.text(left + indent, y, ln, size, font, rgb)
            y += size + 5

    line("Unclaimed benefits report", 18, "F2", (0.02, 0.37, 0.27))
    line(f"{d.get('batches', 0)} saved batch(es): {', '.join(d.get('labels') or []) or 'unnamed'}", 9, rgb=(0.35, 0.35, 0.35))
    line(d["note"], 9, rgb=(0.35, 0.35, 0.35))
    ov = d.get("overall")
    if ov:
        y += 6
        line(f"All groups: {ov['people']} people screened, {ov['eligible_not_applied']} eligible but not applied, "
             f"about Rs {ov['unclaimed_per_year']:,} a year unclaimed.", 11, "F2")
    for g in d["groups"]:
        y += 10
        line(g["group"], 13, "F2")
        line(f"{g['people']} people screened | {g['with_eligible']} eligible for at least one scheme | "
             f"{g['eligible_not_applied']} eligible but not applied | about Rs {g['unclaimed_per_year']:,} a year unclaimed")
        if g["top_schemes"]:
            line("Schemes to run camps for:", 10, "F2", indent=8)
            for s in g["top_schemes"]:
                line(f"- {s['name']}: {s['people']} people", indent=16)
        if g["top_missing_documents"]:
            line("Documents to arrange (tehsil / CSC camp):", 10, "F2", indent=8)
            for m in g["top_missing_documents"]:
                line(f"- {m['label']}: {m['people']} people", indent=16)
    if d["suppressed"]["people"]:
        y += 8
        line(f"{d['suppressed']['people']} people in {d['suppressed']['groups']} small group(s) are not shown "
             f"(fewer than {d['k']} people).", 9, "F3", (0.4, 0.4, 0.4))
    y += 10
    line("Estimates from official scheme rules (myScheme.gov.in); confirm on the official page before applying. "
         "Generated by Haqdar AI. No names or individual rows are included.", 8, "F3", (0.4, 0.4, 0.4))
    return doc.output()
