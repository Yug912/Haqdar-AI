"""Haqdar Plan (F15): a dated, week-by-week to-do list from "you are eligible" to "applied".

    make_plan(store, profile, have=["aadhaar"], lang="hi", district="Lucknow") ->
      {"weeks": [{"week": 1, "starts": "2026-12-21", "steps": [step, ...]}, ...],
       "steps": [...], "summary": {"total_per_year", "steps", "office_visits", "weeks", ...},
       "conflicts": [...], "skipped": [...]}

step = {"id", "kind": "get_document" | "apply", "title", "why", "where": {"mode": online|office, "text", "office"?},
        "carry": [labels], "deadline": ISO | null, "source_url", "week", "doc_id" | "slug", "needs": [doc ids]}

How it is built (deterministic, no LLM):
1. Rule engine -> eligible + maybe schemes (features.journey.candidates), then the Benefit Stacking Optimizer
   (F17) keeps the best set that doesn't clash, so the plan never says "apply for both pensions".
2. Missing documents first (F16), ranked by ₹ unlocked: at most DOCS_PER_WEEK office visits a week.
3. One application per scheme, ordered by earliest deadline, then ₹ value, then online before offline on the same
   date; each lands in the first week after the documents it needs (at most APPS_PER_WEEK a week).
4. A step without an official source_url is never shown; such schemes are listed in `skipped`.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional

from backend.features.doc_unlock import clean_have, unlock_map, where_to_get
from backend.features.household import closing
from backend.features.journey import Candidate, candidates, stated_amount
from backend.features.ranking import SERVICE, rank
from backend.rules.special import is_grant
from backend.features.stacking import stack
from backend.rag.store import Store
from backend.rules.documents import DOCS, label, needed

DOCS_PER_WEEK = 2
APPS_PER_WEEK = 3
MAX_APPLY = 8
# office type in doc_sources.json -> the /offices table type to suggest
OFFICE_TABLE = {"tehsil": "tehsil_office", "block": "block_office", "gram_panchayat": "block_office", "csc": "csc"}

T = {
    "en": {"get": "Get your {doc}", "unlocks": "Unlocks {n} scheme(s){amt}: {names}", "apply": "Apply: {name}",
           "worth": "Worth about ₹{amt:,} a year", "benefit": "See the official page for the benefit amount",
           "upto": "Up to ₹{amt:,} a year (check the conditions)",
           "online": "Apply online on the official portal", "offline": "Apply at the block office / CSC",
           "maybe": "Check the conditions on the official page first (we need more details to be sure)",
           "late": "The last date may be too close: apply as soon as your documents are ready",
           "carry_cert": "Usually asked: identity and address proof (Aadhaar covers both). Check the portal.",
           "per_year": " · ₹{amt:,}/year"},
    "hi": {"get": "{doc} बनवाएँ", "unlocks": "{n} योजना(एँ) खुलेंगी{amt}: {names}", "apply": "आवेदन करें: {name}",
           "worth": "लगभग ₹{amt:,} सालाना", "benefit": "लाभ की राशि आधिकारिक पेज पर देखें",
           "upto": "₹{amt:,} सालाना तक (शर्तें जाँच लें)",
           "online": "आधिकारिक पोर्टल पर ऑनलाइन आवेदन करें", "offline": "ब्लॉक कार्यालय / CSC पर आवेदन करें",
           "maybe": "पहले आधिकारिक पेज पर शर्तें जाँच लें (पक्का कहने के लिए और जानकारी चाहिए)",
           "late": "आख़िरी तारीख़ बहुत पास हो सकती है: दस्तावेज़ तैयार होते ही आवेदन करें",
           "carry_cert": "आम तौर पर पहचान और पते का प्रमाण माँगा जाता है (आधार दोनों के लिए चलता है)। पोर्टल पर जाँच लें।",
           "per_year": " · ₹{amt:,}/साल"},
}
T["hinglish"] = {**T["en"], "get": "{doc} banwayein", "apply": "Apply karein: {name}",
                 "unlocks": "{n} yojana khulengi{amt}: {names}", "worth": "Lagbhag ₹{amt:,} saalana",
                 "online": "Official portal par online apply karein", "offline": "Block office / CSC par apply karein"}


def _week_start(start: date, w: int) -> date:
    return start + timedelta(days=7 * w)


def _office(store: Store, profile: Dict[str, Any], district: Optional[str], kind: Optional[str]) -> Optional[Dict[str, Any]]:
    """The first office of this type in the person's district (offices table), or None."""
    if not (district and profile.get("state") and kind):
        return None
    try:
        from backend.features.offices import nearest
        rows = nearest(store, profile["state"], district, None, None, kind, 1)
    except Exception:  # noqa: BLE001 - offices are a nice-to-have on a plan step
        return None
    return rows[0] if rows else None


