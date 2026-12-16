"""Document check: "is this the right paper for this scheme, and is it still valid?" before a trip to the office.

    check_document(data, mime, scheme, doc_name, lang)
    -> {"ok", "doc_type", "issue_date", "expiry_date", "problems": [{"code", "message"}], "advice"}

The image (JPEG / PNG / PDF, max 5 MB) goes to the vision model through the LLM provider interface and is held in
memory only: it is never written to disk, the database, the cache, logs or traces. The model is asked for the
document *type*, its dates and whether a name is printed, never for the name or any number on it, and only those
keys are kept from its reply. Offline (no GEMINI_API_KEY) the fake model answers "unclear", so the check degrades
to "we couldn't read it, compare it yourself" instead of failing.
"""
from __future__ import annotations

import re
from datetime import date
from email import message_from_bytes
from email.policy import HTTP
from typing import Any, Dict, List, Optional, Tuple

from backend.providers.llm import LLM, get_fast_llm, parse_json

MAX_BYTES = 5 * 1024 * 1024
MIME_MAGIC = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",), "application/pdf": (b"%PDF",)}
INCOME_MAX_AGE_DAYS = 365          # income certificates are usually accepted only if issued within a year
OLD_DOC_DAYS = 3 * 365             # other certificates: warn (not fail) when older than this

DOC_TYPES = ("aadhaar", "ration_card", "income_certificate", "caste_certificate", "domicile_certificate",
             "bank_passbook", "land_record", "birth_certificate", "disability_certificate", "age_proof",
             "photo", "voter_id", "pan_card", "bpl_card", "other", "unclear")
# words in a scheme's documents_required entry -> the type we expect to see
EXPECT = [
    (r"aadha?a?r|आधार", "aadhaar"), (r"ration|राशन", "ration_card"), (r"income|आय", "income_certificate"),
    (r"caste|जाति|\bsc\b|\bst\b|\bobc\b", "caste_certificate"),
    (r"domicile|residen|niwas|निवास|मूल", "domicile_certificate"),
    (r"bank|passbook|account|पासबुक|बैंक", "bank_passbook"), (r"land|khasra|khatauni|bhulekh|भूमि|ज़मीन|जमीन", "land_record"),
    (r"birth|जन्म", "birth_certificate"), (r"disab|divyang|दिव्यांग|विकलांग", "disability_certificate"),
    (r"\bage\b|उम्र|आयु", "age_proof"), (r"photo|फोटो", "photo"), (r"voter|epic|मतदाता", "voter_id"),
    (r"\bpan\b", "pan_card"), (r"\bbpl\b|below poverty", "bpl_card"),
]
# a document that can stand in for another (age proof: birth certificate, Aadhaar, voter ID)
ACCEPTS = {"age_proof": {"age_proof", "birth_certificate", "aadhaar", "voter_id", "pan_card"},
           "bpl_card": {"bpl_card", "ration_card"}, "domicile_certificate": {"domicile_certificate"}}

