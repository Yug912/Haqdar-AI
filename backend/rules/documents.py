"""Canonical document types: raw "documents required" strings (English, Hindi, Hinglish) -> one document id.

    normalise("Income certificate of your family")  -> "income_certificate"
    normalise("आय प्रमाण पत्र")                      -> "income_certificate"
    normalise("khatauni ki nakal")                   -> "land_record"
    normalise_all("1) Aadhaar number 2) land documents 3) bank details") -> ["aadhaar", "land_record", "bank_passbook"]
    is_noise("Note 1") -> True     (scraping leftovers and "any other document as required" are not documents)

Matching is deterministic: the longest alias found in the text wins (so "death certificate of husband" beats
"death certificate", and "proof of age i.e. birth certificate" is a birth certificate); short strings that match
nothing get one fuzzy pass (difflib) for spelling variants such as "adhar crd".

Generic proofs ("proof of identity", "address proof", "age proof") are their own ids, satisfied by any of several
specific documents (SATISFIED_BY): someone with an Aadhaar card has an identity proof.
"""
from __future__ import annotations

import difflib
import re
from functools import lru_cache
from typing import Dict, Iterable, List, Optional, Set

# id -> en / hi label, aliases (lowercase; English, Hindi, Hinglish), where to get it (office type, see
# backend/data/doc_sources.json), trivial = not worth a plan step (a photo, a signature, the form itself).
DOCS: Dict[str, Dict] = {
    "aadhaar": {"en": "Aadhaar card", "hi": "आधार कार्ड", "aliases": [
        "aadhaar", "aadhar", "adhaar", "adhar", "aadhaar card", "aadhar card", "aadhaar number", "uid card",
        "आधार", "आधार कार्ड", "आधार संख्या", "e-aadhaar", "eaadhaar"]},
    "income_certificate": {"en": "Income certificate", "hi": "आय प्रमाण पत्र", "aliases": [
        "income certificate", "income proof", "proof of income", "income declaration", "family income certificate",
        "salary certificate", "salary slip", "income tax return", "itr", "it return", "ews certificate",
        "lig certificate", "mig certificate", "income and asset certificate", "आय प्रमाण पत्र", "आय प्रमाणपत्र",
        "आय का प्रमाण", "aay praman patra", "aay praman", "aay ka praman", "income ka certificate", "income cert"]},
    "caste_certificate": {"en": "Caste certificate", "hi": "जाति प्रमाण पत्र", "aliases": [
        "caste certificate", "community certificate", "sc certificate", "st certificate", "obc certificate",
        "caste proof", "tribe certificate", "non creamy layer", "non-creamy layer", "jati praman patra",
        "jaati praman patra", "जाति प्रमाण पत्र", "जाति प्रमाणपत्र", "caste cert"]},
    "domicile": {"en": "Domicile / residence certificate", "hi": "निवास प्रमाण पत्र", "aliases": [
        "domicile", "domicile certificate", "residence certificate", "residential certificate", "nativity certificate",
        "native certificate", "permanent resident certificate", "bonafide resident", "residential proof",
        "proof of residence", "niwas praman patra", "niwas praman", "mool niwas", "निवास प्रमाण पत्र", "मूल निवास",
        "निवास प्रमाणपत्र", "अधिवास प्रमाण पत्र"]},
    "ration_card": {"en": "Ration card", "hi": "राशन कार्ड", "aliases": [
        "ration card", "ration", "nfsa card", "antyodaya card", "aay card", "priority household card", "phh card",
        "राशन कार्ड", "राशनकार्ड", "food security card"]},
    "bpl_card": {"en": "BPL card / certificate", "hi": "बीपीएल कार्ड", "aliases": [
        "bpl card", "bpl certificate", "below poverty line", "bpl ration card", "bpl", "बीपीएल", "बीपीएल कार्ड",
        "गरीबी रेखा", "secc", "sec c"]},
    "bank_passbook": {"en": "Bank passbook / account details", "hi": "बैंक पासबुक", "aliases": [
        "bank passbook", "passbook", "bank account", "bank details", "account details", "bank account details",
        "cancelled cheque", "cancel cheque", "ifsc", "bank statement", "statement of accounts", "statement of account", "post office savings account", "pass book",
        "बैंक पासबुक", "बैंक खाता", "पासबुक", "bank khata", "khata number"]},
    "land_record": {"en": "Land record (khatauni / 7-12 / patta)", "hi": "भूमि अभिलेख (खतौनी)", "aliases": [
        "land record", "land records", "land document", "land documents", "land ownership", "land holding",
        "landholding", "khatauni", "khasra", "jamabandi", "7/12", "7-12", "satbara", "patta", "pattadar",
        "record of rights", "ror", "fard", "land papers", "possession certificate", "khatoni",
        "भूमि अभिलेख", "खतौनी", "खसरा", "जमाबंदी", "ज़मीन के कागज", "जमीन के कागज", "zameen ke kagaz", "bhulekh"]},
    "birth_certificate": {"en": "Birth certificate", "hi": "जन्म प्रमाण पत्र", "aliases": [
        "birth certificate", "date of birth certificate", "certificate of birth", "janm praman patra",
        "janam praman patra", "जन्म प्रमाण पत्र", "जन्म प्रमाणपत्र"]},
    "disability_certificate": {"en": "Disability certificate / UDID card", "hi": "दिव्यांग प्रमाण पत्र (UDID)", "aliases": [
        "disability certificate", "certificate of disability", "udid", "unique disability id", "handicap certificate",
        "medical board certificate", "pwd certificate", "divyang praman patra", "viklang praman patra",
        "दिव्यांग प्रमाण पत्र", "विकलांग प्रमाण पत्र", "दिव्यांगता प्रमाण पत्र"]},
    "death_certificate_spouse": {"en": "Death certificate of spouse", "hi": "पति/पत्नी का मृत्यु प्रमाण पत्र", "aliases": [
        "death certificate of husband", "husband's death certificate", "husband death certificate",
        "death certificate of the husband", "death certificate of spouse", "spouse death certificate",
        "death certificate of wife", "पति का मृत्यु प्रमाण पत्र", "pati ka mrityu praman patra"]},
    "death_certificate": {"en": "Death certificate", "hi": "मृत्यु प्रमाण पत्र", "aliases": [
        "death certificate", "mrityu praman patra", "मृत्यु प्रमाण पत्र", "मृत्यु प्रमाणपत्र"]},
    "school_marksheet": {"en": "School marksheet / certificate", "hi": "अंकपत्र / मार्कशीट", "aliases": [
        "marksheet", "mark sheet", "marks card", "marks sheet", "class 10", "class 12", "10th certificate",
        "12th certificate", "matriculation", "previous class", "qualifying examination", "school leaving certificate",
        "transfer certificate", "educational qualification", "educational certificate", "degree certificate",
        "proof of educational", "academic certificate", "अंकपत्र", "मार्कशीट", "अंक पत्र", "ankpatra"]},
    "student_enrolment": {"en": "Admission / bonafide / fee receipt", "hi": "प्रवेश / बोनाफाइड / फ़ीस रसीद", "aliases": [
        "bonafide certificate", "bonafide student", "admission letter", "admission proof", "fee receipt",
        "admission certificate", "certificate of admission", "studying in", "id of institution",
        "enrollment number", "enrolment number", "student id", "college id", "identity card issued by the institute",
        "बोनाफाइड", "फीस रसीद"]},
    "job_card": {"en": "MGNREGA job card", "hi": "मनरेगा जॉब कार्ड", "aliases": [
        "job card", "mgnrega", "nrega", "mnrega", "jobcard", "जॉब कार्ड", "मनरेगा"]},
    "labour_card": {"en": "Labour card (BOCW / e-Shram)", "hi": "श्रमिक कार्ड (ई-श्रम)", "aliases": [
        "labour card", "labor card", "labour registration", "labor registration", "construction worker registration",
        "bocw", "e-shram", "eshram", "uan card", "unorganised worker card", "shramik card", "worker registration card",
        "श्रमिक कार्ड", "ई-श्रम", "लेबर कार्ड", "मजदूर कार्ड"]},
    "pan": {"en": "PAN card", "hi": "पैन कार्ड", "aliases": ["pan card", "pan number", "pan", "पैन कार्ड", "पैन"]},
    "voter_id": {"en": "Voter ID (EPIC)", "hi": "मतदाता पहचान पत्र", "aliases": [
        "voter id", "voter card", "voter identity card", "epic", "election card", "electoral photo identity",
        "मतदाता पहचान पत्र", "वोटर आईडी", "वोटर कार्ड"]},
    "passport": {"en": "Passport", "hi": "पासपोर्ट", "aliases": ["passport", "पासपोर्ट"]},
    "driving_licence": {"en": "Driving licence", "hi": "ड्राइविंग लाइसेंस", "aliases": [
        "driving license", "driving licence", "driving lisence", "ड्राइविंग लाइसेंस"]},
    "marriage_certificate": {"en": "Marriage certificate", "hi": "विवाह प्रमाण पत्र", "aliases": [
        "marriage certificate", "marriage registration", "wedding card", "vivah praman patra", "विवाह प्रमाण पत्र"]},
    "medical_certificate": {"en": "Medical certificate", "hi": "चिकित्सा प्रमाण पत्र", "aliases": [
        "medical certificate", "medical report", "doctor's certificate", "fitness certificate", "pregnancy",
        "mcp card", "mother and child protection card", "anc registration", "sterilization certificate",
        "sterilisation certificate", "no male child certificate", "disease related", "hospital",
        "immunization card", "immunisation card", "delivery", "medical documents", "discharge summary", "चिकित्सा प्रमाण पत्र"]},
    "business_registration": {"en": "Business registration (Udyam / GST / licence)", "hi": "व्यवसाय पंजीकरण (उद्यम)", "aliases": [
        "udyam", "udyog aadhaar", "gst registration", "gst certificate", "registration certificate", "trade licence",
        "trade license", "shop and establishment", "msme registration", "incorporation certificate", "project report",
        "उद्यम पंजीकरण"]},
    "legal_heir_certificate": {"en": "Legal heir / succession certificate", "hi": "उत्तराधिकार प्रमाण पत्र", "aliases": [
        "legal heir", "succession certificate", "heirship certificate", "nomination", "family member certificate",
        "parivar register", "family register", "उत्तराधिकार प्रमाण पत्र", "परिवार रजिस्टर", "varisan praman patra"]},
    "character_certificate": {"en": "Character certificate", "hi": "चरित्र प्रमाण पत्र", "aliases": [
        "character certificate", "conduct certificate", "police verification", "चरित्र प्रमाण पत्र"]},
    "identity_proof": {"en": "Identity proof", "hi": "पहचान पत्र", "aliases": [
        "proof of identity", "identity proof", "id proof", "photo id", "identification proof", "photo identity",
        "identity card", "पहचान पत्र", "पहचान का प्रमाण", "pehchan patra"]},
    "address_proof": {"en": "Address proof", "hi": "पते का प्रमाण", "aliases": [
        "address proof", "proof of address", "residential address", "complete address", "rent agreement", "पते का प्रमाण", "पता प्रमाण", "pata praman"]},
    "age_proof": {"en": "Age proof", "hi": "आयु प्रमाण", "aliases": [
        "age proof", "proof of age", "age certificate", "date of birth proof", "dob proof", "आयु प्रमाण",
        "उम्र का प्रमाण", "umar ka praman"]},
    "photo": {"en": "Passport-size photo", "hi": "पासपोर्ट साइज़ फ़ोटो", "trivial": True, "aliases": [
        "photograph", "photo", "passport size", "photographs", "फोटो", "फ़ोटो", "तस्वीर"]},
    "signature": {"en": "Signature", "hi": "हस्ताक्षर", "trivial": True, "aliases": ["signature", "हस्ताक्षर"]},
    "application_form": {"en": "Filled application form", "hi": "भरा हुआ आवेदन पत्र", "trivial": True, "aliases": [
        "application form", "filled application", "application in the prescribed", "prescribed format", "prescribed proforma",
        "online application form", "account opening form", "request letter", "आवेदन पत्र", "आवेदन फॉर्म"]},
    "bills_receipts": {"en": "Bills / receipts you already hold", "hi": "बिल / रसीदें", "trivial": True, "aliases": [
        "invoice", "original bill", "bills", "receipt", "expenditure statement", "quotation", "estimate",
        "proof of deposit", "contribution"]},
    "cv": {"en": "CV / statement of purpose", "hi": "बायोडाटा", "trivial": True, "aliases": [
        "curriculum vitae", "resume", "biodata", "bio data", "statement of purpose", "बायोडाटा"]},
    "self_declaration": {"en": "Self-declaration / affidavit", "hi": "स्व-घोषणा / शपथ पत्र", "trivial": True, "aliases": [
        "self declaration", "self-declaration", "self attested declaration", "affidavit", "undertaking", "application and self",
        "शपथ पत्र", "स्व घोषणा", "हलफनामा"]},
}

