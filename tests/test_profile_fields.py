"""F4: the six new optional profile fields are accepted everywhere a profile is."""
from fastapi.testclient import TestClient

from backend.api.main import app

NEW = {"education": "graduate", "pregnant": True, "children": 2, "girl_children": 1, "ration_card": "PHH",
       "ex_serviceman": False}


def test_eligibility_accepts_new_fields(store):
    r = TestClient(app).post("/eligibility", json={"profile": {"state": "Uttar Pradesh", "gender": "female", **NEW}})
    assert r.status_code == 200
    assert {k: r.json()["profile"][k] for k in NEW} == NEW


def test_household_and_batch_accept_new_fields(store):
    c = TestClient(app)
    r = c.post("/household", json={"shared": {"state": "Bihar", "ration_card": "AAY"},
                                   "members": [{"label": "Mother", "gender": "female", "age": 30, **NEW}]})
    member = r.json()["members"][0]["profile"]
    assert r.status_code == 200 and member["education"] == "graduate" and member["ration_card"] == "AAY"   # shared wins
    r = c.post("/eligibility/batch", json={"profiles": [{"ref": "7", "age": 50, "ex_serviceman": True}]})
    assert r.status_code == 200 and r.json()["results"][0]["profile"]["ex_serviceman"] is True


def test_new_fields_are_validated(store):
    c = TestClient(app)
    for bad in ({"education": "phd"}, {"ration_card": "BPL"}, {"children": -1}, {"children": 1, "girl_children": 2}):
        assert c.post("/eligibility", json={"profile": bad}).status_code == 422, bad
    # unknown keys (names, phone numbers) are still dropped, not stored
    r = c.post("/eligibility", json={"profile": {"age": 30, "name": "X", "phone": "9999999999"}})
    assert r.status_code == 200 and set(r.json()["profile"]) == {"age"}