def _online(c: Candidate) -> bool:
    modes = (c.scheme.get("tags") or {}).get("applicationMode") or []
    return any(str(m).lower().startswith("online") for m in modes)


class _V:
    """A candidate's verdict in the shape features.ranking reads."""

    def __init__(self, c: Candidate) -> None:
        self.verdict, self.reasons, self.checks = c.verdict, c.reasons, []


def make_plan(store: Store, profile: Dict[str, Any], have: Iterable[str] = (), lang: str = "en",
              district: Optional[str] = None, start: Optional[date] = None,
              cands: Optional[List[Candidate]] = None) -> Dict[str, Any]:
    t = T.get(lang, T["en"])
    start = start or date.today()
    have = clean_have(have)
    cands = cands if cands is not None else candidates(store, profile, lang)
    stacked = stack(cands, lang)
    keep = set(stacked["best_set"])
    chosen = [c for c in cands if c.slug in keep]
    skipped = [{"slug": c.slug, "name": c.name, "reason": "no_official_link"} for c in chosen if not c.scheme.get("source_url")]
    chosen = [c for c in chosen if c.scheme.get("source_url")]
    # confirmed schemes; a "maybe" only when it carries money (an uncertain scheme worth nothing isn't a to-do)
    chosen = [c for c in chosen if c.verdict == "eligible" or c.value or stated_amount(c.scheme)]
    # best first (features.ranking: money you get, confirmed, deadline, effort); a second pension for the same
    # group is the same payment (UP's widow pension includes the central share) and is left out
    by_slug = {c.slug: c for c in chosen}
    ranked = rank([(c.scheme, _V(c)) for c in chosen], start, docs_of=lambda s: by_slug[s["slug"]].docs)
    same = {r.slug: r.same_payment for r in ranked if r.same_payment}
    skipped += [{"slug": k, "name": by_slug[k].name, "reason": "same_payment", "with": v} for k, v in same.items()]
    order = {r.slug: i for i, r in enumerate(ranked)}
    values = {r.slug: r.value for r in ranked}
    # services (helplines, forums), loans and savings aren't a to-do for "money you get"
    keep_ok = {r.slug for r in ranked if r.score > 0 and is_grant(r.scheme)
               and not SERVICE.search(r.scheme.get("name") or "")}
    chosen = [c for c in chosen if c.slug in order and c.slug not in same and c.slug in keep_ok]
    for c in chosen:
        c.value = values[c.slug]
    chosen.sort(key=lambda c: order[c.slug])
    chosen = chosen[:MAX_APPLY]

    # 1. documents, most ₹ unlocked first
    umap = unlock_map(chosen, have, lang)
    # documents in the order of the best scheme they unlock (the plan's ranking), then by ₹ unlocked
    pos = {c.slug: i for i, c in enumerate(chosen)}
    umap["missing"].sort(key=lambda row: (min((pos.get(x["slug"], 99) for x in row["schemes"]), default=99),
                                          -row["rupees_unlocked"]))
    steps: List[Dict[str, Any]] = []
    doc_week: Dict[str, int] = {}
    for i, row in enumerate(umap["missing"]):
        src = where_to_get(row["doc_id"], lang)
        if not src or not src.get("source_url"):
            continue
        w = len(doc_week) // DOCS_PER_WEEK
        doc_week[row["doc_id"]] = w
        names = [s["name"] for s in row["schemes"]][:3]
        amt = t["per_year"].format(amt=row["rupees_unlocked"]) if row["rupees_unlocked"] else ""
        office = _office(store, profile, district, OFFICE_TABLE.get(src["office"]))
        steps.append({
            "id": f"doc:{row['doc_id']}", "kind": "get_document", "doc_id": row["doc_id"], "week": w + 1,
            "title": t["get"].format(doc=row["label"]),
            "why": t["unlocks"].format(n=row["schemes_unlocked"], amt=amt, names=", ".join(names)),
            "rupees": row["rupees_unlocked"], "schemes": [s["slug"] for s in row["schemes"]],
            "where": {"mode": "online" if src["office"] == "online" else "office", "office_type": src["office"],
                      "text": src["text"], "office": office, "portal": src["source_name"]},
            "carry": [t["carry_cert"]], "deadline": None, "source_url": src["source_url"], "needs": [],
        })

    # 2. applications: deadline, then ₹, then online first; each after the documents it needs
    rank_of = {c.slug: i for i, c in enumerate(chosen)}

    def app_key(c: Candidate):
        # a deadline within 45 days jumps the queue; otherwise the ranking's order (best value first)
        d = closing(c.scheme).get("closes_on")
        soon = bool(d) and (date.fromisoformat(d) - start).days <= 45
        return (not soon, d or "9999-12-31" if soon else "", rank_of[c.slug])

    load: Dict[int, int] = {}
    for c in sorted(chosen, key=app_key):
        miss = [d for d in needed(c.docs, have) if d in doc_week]
        ready = max((doc_week[d] + 1 for d in miss), default=0)
        w = ready
        while load.get(w, 0) >= APPS_PER_WEEK:
            w += 1
        load[w] = load.get(w, 0) + 1
        deadline = closing(c.scheme).get("closes_on")
        online = _online(c)
        notes = []
        if c.verdict == "maybe":
            notes.append(t["maybe"])
        if deadline and date.fromisoformat(deadline) < _week_start(start, w):
            notes.append(t["late"])
        office = None if online else _office(store, profile, district, "block_office")
        steps.append({
            "id": f"apply:{c.slug}", "kind": "apply", "slug": c.slug, "week": w + 1, "verdict": c.verdict,
            "title": t["apply"].format(name=c.name),
            "why": t["worth"].format(amt=c.value) if c.value else
                   (t["upto"].format(amt=stated_amount(c.scheme)) if stated_amount(c.scheme) else t["benefit"]),
            "rupees": c.value, "notes": notes,
            "where": {"mode": "online" if online else "office", "text": t["online"] if online else t["offline"],
                      "office": office},
            "carry": [label(d, lang) for d in c.docs if not DOCS[d].get("trivial")] or
                     list(c.scheme.get("documents_required") or [])[:6],
            "deadline": deadline, "source_url": c.scheme["source_url"], "needs": miss,
        })

    order = {s["id"]: i for i, s in enumerate(steps)}   # documents by ₹, applications by deadline / ₹ / online
    steps.sort(key=lambda s: (s["week"], s["kind"] != "get_document", order[s["id"]]))
    weeks = []
    for w in sorted({s["week"] for s in steps}):
        weeks.append({"week": w, "starts": _week_start(start, w - 1).isoformat(),
                      "ends": (_week_start(start, w) - timedelta(days=1)).isoformat(),
                      "steps": [s for s in steps if s["week"] == w]})
    visits = sum(1 for s in steps if s["where"]["mode"] == "office")
    return {
        "start": start.isoformat(), "profile": profile, "have": have, "weeks": weeks, "steps": steps,
        # confirmed schemes only: a "maybe" isn't money you get until the missing answers are in
        "summary": {"total_per_year": sum(s["rupees"] for s in steps if s["kind"] == "apply" and s["verdict"] == "eligible"),
                    "maybe_per_year": sum(s["rupees"] for s in steps if s["kind"] == "apply" and s["verdict"] != "eligible"),
                    "steps": len(steps), "documents": sum(s["kind"] == "get_document" for s in steps),
                    "applications": sum(s["kind"] == "apply" for s in steps), "office_visits": visits,
                    "weeks": len(weeks)},
        # only clashes that touch a scheme on this plan ("we chose A over B for you")
        "conflicts": [c for c in stacked["conflicts"] if c["keep"] in {x.slug for x in chosen}], "skipped": skipped,
        "note": "Amounts are estimates from each scheme's official benefit text; the department decides.",
    }


