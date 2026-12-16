"""F8: deadline on the scheme page, .ics reminder, and the 3-day alert."""
from datetime import date

from fastapi.testclient import TestClient

from backend.api.main import app
from backend.features.deadlines import reminder_ics

TODAY = date(2026, 12, 15)


def test_deadline_on_scheme_detail(store):
    c = TestClient(app)
    assert c.get("/schemes/ksy").json()["deadline"] is None
    store.update_meta("ksy", {"tags": {"closeDate": ["2027-03-31"]}})
    body = c.get("/schemes/ksy").json()
    assert body["deadline"] == "2027-03-31" and body["closed"] is False


def test_ics_event(store):
    s = {"slug": "ksy", "name": "Kanya Sumangala Yojana, UP; girls", "source_url": "https://www.myscheme.gov.in/schemes/ksy",
         "tags": {"closeDate": ["2027-03-31"]}}
    ics = reminder_ics(s, 3, today=TODAY)
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert "DTSTART;VALUE=DATE:20270328" in ics and "DTEND;VALUE=DATE:20270329" in ics
    assert "Kanya Sumangala Yojana\\, UP\\; girls" in ics and "URL:https://www.myscheme.gov.in/schemes/ksy" in ics
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
    hi = reminder_ics(s, 3, today=TODAY, lang="hi")
    assert "आवेदन करें" in hi.replace("\r\n ", "")
    # deadline closer than N days: reminder today; past deadline or none: no file
    assert "DTSTART;VALUE=DATE:20270330" in reminder_ics(s, 3, today=date(2027, 3, 30))
    assert reminder_ics(s, 3, today=date(2027, 4, 1)) is None and reminder_ics({"slug": "x", "name": "x"}) is None


def test_ics_endpoint(store):
    c = TestClient(app)
    assert c.get("/schemes/ksy/reminder.ics").status_code == 404           # no deadline published
    store.update_meta("ksy", {"tags": {"closeDate": ["2099-01-10"]}})
    r = c.get("/schemes/ksy/reminder.ics?days_before=7")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    assert "DTSTART;VALUE=DATE:20990103" in r.text and "attachment" in r.headers["content-disposition"]
    assert c.get("/schemes/nope/reminder.ics").status_code == 404
