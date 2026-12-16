"""F12 feedback: stored with eligibility fields only; personal numbers scrubbed; counted per scheme."""
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.features.feedback import by_scheme, counts, scrub


def test_feedback_is_stored_without_personal_data(store):
    c = TestClient(app)
    r = c.post("/feedback", json={"slug": "pm-kisan", "verdict_shown": "eligible",
                                  "reason": "Office said no. Call me on +91 98765 43210, Aadhaar 1234 5678 9012, "
                                            "mail sita@example.com. Land is 2 acres, income 80000.",
                                  "profile": {"state": "Bihar", "age": 45, "name": "Sita", "phone": "9876543210"}})
    assert r.status_code == 200
    row = store.get_record("feedback", r.json()["id"])
    assert row["profile"] == {"state": "Bihar", "age": 45}
    assert "98765" not in row["reason"] and "1234" not in row["reason"] and "sita@" not in row["reason"]
    assert "2 acres, income 80000" in row["reason"]                     # short numbers are kept
    assert c.post("/feedback", json={"slug": "nope", "verdict_shown": "no"}).status_code == 404
    assert c.post("/feedback", json={"slug": "pm-kisan", "verdict_shown": "great"}).status_code == 422


def test_counts_and_grouping(store):
    c = TestClient(app)
    for slug, v in (("pm-kisan", "eligible"), ("pm-kisan", "no"), ("pmuy", "maybe")):
        c.post("/feedback", json={"slug": slug, "verdict_shown": v, "reason": "x"})
    assert counts(store) == {"pm-kisan": 2, "pmuy": 1}
    top = by_scheme(store)[0]
    assert top["slug"] == "pm-kisan" and top["verdicts"] == {"eligible": 1, "no": 1} and len(top["latest"]) == 2
    assert scrub("ration card no 123456789012") == "ration card no [removed]"