TEXT = {
    "en": {"unreadable": "We couldn't read this document clearly. Take the photo again in good light, flat, with all "
                         "four corners visible.",
           "wrong_type": "This looks like a {got}, but the scheme asks for a {want}.",
           "not_required": "This scheme's official list doesn't mention \"{doc}\". Check the list before you go.",
           "expired": "This document expired on {d}. Get it renewed before applying.",
           "too_old": "This income certificate was issued on {d}. Most offices accept only one issued in the last "
                      "12 months; get a fresh one.",
           "old": "This certificate was issued on {d}, more than 3 years ago. Some offices ask for a recent copy.",
           "no_name": "We couldn't see a name printed on it. Make sure the holder's name is visible.",
           "ok": "This looks like the right document. Carry the original and one photocopy.",
           "fix": "Fix the points above before you go to the office.",
           "offline": "Automatic reading isn't available right now. Compare the document with the scheme's list yourself."},
    "hi": {"unreadable": "यह दस्तावेज़ साफ़ नहीं पढ़ा जा सका। अच्छी रोशनी में, सीधा रखकर, चारों कोने दिखाते हुए फिर से फ़ोटो लें।",
           "wrong_type": "यह {got} लगता है, लेकिन योजना में {want} माँगा गया है।",
           "not_required": "इस योजना की आधिकारिक सूची में \"{doc}\" नहीं है। जाने से पहले सूची देख लें।",
           "expired": "यह दस्तावेज़ {d} को समाप्त हो चुका है। आवेदन से पहले इसे नया बनवाएँ।",
           "too_old": "यह आय प्रमाण पत्र {d} को बना है। ज़्यादातर दफ़्तर पिछले 12 महीनों का ही मानते हैं; नया बनवाएँ।",
           "old": "यह प्रमाण पत्र {d} को बना है, 3 साल से ज़्यादा पुराना। कुछ दफ़्तर नई प्रति माँगते हैं।",
           "no_name": "इस पर नाम नहीं दिखा। ध्यान दें कि धारक का नाम साफ़ दिखे।",
           "ok": "यह सही दस्तावेज़ लगता है। मूल और एक फ़ोटोकॉपी साथ ले जाएँ।",
           "fix": "दफ़्तर जाने से पहले ऊपर की बातें ठीक कर लें।",
           "offline": "अभी अपने-आप पढ़ने की सुविधा उपलब्ध नहीं है। दस्तावेज़ को योजना की सूची से खुद मिलाएँ।"},
    "hinglish": {"unreadable": "Yeh document saaf nahi padha gaya. Achhi roshni mein, seedha rakhkar, chaaron kone dikhate "
                               "hue phir se photo lijiye.",
                 "wrong_type": "Yeh {got} lagta hai, lekin yojana mein {want} maanga gaya hai.",
                 "not_required": "Is yojana ki official list mein \"{doc}\" nahi hai. Jaane se pehle list dekh lijiye.",
                 "expired": "Yeh document {d} ko expire ho chuka hai. Apply karne se pehle naya banwaiye.",
                 "too_old": "Yeh income certificate {d} ka hai. Zyadatar office pichhle 12 mahine ka hi maante hain; "
                            "naya banwaiye.",
                 "old": "Yeh certificate {d} ka hai, 3 saal se purana. Kuch office nayi copy maangte hain.",
                 "no_name": "Is par naam nahi dikha. Dhyaan dijiye ki naam saaf dikhe.",
                 "ok": "Yeh sahi document lagta hai. Original aur ek photocopy saath le jaiye.",
                 "fix": "Office jaane se pehle upar ki baatein theek kar lijiye.",
                 "offline": "Abhi automatic padhne ki suvidha nahi hai. Document ko yojana ki list se khud milaiye."},
}
TYPE_NAMES = {
    "en": {"aadhaar": "Aadhaar card", "ration_card": "ration card", "income_certificate": "income certificate",
           "caste_certificate": "caste certificate", "domicile_certificate": "domicile certificate",
           "bank_passbook": "bank passbook", "land_record": "land record", "birth_certificate": "birth certificate",
           "disability_certificate": "disability certificate", "age_proof": "age proof", "photo": "photograph",
           "voter_id": "voter ID", "pan_card": "PAN card", "bpl_card": "BPL card", "other": "different document",
           "unclear": "unclear document"},
    "hi": {"aadhaar": "आधार कार्ड", "ration_card": "राशन कार्ड", "income_certificate": "आय प्रमाण पत्र",
           "caste_certificate": "जाति प्रमाण पत्र", "domicile_certificate": "निवास प्रमाण पत्र",
           "bank_passbook": "बैंक पासबुक", "land_record": "भूमि अभिलेख", "birth_certificate": "जन्म प्रमाण पत्र",
           "disability_certificate": "दिव्यांगता प्रमाण पत्र", "age_proof": "उम्र का प्रमाण", "photo": "फ़ोटो",
           "voter_id": "वोटर आईडी", "pan_card": "पैन कार्ड", "bpl_card": "बीपीएल कार्ड", "other": "कोई और दस्तावेज़",
           "unclear": "अस्पष्ट दस्तावेज़"},
}
TYPE_NAMES["hinglish"] = TYPE_NAMES["en"]

PROMPT = (
    "You check a photo or scan of an Indian identity or welfare document. Return JSON with exactly these keys:\n"
    f"doc_type: one of {', '.join(DOC_TYPES)};\n"
    "readable: true if the text is legible;\n"
    "issue_date, expiry_date: YYYY-MM-DD as printed, or null;\n"
    "name_present: true if a person's name is printed.\n"
    "Do NOT copy any name, number, address or other personal detail into the reply."
)


class UploadError(ValueError):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def parse_upload(body: bytes, content_type: str) -> Tuple[Dict[str, str], Optional[Tuple[bytes, str]]]:
    """multipart/form-data -> (text fields, (file bytes, declared mime)), entirely in memory.

    Starlette's UploadFile spools parts over 1 MB to a temporary file on disk, which this feature must never do.
    """
    if "multipart/form-data" not in (content_type or ""):
        raise UploadError(415, "Send the document as multipart/form-data.")
    msg = message_from_bytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body, policy=HTTP)
    fields: Dict[str, str] = {}
    upload = None
    for part in msg.iter_parts() if msg.is_multipart() else []:
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        if part.get_filename() is not None or name in ("image", "file"):
            upload = (payload, part.get_content_type())
        else:
            fields[name] = payload.decode("utf-8", "replace")[:500]
    return fields, upload


