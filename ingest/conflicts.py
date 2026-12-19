"""Offline pass: which schemes exclude each other (F17 Benefit Stacking Optimizer).

    python -m ingest.conflicts                    # regex over every active scheme's exclusions + eligibility text
    python -m ingest.conflicts --llm --max-calls 100   # then an LLM pass (5 schemes per call, resumable) for schemes
                                                       # the regex could not settle
    python -m ingest.conflicts --dry-run

Stored as criteria._conflicts = {"by": "regex" | "llm" | "none", "items": [{type, value, evidence}]}, written with
Store.set_derived (updated_at untouched, so no false "scheme updated" alerts). Every item keeps the official
sentence it came from in `evidence`; an LLM answer whose evidence is not found in the scheme's own text is dropped.

"Unsettled" = the regex found nothing, but the text has a hint of exclusivity ("any other", "already availing",
"अन्य", ...). Those, and only those, go to the LLM. Progress lives in `by`, so re-runs continue where they stopped.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.providers.llm import LLM, get_llm  # noqa: E402
from backend.rag.store import Store, get_store  # noqa: E402
from backend.rules.conflicts import CATEGORIES, find_conflicts, sentences  # noqa: E402

HINT = re.compile(r"any other|already (?:avail|receiv|benefit|get)|another scheme|other scheme|similar scheme|"
                  r"more than one|not (?:be )?(?:availing|receiving|getting|drawing)|अन्य|पहले से|किसी और", re.I)
CALLS_PER_MINUTE = int(os.environ.get("LLM_CALLS_PER_MINUTE", "12"))

PROMPT = """For each government scheme below, list the OTHER benefits it says a person must NOT already be getting
(mutually exclusive benefits). Use only what the text states.
Return JSON: {{"1": [{{"type": "category", "value": one of {categories}, "evidence": "<exact sentence copied from the text>"}}], "2": [], ...}}
Use type "category" only. Return [] for a scheme with no such rule. Copy the evidence sentence word for word.

{schemes}"""


def _text(s: Dict[str, Any]) -> str:
    secs = s.get("sections") or {}
    return f"{secs.get('exclusions') or ''}\n{secs.get('eligibility') or ''}".strip()


def _with_text(store: Store, s: Dict[str, Any]) -> Dict[str, Any]:
    """Rows loaded from the HF dump keep no `sections`: rebuild exclusions + eligibility from the indexed chunks."""
    if _text(s):
        return s
    secs: Dict[str, str] = {}
    for h in store.scheme_chunks([s["id"]], limit=60):
        if h.lang == "en" and h.section in ("exclusions", "eligibility"):
            secs[h.section] = (secs.get(h.section, "") + "\n" + h.text).strip()
    return {**s, "sections": secs} if secs else s


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").lower()).strip()


def llm_conflicts(group: List[Dict[str, Any]], llm: LLM) -> Dict[str, List[Dict[str, str]]]:
    """{slug: items} for the schemes the LLM answered; evidence must appear in that scheme's text."""
    blocks = [f"### {n}\n{_text(s)[:2500]}" for n, s in enumerate(group, 1)]
    try:
        data = llm.complete_json(PROMPT.format(categories=list(CATEGORIES), schemes="\n\n".join(blocks)))
    except Exception:  # noqa: BLE001 - quota / malformed: these schemes stay unsettled for the next run
        return {}
    out: Dict[str, List[Dict[str, str]]] = {}
    if not isinstance(data, dict):
        return out
    for n, s in enumerate(group, 1):
        raw = data.get(str(n), data.get(n))
        if not isinstance(raw, list):
            continue
        text = _norm(_text(s))
        items = []
        for it in raw:
            if not isinstance(it, dict) or it.get("value") not in CATEGORIES:
                continue
            ev = str(it.get("evidence") or "").strip()
            if len(ev) < 12 or _norm(ev)[:120] not in text:
                continue                     # no verifiable official sentence, no conflict
            items.append({"type": "category", "value": it["value"], "evidence": ev[:400]})
        out[s["slug"]] = items
    return out


def run(store: Optional[Store] = None, use_llm: bool = False, max_calls: int = 100, size: int = 5,
        dry_run: bool = False, llm: Optional[LLM] = None, log=print) -> Dict[str, int]:
    store = store or get_store()
    listed = store.list_schemes()
    names = {s["slug"]: s["name"] for s in listed}
    stats = {"schemes": len(listed), "regex": 0, "llm": 0, "none": 0, "unsettled": 0, "calls": 0, "written": 0}
    unsettled: List[Dict[str, Any]] = []
    for row in listed:
        prev = (row.get("criteria") or {}).get("_conflicts") or {}
        if isinstance(prev, dict) and prev.get("by") == "llm":
            stats["llm"] += 1
            continue                                   # an LLM answer is kept until the text changes
        s = _with_text(store, store.get_scheme(row["slug"]) or row)   # list_schemes leaves out the section text
        items = find_conflicts(_text(s), own=s, known_names=names)
        by = "regex" if items else "none"
        if not items and HINT.search(_text(s)):
            unsettled.append(s)
            stats["unsettled"] += 1
        stats[by] += 1
        new = {"by": by, "items": items}
        if not dry_run and prev != new:
            stats["written"] += bool(store.set_derived(s["slug"], "_conflicts", new))
    if use_llm and unsettled:
        llm = llm or get_llm()
        if llm.is_fake:
            log("no LLM configured (GEMINI_API_KEY): skipping the LLM pass")
        else:
            for i in range(0, len(unsettled), size):
                if stats["calls"] >= max_calls:
                    break
                t0 = time.time()
                group = unsettled[i:i + size]
                got = llm_conflicts(group, llm)
                stats["calls"] += 1
                for s in group:
                    if s["slug"] in got and not dry_run:
                        items = got[s["slug"]]
                        stats["written"] += bool(store.set_derived(s["slug"], "_conflicts",
                                                                   {"by": "llm", "items": items}))
                        stats["llm"] += 1
                wait = 60.0 / CALLS_PER_MINUTE - (time.time() - t0)
                if wait > 0:
                    time.sleep(wait)
    log(f"conflicts: {stats}")
    return stats


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="LLM pass for schemes the regex could not settle")
    ap.add_argument("--max-calls", type=int, default=100)
    ap.add_argument("--size", type=int, default=5)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    run(use_llm=args.llm, max_calls=args.max_calls, size=args.size, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
