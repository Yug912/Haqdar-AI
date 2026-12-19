"""F19 Rejection Decoder: real-looking SMS / portal statuses in English, Hindi and Hinglish -> the right reason."""
import pytest
from fastapi.testclient import TestClient

from backend.features.rejection import can_reapply, decode, match

FIXTURES = [
    ("Application rejected - Reason: 04 Income cert invalid", "income_certificate"),
    ("Your application UP/SCH/2026/1234 has been rejected. Remarks: Income certificate expired.", "income_certificate"),
    ("आपका आवेदन निरस्त कर दिया गया है। कारण: आय प्रमाण पत्र मान्य नहीं", "income_certificate"),
    ("aapka form reject ho gaya, aay praman patra galat hai", "income_certificate"),
    ("PFMS: Payment failed. Reason: Aadhaar not seeded with bank account (NPCI mapper inactive)", "aadhaar_seeding"),
    ("भुगतान असफल: खाता आधार से लिंक नहीं है", "aadhaar_seeding"),
    ("Rejected: Invalid IFSC code / account number", "bank_details"),
    ("Status: Rejected. Name mismatch between Aadhaar and bank record", "name_mismatch"),
    ("आवेदन अस्वीकृत: आधार और बैंक में नाम मेल नहीं खाता", "name_mismatch"),
    ("PM-KISAN: eKYC pending. Complete e-KYC to receive the next instalment", "ekyc"),
    ("Rejected at tehsil level - land record (khatauni) not matching", "land_record"),
    ("Application rejected: caste certificate not verified", "caste_certificate"),
    ("Aapka aavedan reject: documents adhure hain, kagaz kam hai", "document_missing"),
    ("Uploaded document is not clear / illegible, please re-upload", "document_unclear"),
    ("You have already availed benefit under this scheme. Duplicate application.", "duplicate"),
    ("आवेदन अपात्र पाया गया", "not_eligible"),
    ("Form received after the last date, rejected", "late"),
]


@pytest.mark.parametrize("text,code", FIXTURES)
def test_fixture_maps_to_reason(text, code):
    hit = match(text)
    assert hit and hit[0] == code, (text, hit)
    out = decode(text, lang="en")
    assert out["reason_code"] == code and out["by"] == "pattern" and out["fix_steps"]


def test_portal_code_and_docs_linked():
    out = decode("Application rejected - Reason: 04 Income cert invalid")
    assert out["portal_code"] == "04"
    assert [d["doc_id"] for d in out["documents"]] == ["income_certificate"]


def test_hindi_output():
    out = decode("Rejected: Invalid IFSC", lang="hi")
    assert "बैंक" in out["reason"] and all(any("\u0900" <= ch <= "\u097f" for ch in s) for s in out["fix_steps"])


def test_unknown_without_llm():
    out = decode("Your file has been processed. Thank you.")
    assert out["reason_code"] == "unknown" and out["by"] == "none" and out["can_reapply"] is None


def test_llm_used_only_when_no_pattern():
    calls = []

    class Spy:
        is_fake = False

        def complete_json(self, prompt):
            calls.append(prompt)
            return {"code": "bank_details"}

    assert decode("Rejected: Invalid IFSC", llm=Spy())["by"] == "pattern" and not calls
    out = decode("Your file was returned by the DDO.", llm=Spy())
    assert out["reason_code"] == "bank_details" and out["by"] == "llm" and calls

    class Bad(Spy):
        def complete_json(self, prompt):
            return {"code": "made_up"}

    assert decode("Your file was returned by the DDO.", llm=Bad())["reason_code"] == "unknown"


def test_can_reapply_only_from_scheme_text():
    assert can_reapply(None) is None
    assert can_reapply({"sections": {"eligibility": "Women aged 18-60."}}) is None
    assert can_reapply({"sections": {"application_process": "Rejected applicants can re-apply in the next cycle."}}) is True
    assert can_reapply({"sections": {"exclusions": "The benefit is available only once in a lifetime."}}) is False


def test_endpoint(monkeypatch):
    from backend.api.main import app
    c = TestClient(app)
    r = c.post("/rejection/decode", json={"text": "Rejected: Aadhaar not seeded for DBT", "lang": "hi"})
    assert r.status_code == 200 and r.json()["reason_code"] == "aadhaar_seeding"
    assert c.post("/rejection/decode", json={"text": "  "}).status_code == 422
    assert c.post("/rejection/decode", json={"text": "x rejected", "slug": "no-such-scheme"}).status_code == 404
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 64        # offline: the fake LLM reads no text, the typed text decides
    r = c.post("/rejection/decode/image", data={"text": "income certificate invalid", "lang": "en"},
               files={"image": ("letter.png", png, "image/png")})
    assert r.status_code == 200 and r.json()["reason_code"] == "income_certificate"
    r = c.post("/rejection/decode/image", files={"image": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 415
