"""F13 admin review: token, queue, approve / edit / reject."""
from fastapi.testclient import TestClient

from backend.api.main import app

H = {"X-Admin-Token": "test-admin"}


def test_needs_admin_token(store):
    c = TestClient(app)
    assert c.get("/admin/review").status_code == 401
    assert c.get("/admin/review", headers={"X-Admin-Token": "wrong"}).status_code == 401
    assert c.post("/admin/review/pmuy", json={"action": "approve"}).status_code == 401


def test_queue(store):
    store.set_criteria("pmuy", {**store.get_scheme("pmuy")["criteria"], "_extracted_by": "manual-draft"})
    store.set_verification("ksy", "stale")
    c = TestClient(app)
    c.post("/feedback", json={"slug": "ksy", "verdict_shown": "eligible", "reason": "income limit changed"})
    q = c.get("/admin/review", headers=H).json()
    assert [d["slug"] for d in q["drafts"]] == ["pmuy"]
    assert [d["slug"] for d in q["changed_since_verification"]] == ["ksy"]
    assert q["changed_since_verification"][0]["feedback"] == 1 and q["feedback"][0]["slug"] == "ksy"
    assert q["counts"] == {"drafts": 1, "changed_since_verification": 1, "schemes_with_feedback": 1, "verified": 0}


def test_approve_edit_reject(store):
    c = TestClient(app)
    r = c.post("/admin/review/pmuy", json={"action": "approve"}, headers=H).json()
    assert r["verification"] == "verified" and store.get_scheme("pmuy")["criteria"]["_review"] == "approved"
    new = {"states": ["ALL"], "gender": "female", "age": {"min": 18}, "_extracted_by": "sneaky"}
    r = c.post("/admin/review/ksy", json={"action": "edit", "criteria": new}, headers=H).json()
    saved = store.get_scheme("ksy")
    assert saved["verification"] == "verified" and saved["criteria"]["_extracted_by"] == "admin-edit"
    assert saved["criteria"]["gender"] == "female"
    store.update_meta("pm-kisan", {"tags": {"gender": ["Male", "Female"]}})
    r = c.post("/admin/review/pm-kisan", json={"action": "reject"}, headers=H).json()
    crit = store.get_scheme("pm-kisan")["criteria"]
    assert r["verification"] == "auto" and crit["_review"] == "rejected" and not crit.get("occupation")
    assert c.post("/admin/review/ksy", json={"action": "edit"}, headers=H).status_code == 422
    assert c.post("/admin/review/nope", json={"action": "approve"}, headers=H).status_code == 404
    assert c.post("/admin/review/ksy", json={"action": "delete"}, headers=H).status_code == 422
