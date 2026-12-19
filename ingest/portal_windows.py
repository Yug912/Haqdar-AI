"""Portal windows (F22): load the seed into the table, and flag rows whose official page changed.

    python -m ingest.portal_windows load      # backend/data/portal_windows.json -> portal_windows table (needs the
                                              # migration db/migrations/2026-12-19_portal_windows.sql first)
    python -m ingest.portal_windows check     # fetch every source_url, hash its text; a changed hash marks the row
                                              # stale so a human re-reads the notice (works on the seed file too)
    python -m ingest.portal_windows list [--state "Uttar Pradesh"]

`check` never changes dates: it only says "this page changed since a human last read it".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional

SEED = os.path.join(os.path.dirname(os.path.dirname(__file__)), "backend", "data", "portal_windows.json")


def page_text(html: str) -> str:
    """Visible text only, without scripts, styles, tokens and whitespace noise (so the hash tracks the notice)."""
    t = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html or "", flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"__VIEWSTATE\S*|\b[0-9a-f]{24,}\b|\d{1,2}:\d{2}(:\d{2})?", " ", t)       # ASP.NET state, ids, clocks
    return re.sub(r"\s+", " ", t).strip()


def content_hash(html: str) -> str:
    return hashlib.sha256(page_text(html).encode("utf-8")).hexdigest()


def fetch(url: str) -> Optional[str]:
    import httpx
    try:
        r = httpx.get(url, timeout=20, follow_redirects=True, headers={"User-Agent": "HaqdarAI-window-check/1.0"})
        return r.text if r.status_code == 200 else None
    except Exception:  # noqa: BLE001
        return None


def check_rows(rows: List[Dict[str, Any]], fetcher: Callable[[str], Optional[str]] = fetch) -> List[Dict[str, Any]]:
    """Returns one result per row: {key, result: same | changed | first | unreachable, hash}. Rows are updated in
    place: content_hash set, stale=True when the page changed since the stored hash."""
    cache: Dict[str, Optional[str]] = {}
    out = []
    for r in rows:
        url = r.get("source_url")
        if url not in cache:
            html = fetcher(url) if url else None
            cache[url] = content_hash(html) if html else None
        h = cache[url]
        if h is None:
            res = "unreachable"
        elif not r.get("content_hash"):
            res = "first"
        elif r["content_hash"] != h:
            res = "changed"
        else:
            res = "same"
        if h:
            if res == "changed":
                r["stale"] = True
            r["content_hash"] = h
        out.append({"key": r.get("key"), "result": res, "hash": h})
    return out


def _seed() -> Dict[str, Any]:
    with open(SEED, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["load", "check", "list"])
    ap.add_argument("--state")
    ap.add_argument("--seed-only", action="store_true", help="check: update the seed file instead of the DB")
    args = ap.parse_args(argv)
    from backend.rag.store import get_store
    store = get_store()
    if args.cmd == "load":
        rows = _seed()["windows"]
        cols = ("key", "portal", "title", "state", "scheme_slugs", "kind", "opens", "closes", "source_url",
                "last_checked", "notes", "content_hash", "stale")
        n = store.replace_records("portal_windows", [{c: r.get(c, False if c == "stale" else None) for c in cols}
                                                     for r in rows], "seed")
        print(f"loaded {n} portal windows")
    elif args.cmd == "check":
        from backend.features.portal_windows import load
        rows, source = load(None if args.seed_only else store)
        results = check_rows(rows)
        if source == "db":
            for r in rows:
                store.update_record("portal_windows", r["id"], {"content_hash": r.get("content_hash"),
                                                                "stale": bool(r.get("stale"))})
        else:
            data = _seed()
            by_key = {r["key"]: r for r in rows}
            for w in data["windows"]:
                w["content_hash"] = by_key[w["key"]].get("content_hash")
                w["stale"] = bool(by_key[w["key"]].get("stale"))
            with open(SEED, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=1)
                fh.write("\n")
        for res in results:
            print(f"{res['result']:12} {res['key']}")
        stale = [r["key"] for r in rows if r.get("stale")]
        print(f"{source}: {len(rows)} rows, stale (re-read the notice, then set last_checked and stale=false): {stale or 'none'}")
    else:
        from backend.features.portal_windows import windows_for
        out = windows_for(store, args.state, date.today())
        for w in out["windows"]:
            print(f"{w['status']:14} {w['message']}")


if __name__ == "__main__":
    main()