def sniff(data: bytes) -> Optional[str]:
    for mime, magics in MIME_MAGIC.items():
        if any(data.startswith(m) for m in magics):
            return mime
    return None


def expected_type(doc_name: str) -> Optional[str]:
    low = (doc_name or "").lower()
    for pat, kind in EXPECT:
        if re.search(pat, low):
            return kind
    return None


def _date(v: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def read_document(data: bytes, mime: str, llm: Optional[LLM] = None) -> Dict[str, Any]:
    """Vision model -> {doc_type, readable, issue_date, expiry_date, name_present}; nothing else is kept."""
    llm = llm or get_fast_llm()
    try:
        raw = parse_json(llm.vision(PROMPT, data, mime)) or {}
    except NotImplementedError:
        raw = {}
    except Exception:  # noqa: BLE001 - a failed call reads as "unclear"; the bytes are not logged
        raw = {"doc_type": "unclear", "readable": False, "_error": True}
    kind = raw.get("doc_type") if raw.get("doc_type") in DOC_TYPES else "unclear"
    issue, expiry = _date(raw.get("issue_date")), _date(raw.get("expiry_date"))
    return {"doc_type": kind, "readable": bool(raw.get("readable")) and kind != "unclear",
            "issue_date": issue.isoformat() if issue else None, "expiry_date": expiry.isoformat() if expiry else None,
            "name_present": raw.get("name_present") if isinstance(raw.get("name_present"), bool) else None,
            "offline": getattr(llm, "is_fake", False) or bool(raw.get("_error"))}


def judge(found: Dict[str, Any], scheme: Dict[str, Any], doc_name: str, lang: str = "en",
          today: Optional[date] = None) -> Dict[str, Any]:
    """The deterministic part: compare what was read with what the scheme asks for."""
    t = TEXT.get(lang, TEXT["en"])
    names = TYPE_NAMES.get(lang, TYPE_NAMES["en"])
    today = today or date.today()
    problems: List[Dict[str, str]] = []

    def add(code: str, **kw: Any) -> None:
        problems.append({"code": code, "message": t[code].format(**kw)})

    required = scheme.get("documents_required") or []
    want = expected_type(doc_name)
    listed = any((want and expected_type(r) == want) or r.strip().lower() == (doc_name or "").strip().lower()
                 for r in required)
    if doc_name and required and not listed:
        add("not_required", doc=doc_name)
    kind = found["doc_type"]
    if not found["readable"]:
        add("unreadable")
    else:
        if want and kind not in ACCEPTS.get(want, {want}) and kind != "other":
            add("wrong_type", got=names.get(kind, kind), want=names.get(want, doc_name))
        elif want and kind == "other":
            add("wrong_type", got=names["other"], want=names.get(want, doc_name))
        expiry, issue = _date(found.get("expiry_date")), _date(found.get("issue_date"))
        if expiry and expiry < today:
            add("expired", d=expiry.strftime("%d/%m/%Y"))
        if issue and kind == "income_certificate" and (today - issue).days > INCOME_MAX_AGE_DAYS:
            add("too_old", d=issue.strftime("%d/%m/%Y"))
        elif issue and kind in ("caste_certificate", "domicile_certificate", "disability_certificate") \
                and (today - issue).days > OLD_DOC_DAYS:
            add("old", d=issue.strftime("%d/%m/%Y"))
        if found.get("name_present") is False and kind not in ("photo", "bank_passbook"):
            add("no_name")
    blocking = [p for p in problems if p["code"] != "old"]
    if found.get("offline"):
        advice = t["offline"]
    else:
        advice = t["fix"] if blocking else t["ok"]
    return {"ok": not blocking and not found.get("offline"), "doc_type": kind,
            "issue_date": found.get("issue_date"), "expiry_date": found.get("expiry_date"),
            "problems": problems, "advice": advice}


def check_document(data: bytes, mime: str, scheme: Dict[str, Any], doc_name: str, lang: str = "en",
                   llm: Optional[LLM] = None, today: Optional[date] = None) -> Dict[str, Any]:
    if len(data) > MAX_BYTES:
        raise UploadError(413, "File too large (max 5 MB).")
    real = sniff(data)
    if real is None:
        raise UploadError(415, "Only JPEG, PNG or PDF files are accepted.")
    return judge(read_document(data, real, llm), scheme, doc_name, lang, today)
