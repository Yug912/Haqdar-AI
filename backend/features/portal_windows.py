"""Portal Window Tracker (F22): registration / correction / renewal / eKYC windows that open for a few weeks a year.

    windows_for(store, state="Uttar Pradesh", today=date(2026, 12, 19))
      -> {"windows": [{key, portal, title, kind, opens, closes, status: open | opens_soon | upcoming | closed |
                       not_announced, days_left, days_to_open, closing_soon, message, source_url, stale, ...}],
          "open_now": [...], "source": "db" | "seed"}

Rows come from the `portal_windows` table (db/migrations/2026-12-19_portal_windows.sql), or the seed file shipped
with the API (backend/data/portal_windows.json) until that migration has run. A NULL `opens` is never shown as open.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from backend.features.journey import data_file

log = logging.getLogger("haqdar.portal_windows")
SOON_DAYS = 14          # "opens within 14 days"
CLOSING_SOON_DAYS = 7
ORDER = {"open": 0, "opens_soon": 1, "upcoming": 2, "not_announced": 3, "closed": 4}
TEXT = {
    "en": {"open": "🟢 Open now: {title}, closes {closes}", "open_nodate": "🟢 Open now: {title} (closing date not announced)",
           "opens_soon": "🔜 Opens {opens}: {title}", "upcoming": "Opens {opens}: {title}",
           "closed": "Closed on {closes}: {title}", "not_announced": "Date not announced: {title}",
           "alert_open": "🟢 {title} is open now (closes {closes}). Official notice: {url}",
           "alert_closing": "⏰ {title} closes on {closes}. Official notice: {url}",
           "kind": {"registration": "registration", "correction": "correction window", "renewal": "renewal", "ekyc": "eKYC"}},
    "hi": {"open": "🟢 अभी खुला है: {title}, {closes} को बंद", "open_nodate": "🟢 अभी खुला है: {title} (बंद होने की तारीख़ घोषित नहीं)",
           "opens_soon": "🔜 {opens} को खुलेगा: {title}", "upcoming": "{opens} को खुलेगा: {title}",
           "closed": "{closes} को बंद हो गया: {title}", "not_announced": "तारीख़ घोषित नहीं: {title}",
           "alert_open": "🟢 {title} अभी खुला है ({closes} तक)। आधिकारिक सूचना: {url}",
           "alert_closing": "⏰ {title} {closes} को बंद होगा। आधिकारिक सूचना: {url}",
           "kind": {"registration": "पंजीकरण", "correction": "सुधार (करेक्शन) विंडो", "renewal": "नवीनीकरण", "ekyc": "ई-केवाईसी"}},
}


def _d(v: Any) -> Optional[date]:
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def status(row: Dict[str, Any], today: Optional[date] = None) -> Dict[str, Any]:
    today = today or date.today()
    opens, closes = _d(row.get("opens")), _d(row.get("closes"))
    out: Dict[str, Any] = {"days_left": None, "days_to_open": None, "closing_soon": False}
    if opens is None:                                      # never "open" without an announced opening date
        out["status"] = "closed" if closes and closes < today else "not_announced"
        return out
    if today < opens:
        out["days_to_open"] = (opens - today).days
        out["status"] = "opens_soon" if out["days_to_open"] <= SOON_DAYS else "upcoming"
        return out
    if closes and today > closes:
        out["status"] = "closed"
        return out
    out["status"] = "open"
    if closes:
        out["days_left"] = (closes - today).days
        out["closing_soon"] = out["days_left"] <= CLOSING_SOON_DAYS
    return out


def load(store=None) -> tuple:
    """(rows, "db" | "seed"). The table is used once it exists and has rows."""
    if store is not None:
        try:
            rows = store.find_records("portal_windows", limit=2000)
            if rows:
                return rows, "db"
        except Exception:  # noqa: BLE001 - table not migrated yet: serve the seed file
            log.info("portal_windows table not available; using the seed file")
    return [dict(r) for r in data_file("portal_windows.json")["windows"]], "seed"


def describe(row: Dict[str, Any], today: Optional[date] = None, lang: str = "en") -> Dict[str, Any]:
    t = TEXT["hi" if lang == "hi" else "en"]
    st = status(row, today)
    title = row.get("title") or f"{row.get('portal')} {t['kind'].get(row.get('kind'), row.get('kind'))}"
    key = "open_nodate" if st["status"] == "open" and not row.get("closes") else st["status"]
    fmt = {"title": title, "opens": str(row.get("opens") or "")[:10], "closes": str(row.get("closes") or "")[:10]}
    clean = {k: (str(v)[:10] if k in ("opens", "closes", "last_checked") and v else v) for k, v in row.items()
             if k not in ("id", "created_at", "source", "content_hash")}
    return clean | st | {"title": title, "kind_label": t["kind"].get(row.get("kind"), row.get("kind")),
                         "message": t[key].format(**fmt)}


def windows_for(store=None, state: Optional[str] = None, today: Optional[date] = None, lang: str = "en",
                slugs: Optional[List[str]] = None) -> Dict[str, Any]:
    today = today or date.today()
    rows, source = load(store)
    if state:
        rows = [r for r in rows if r.get("state") in ("ALL", None, "", state)]
    if slugs:
        want = set(slugs)
        rows = [r for r in rows if want & set(r.get("scheme_slugs") or [])]
    out = [describe(r, today, lang) for r in rows]
    out.sort(key=lambda w: (ORDER[w["status"]], w["days_left"] if w["days_left"] is not None else 10**6,
                            w["days_to_open"] or 0, w["title"]))
    return {"today": today.isoformat(), "state": state, "source": source, "windows": out,
            "open_now": [w for w in out if w["status"] == "open"],
            "counts": {k: sum(w["status"] == k for w in out) for k in ORDER}}


def alert_events(rows: List[Dict[str, Any]], today: date, remind_days: int = 3) -> List[Dict[str, Any]]:
    """Windows worth a notification today: opened today, or closing in `remind_days` days. Needs linked schemes."""
    out = []
    for r in rows:
        opens, closes = _d(r.get("opens")), _d(r.get("closes"))
        if not r.get("scheme_slugs") or opens is None:
            continue
        if opens == today:
            out.append(r | {"event": "open"})
        elif closes and closes == today + timedelta(days=remind_days) and opens <= today:
            out.append(r | {"event": "closing"})
    return out


def alert_line(row: Dict[str, Any], lang: str = "en") -> str:
    t = TEXT["hi" if lang == "hi" else "en"]
    title = row.get("title") or row.get("portal")
    closes = str(row.get("closes") or "?")[:10]
    return t["alert_open" if row["event"] == "open" else "alert_closing"].format(title=title, closes=closes,
                                                                                    url=row.get("source_url"))
