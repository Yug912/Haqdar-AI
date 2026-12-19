"""F22 Portal Window Tracker: status around dates, null dates never open, seed fallback, alerts, page-change check."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.features.portal_windows import alert_events, load, status, windows_for
from backend.rag.store import MemoryStore
from ingest.portal_windows import check_rows, content_hash, page_text
from tests.test_journey import jstore  # noqa: F401 - fixture

W = {"key": "w", "portal": "P", "title": "UP Scholarship correction", "state": "Uttar Pradesh", "kind": "correction",
     "opens": "2027-01-10", "closes": "2027-01-25", "scheme_slugs": ["kanya"], "source_url": "https://x.gov.in/"}


@pytest.mark.parametrize("today,expect", [
    (date(2026, 12, 1), "upcoming"),        # 40 days before
    (date(2026, 12, 27), "opens_soon"),     # 14 days before: within the window
    (date(2026, 12, 26), "upcoming"),       # 15 days before
    (date(2027, 1, 10), "open"),            # opening day
    (date(2027, 1, 25), "open"),            # closing day is still open
    (date(2027, 1, 26), "closed"),
])
def test_status_around_dates(today, expect):
    assert status(W, today)["status"] == expect


def test_days_and_closing_soon():
    st = status(W, date(2027, 1, 20))
    assert st["days_left"] == 5 and st["closing_soon"] is True
    assert status(W, date(2027, 1, 11))["closing_soon"] is False
    assert status(W, date(2027, 1, 1))["days_to_open"] == 9


@pytest.mark.parametrize("opens,closes", [(None, None), (None, "2099-01-01"), ("", "")])
def test_null_dates_never_open(opens, closes):
    st = status(W | {"opens": opens, "closes": closes}, date(2027, 1, 15))
    assert st["status"] == "not_announced"


def test_null_open_with_past_close_is_closed():
    assert status(W | {"opens": None, "closes": "2026-01-01"}, date(2027, 1, 15))["status"] == "closed"


def test_open_without_closing_date():
    st = status(W | {"closes": None}, date(2027, 1, 15))
    assert st["status"] == "open" and st["days_left"] is None


def test_seed_file_has_official_sources_and_honest_nulls():
    rows, source = load(None)
    assert source == "seed" and len(rows) >= 8
    for r in rows:
        assert r["source_url"].startswith("https://") and r["kind"] in ("registration", "correction", "renewal", "ekyc")
        if r["opens"]:
            assert r["last_checked"] and r["notes"], r["key"]      # a dated row must quote its notice
    assert any(r["opens"] is None for r in rows)


def test_windows_for_state_filter_order_and_messages():
    out = windows_for(None, "Uttar Pradesh", date(2026, 12, 19))
    states = {w["state"] for w in out["windows"]}
    assert states <= {"ALL", "Uttar Pradesh"}
    order = [w["status"] for w in out["windows"]]
    assert order == sorted(order, key=["open", "opens_soon", "upcoming", "not_announced", "closed"].index)
    csss = next(w for w in out["windows"] if w["key"] == "nsp-csss-fresh-2026")
    assert csss["status"] == "open" and csss["days_left"] == 12 and "closes 2026-12-31" in csss["message"]
    assert all(w["status"] != "open" for w in out["windows"] if not w.get("opens"))
    hi = windows_for(None, "Uttar Pradesh", date(2026, 12, 19), lang="hi")
    assert any("अभी खुला है" in w["message"] for w in hi["windows"])


def test_db_rows_used_when_present():
    st = MemoryStore()
    st.add_record("portal_windows", {k: W[k] for k in W} | {"stale": False})
    rows, source = load(st)
    assert source == "db" and rows[0]["key"] == "w"


def test_alert_events():
    assert alert_events([W], date(2027, 1, 10))[0]["event"] == "open"
    assert alert_events([W], date(2027, 1, 22), 3)[0]["event"] == "closing"
    assert alert_events([W], date(2027, 1, 15)) == []
    assert alert_events([W | {"opens": None}], date(2027, 1, 10)) == []
    assert alert_events([W | {"scheme_slugs": []}], date(2027, 1, 10)) == []


def test_alerts_job_notifies_eligible_subscribers(jstore):
    from backend.features.alerts import run_alerts
    jstore.add_record("portal_windows", dict(W) | {"stale": False})
    jstore.add_record("alerts", {"channel": "push", "endpoint": '{"endpoint": "https://push.example/1"}',
                                 "profile": {"state": "Uttar Pradesh", "age": 8, "gender": "female"}, "lang": "en"})
    jstore.add_record("alerts", {"channel": "push", "endpoint": '{"endpoint": "https://push.example/2"}',
                                 "profile": {"state": "Uttar Pradesh", "age": 70, "gender": "male"}, "lang": "en"})
    sent = []
    from datetime import datetime, timezone
    run_alerts(jstore, since=datetime(2100, 1, 1, tzinfo=timezone.utc), today=date(2027, 1, 10),
               push=lambda ep, title, body: sent.append((ep, body)) or "sent")
    assert len(sent) == 1 and "/1" in sent[0][0] and "UP Scholarship correction is open now" in sent[0][1]


def test_page_hash_ignores_scripts_and_clocks():
    a = "<html><script>var t=1</script><p>Last date 31-12-2026</p> 10:45:01</html>"
    b = "<html><script>var t=2</script><p>Last date   31-12-2026</p> 11:02:59</html>"
    assert page_text(a) == "Last date 31-12-2026" and content_hash(a) == content_hash(b)
    assert content_hash(a) != content_hash("<p>Last date 15-01-2027</p>")


def test_check_rows_marks_changed_pages_stale():
    rows = [dict(W, key="a", content_hash=None), dict(W, key="b", content_hash=content_hash("<p>old</p>")),
            dict(W, key="c", source_url="https://down.gov.in/")]
    pages = {"https://x.gov.in/": "<p>new notice</p>", "https://down.gov.in/": None}
    res = {r["key"]: r["result"] for r in check_rows(rows, pages.get)}
    assert res == {"a": "first", "b": "changed", "c": "unreachable"}
    assert rows[1]["stale"] is True and not rows[0].get("stale")
    again = check_rows([dict(rows[1], stale=False)], pages.get)
    assert again[0]["result"] == "same"


def test_endpoint():
    from backend.api.main import app
    r = TestClient(app).get("/portal-windows", params={"state": "Uttar Pradesh"})
    assert r.status_code == 200 and r.json()["windows"]
    r = TestClient(app).get("/portal-windows", params={"slugs": "pm-kisan"})
    assert [w["key"] for w in r.json()["windows"]] == ["pmkisan-ekyc"]