# A generic proof is satisfied by any of these specific documents.
SATISFIED_BY: Dict[str, Set[str]] = {
    "identity_proof": {"aadhaar", "voter_id", "pan", "passport", "driving_licence"},
    "address_proof": {"aadhaar", "voter_id", "ration_card", "passport", "domicile", "driving_licence"},
    "age_proof": {"birth_certificate", "aadhaar", "school_marksheet", "passport", "voter_id"},
    "bpl_card": {"ration_card"},    # many states issue the BPL status on the (AAY / PHH) ration card itself
}

NOISE = re.compile(
    r"^\W*(self|one self|note|note\s*\d*|source|bio|notary|document no \w+|in case of \w+|indicative documents|"
    r"list of (the )?required documents.*|essential documents|.*supporting documents|at the time of .*|any other .*|.*as required.*|.*as may be required.*|"
    r"no documents? (are )?required.*|.*documents? (to be )?submitted .*|\W*\d[\d,.]*\s*(lakh|crore)?.*per annum|"
    r"\d[\d,.]*\s*(lakhs?|crores?)\b.*|beneficiaries need documents.*)\W*$")

_SPACE = re.compile(r"[\s_/\\|,;:()\[\]{}\"'`.+-]+")


_GLUED = re.compile(r"(?<=[a-z\u0900-\u097f])(?=\d)|(?<=\d)(?=[a-z\u0900-\u097f])")


