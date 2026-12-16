"""Application deadlines: the scheme's published close date, and an .ics reminder for the user's calendar.

    deadline(scheme) -> "2027-03-31" | None        (myScheme's closeDate tag, via household.closing)
    reminder_ics(scheme, days_before=3) -> text/calendar: an all-day event N days before the deadline

The nightly alerts job (features/alerts.py) also sends subscribers a reminder 3 days before a deadline.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional

from backend.features.household import closing


def deadline(scheme: Dict[str, Any]) -> Optional[str]:
    return closing(scheme).get("closes_on")


def _esc(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """RFC 5545: lines over 75 octets continue on the next line after a space (never splitting a character)."""
    out, cur = [], b""
    for ch in line:
        b = ch.encode()
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode())
            cur = b""
        cur += b
    out.append(cur.decode())
    return "\r\n ".join(out)


def reminder_ics(scheme: Dict[str, Any], days_before: int = 3, today: Optional[date] = None,
                 lang: str = "en") -> Optional[str]:
    """None when the scheme has no published deadline or it has passed."""
    d = deadline(scheme)
    if not d:
        return None
    close = date.fromisoformat(d)
    today = today or date.today()
    if close < today:
        return None
    day = max(close - timedelta(days=max(days_before, 0)), today)
    link = scheme.get("source_url") or ""
    if lang == "hi":
        summary = f"आवेदन करें: {scheme['name']} ({close.strftime('%d/%m/%Y')} को बंद)"
        desc = f"{scheme['name']} के आवेदन {close.strftime('%d/%m/%Y')} को बंद होंगे। आधिकारिक पेज: {link}"
    else:
        summary = f"Apply: {scheme['name']} (closes {close.strftime('%d %b %Y')})"
        desc = f"Applications for {scheme['name']} close on {close.strftime('%d %b %Y')}. Official page: {link}"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Haqdar AI//Scheme reminders//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "BEGIN:VEVENT", f"UID:{scheme['slug']}-{d}@haqdar-ai", f"DTSTAMP:{stamp}",
             f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
             f"DTEND;VALUE=DATE:{(day + timedelta(days=1)).strftime('%Y%m%d')}",
             f"SUMMARY:{_esc(summary)}", f"DESCRIPTION:{_esc(desc)}"]
    if link:
        lines.append(f"URL:{link}")
    lines += ["TRANSP:TRANSPARENT", "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(summary)}",
              "TRIGGER:PT9H", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"
