"""Phase 1: Document Unlock Map (F16), Benefit Stacking Optimizer (F17), Haqdar Plan (F15), Forecast (F18)."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.features.doc_unlock import unlock
from backend.features.forecast import event_diff, forecast
from backend.features.journey import candidates
from backend.features.plan import make_plan, plan_ics, plan_pdf
from backend.features.stacking import stack
from backend.rag.store import MemoryStore, set_store
from backend.rules.conflicts import conflict_edges, find_conflicts
from backend.rules.documents import canonical, is_noise, needed, normalise, normalise_all
from backend.rules.optimizer import EXACT_LIMIT, optimise

UP = "Uttar Pradesh"
CASH = {"benefitTypes": ["Cash"]}


def _s(slug, name, criteria, amount=None, docs=(), deadline=None, online=True, url=True, conflicts=None, **kw):
    tags = dict(CASH, applicationMode=["Online"] if online else ["Offline"])
    if deadline:
        tags["closeDate"] = [deadline]
    crit = {"states": [UP], **criteria}
    if conflicts:
        crit["_conflicts"] = {"by": "regex", "items": conflicts}
    return {"slug": slug, "name": name, "state": UP, "criteria": crit, "benefit_amount": amount,
            "documents_required": list(docs), "tags": tags,
            "source_url": f"https://www.myscheme.gov.in/schemes/{slug}" if url else None, **kw}


PENSION_RULE = {"type": "category", "value": "pension",
                "evidence": "The applicant should not be receiving pension from any other scheme."}
SCHEMES = [
    _s("widow-pension", "Widow Pension Scheme", {"gender": "female", "marital_status": ["widowed"], "bpl": True},
       12000, ["Aadhaar Card", "Income Certificate", "Death certificate of husband", "Bank passbook"],
       deadline="2030-01-31", conflicts=[PENSION_RULE], category="pension"),
    _s("destitute-pension", "Destitute Women Pension", {"gender": "female", "bpl": True},
       6000, ["Aadhaar Card", "Bank passbook"], conflicts=[PENSION_RULE], category="pension"),
    _s("sewing-machine", "Free Sewing Machine Scheme", {"gender": "female", "annual_income": {"max": 100000}},
       5000, ["Aadhaar Card", "Income certificate", "Caste certificate"], deadline="2029-12-31", online=False),
    _s("ration-subsidy", "Ration Subsidy", {"bpl": True, "annual_income": {"max": 100000}}, 3000, ["Ration card"]),
    _s("no-link", "Scheme Without A Link", {"gender": "female", "bpl": True}, 2000, ["Aadhaar"], url=False),
    _s("youth-skill", "Youth Skill Stipend", {"age": {"max": 46}, "gender": "female"}, 4000, ["Aadhaar"]),
    _s("vridha-pension", "Vridha Pension", {"age": {"min": 47}, "bpl": True}, 9000, ["Aadhaar"], category="pension"),
    _s("kanya", "Kanya Vidya Dhan", {"gender": "female", "age": {"max": 10}, "bpl": True}, 15000,
       ["Birth certificate"]),
]
PROFILE = {"state": UP, "age": 45, "gender": "female", "marital_status": "widowed", "bpl": True,
           "annual_income": 50000, "occupation": "labourer"}


@pytest.fixture()
def jstore():
    st = MemoryStore()
    for s in SCHEMES:
        st.upsert_scheme(dict(s))
    set_store(st)
    yield st
    set_store(None)


# ------------------------------------------------------------------ F16 documents
@pytest.mark.parametrize("raw,doc", [
    ("आय प्रमाण पत्र", "income_certificate"), ("Income certificate of your family", "income_certificate"),
    ("aay praman patra", "income_certificate"), ("जाति प्रमाण पत्र", "caste_certificate"),
    ("khatauni ki nakal", "land_record"), ("Death certificate of husband", "death_certificate_spouse"),
    ("Proof of age i.e. birth certificate", "birth_certificate"), ("adhar crd", "aadhaar"),
    ("मनरेगा जॉब कार्ड", "job_card"), ("UDID card", "disability_certificate"), ("e-Shram card", "labour_card"),
    ("Copy of bank passbook for account number, branch name and IFSC code", "bank_passbook"),
])
def test_alias_normalisation(raw, doc):
    assert normalise(raw) == doc


def test_combined_strings_and_noise():
    assert normalise_all("1) Aadhaar number2) land documents3) bank details4) photographs") == \
        ["aadhaar", "land_record", "bank_passbook", "photo"]
    assert is_noise("Note 1") and is_noise("Any other document, as required") and not is_noise("Aadhaar")
    assert normalise("Note 1") is None


def test_generic_proof_satisfied_by_specific_document():
    assert needed(["identity_proof", "address_proof", "photo"], ["aadhaar"]) == []
    assert needed(["income_certificate"], ["aadhaar"]) == ["income_certificate"]


def test_unlock_ranks_documents_by_rupees(jstore):
    out = unlock(jstore, PROFILE, ["aadhaar"], "en")
    ids = [r["doc_id"] for r in out["missing"]]
    rupees = [r["rupees_unlocked"] for r in out["missing"]]
    assert rupees == sorted(rupees, reverse=True)
    inc = next(r for r in out["missing"] if r["doc_id"] == "income_certificate")
    assert inc["schemes_unlocked"] == 2 and inc["rupees_unlocked"] == 17000       # widow 12k + sewing 5k
    assert inc["where_to_get"]["source_url"].startswith("https://")
    assert "bank_passbook" in ids and "photo" not in ids


def test_unlock_with_every_document_is_empty(jstore):
    every = ["aadhaar", "income_certificate", "caste_certificate", "death_certificate_spouse", "bank_passbook",
             "ration_card", "birth_certificate"]
    out = unlock(jstore, PROFILE, every, "en")
    assert out["missing"] == [] and out["summary"]["documents_missing"] == 0


def test_unlock_accepts_free_text_and_hindi_labels(jstore):
    out = unlock(jstore, PROFILE, ["आय प्रमाण पत्र", "aadhaar"], "hi")
    assert "income_certificate" in out["have"]
    assert all(r["doc_id"] != "income_certificate" for r in out["missing"])
    assert any("पासबुक" in r["label"] for r in out["missing"])


# ------------------------------------------------------------------ F17 conflicts + optimizer
def test_regex_finds_conflicts_with_evidence():
    found = find_conflicts("Exclusions: The applicant should not be receiving pension from any other scheme of the "
                           "state.A scholarship holder under this scheme cannot hold any other scholarship or stipend.")
    assert {(c["type"], c["value"]) for c in found} == {("category", "pension"), ("category", "scholarship")}
    assert all(c["evidence"] for c in found)
    assert find_conflicts("किसी अन्य पेंशन योजना का लाभ न ले रहा हो।")[0]["value"] == "pension"
    assert find_conflicts("Applicant must be a resident of Uttar Pradesh.") == []


def _items(*pairs):
    return [{"slug": s, "name": s.upper(), "value": v, "verdict": "eligible"} for s, v in pairs]


def test_optimizer_picks_the_heavier_side():
    res = optimise(_items(("a", 12000), ("b", 6000), ("c", 3000)), {("a", "b"): {"evidence": "no other pension"}})
    assert set(res["best_set"]) == {"a", "c"} and res["total"] == 15000
    assert res["conflicts"][0]["drop"] == "b" and res["conflicts"][0]["gain"] == 6000


def test_optimizer_beats_greedy_on_a_path():
    # a-b-c path: greedy takes b (10) alone; the best is a + c (16)
    edges = {("a", "b"): {"evidence": "x"}, ("b", "c"): {"evidence": "y"}}
    res = optimise(_items(("a", 8), ("b", 10), ("c", 8)), edges)
    assert set(res["best_set"]) == {"a", "c"} and res["method"] == "exact"


def test_optimizer_triangle_and_isolated():
    edges = {("a", "b"): {"evidence": "e"}, ("b", "c"): {"evidence": "e"}, ("a", "c"): {"evidence": "e"}}
    res = optimise(_items(("a", 5), ("b", 7), ("c", 6), ("d", 1)), edges)
    assert set(res["best_set"]) == {"b", "d"}
    assert all(c["evidence"] for c in res["conflicts"]) and len(res["conflicts"]) == 2


def test_optimizer_no_conflicts_keeps_everything():
    res = optimise(_items(("a", 1), ("b", 2)), {})
    assert set(res["best_set"]) == {"a", "b"} and res["conflicts"] == [] and res["method"] == "none"


def test_optimizer_greedy_beyond_the_exact_limit():
    n = EXACT_LIMIT + 5
    items = _items(*[(f"s{i}", i + 1) for i in range(n)])
    edges = {(f"s{i}", f"s{i + 1}"): {"evidence": "e"} for i in range(n - 1)}
    res = optimise(items, edges)
    assert res["method"] == "greedy"
    chosen = set(res["best_set"])
    assert not any((a in chosen and b in chosen) for a, b in edges)


def test_stacking_message_and_evidence(jstore):
    res = stack(candidates(jstore, PROFILE), "en")
    assert "destitute-pension" in res["dropped"] and "widow-pension" in res["best_set"]
    c = next(c for c in res["conflicts"] if c["drop"] == "destitute-pension")
    assert c["evidence"] and "₹6,000 more per year" in c["message"]


# ------------------------------------------------------------------ F15 plan
START = date(2026, 12, 21)


def test_plan_orders_documents_first_then_deadlines(jstore):
    p = make_plan(jstore, PROFILE, ["aadhaar"], "en", start=START)
    kinds = [s["kind"] for s in p["steps"]]
    first_apply = kinds.index("apply")
    assert all(k == "get_document" for k in kinds[:first_apply])
    assert p["steps"][0]["week"] == 1
    # documents in the order of the best scheme they unlock (applications follow the plan's ranking)
    docs = [s for s in p["steps"] if s["kind"] == "get_document"]
    apps = [s for s in p["steps"] if s["kind"] == "apply"]
    rank_of = {s["slug"]: i for i, s in enumerate(sorted(apps, key=lambda a: (a["week"], p["steps"].index(a))))}
    firsts = [min((rank_of.get(x, 99) for x in d["schemes"]), default=99) for d in docs]
    assert firsts == sorted(firsts)
    # a deadline within 45 days goes first in its week
    for wk in p["weeks"]:
        wapps = [s for s in wk["steps"] if s["kind"] == "apply"]
        soon = [bool(s["deadline"]) and (date.fromisoformat(s["deadline"]) - START).days <= 45 for s in wapps]
        assert soon == sorted(soon, reverse=True)
    # an application never comes before the documents it needs
    week_of = {s["doc_id"]: s["week"] for s in docs}
    for s in p["steps"]:
        if s["kind"] == "apply":
            assert all(week_of[d] < s["week"] for d in s["needs"])


def test_plan_never_suggests_clashing_schemes_or_unlinked_ones(jstore):
    p = make_plan(jstore, PROFILE, ["aadhaar"], "en", start=START)
    slugs = {s.get("slug") for s in p["steps"]}
    assert "widow-pension" in slugs and "destitute-pension" not in slugs
    assert "no-link" not in slugs and {"slug": "no-link", "name": "Scheme Without A Link", "reason": "no_official_link"} in p["skipped"]
    assert all(s["source_url"] and s["source_url"].startswith("https://") for s in p["steps"])


def test_plan_with_all_documents_has_no_get_document_steps(jstore):
    every = ["aadhaar", "income_certificate", "caste_certificate", "death_certificate_spouse", "bank_passbook",
             "ration_card", "birth_certificate"]
    p = make_plan(jstore, PROFILE, every, "en", start=START)
    assert p["steps"] and all(s["kind"] == "apply" for s in p["steps"])
    assert p["summary"]["documents"] == 0


def test_plan_in_hindi(jstore):
    p = make_plan(jstore, PROFILE, ["aadhaar"], "hi", start=START)
    assert any("बनवाएँ" in s["title"] for s in p["steps"] if s["kind"] == "get_document")
    assert any(s["title"].startswith("आवेदन करें") for s in p["steps"] if s["kind"] == "apply")


def test_plan_summary_ics_and_pdf(jstore):
    p = make_plan(jstore, PROFILE, ["aadhaar"], "en", start=START)
    sm = p["summary"]
    assert sm["steps"] == len(p["steps"]) and 1 <= sm["weeks"] <= 5
    assert sm["total_per_year"] == sum(s["rupees"] for s in p["steps"] if s["kind"] == "apply")
    ics = plan_ics(p)
    assert ics.count("BEGIN:VEVENT") == 2 and "sewing-machine" in ics
    pdf = plan_pdf(p)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500


def test_plan_endpoints(jstore):
    from backend.api.main import app
    c = TestClient(app)
    body = {"profile": PROFILE, "have_documents": ["aadhaar"], "lang": "en", "start": "2026-12-21"}
    r = c.post("/plan", json=body)
    assert r.status_code == 200 and r.json()["steps"]
    assert c.post("/plan/pdf", json=body).headers["content-type"] == "application/pdf"
    assert c.post("/plan/ics", json=body).headers["content-type"].startswith("text/calendar")
    u = c.post("/documents/unlock", json=body).json()
    assert u["missing"][0]["rupees_unlocked"] >= u["missing"][-1]["rupees_unlocked"]
    assert c.post("/stacking", json={"profile": PROFILE}).json()["dropped"] == ["destitute-pension"]
    assert any(d["id"] == "income_certificate" for d in c.get("/documents/types").json()["documents"])


# ------------------------------------------------------------------ F18 forecast
def test_age_cutoffs_cross_both_ways(jstore):
    out = forecast(jstore, PROFILE, years=5, today=date(2026, 12, 19))
    by = {(c["slug"], c["change"]): c for c in out["changes"]}
    assert by[("vridha-pension", "opens")]["in_years"] == 2 and by[("vridha-pension", "opens")]["at_age"] == 47
    assert by[("youth-skill", "closes")]["in_years"] == 2 and by[("youth-skill", "closes")]["year"] == 2028
    assert ("widow-pension", "closes") not in by


def test_child_age_is_forecast_too(jstore):
    out = forecast(jstore, PROFILE, members=[{"label": "Daughter", "age": 8, "gender": "female"}], years=5)
    kanya = [c for c in out["changes"] if c["slug"] == "kanya"]
    assert kanya and kanya[0]["who"] == "Daughter" and kanya[0]["change"] == "closes" and kanya[0]["at_age"] == 11


def test_life_event_that_changes_nothing_is_empty(jstore):
    p = dict(PROFILE, occupation="unemployed")
    d = event_diff("job_loss", p, jstore.list_schemes(), "en")
    assert d["opens"] == [] and d["closes"] == [] and not d["changed"]


def test_life_event_spouse_death_and_baby(jstore):
    married = dict(PROFILE, marital_status="married")
    d = event_diff("spouse_death", married, jstore.list_schemes(), "en")
    assert "widow-pension" in [i["slug"] for i in d["opens"]]
    b = event_diff("baby_born", PROFILE, jstore.list_schemes(), "en")
    assert any(i["slug"] == "kanya" for g in b["for_child"] for i in g["opens"])


def test_forecast_endpoint(jstore):
    from backend.api.main import app
    r = TestClient(app).post("/forecast", json={"profile": PROFILE, "years": 3, "event": "turning_60"})
    assert r.status_code == 200
    assert r.json()["timeline"] and r.json()["event"]["event"] == "turning_60"


def test_canonical_is_ordered_and_unique():
    assert canonical(["Aadhaar Card", "aadhar number", "Income certificate"]) == ["aadhaar", "income_certificate"]


def test_conflict_edges_need_both_schemes_present():
    a = {"slug": "a", "name": "A Pension", "criteria": {"_conflicts": {"items": [PENSION_RULE]}}}
    b = {"slug": "b", "name": "B Scholarship", "criteria": {}}
    assert conflict_edges([a, b]) == {}
    c = {"slug": "c", "name": "C Pension", "criteria": {}}
    assert ("a", "c") in conflict_edges([a, b, c])