def _norm(text: str) -> str:
    t = _GLUED.sub(" ", (text or "").lower())      # "number2) land documents3)" -> "number 2 land documents 3"
    return " " + _SPACE.sub(" ", t).strip() + " "


@lru_cache(maxsize=1)
def _alias_index() -> List[tuple]:
    """[(normalised alias, doc_id)], longest first, so the most specific alias wins."""
    pairs = []
    for doc_id, d in DOCS.items():
        for a in d["aliases"]:
            pairs.append((_norm(a), doc_id))
    pairs.sort(key=lambda p: -len(p[0]))
    return pairs


def _matches(text: str) -> List[tuple]:
    """Non-overlapping alias hits in `text`, longest alias first: [(start, doc_id)]."""
    t = _norm(text)
    taken = [False] * len(t)
    hits = []
    for alias, doc_id in _alias_index():
        start = t.find(alias)
        while start >= 0:
            span = range(start + 1, start + len(alias) - 1)
            if not any(taken[i] for i in span):
                for i in span:
                    taken[i] = True
                hits.append((start, doc_id, len(alias)))
            start = t.find(alias, start + 1)
    return hits


def is_noise(raw: str) -> bool:
    return bool(NOISE.match((raw or "").strip().lower())) or len((raw or "").strip()) < 3


