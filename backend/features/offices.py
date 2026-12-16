"""Where to go: tehsil / taluka offices (certificates) and block development offices (scheme applications).

    nearest(store, state="Bihar", district="Patna")              -> offices in the district, by name
    nearest(store, lat=25.6, lng=85.1, state="Bihar")             -> offices with coordinates first, by distance

Data: scripts/load_offices.py (LGD, Ministry of Panchayati Raj, data.gov.in, GODL-India). LGD has no coordinates,
so `distance_km` only appears for sources that have them; offices without coordinates follow, sorted by name.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from backend.core.states import normalise_state
from backend.rag.store import Store

ATTRIBUTION = "Source: Local Government Directory (LGD), Ministry of Panchayati Raj, data.gov.in (GODL-India)"
TYPES = ("tehsil_office", "block_office", "csc")


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _norm(s: Optional[str]) -> str:
    return " ".join((s or "").lower().replace("(", " ").replace(")", " ").split())


def _district_match(rows: List[Dict[str, Any]], district: str) -> List[Dict[str, Any]]:
    """Exact district first; else districts that start with it ("Jaipur" -> "Jaipur (Gramin)"); else contain it."""
    want = _norm(district)
    for test in (lambda d: d == want, lambda d: d.startswith(want), lambda d: want in d):
        hit = [r for r in rows if r.get("district") and test(_norm(r["district"]))]
        if hit:
            return hit
    return []


def nearest(store: Store, state: Optional[str] = None, district: Optional[str] = None,
            lat: Optional[float] = None, lng: Optional[float] = None, kind: Optional[str] = None,
            limit: int = 20) -> List[Dict[str, Any]]:
    where: Dict[str, Any] = {}
    st = normalise_state(state) if state else None
    if st:
        where["state"] = st
    if kind:
        where["type"] = kind
    rows = store.find_records("offices", where, limit=50_000)
    if district:
        rows = _district_match(rows, district)
    out = []
    for r in rows:
        item = {k: r.get(k) for k in ("name", "type", "address", "district", "lat", "lng")}
        if lat is not None and lng is not None and r.get("lat") is not None and r.get("lng") is not None:
            item["distance_km"] = round(haversine_km(lat, lng, r["lat"], r["lng"]), 1)
        out.append(item)
    out.sort(key=lambda o: (o.get("distance_km") is None, o.get("distance_km") or 0, o["type"] != "block_office",
                            o["name"].lower()))
    return out[:limit]
