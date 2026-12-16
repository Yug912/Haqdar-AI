"""F11 saved batches: results, totals per group, PDF, 30-day expiry, no names."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.api.main import app

ROWS = [{"ref": "1", "group": "Ward 3", "profile": {"state": "Uttar Pradesh", "gender": "female", "age": 60, "bpl": True}},
        {"ref": "2", "group": "Ward 3", "profile": {"occupation": "farmer", "age": 50}},
        {"ref": "3", "group": "Ward 9", "profile": {"gender": "male", "age": 30}}]


def test_create_get_totals(store):
    store.set_benefit_amount("ignwps", 3600)
    c = TestClient(app)
    r = c.post("/batches", json={"rows": ROWS, "label": "Camp 14 Dec"})
    assert r.status_code == 200
    bid, totals = r.json()["id"], r.json()["totals"]
    assert totals["beneficiaries"] == 3 and set(totals["by_group"]) == {"Ward 3", "Ward 9"}
    assert totals["by_group"]["Ward 3"]["beneficiaries"] == 2
    assert totals["eligible_total"] == sum(g["eligible_total"] for g in totals["by_group"].values())
    b = c.get(f"/batches/{bid}").json()
    assert b["label"] == "Camp 14 Dec" and [x["ref"] for x in b["results"]] == ["1", "2", "3"]
    widow = b["results"][0]
    assert "ignwps" in {s["slug"] for s in widow["eligible"]} and widow["eligible"][0]["source_url"]
    assert c.get("/batches/00000000-0000-0000-0000-000000000000").status_code == 404


def test_rows_keep_ref_only(store):
    c = TestClient(app)
    bid = c.post("/batches", json={"rows": [{"ref": "7", "name": "Sita Devi", "phone": "9876543210",
                                             "profile": {"age": 40, "aadhaar": "1234 5678 9012"}}]}).json()["id"]
    saved = store.get_record("batches", bid)
    text = str(saved)
    assert "Sita" not in text and "9876543210" not in text and "1234 5678" not in text


def test_pdf_one_page_per_beneficiary(store):
    from pypdf import PdfReader
    import io
    c = TestClient(app)
    bid = c.post("/batches", json={"rows": ROWS, "label": "Camp – ₹ test"}).json()["id"]
    r = c.get(f"/batches/{bid}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    pages = PdfReader(io.BytesIO(r.content)).pages
    assert len(pages) == 3
    first = pages[0].extract_text()
    assert "Beneficiary 1" in first and "Indira Gandhi National Widow Pension" in first and "myscheme.gov.in" in first


def test_batches_expire_after_30_days(store):
    c = TestClient(app)
    bid = c.post("/batches", json={"rows": ROWS[:1]}).json()["id"]
    old = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
    store.records["batches"][bid]["created_at"] = old
    assert c.get(f"/batches/{bid}").status_code == 404 and store.get_record("batches", bid) is None
    bid2 = c.post("/batches", json={"rows": ROWS[:1]}).json()["id"]
    store.records["batches"][bid2]["created_at"] = old
    assert store.purge_records("batches", 30) == 1
