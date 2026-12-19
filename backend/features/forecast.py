"""Future Benefits Forecast (F18): what you (and your family) become eligible for, or lose, in the next N years.

    forecast(store, profile, members=[{"label": "Daughter", "age": 8, "gender": "female"}], years=5)
      -> {"changes": [{"who", "year", "in_years", "at_age", "change": "opens" | "closes", "slug", "name", "value",
                       "reason", "source_url"}], "timeline": {2027: [...], ...}, "event": None}
    forecast(store, profile, event="spouse_death") -> {"event": {..., "opens": [...], "closes": [...]}}

How: the same deterministic rule engine, re-run with each person aged +1 ... +N years (only age moves; income, land
and the rest stay as given). A scheme "opens" when its verdict moves up (no -> maybe, or to eligible) and "closes"
when it falls to "no", usually an age cut-off. The first year it happens is reported. Family members share the
household facts (state, income, BPL, area, category, minority, land) like POST /household.

Life events apply one change to the profile and diff the result. Events that add a person (a baby, a child starting
school or class 9) evaluate that child as a new member; only confirmed ("eligible") schemes are listed for them,
because a newborn with no details is "maybe" for almost everything.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from backend.features.household import SHARED_FIELDS, closing
from backend.features.journey import _Probe
from backend.features.household import countable_amount
from backend.rag.store import Store
from backend.rules import evaluate

RANK = {"no": 0, "maybe": 1, "eligible": 2}
EVENTS = ("baby_born", "child_school_entry", "child_class_9", "marriage", "spouse_death", "turning_60",
          "job_loss", "disability")
WHO = {"en": "You", "hi": "आप", "hinglish": "Aap"}
CHILD = {"en": {"female": "Daughter", "male": "Son", None: "Child"},
         "hi": {"female": "बेटी", "male": "बेटा", None: "बच्चा"},
         "hinglish": {"female": "Beti", "male": "Beta", None: "Baccha"}}


def _status(profile: Dict[str, Any], schemes: List[Dict[str, Any]], lang: str) -> Dict[str, Tuple[int, Any, Dict]]:
    """{name: (rank, verdict, scheme)}: the best verdict per scheme name, open schemes only."""
    out: Dict[str, Tuple[int, Any, Dict]] = {}
    by_id = {s["id"]: s for s in schemes}
    for v in evaluate(profile, schemes, lang):
        s = by_id[v.scheme_id]
        if closing(s).get("closed"):
            continue
        key = s["name"].strip().lower()
        if key not in out or RANK[v.verdict] > out[key][0]:
            out[key] = (RANK[v.verdict], v, s)
    return out


def _value(v: Any, s: Dict[str, Any]) -> int:
    return countable_amount(s, v if v.verdict == "eligible" else _Probe())


def _item(v: Any, s: Dict[str, Any]) -> Dict[str, Any]:
    return {"slug": s["slug"], "name": s["name"], "verdict": v.verdict, "value": _value(v, s),
            "reason": "; ".join(v.reasons[:2]), "source_url": s.get("source_url"), "category": s.get("category")}


def diff(before: Dict[str, Tuple], after: Dict[str, Tuple], eligible_only: bool = False) -> Dict[str, List[Dict[str, Any]]]:
    opens, closes = [], []
    for key, (rank, v, s) in after.items():
        old = before.get(key, (0, None, s))[0]
        if eligible_only and rank < 2:
            continue
        if (rank == 2 and old < 2) or (rank == 1 and old == 0):
            opens.append(_item(v, s))
    for key, (rank, v, s) in before.items():
        new_rank, new_v, _ = after.get(key, (0, None, s))
        if rank > 0 and new_rank == 0:
            closes.append({**_item(v, s), "reason": "; ".join(new_v.reasons[:2]) if new_v else ""})
    key = lambda i: (-i["value"], i["verdict"] != "eligible", i["name"])   # noqa: E731
    return {"opens": sorted(opens, key=key), "closes": sorted(closes, key=key)}


def _people(profile: Dict[str, Any], members: List[Dict[str, Any]], lang: str) -> List[Tuple[str, Dict[str, Any]]]:
    shared = {k: v for k, v in profile.items() if k in SHARED_FIELDS and v is not None}
    out = [(WHO.get(lang, "You"), dict(profile))]
    for i, m in enumerate(members or []):
        label = str(m.get("label") or CHILD.get(lang, CHILD["en"]).get(m.get("gender")) or f"Member {i + 1}")[:40]
        out.append((label, {**{k: v for k, v in m.items() if k != "label" and v is not None}, **shared}))
    return out


def age_forecast(profile: Dict[str, Any], members: List[Dict[str, Any]], schemes: List[Dict[str, Any]],
                 years: int = 5, lang: str = "en", today: Optional[date] = None) -> List[Dict[str, Any]]:
    today = today or date.today()
    changes: List[Dict[str, Any]] = []
    for who, p in _people(profile, members, lang):
        if p.get("age") is None:
            continue                                   # without an age nothing moves
        prev = _status(p, schemes, lang)
        seen = set()
        for k in range(1, years + 1):
            cur = _status({**p, "age": int(p["age"]) + k}, schemes, lang)
            d = diff(prev, cur)
            for kind in ("opens", "closes"):
                for it in d[kind]:
                    if (kind, it["slug"]) in seen:
                        continue
                    seen.add((kind, it["slug"]))
                    changes.append({"who": who, "change": kind, "in_years": k, "year": today.year + k,
                                    "at_age": int(p["age"]) + k, **it})
            prev = cur
    changes.sort(key=lambda c: (c["in_years"], c["change"] != "closes", -c["value"], c["name"]))
    return changes


def apply_event(event: str, profile: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """-> (the person's profile after the event, new household members it adds)."""
    p = dict(profile)
    new: List[Dict[str, Any]] = []
    if event == "marriage":
        p["marital_status"] = "married"
    elif event == "spouse_death":
        p["marital_status"] = "widowed"
    elif event == "turning_60":
        p["age"] = max(int(p.get("age") or 0), 60)
    elif event == "job_loss":
        p["occupation"] = "unemployed"
    elif event == "disability":
        p["disability"] = True
    elif event == "baby_born":
        p["pregnant"] = False
        p["children"] = int(p.get("children") or 0) + 1
        new = [{"age": 0, "gender": "female"}, {"age": 0, "gender": "male"}]
    elif event == "child_school_entry":
        new = [{"age": 6, "gender": g, "occupation": "student", "education": "none"} for g in ("female", "male")]
    elif event == "child_class_9":
        new = [{"age": 14, "gender": g, "occupation": "student", "education": "primary"} for g in ("female", "male")]
    return p, new


def event_diff(event: str, profile: Dict[str, Any], schemes: List[Dict[str, Any]], lang: str = "en") -> Dict[str, Any]:
    after, new_members = apply_event(event, profile)
    d = diff(_status(profile, schemes, lang), _status(after, schemes, lang)) if after != profile \
        else {"opens": [], "closes": []}
    out: Dict[str, Any] = {"event": event, "profile_after": after, **d, "for_child": []}
    shared = {k: v for k, v in profile.items() if k in SHARED_FIELDS and v is not None}
    for m in new_members:
        child = _status({**m, **shared}, schemes, lang)
        opens = diff({}, child, eligible_only=True)["opens"]
        if opens:
            out["for_child"].append({"gender": m["gender"], "age": m["age"], "opens": opens})
    if len(out["for_child"]) == 2:          # same schemes for a girl and a boy: say it once
        a, b = out["for_child"]
        if {i["slug"] for i in a["opens"]} == {i["slug"] for i in b["opens"]}:
            out["for_child"] = [{**a, "gender": None}]
    out["changed"] = bool(out["opens"] or out["closes"] or out["for_child"])
    return out


def forecast(store: Store, profile: Dict[str, Any], members: Optional[List[Dict[str, Any]]] = None, years: int = 5,
             event: Optional[str] = None, lang: str = "en", today: Optional[date] = None) -> Dict[str, Any]:
    schemes = store.list_schemes(state=profile.get("state"))
    today = today or date.today()
    changes = age_forecast(profile, members or [], schemes, years, lang, today)
    timeline: Dict[int, List[Dict[str, Any]]] = {}
    for c in changes:
        timeline.setdefault(c["year"], []).append(c)
    return {"years": years, "from": today.isoformat(), "changes": changes,
            "timeline": [{"year": y, "changes": timeline[y]} for y in sorted(timeline)],
            "event": event_diff(event, profile, schemes, lang) if event in EVENTS else None,
            "note": "Only age moves in this forecast; income, land and the rest are assumed to stay the same."}