def plan_ics(plan: Dict[str, Any], days_before: int = 3, lang: str = "en") -> Optional[str]:
    """One calendar with an all-day event N days before every deadline in the plan (None when there are none)."""
    from datetime import datetime, timezone
    from backend.features.deadlines import _esc, _fold
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    today = date.today()
    events = []
    for s in plan["steps"]:
        if not s.get("deadline"):
            continue
        close = date.fromisoformat(s["deadline"])
        if close < today:
            continue
        day = max(close - timedelta(days=max(days_before, 0)), today)
        name = s["title"]
        summary = f"{name} ({close.strftime('%d/%m/%Y')})" if lang == "hi" else f"{name} (closes {close.strftime('%d %b %Y')})"
        desc = f"Haqdar plan, week {s['week']}. Official page: {s['source_url']}"
        events += ["BEGIN:VEVENT", f"UID:{s['id'].replace(':', '-')}-{s['deadline']}@haqdar-ai", f"DTSTAMP:{stamp}",
                   f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
                   f"DTEND;VALUE=DATE:{(day + timedelta(days=1)).strftime('%Y%m%d')}",
                   f"SUMMARY:{_esc(summary)}", f"DESCRIPTION:{_esc(desc)}", f"URL:{s['source_url']}",
                   "TRANSP:TRANSPARENT", "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(summary)}",
                   "TRIGGER:PT9H", "END:VALARM", "END:VEVENT"]
    if not events:
        return None
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Haqdar AI//Plan deadlines//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", *events, "END:VCALENDAR"]
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"


