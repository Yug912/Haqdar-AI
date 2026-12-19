"""Schemes myScheme dropped but the government still runs (ingest/retained_schemes.json).

Why this exists: the scraper only knows myScheme. When myScheme stops publishing a live scheme (Sukanya
Samriddhi: slug `ssy` now returns `data: null`), the scraper saves the page as `not_found` and the refresh
marks the scheme inactive, so it disappears from the live database even though it is still open.

    python -m ingest.retained load      # (re)load retained schemes from eval/corpus_sample.jsonl, official URL
    python -m ingest.retained list      # what is retained and why
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from functools import lru_cache
from typing import Any, Dict, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.rag.indexer import content_hash, index_scheme  # noqa: E402
from backend.rag.store import Store, get_store  # noqa: E402

RETAINED_FILE = os.path.join(os.path.dirname(__file__), "retained_schemes.json")
CORPUS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval", "corpus_sample.jsonl")


@lru_cache(maxsize=1)
def retained() -> Dict[str, Dict[str, Any]]:
    with open(RETAINED_FILE, encoding="utf-8") as fh:
        return {k: v for k, v in json.load(fh).items() if not k.startswith("_")}


def is_retained(slug: str) -> bool:
    return slug in retained()


def load(store: Optional[Store] = None, corpus: str = CORPUS, log=print) -> Dict[str, str]:
    """Index each retained scheme from the corpus, with its official (non-myScheme) source URL. Re-activates
    a scheme an earlier refresh marked inactive. -> {slug: added | updated | unchanged | missing_in_corpus}."""
    store = store or get_store()
    keep = retained()
    out: Dict[str, str] = {slug: "missing_in_corpus" for slug in keep}
    with open(corpus, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            slug = rec["scheme"]["slug"]
            if slug not in keep:
                continue
            scheme = {k: v for k, v in rec["scheme"].items() if k != "tags"}
            scheme.update(source_url=keep[slug]["source_url"], status="active",
                          content_hash=content_hash(rec["sections"]))
            existing = store.get_scheme(slug)
            if existing:   # keep criteria a person wrote or a later pass extracted
                scheme["criteria"] = existing.get("criteria") or scheme.get("criteria")
                scheme["verification"] = existing.get("verification") or "auto"
            # the URL lives on the row, not in the hashed text: force a write when only the URL changed
            force = bool(existing and existing.get("source_url") != scheme["source_url"])
            out[slug] = index_scheme(scheme, rec["sections"], store=store, force=force)
    for slug, status in out.items():
        log(f"  {slug}: {status}")
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["load", "list"])
    ap.add_argument("--corpus", default=CORPUS)
    args = ap.parse_args(argv)
    if args.cmd == "list":
        for slug, row in retained().items():
            print(f"{slug}: {row['name']} -> {row['source_url']}\n    {row['why']}")
        return
    load(corpus=args.corpus)


if __name__ == "__main__":
    main()
