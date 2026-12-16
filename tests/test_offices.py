"""F10 offices: LGD rows -> office rows, district lookup, haversine sort, endpoint."""
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.features.offices import haversine_km, nearest
from scripts.load_offices import build_rows

SUBS = [{"state_name_english": "Bihar", "district_name_english": "Patna", "subdistrict_name_english": "Phulwari",
         "subdistrict_code": 1},
        {"state_name_english": "Bihar", "district_name_english": "Patna", "subdistrict_name_english": "Danapur",
         "subdistrict_code": 2},
        {"state_name_english": "Rajasthan", "district_name_english": "Jaipur (Gramin)",
         "subdistrict_name_english": "Aandhi", "subdistrict_code": 3}]
BODIES = [{"stateNameEnglish": "Bihar", "localBodyCode": 10, "localBodyNameEnglish": "Phulwari Sharif",
           "localBodyTypeCode": "2", "entityName": "Phulwari"},
          {"stateNameEnglish": "Bihar", "localBodyCode": 10, "localBodyNameEnglish": "Phulwari Sharif",
           "localBodyTypeCode": "2", "entityName": "Phulwari"},                       # duplicate coverage row
          {"stateNameEnglish": "Bihar", "localBodyCode": 11, "localBodyNameEnglish": "Some Gram",
           "localBodyTypeCode": "3", "entityName": "Phulwari"}]                       # village panchayat: skipped


def test_build_rows():
    rows = build_rows(SUBS, BODIES)
    assert len(rows) == 4
    block = next(r for r in rows if r["type"] == "block_office")
    assert block["district"] == "Patna" and block["name"] == "Phulwari Sharif Block Development Office"


def test_nearest_by_district_and_distance(store):
    store.replace_records("offices", build_rows(SUBS, BODIES), source="lgd")
    patna = nearest(store, "Bihar", "patna")
    assert [o["type"] for o in patna] == ["block_office", "tehsil_office", "tehsil_office"]
    assert nearest(store, "Rajasthan", "Jaipur")[0]["district"] == "Jaipur (Gramin)"     # prefix match
    store.add_record("offices", {"name": "CSC Danapur", "type": "csc", "state": "Bihar", "district": "Patna",
                                 "lat": 25.63, "lng": 85.05, "source": "test"})
    store.add_record("offices", {"name": "CSC Far", "type": "csc", "state": "Bihar", "district": "Patna",
                                 "lat": 26.5, "lng": 86.0, "source": "test"})
    near = nearest(store, "Bihar", None, lat=25.61, lng=85.08)
    assert [o["name"] for o in near[:2]] == ["CSC Danapur", "CSC Far"] and near[0]["distance_km"] < 5
    assert "distance_km" not in near[2]                                            # no coordinates: after, by name
    assert 1140 < haversine_km(28.6139, 77.2090, 19.0760, 72.8777) < 1160            # Delhi - Mumbai


def test_offices_endpoint(store):
    store.replace_records("offices", build_rows(SUBS, BODIES), source="lgd")
    c = TestClient(app)
    r = c.get("/offices", params={"state": "bihar", "district": "Patna"})
    assert r.status_code == 200 and len(r.json()) == 3 and "LGD" in r.headers["x-data-source"]
    assert set(r.json()[0]) == {"name", "type", "address", "district", "lat", "lng"}
    assert c.get("/offices", params={"state": "Bihar", "district": "Patna", "type": "tehsil_office"}).json()[0]["type"] == "tehsil_office"
    assert c.get("/offices").status_code == 422
    assert c.get("/offices", params={"lat": 100, "lng": 1}).status_code == 422
    assert c.get("/offices", params={"state": "Bihar", "type": "bank"}).status_code == 422
