"""F26 Unclaimed Benefits Dashboard: k-anonymity, pooling, applied / missing documents, no individual rows, PDF."""
from fastapi.testclient import TestClient

from backend.features import batches
from backend.features.dashboard import aggregate, dashboard, report_pdf
from tests.test_journey import jstore  # noqa: F401 - fixture

WIDOW = {"state": "Uttar Pradesh", "age": 45, "gender": "female", "marital_status": "widowed", "bpl": True,
         "annual_income": 50000, "occupation": "labourer"}


def _row(group, applied=(), docs=(), ref="1"):
    return {"ref": ref, "group": group, "profile": WIDOW, "applied": list(applied), "documents": list(docs)}


def _results(rows, store):
    return batches.get(store, batches.create(store, rows)["id"])["results"]


def test_small_groups_hidden_or_pooled(jstore):
    rows = [_row("Rampur", ref=str(i)) for i in range(12)] + [_row("Sitapur", ref=f"s{i}") for i in range(4)] \
        + [_row("Hamirpur", ref=f"h{i}") for i in range(3)]
    out = aggregate(_results(rows, jstore), jstore)
    names = [g["group"] for g in out["groups"]]
    assert "Rampur" in names and "Sitapur" not in names and "Hamirpur" not in names
    assert out["suppressed"] == {"groups": 2, "people": 7}          # 7 < 10: not even pooled
    rows += [_row("Kanpur", ref=f"k{i}") for i in range(5)]
    out = aggregate(_results(rows, jstore), jstore)
    assert "Other groups (combined)" in [g["group"] for g in out["groups"]] and out["suppressed"]["people"] == 0
    assert all(g["people"] >= 10 for g in out["groups"])


def test_whole_dashboard_hidden_below_k(jstore):
    out = aggregate(_results([_row("A", ref=str(i)) for i in range(9)], jstore), jstore)
    assert out["groups"] == [] and out["overall"] is None and out["suppressed"]["people"] == 9


def test_applied_and_missing_documents(jstore):
    res = _results([_row("V", ref=str(i)) for i in range(10)], jstore)
    base = aggregate(res, jstore)["groups"][0]
    assert base["eligible_not_applied"] == 10 and base["unclaimed_per_year"] > 0
    slugs = [s["slug"] for s in res[0]["eligible"]]
    applied = _results([_row("V", applied=slugs, ref=str(i)) for i in range(10)], jstore)
    g = aggregate(applied, jstore)["groups"][0]
    assert g["eligible_not_applied"] == 0 and g["unclaimed_per_year"] < base["unclaimed_per_year"]
    assert g["top_schemes"] == []


def test_no_individual_rows_in_output(jstore):
    res = _results([_row("V", ref=f"R-{i}") for i in range(10)], jstore)
    text = repr(aggregate(res, jstore))
    assert "R-0" not in text and "'ref'" not in text and "profile" not in text


def test_dashboard_endpoint_and_pdf(jstore):
    from backend.api.main import app
    c = TestClient(app)
    rows = [{"ref": str(i), "group": "Rampur", "profile": WIDOW, "documents": ["aadhaar", "आय प्रमाण पत्र"]} for i in range(10)]
    bid = c.post("/batches", json={"rows": rows, "label": "Camp"}).json()["id"]
    d = c.post("/batches/dashboard", json={"ids": [bid, "missing-id"]}).json()
    assert d["batches"] == 1 and d["groups"][0]["group"] == "Rampur" and d["groups"][0]["documents_known_for"] == 10
    assert all(m["doc_id"] != "income_certificate" for m in d["groups"][0]["top_missing_documents"])
    pdf = c.post("/batches/dashboard/pdf", json={"ids": [bid]})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert report_pdf(dashboard(jstore, [bid])).startswith(b"%PDF")