def plan_pdf(plan: Dict[str, Any]) -> bytes:
    """A4 pages: summary, then each week's steps with where to go, what to carry, deadline and the official link
    (QR code for applications). English text (the PDF's built-in font has no Indian scripts)."""
    from backend.features.batches import _latin
    from backend.features.pdfdoc import Document, wrap
    left, right, bottom = 45.0, 550.0, 790.0
    doc = Document("Haqdar AI - my plan")
    page = doc.page()
    y = 60.0

    def line(text: str, size: float = 10, font: str = "F1", rgb=(0, 0, 0), indent: float = 0, width: float = 0) -> None:
        nonlocal page, y
        for ln in wrap(_latin(text), size, (width or right - left) - indent, bold=font == "F2"):
            if y > bottom:
                page = doc.page()
                y = 60.0
            page.text(left + indent, y, ln, size, font, rgb)
            y += size + 4

    sm = plan["summary"]
    line("Haqdar AI - my plan", 18, "F2", (0.02, 0.37, 0.27))
    line(f"Starts {plan['start']}  |  {sm['steps']} steps in {sm['weeks']} week(s)  |  {sm['office_visits']} office "
         f"visit(s)  |  about Rs {sm['total_per_year']:,} a year", 10, rgb=(0.3, 0.3, 0.3))
    y += 6
    for c in plan.get("conflicts") or []:
        line(f"! Can't take both {c['keep_name']} and {c['drop_name']}: plan keeps {c['keep_name']}.", 9, "F3", (0.6, 0.3, 0))
        line(f'  Official rule: "{c["evidence"]}"', 8, "F3", (0.4, 0.4, 0.4), indent=10)
    for wk in plan["weeks"]:
        y += 8
        line(f"Week {wk['week']}  ({wk['starts']} to {wk['ends']})", 13, "F2")
        for s in wk["steps"]:
            if y > bottom - 90:
                page = doc.page()
                y = 60.0
            top = y
            text_w = right - left - (80 if s["kind"] == "apply" else 0)
            line(f"[ ] {s['title']}", 11, "F2", width=text_w)
            line(s["why"], 9, indent=14, width=text_w)
            where = s["where"]["text"] + (f" - nearest: {s['where']['office']['name']}" if s["where"].get("office") else "")
            line(f"Where: {where}", 9, indent=14, width=text_w)
            if s.get("carry"):
                line("Carry: " + "; ".join(s["carry"])[:400], 9, indent=14, width=text_w)
            if s.get("deadline"):
                line(f"Last date: {s['deadline']}", 9, "F2", (0.7, 0.1, 0.1), indent=14, width=text_w)
            for n in s.get("notes") or []:
                line(n, 8, "F3", (0.5, 0.3, 0), indent=14, width=text_w)
            line(s["source_url"], 8, rgb=(0.02, 0.37, 0.27), indent=14, width=text_w)
            page.link(left, top - 10, text_w, y - top, s["source_url"])
            if s["kind"] == "apply":
                page.qr(right - 66, top - 10, 66, s["source_url"])
                y = max(y, top + 66)
            y += 6
    y += 6
    line("Unofficial assistant. Final eligibility and amounts are decided by the department; apply via the official "
         "link. Data: myScheme.gov.in, Govt. of India.", 8, rgb=(0.4, 0.4, 0.4))
    return doc.output()
