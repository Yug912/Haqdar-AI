"""F6 document check: deterministic judging, upload limits, and proof that the image is never stored."""
import builtins
import copy
import json
import logging
import tempfile
from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.features import doccheck
from backend.features.doccheck import judge, read_document
from backend.providers.llm import FakeLLM, set_llm

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64 + b"SECRET-PIXELS-7f3a" + b"\x00" * 64
TODAY = date(2026, 12, 15)
SCHEME = {"slug": "x", "documents_required": ["Aadhaar Card", "Income Certificate", "Bank account details"]}


class VisionLLM(FakeLLM):
    """Answers like Gemini would; also tries to leak a name and a number, which must be dropped."""
    is_fake = False

    def __init__(self, reply):
        self.reply, self.seen = reply, []

    def vision(self, prompt, data, mime):
        self.seen.append((len(data), mime))
        return json.dumps({**self.reply, "holder_name": "Ramesh Kumar", "number": "1234 5678 9012"})


def found(**kw):
    base = {"doc_type": "income_certificate", "readable": True, "issue_date": None, "expiry_date": None,
            "name_present": True, "offline": False}
    return {**base, **kw}


def codes(res):
    return [p["code"] for p in res["problems"]]


def test_judge_rules():
    assert judge(found(issue_date="2026-06-01"), SCHEME, "Income Certificate", today=TODAY)["ok"] is True
    old = judge(found(issue_date="2025-01-10"), SCHEME, "Income Certificate", today=TODAY)
    assert codes(old) == ["too_old"] and not old["ok"] and "10/01/2025" in old["problems"][0]["message"]
    exp = judge(found(doc_type="aadhaar", expiry_date="2026-01-01"), SCHEME, "Aadhaar Card", today=TODAY)
    assert codes(exp) == ["expired"]
    wrong = judge(found(doc_type="ration_card"), SCHEME, "Income Certificate", today=TODAY)
    assert codes(wrong) == ["wrong_type"] and "ration card" in wrong["problems"][0]["message"]
    assert codes(judge(found(readable=False, doc_type="unclear"), SCHEME, "Income Certificate", today=TODAY)) == ["unreadable"]
    assert codes(judge(found(doc_type="caste_certificate"), SCHEME, "Caste Certificate", today=TODAY)) == ["not_required"]
    assert codes(judge(found(doc_type="aadhaar", name_present=False), SCHEME, "Aadhaar Card", today=TODAY)) == ["no_name"]
    # age proof can be a birth certificate; a 4-year-old caste certificate is a warning, not a failure
    assert judge(found(doc_type="birth_certificate"), {"documents_required": ["Age proof"]}, "Age proof", today=TODAY)["ok"]
    warn = judge(found(doc_type="caste_certificate", issue_date="2022-01-01"),
                 {"documents_required": ["Caste certificate"]}, "Caste certificate", today=TODAY)
    assert codes(warn) == ["old"] and warn["ok"] is True


def test_judge_in_hindi_and_hinglish():
    hi = judge(found(issue_date="2025-01-10"), SCHEME, "Income Certificate", "hi", today=TODAY)
    assert "आय प्रमाण पत्र" in hi["problems"][0]["message"] and "ठीक" in hi["advice"]
    hg = judge(found(doc_type="ration_card"), SCHEME, "Income Certificate", "hinglish", today=TODAY)
    assert "yojana mein" in hg["problems"][0]["message"]


def test_read_document_keeps_only_allowed_keys():
    llm = VisionLLM({"doc_type": "aadhaar", "readable": True, "issue_date": "2020-02-30", "name_present": True})
    out = read_document(JPEG, "image/jpeg", llm)
    assert set(out) == {"doc_type", "readable", "issue_date", "expiry_date", "name_present", "offline"}
    assert out["issue_date"] is None                        # not a real date: dropped, not guessed
    assert "Ramesh" not in json.dumps(out) and "1234" not in json.dumps(out)
    assert read_document(JPEG, "image/jpeg", FakeLLM())["doc_type"] == "unclear"


def _post(client, data=JPEG, slug="pm-kisan", doc="Aadhaar Card", lang="en", ctype="image/jpeg"):
    return client.post("/documents/check", data={"slug": slug, "doc_name": doc, "lang": lang},
                       files={"image": ("doc.jpg", data, ctype)})


def test_endpoint_offline_degrades_gracefully(store):
    r = _post(TestClient(app))
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False and body["doc_type"] == "unclear" and "yourself" in body["advice"]


def test_endpoint_limits(store, monkeypatch):
    c = TestClient(app)
    assert _post(c, data=b"GIF89a" + b"\x00" * 50, ctype="image/gif").status_code == 415
    assert _post(c, data=b"%PDF-1.7 hello", ctype="application/pdf").status_code == 200
    assert _post(c, slug="nope").status_code == 404
    assert c.post("/documents/check", data={"slug": "pm-kisan"}).status_code in (415, 422)
    monkeypatch.setattr(doccheck, "MAX_BYTES", 100)
    assert _post(c).status_code == 413


def test_endpoint_with_vision_model(store):
    llm = VisionLLM({"doc_type": "aadhaar", "readable": True, "name_present": True})
    set_llm(llm)
    try:
        body = _post(TestClient(app), lang="hi").json()
    finally:
        set_llm(None)
    assert body["ok"] is True and body["doc_type"] == "aadhaar" and llm.seen == [(len(JPEG), "image/jpeg")]
    assert "Ramesh" not in json.dumps(body, ensure_ascii=False)


def test_image_is_never_stored(store, monkeypatch, caplog):
    """The bytes reach the vision model and nothing else: no file, no DB row, no cache entry, no log, no trace."""
    from backend.core import tracing
    from backend.core.cache import get_cache
    llm = VisionLLM({"doc_type": "aadhaar", "readable": True, "name_present": True})
    set_llm(llm)
    client = TestClient(app)
    _post(client)                                            # warm-up: imports and lazy setup happen here

    traces = []
    monkeypatch.setattr(tracing, "_get_sink", lambda: type("S", (), {"send": lambda self, t: traces.append(t)})())
    opened = []
    real_open = builtins.open

    def spy_open(file, mode="r", *a, **kw):
        if any(m in mode for m in "wax+"):
            opened.append(file)
        return real_open(file, mode, *a, **kw)
    monkeypatch.setattr(builtins, "open", spy_open)
    for name in ("TemporaryFile", "NamedTemporaryFile", "SpooledTemporaryFile", "mkstemp"):
        monkeypatch.setattr(tempfile, name, lambda *a, _n=name, **k: pytest.fail(f"tempfile.{_n} used"))

    before = copy.deepcopy({k: v for k, v in vars(store).items() if k != "_lock"})
    cache_before = set(get_cache()._data) if hasattr(get_cache(), "_data") else None
    big = JPEG + b"\x00" * (2 * 1024 * 1024)                 # 2 MB: above the 1 MB point where uploads spool to disk
    with caplog.at_level(logging.DEBUG):
        try:
            r = _post(client, data=big)
        finally:
            set_llm(None)
    assert r.status_code == 200
    assert llm.seen[-1][0] == len(big)                       # the model did get the image...
    assert opened == []                                      # ...but nothing was written to a file
    assert {k: v for k, v in vars(store).items() if k != "_lock"} == before
    if cache_before is not None:
        assert all("rl:" in k for k in set(get_cache()._data) - cache_before)
    marker = "SECRET-PIXELS"
    assert marker not in caplog.text
    assert traces and all(marker not in json.dumps({"i": t.input, "o": t.output, "s": t.spans}, default=str)
                          for t in traces)
    assert traces[-1].input["bytes"] == len(big)
