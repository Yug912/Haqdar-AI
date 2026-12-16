"""Load public offices into the `offices` table: every tehsil / taluka office and every block (intermediate panchayat)
office in India, from the Local Government Directory (LGD).

Source: "Local Government Directory (LGD) - Sub-Districts" and "- Local Bodies", Ministry of Panchayati Raj, on
data.gov.in, licensed under the Government Open Data License - India (attribution: "Source: LGD, Ministry of
Panchayati Raj, data.gov.in"). The LGD has no coordinates, so GET /offices sorts by name within the district;
datasets with lat/lng (e.g. a state's CSC list) can be added as another `source` later.

    python -m scripts.load_offices                       # fetch + replace the 'lgd' rows (~15 min with the demo key)
    python -m scripts.load_offices --dump data/offices_lgd.json        # also keep the fetched rows
    python -m scripts.load_offices --from-json data/offices_lgd.json   # re-load without fetching
    DATA_GOV_IN_API_KEY=<your free key> python -m scripts.load_offices # bigger pages, much faster

The demo key is data.gov.in's public sample key (10 rows per request).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any, Dict, List, Optional

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.core.states import normalise_state  # noqa: E402
from backend.rag.store import get_store  # noqa: E402

API = "https://api.data.gov.in/resource/"
SUBDISTRICTS = "6be51a29-876a-403a-a6da-42fde795e751"
LOCAL_BODIES = "1a6c26ed-d67c-40ea-aa20-d38d35f341a5"
DEMO_KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"
SOURCE = "lgd"
ATTRIBUTION = "Source: Local Government Directory (LGD), Ministry of Panchayati Raj, data.gov.in (GODL-India)"


def pages(resource: str, key: str, filters: Optional[Dict[str, str]] = None, log=print,
          client: Optional[httpx.Client] = None, checkpoint: str = "") -> List[Dict[str, Any]]:
    """Every record of a data.gov.in resource. With `checkpoint`, rows fetched so far are kept in that file and a
    rerun continues from there (the demo key gets throttled every few thousand rows)."""
    # data.gov.in stalls requests that carry the default "python-httpx" User-Agent
    client = client or httpx.Client(timeout=60.0, headers={"User-Agent": "Mozilla/5.0 (compatible; offices-loader)"})
    size = 10 if key == DEMO_KEY else 1000
    params = {"api-key": key, "format": "json", "limit": size}
    params.update({f"filters[{k}]": v for k, v in (filters or {}).items()})
    rows: List[Dict[str, Any]] = []
    if checkpoint and os.path.exists(checkpoint):
        with open(checkpoint, encoding="utf-8") as fh:
            rows = json.load(fh)
        log(f"  {resource[:8]}: resuming at {len(rows)}")
    total = None
    while total is None or len(rows) < total:
        for attempt in range(10):
            try:
                r = client.get(API + resource, params={**params, "offset": len(rows)})
                r.raise_for_status()
                data = r.json()
                break
            except (httpx.HTTPError, ValueError):
                time.sleep(min(5 * 2 ** attempt, 120))
        else:
            raise RuntimeError(f"data.gov.in kept failing at offset {len(rows)} (rerun to resume)")
        total = int(data.get("total") or 0)
        got = data.get("records") or []
        if not got:
            break
        rows.extend(got)
        if checkpoint and len(rows) % 500 < size:
            with open(checkpoint, "w", encoding="utf-8") as fh:
                json.dump(rows, fh)
            log(f"  {resource[:8]}: {len(rows)}/{total}")
        time.sleep(0.3)
    if checkpoint:
        with open(checkpoint, "w", encoding="utf-8") as fh:
            json.dump(rows, fh)
    return rows


def _s(v: Any) -> str:
    return " ".join(str(v or "").split())


def build_rows(subdistricts: List[Dict[str, Any]], bodies: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Raw LGD records -> office rows (tehsil offices + block offices), states in canonical spelling."""
    rows: List[Dict[str, Any]] = []
    district_of: Dict[tuple, str] = {}
    for r in subdistricts:
        state = normalise_state(_s(r.get("state_name_english"))) or _s(r.get("state_name_english"))
        district, name = _s(r.get("district_name_english")), _s(r.get("subdistrict_name_english"))
        if not name:
            continue
        district_of[(state, name.lower())] = district
        rows.append({"lgd_code": f"sd:{r.get('subdistrict_code')}", "name": f"{name} Tehsil / Taluka Office",
                     "type": "tehsil_office", "address": f"{name}, {district}, {state}", "state": state,
                     "district": district})
    seen = set()
    for r in bodies:
        if str(r.get("localBodyTypeCode")) != "2" or r.get("localBodyCode") in seen:
            continue
        seen.add(r.get("localBodyCode"))
        state = normalise_state(_s(r.get("stateNameEnglish"))) or _s(r.get("stateNameEnglish"))
        name, sub = _s(r.get("localBodyNameEnglish")), _s(r.get("entityName"))
        district = district_of.get((state, sub.lower()), "")
        rows.append({"lgd_code": f"lb:{r.get('localBodyCode')}", "name": f"{name} Block Development Office",
                     "type": "block_office", "address": ", ".join(x for x in (name, sub, district, state) if x),
                     "state": state, "district": district})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", default="", help="save the office rows to this JSON file")
    ap.add_argument("--from-json", default="", help="load rows from a previous --dump instead of fetching")
    ap.add_argument("--cache-dir", default="data/lgd", help="raw pages kept here; a rerun resumes")
    args = ap.parse_args()
    if args.from_json:
        with open(args.from_json, encoding="utf-8") as fh:
            rows = json.load(fh)
    else:
        key = os.environ.get("DATA_GOV_IN_API_KEY") or DEMO_KEY
        cache = args.cache_dir
        os.makedirs(cache, exist_ok=True)
        print("fetching sub-districts ...")
        subs = pages(SUBDISTRICTS, key, checkpoint=os.path.join(cache, "lgd_subdistricts.json"))
        print("fetching block panchayats ...")
        bodies = pages(LOCAL_BODIES, key, {"localBodyTypeCode": "2"},
                       checkpoint=os.path.join(cache, "lgd_block_panchayats.json"))
        rows = build_rows(subs, bodies)
    if args.dump:
        with open(args.dump, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False)
    n = get_store().replace_records("offices", rows, source=SOURCE)
    no_district = sum(1 for r in rows if not r["district"])
    print(f"offices: {n} loaded ({sum(r['type'] == 'tehsil_office' for r in rows)} tehsil, "
          f"{sum(r['type'] == 'block_office' for r in rows)} block; {no_district} without a district). {ATTRIBUTION}")


if __name__ == "__main__":
    main()
