"""Scheme alerts: "a new scheme you qualify for" and "applications close in 3 days", at most once a day.

    subscribe(store, "push", '{"endpoint": "https://...", "keys": {...}}', profile, "hi") -> id
    subscribe(store, "whatsapp", "+91 98xxxxxxxx", profile, "en")                         -> id
    run_alerts(store)            # nightly, after ingest.refresh: python -m backend.features.alerts

Who gets what is decided by the rule engine, never by the LLM: each subscriber's saved profile is evaluated against
the schemes that were added or changed since the last run, and against schemes whose close date is 3 days away.

Privacy:
* web push: the endpoint is the browser's push subscription (a URL + keys), not a person;
* WhatsApp: the number is replaced by an HMAC (as in whatsapp.py) before anything is stored, so the bot can't message
  it out of the blue. Alerts wait in `pending` and are delivered the next time the person messages the bot, which
  is also the only time Meta allows a free-form message without a paid template. "alerts on" / "alerts off" on
  WhatsApp subscribe with the chat's saved profile or unsubscribe.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

from backend.features.household import closing
from backend.rag.store import Store, get_store
from backend.rules import evaluate

log = logging.getLogger("haqdar.alerts")
REMIND_DAYS = 3
MAX_ITEMS = 5
MAX_PENDING = 3
SUPPORTED = ("en", "hi", "hinglish")
TEXT = {
    "en": {"new": "New scheme(s) you may qualify for:", "closing": "Applications close in {n} days:",
           "footer": "Reply \"alerts off\" to stop. Unofficial; check the official page before applying."},
    "hi": {"new": "नई योजना(एँ) जिनके लिए आप पात्र हो सकते हैं:", "closing": "{n} दिन में आवेदन बंद:",
           "footer": "बंद करने के लिए \"alerts off\" लिखें। अनौपचारिक; आवेदन से पहले आधिकारिक पेज देखें।"},
    "hinglish": {"new": "Nayi yojana jinke liye aap patra ho sakte hain:", "closing": "{n} din mein aavedan band:",
                 "footer": "Band karne ke liye \"alerts off\" likhiye. Unofficial; apply se pehle official page dekhiye."},
}


class AlertError(ValueError):
    pass


def hash_wa(number: str) -> str:
    """HMAC of the WhatsApp number (digits only, so "+91 98..." and "9198..." match the webhook's `from`)."""
    from backend.features.whatsapp import _env
    digits = re.sub(r"\D", "", number or "")
    if len(digits) < 10:
        raise AlertError("Enter a WhatsApp number with country code.")
    key = _env("WHATSAPP_APP_SECRET").encode() or b"haqdar"
    return "wa:" + hmac.new(key, b"alert:" + digits.encode(), hashlib.sha256).hexdigest()


def _push_endpoint(endpoint: str) -> str:
    try:
        sub = json.loads(endpoint)
    except (TypeError, json.JSONDecodeError):
        raise AlertError("For push, send the browser's PushSubscription JSON as endpoint.") from None
    keys = sub.get("keys") or {} if isinstance(sub, dict) else {}
    if not (isinstance(sub, dict) and str(sub.get("endpoint", "")).startswith("https://")
            and keys.get("p256dh") and keys.get("auth")):
        raise AlertError("Push subscription needs an https endpoint and p256dh / auth keys.")
    return json.dumps({"endpoint": sub["endpoint"], "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]}},
                      sort_keys=True)


def subscribe(store: Store, channel: str, endpoint: str, profile: Dict[str, Any], lang: str = "en") -> str:
    key = hash_wa(endpoint) if channel == "whatsapp" else _push_endpoint(endpoint)
    lang = lang if lang in SUPPORTED else "en"
    existing = store.find_records("alerts", {"channel": channel, "endpoint": key}, limit=1)
    if existing:   # same browser / number again: update the profile instead of a second subscription
        store.update_record("alerts", existing[0]["id"], {"profile": profile, "lang": lang})
        return existing[0]["id"]
    return store.add_record("alerts", {"channel": channel, "endpoint": key, "profile": profile, "lang": lang,
                                       "pending": []})


def unsubscribe(store: Store, alert_id: str) -> bool:
    return store.delete_record("alerts", alert_id)


def _when(v: Any) -> Optional[datetime]:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def matches(profile: Dict[str, Any], changed: List[Dict[str, Any]], closing_soon: List[Dict[str, Any]],
            lang: str = "en") -> Dict[str, List[Dict[str, Any]]]:
    """Rule-engine picks for one subscriber: new/changed schemes they are eligible for (or may be, with nothing
    ruled out), and open schemes closing soon that they are eligible for."""
    state = profile.get("state")

    def local(rows):
        return [s for s in rows if not state or s.get("state") in ("ALL", state)]

    def pick(rows, kinds):
        out, seen = [], set()
        for v in evaluate(profile, local(rows), lang):
            if v.verdict in kinds and v.slug not in seen:
                seen.add(v.slug)
                out.append(v.slug)
        return out
    by_slug = {s["slug"]: s for s in changed + closing_soon}
    new = [by_slug[x] for x in pick(changed, ("eligible",))]
    soon = [by_slug[x] for x in pick(closing_soon, ("eligible", "maybe"))]
    return {"new": new[:MAX_ITEMS], "closing": soon[:MAX_ITEMS]}


def _window_events(store: Store, today: date) -> List[Dict[str, Any]]:
    """Portal windows opening today / closing in REMIND_DAYS, each with its linked scheme records attached."""
    from backend.features.portal_windows import alert_events, load
    try:
        events = alert_events(load(store)[0], today, REMIND_DAYS)
    except Exception:  # noqa: BLE001 - windows never block scheme alerts
        log.exception("portal windows failed")
        return []
    for ev in events:
        ev["_schemes"] = [s for s in (store.get_scheme(x) for x in ev.get("scheme_slugs") or []) if s]
    return [ev for ev in events if ev["_schemes"]]


def window_matches(profile: Dict[str, Any], events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Windows linked to a scheme this subscriber is eligible for (or may be)."""
    out = []
    for ev in events:
        if any(v.verdict in ("eligible", "maybe") for v in evaluate(profile, ev["_schemes"], "en")):
            out.append({k: v for k, v in ev.items() if k != "_schemes"})
    return out[:MAX_ITEMS]


def compose(found: Dict[str, List[Dict[str, Any]]], lang: str = "en") -> str:
    t = TEXT.get(lang, TEXT["en"])
    parts = []
    if found["new"]:
        parts.append(t["new"] + "\n" + "\n".join(f"• {s['name']}: {s.get('source_url') or ''}" for s in found["new"]))
    if found["closing"]:
        parts.append(t["closing"].format(n=REMIND_DAYS) + "\n" + "\n".join(
            f"• {s['name']} ({closing(s).get('closes_on')}): {s.get('source_url') or ''}" for s in found["closing"]))
    if found.get("windows"):
        from backend.features.portal_windows import alert_line
        parts.append("\n".join(alert_line(w, "hi" if lang == "hi" else "en") for w in found["windows"]))
    return "\n\n".join(parts + [t["footer"]]) if parts else ""


def push_configured() -> bool:
    return bool(os.environ.get("VAPID_PRIVATE_KEY") and os.environ.get("VAPID_PUBLIC_KEY"))


def send_push(endpoint: str, title: str, body: str) -> str:
    """'sent' | 'gone' (subscription expired: delete it) | 'failed' | 'off' (no VAPID keys)."""
    if not push_configured():
        return "off"
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        return "off"
    try:
        webpush(subscription_info=json.loads(endpoint), data=json.dumps({"title": title, "body": body[:1500]}),
                vapid_private_key=os.environ["VAPID_PRIVATE_KEY"],
                vapid_claims={"sub": os.environ.get("VAPID_SUBJECT", "mailto:admin@haqdar.invalid")}, ttl=86400)
        return "sent"
    except WebPushException as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        return "gone" if code in (404, 410) else "failed"
    except Exception:  # noqa: BLE001
        return "failed"


def run_alerts(store: Optional[Store] = None, since: Optional[datetime] = None, today: Optional[date] = None,
               push: Callable[[str, str, str], str] = send_push) -> Dict[str, int]:
    """One pass over every subscriber. `since` defaults to 26 hours ago (the nightly job, with slack)."""
    store = store or get_store()
    today = today or date.today()
    now = datetime.now(timezone.utc)
    since = since or now - timedelta(hours=26)
    schemes = store.list_schemes()
    changed = [s for s in schemes if (_when(s.get("updated_at")) or now) >= since and not closing(s).get("closed")]
    remind_on = (today + timedelta(days=REMIND_DAYS)).isoformat()
    closing_soon = [s for s in schemes if closing(s).get("closes_on") == remind_on]
    windows = _window_events(store, today)
    stats = {"subscribers": 0, "sent": 0, "queued": 0, "skipped_today": 0, "nothing_new": 0, "removed": 0,
             "failed": 0, "push_off": 0}
    for sub in store.find_records("alerts", limit=100_000):
        stats["subscribers"] += 1
        last = _when(sub.get("last_sent_at"))
        if last and last.date() >= today:
            stats["skipped_today"] += 1
            continue
        found = matches(sub.get("profile") or {}, changed, closing_soon, sub.get("lang") or "en")
        found["windows"] = window_matches(sub.get("profile") or {}, windows)
        text = compose(found, sub.get("lang") or "en")
        if not text:
            stats["nothing_new"] += 1
            continue
        if sub["channel"] == "push":
            res = push(sub["endpoint"], "Haqdar AI", text)
            if res == "gone":
                store.delete_record("alerts", sub["id"])
                stats["removed"] += 1
                continue
            if res != "sent":
                stats["failed" if res == "failed" else "push_off"] += 1
                continue
            stats["sent"] += 1
        else:
            pending = (sub.get("pending") or [])[-(MAX_PENDING - 1):] + [text]
            store.update_record("alerts", sub["id"], {"pending": pending})
            stats["queued"] += 1
        store.update_record("alerts", sub["id"], {"last_sent_at": now.isoformat()})
    try:
        stats["batches_purged"] = store.purge_records("batches", 30)
    except Exception:  # noqa: BLE001 - housekeeping never blocks alerts
        log.exception("batch purge failed")
    return stats


def whatsapp_command(store: Store, wa_id: str, text: str, profile: Optional[Dict[str, Any]], lang: str) -> Optional[str]:
    """"alerts on" / "alerts off" from a WhatsApp chat. Returns the reply, or None when it isn't a command."""
    low = text.strip().lower()
    if low in ("alerts off", "alert off", "stop alerts"):
        for row in store.find_records("alerts", {"channel": "whatsapp", "endpoint": hash_wa(wa_id)}, limit=5):
            store.delete_record("alerts", row["id"])
        return "Alerts stopped." if lang != "hi" else "अलर्ट बंद कर दिए गए।"
    if low in ("alerts on", "alert on", "alerts", "start alerts"):
        if not profile:
            return ("Tell me about yourself first (state, age, work, income), then send \"alerts on\"."
                    if lang != "hi" else "पहले अपने बारे में बताइए (राज्य, उम्र, काम, आय), फिर \"alerts on\" भेजिए।")
        subscribe(store, "whatsapp", wa_id, profile, lang)
        return ("Done. I'll tell you about new schemes for you and closing dates, at most once a day, when you next "
                "message me." if lang != "hi" else
                "हो गया। आपके लिए नई योजनाओं और अंतिम तारीख़ों की जानकारी, दिन में अधिकतम एक बार, आपके अगले संदेश पर दूँगा।")
    return None


def take_pending(store: Store, wa_id: str) -> List[str]:
    """Alerts waiting for this WhatsApp number; cleared once taken."""
    try:
        rows = store.find_records("alerts", {"channel": "whatsapp", "endpoint": hash_wa(wa_id)}, limit=1)
    except AlertError:
        return []
    if not rows or not rows[0].get("pending"):
        return []
    store.update_record("alerts", rows[0]["id"], {"pending": []})
    return list(rows[0]["pending"])


def main() -> None:
    ap = argparse.ArgumentParser(description="Send scheme alerts (run after ingest.refresh)")
    ap.add_argument("--since-hours", type=float, default=26.0)
    args = ap.parse_args()
    print(run_alerts(since=datetime.now(timezone.utc) - timedelta(hours=args.since_hours)))


if __name__ == "__main__":
    main()
