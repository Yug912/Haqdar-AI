"""F20 Escalation ladder + RTI application."""
import re
from datetime import date

from fastapi.testclient import TestClient

from backend.features.rti import ladder, rti_letter, rules

CENTRAL = {"slug": "pm-kisan", "name": "PM-KISAN", "ministry": "Ministry of Agriculture and Farmers Welfare",
           "state": None, "source_url": "https://pmkisan.gov.in/"}
STATE = {"slug": "up-widow", "name": "Widow Pension", "ministry": "Department of Women Welfare", "state": "Uttar Pradesh"}
NO_DEPT = {"slug": "x", "name": "Some Scheme", "ministry": None, "state": "Bihar"}


def test_letter_has_department_and_section_6_1():
    out = rti_letter(CENTRAL, "2026-09-01")
    assert "The Public Information Officer," in out["letter"]
    assert "Ministry of Agriculture and Farmers Welfare" in out["letter"]
    assert "Section 6(1)" in out["letter"] and "Right to Information Act, 2005" in out["letter"]
    for ask in ("current status", "daily progress", "names and designations", "time limit"):
        assert ask in out["letter"]
    assert out["fee"]["central"] is True and "rtionline.gov.in" in out["fee"]["text"]
    assert all(u.startswith("https://") for u in out["fee"]["sources"])


def test_state_department_and_missing_department():
    assert "Department of Women Welfare, Uttar Pradesh" in rti_letter(STATE)["letter"]
    assert "[Department running the scheme]" in rti_letter(NO_DEPT)["letter"]
    assert rti_letter(STATE)["fee"]["central"] is False
    allin = dict(CENTRAL, state="ALL")
    assert rti_letter(allin)["fee"]["central"] is True and "Welfare, ALL" not in rti_letter(allin)["letter"]


def test_no_personal_data_filled():
    out = rti_letter(CENTRAL, "2026-09-01", "UP123456789")          # a real-looking number is never echoed
    text = out["letter"]
    assert "UP123456789" not in text
    for ph in ("[Your full name]", "[Your full postal address]", "[application / reference number]", "[Signature]"):
        assert ph in text
    assert not re.search(r"\b\d{12}\b|\b\d{10}\b", text)            # no Aadhaar / phone-like numbers


def test_hindi_letter():
    out = rti_letter(CENTRAL, lang="hi")
    assert "लोक सूचना अधिकारी" in out["letter"] and "धारा 6(1)" in out["letter"] and "[आपका पूरा नाम]" in out["letter"]
    assert "[आवेदन की तारीख़]" in out["letter"]


def test_facts_come_from_rules_file_with_sources():
    r = rules()
    for k, f in r["facts"].items():
        assert f.get("source_url", "").startswith("https://"), k
    assert r["facts"]["reply_days"]["value"] == 30 and r["facts"]["bpl_exempt"]["value"] is True


def test_ladder_dates():
    lad = ladder(CENTRAL, applied_on=date(2026, 9, 1), today=date(2026, 11, 5))
    by = {s["id"]: s for s in lad["steps"]}
    assert [s["id"] for s in lad["steps"]] == ["wait", "follow_up", "cpgrams", "rti", "first_appeal", "second_appeal"]
    assert by["wait"]["available_from"] == "2026-09-01"
    assert by["follow_up"]["available_from"] == "2026-10-01"
    assert by["cpgrams"]["available_from"] == "2026-10-16"
    assert by["rti"]["available_from"] == "2026-10-31"
    # the appeals count from the day the RTI is filed (Section 19(1)), not from the application: not filed yet,
    # so no made-up date, just "30 days after you file your RTI"
    assert by["first_appeal"]["available_from"] is None and by["first_appeal"]["counts_from"] == "rti_filed"
    assert by["first_appeal"]["when_text"] == "30 days after you file your RTI"
    assert by["rti"]["status"] == "now" and by["first_appeal"]["status"] is None
    assert lad["current_step"] == "rti"
    assert by["first_appeal"]["basis"] == "law" and by["follow_up"]["basis"] == "suggested"


def test_appeals_count_from_the_rti_filing_date():
    lad = ladder(CENTRAL, applied_on=date(2026, 9, 1), rti_filed_on=date(2026, 11, 20), today=date(2026, 12, 28))
    by = {s["id"]: s for s in lad["steps"]}
    assert by["rti"]["available_from"] == "2026-11-20"
    assert by["first_appeal"]["available_from"] == "2026-12-20"      # filed 20 Nov + 30 days, not application + 90
    assert by["second_appeal"]["available_from"] == "2027-02-03"
    assert by["first_appeal"]["status"] == "now" and lad["current_step"] == "first_appeal"


def test_ladder_without_date():
    lad = ladder(CENTRAL, lang="hi")
    assert all(s["available_from"] is None and s["status"] is None for s in lad["steps"])
    assert lad["steps"][3]["day"] == 60 and "RTI" in lad["steps"][3]["title"]


def test_endpoints(store):
    slug = store.list_schemes()[0]["slug"]
    c = TestClient(__import__("backend.api.main", fromlist=["app"]).app)
    r = c.post("/rti", json={"slug": slug, "lang": "en"})
    assert r.status_code == 200 and "Section 6(1)" in r.json()["letter"]
    r = c.post("/rti/pdf", json={"slug": slug})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    r = c.get("/escalation", params={"slug": slug, "applied_on": "2026-01-01"})
    assert r.status_code == 200 and r.json()["steps"][0]["available_from"] == "2026-01-01"
    assert c.get("/escalation", params={"slug": slug, "applied_on": "nope"}).status_code == 422
    assert c.post("/rti", json={"slug": "no-such"}).status_code == 404