def normalise(raw: str) -> Optional[str]:
    """The one document `raw` names (the longest alias found), or None."""
    hits = _matches(raw)
    if hits:
        return max(hits, key=lambda h: (h[2], -h[0]))[1]
    t = _norm(raw).strip()
    if 2 < len(t) <= 40:   # one fuzzy pass for spelling variants ("adhar crd", "income certifcate")
        aliases = {a.strip(): d for a, d in _alias_index()}
        close = difflib.get_close_matches(t, list(aliases), n=1, cutoff=0.84)
        if close:
            return aliases[close[0]]
    return None


def normalise_all(raw: str) -> List[str]:
    """Every document named in `raw` (a combined string like "aadhaar, land documents, bank details"), in order."""
    hits = sorted(_matches(raw))
    out = list(dict.fromkeys(h[1] for h in hits))
    if not out:
        one = normalise(raw)
        out = [one] if one else []
    return out


def canonical(raws: Iterable[str]) -> List[str]:
    """Ordered unique document ids for a scheme's raw documents list."""
    out: List[str] = []
    for r in raws or []:
        for d in normalise_all(r):
            if d not in out:
                out.append(d)
    return out


def scheme_documents(scheme: Dict) -> List[str]:
    """A scheme's canonical documents: the stored offline result (criteria._documents) or computed now."""
    stored = (scheme.get("criteria") or {}).get("_documents")
    if isinstance(stored, list):
        return [d for d in stored if d in DOCS]
    return canonical(scheme.get("documents_required") or [])


def satisfied(doc_id: str, have: Iterable[str]) -> bool:
    have = set(have or [])
    return doc_id in have or bool(SATISFIED_BY.get(doc_id, set()) & have)


def needed(doc_ids: Iterable[str], have: Iterable[str]) -> List[str]:
    """Non-trivial documents from `doc_ids` the person doesn't have yet."""
    have = set(have or [])
    return [d for d in doc_ids if not DOCS[d].get("trivial") and not satisfied(d, have)]


def label(doc_id: str, lang: str = "en") -> str:
    d = DOCS.get(doc_id) or {}
    return d.get("hi" if lang == "hi" else "en") or doc_id
