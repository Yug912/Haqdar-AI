"""Rejection Decoder (F19): a rejection SMS / portal status / letter -> the reason in plain words and how to fix it.

    decode("Application rejected - Reason: 04 Income cert invalid", scheme=None, lang="hi")
      -> {"reason_code": "income_certificate", "reason": "...", "fix_steps": [...], "documents": ["income_certificate"],
          "can_reapply": None | True | False, "reapply_note": "...", "matched": "income cert invalid", "by": "pattern",
          "actions": {"grievance": "/grievance?slug=...", "rti": "/rejected?slug=...#rti"}}

Patterns first (English, Hindi, Hinglish keywords for the reasons in features.grievance plus the common portal
codes), the LLM only when nothing matches and one is configured; it may only pick one of the same reason codes.
`can_reapply` is True / False only when the scheme's own text says so; otherwise None ("check the official page").
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from backend.providers.llm import LLM, get_llm
from backend.rules.documents import label

# code -> (patterns, documents to fix it with). Order matters: specific reasons before generic ones.
REASONS: List[Tuple[str, str, List[str]]] = [
    ("income_certificate", r"income\s*(cert|certificate|proof)|aay\s*praman|aay\s*(ka\s*)?certificate|आय\s*प्रमाण|"
                           r"income (limit|exceed|more than|above|criteria)|आय\s*सीमा|ineligible.*income|income.*ineligible", ["income_certificate"]),
    ("caste_certificate", r"caste\s*(cert|certificate)|jati\s*praman|जाति\s*प्रमाण|category (proof|certificate|mismatch)", ["caste_certificate"]),
    ("domicile", r"domicile|residen(ce|tial) (cert|proof)|niwas|निवास\s*प्रमाण|not a resident|मूल\s*निवासी", ["domicile"]),
    ("aadhaar_seeding", r"(aadhaar|aadhar|आधार).{0,30}(seed|link|npci|dbt)|(seed|link|npci|dbt).{0,30}(aadhaar|aadhar|आधार)|"
                        r"npci (mapper|inactive|failed)|dbt (fail|disabled|not enabled)|आधार\s*(से\s*)?(लिंक|सीड)", ["aadhaar", "bank_passbook"]),
    ("bank_details", r"ifsc|account (number|no\.?|details) (invalid|wrong|incorrect|mismatch)|invalid account|"
                     r"bank (details|account) (invalid|wrong|mismatch|incorrect)|account (closed|dormant|inactive|frozen)|"
                     r"खाता\s*(संख्या|नंबर)?\s*(गलत|बंद|निष्क्रिय)|बैंक\s*विवरण\s*गलत|khata (galat|band)", ["bank_passbook"]),
    ("name_mismatch", r"name (mismatch|does not match|not matching|different)|spelling|नाम\s*(मेल\s*नहीं|अलग|में\s*अंतर)|"
                      r"naam (galat|match nahi|alag)|mismatch in name", ["aadhaar", "bank_passbook"]),
    ("ekyc", r"e-?kyc|ekyc|kyc (pending|not done|incomplete)|ई-?केवाईसी|केवाईसी", ["aadhaar"]),
    ("land_record", r"land (record|details|verification)|khatauni|khasra|bhulekh|भू\s*(अभिलेख|लेख)|खतौनी|"
                    r"land (not|mismatch)|not a land ?holder|ज़मीन|जमीन", ["land_record"]),
    ("age", r"age (limit|criteria|not|above|below|exceed|proof)|over ?age|under ?age|उम्र|आयु\s*(सीमा|प्रमाण)|umar", ["age_proof"]),
    ("duplicate", r"duplicate|already (availed|applied|registered|benefited|receiving)|पहले से (लाभ|आवेदन|पंजीकृत)|"
                  r"dobara|double (benefit|application)", []),
    ("late", r"(after|beyond|past) (the )?(last|due|closing) date|deadline (passed|over)|late (application|submission)|"
             r"अंतिम\s*तिथि\s*(के\s*बाद|निकल)|last date nikal", []),
    ("wrong_office", r"wrong (district|block|office|jurisdiction)|other district|गलत\s*(जिला|ज़िला|ब्लॉक)|jurisdiction", ["domicile"]),
    ("photo_signature", r"photo(graph)? (not clear|unclear|invalid|missing)|signature (missing|mismatch|invalid)|"
                        r"फोटो\s*(साफ़?\s*नहीं|गलत)|हस्ताक्षर", ["photo"]),
    ("document_unclear", r"(not clear|unclear|illegible|blurr?(ed|y)|not readable|unreadable)|अस्पष्ट|साफ\s*नहीं|"
                         r"padha nahi ja", []),
    ("document_missing", r"(document|doc|documents|certificate)s? (missing|not (uploaded|attached|submitted|found))|"
                         r"incomplete (application|documents)|दस्तावेज़?\s*(अधूरे|नहीं|संलग्न\s*नहीं|कम)|"
                         r"kagaz (kam|nahi)|documents? (adhure|nahi lage)", []),
    ("not_eligible", r"not eligible|ineligible|does not (meet|fulfil)|criteria not met|अपात्र|पात्र\s*नहीं|eligible nahi", []),
]
# portal reason codes some states print instead of words ("Reason: 04"): used only with "reason"/"code" nearby
CODE_HINT = re.compile(r"(reason|code|कारण)\s*[:\-–]?\s*(\d{1,3})\b", re.I)

TEXT = {
    "en": {
        "income_certificate": ("Your income certificate was not accepted: it may be expired (most schemes want one issued "
                               "in the last 12 months), from the wrong office, or the income on it is above the limit.",
                               ["Get a fresh income certificate from the tehsil / e-District portal.",
                                "Check that the name matches your Aadhaar exactly.",
                                "If your income really is above the limit, this scheme can't be claimed; look at the plan for others."]),
        "caste_certificate": ("Your caste certificate was not accepted (expired, wrong format, or issued by an office the "
                              "department doesn't accept).", ["Get the caste certificate re-issued from the tehsil / e-District portal.",
                                                               "Use the state's online (digitally signed) certificate if available."]),
        "domicile": ("The department could not confirm that you live in the state / district.",
                     ["Get a domicile (residence) certificate from the tehsil / e-District portal.",
                      "Apply in the district where you actually live."]),
        "aadhaar_seeding": ("Your bank account is not linked (seeded) to Aadhaar for direct benefit transfer, so the payment "
                            "or application failed.", ["Visit your bank branch and ask for Aadhaar seeding / NPCI mapping for DBT.",
                                                       "After 2-3 days, check the status and ask the office to re-process."]),
        "bank_details": ("The bank details were wrong or the account is inactive (wrong IFSC / account number, or no "
                         "transactions for a long time).", ["Check the account number and IFSC on your passbook.",
                                                            "Make a small deposit or withdrawal to re-activate a dormant account.",
                                                            "Give the corrected details to the office / portal."]),
        "name_mismatch": ("Your name is spelt differently on two documents (e.g. Aadhaar vs bank account).",
                          ["Correct the spelling at the Aadhaar centre or the bank so both match.",
                           "Then re-apply or ask the office to update the record."]),
        "ekyc": ("e-KYC is pending: the scheme needs your Aadhaar-based verification first.",
                 ["Complete e-KYC with an Aadhaar OTP on the scheme portal, or with a fingerprint at a CSC."]),
        "land_record": ("Your land details could not be verified with the land records.",
                        ["Get an updated khatauni / land record from the tehsil or the state Bhulekh portal.",
                         "Make sure the land is in your name and the details match your application."]),
        "age": ("Your age did not match the scheme's age limit, or the age proof was not accepted.",
                ["Check the age limit on the official page.", "Give a birth certificate or school certificate as age proof."]),
        "duplicate": ("The department found an earlier application or benefit in your name.",
                      ["Ask the office whether an earlier application is still pending.",
                       "If you never got the benefit, file a complaint with your application number."]),
        "late": ("The application reached after the last date.", ["Note when the next window opens (see the portal "
                 "window tracker) and apply early next time."]),
        "wrong_office": ("The application went to the wrong district / block.", ["Re-apply in the district / block where you live."]),
        "photo_signature": ("The photo or signature was missing or not clear.", ["Upload a clear recent photo and signature and re-submit."]),
        "document_unclear": ("A document you uploaded could not be read.", ["Scan or photograph it again in good light, flat, all corners visible.",
                                                                           "Use the 'Check my document' button before uploading."]),
        "document_missing": ("A required document was missing.", ["See the document checklist on the scheme page and add what is missing."]),
        "not_eligible": ("The department decided you don't meet a condition, but the message doesn't say which one.",
                         ["Ask the office for the written reason: you have a right to it (RTI if they don't reply).",
                          "Re-check the conditions on the official page."]),
        "unknown": ("We couldn't tell the reason from this message.", ["Ask the office for the written reason.",
                                                                       "If you get no reply in 30 days, file an RTI."]),
        "reapply_yes": "The official page says you can apply again.", "reapply_no": "The official page says re-application is not allowed.",
        "reapply_unknown": "Check the official page or ask the office whether you can apply again.",
    },
    "hi": {
        "income_certificate": ("आपका आय प्रमाण पत्र स्वीकार नहीं हुआ: हो सकता है वह पुराना हो (ज़्यादातर योजनाएँ 12 महीने के अंदर "
                               "का माँगती हैं), गलत दफ़्तर से बना हो, या उस पर आय सीमा से ज़्यादा हो।",
                               ["तहसील / ई-डिस्ट्रिक्ट पोर्टल से नया आय प्रमाण पत्र बनवाएँ।", "देखें कि नाम आधार से बिल्कुल मिलता हो।",
                                "अगर आय सच में सीमा से ज़्यादा है, तो यह योजना नहीं मिलेगी; प्लान में दूसरी योजनाएँ देखें।"]),
        "caste_certificate": ("आपका जाति प्रमाण पत्र स्वीकार नहीं हुआ (पुराना, गलत फ़ॉर्मेट, या ऐसे दफ़्तर का जिसे विभाग नहीं मानता)।",
                              ["तहसील / ई-डिस्ट्रिक्ट पोर्टल से जाति प्रमाण पत्र दोबारा बनवाएँ।", "हो सके तो राज्य का ऑनलाइन (डिजिटल हस्ताक्षर वाला) प्रमाण पत्र लगाएँ।"]),
        "domicile": ("विभाग यह पक्का नहीं कर पाया कि आप इस राज्य / ज़िले में रहते हैं।",
                     ["तहसील / ई-डिस्ट्रिक्ट पोर्टल से निवास प्रमाण पत्र बनवाएँ।", "उसी ज़िले में आवेदन करें जहाँ आप रहते हैं।"]),
        "aadhaar_seeding": ("आपका बैंक खाता डीबीटी के लिए आधार से जुड़ा (सीड) नहीं है, इसलिए भुगतान या आवेदन रुका।",
                            ["बैंक शाखा जाकर डीबीटी के लिए आधार सीडिंग / NPCI मैपिंग करवाएँ।", "2-3 दिन बाद स्थिति देखें और दफ़्तर से दोबारा प्रोसेस करने को कहें।"]),
        "bank_details": ("बैंक विवरण गलत था या खाता बंद / निष्क्रिय है (गलत IFSC / खाता संख्या, या लंबे समय से लेन-देन नहीं)।",
                         ["पासबुक पर खाता संख्या और IFSC जाँचें।", "निष्क्रिय खाते में छोटा लेन-देन करके उसे चालू करें।", "सही विवरण दफ़्तर / पोर्टल पर दें।"]),
        "name_mismatch": ("दो दस्तावेज़ों में आपके नाम की स्पेलिंग अलग है (जैसे आधार और बैंक खाता)।",
                          ["आधार केंद्र या बैंक में स्पेलिंग ठीक करवाएँ ताकि दोनों मिलें।", "फिर दोबारा आवेदन करें या दफ़्तर से रिकॉर्ड अपडेट करवाएँ।"]),
        "ekyc": ("ई-केवाईसी बाकी है: योजना को पहले आधार से सत्यापन चाहिए।", ["योजना के पोर्टल पर आधार OTP से या CSC पर अंगूठा लगाकर ई-केवाईसी करें।"]),
        "land_record": ("आपकी ज़मीन का विवरण भूलेख से मेल नहीं खाया।", ["तहसील या राज्य के भूलेख पोर्टल से नई खतौनी लें।",
                                                                      "देखें कि ज़मीन आपके नाम है और विवरण आवेदन से मिलता है।"]),
        "age": ("आपकी उम्र योजना की आयु सीमा से मेल नहीं खाई, या आयु प्रमाण स्वीकार नहीं हुआ।",
                ["आधिकारिक पेज पर आयु सीमा देखें।", "आयु प्रमाण के लिए जन्म प्रमाण पत्र या स्कूल का प्रमाण पत्र दें।"]),
        "duplicate": ("विभाग को आपके नाम पर पहले का आवेदन या लाभ मिला।", ["दफ़्तर से पूछें कि पुराना आवेदन अभी लंबित तो नहीं।",
                                                                        "अगर लाभ कभी नहीं मिला, तो आवेदन संख्या के साथ शिकायत करें।"]),
        "late": ("आवेदन आख़िरी तारीख़ के बाद पहुँचा।", ["अगली बार पोर्टल कब खुलेगा यह नोट करें (पोर्टल विंडो ट्रैकर देखें) और जल्दी आवेदन करें।"]),
        "wrong_office": ("आवेदन गलत ज़िले / ब्लॉक में गया।", ["जहाँ आप रहते हैं उसी ज़िले / ब्लॉक में दोबारा आवेदन करें।"]),
        "photo_signature": ("फ़ोटो या हस्ताक्षर नहीं था या साफ़ नहीं था।", ["साफ़ नई फ़ोटो और हस्ताक्षर लगाकर दोबारा जमा करें।"]),
        "document_unclear": ("आपका कोई दस्तावेज़ पढ़ा नहीं जा सका।", ["अच्छी रोशनी में, सीधा रखकर, चारों कोने दिखाते हुए दोबारा फ़ोटो लें।",
                                                                     "अपलोड से पहले 'मेरा दस्तावेज़ जाँचें' बटन इस्तेमाल करें।"]),
        "document_missing": ("कोई ज़रूरी दस्तावेज़ नहीं लगा था।", ["योजना के पेज पर दस्तावेज़ सूची देखें और जो कम है वह लगाएँ।"]),
        "not_eligible": ("विभाग ने कहा कि आप कोई शर्त पूरी नहीं करते, पर कौन सी, यह नहीं लिखा।",
                         ["दफ़्तर से लिखित कारण माँगें: यह आपका हक़ है (जवाब न मिले तो RTI)।", "आधिकारिक पेज पर शर्तें दोबारा देखें।"]),
        "unknown": ("इस संदेश से कारण समझ नहीं आया।", ["दफ़्तर से लिखित कारण माँगें।", "30 दिन में जवाब न मिले तो RTI लगाएँ।"]),
        "reapply_yes": "आधिकारिक पेज के अनुसार आप दोबारा आवेदन कर सकते हैं।", "reapply_no": "आधिकारिक पेज के अनुसार दोबारा आवेदन की अनुमति नहीं है।",
        "reapply_unknown": "दोबारा आवेदन हो सकता है या नहीं, आधिकारिक पेज देखें या दफ़्तर से पूछें।",
    },
}
CODES = [c for c, _, _ in REASONS] + ["unknown"]
REAPPLY_YES = re.compile(r"(can|may|eligible to) (re-?apply|apply again)|re-?application (is )?(allowed|permitted)|"
                         r"दोबारा आवेदन कर सकते", re.I)
REAPPLY_NO = re.compile(r"(cannot|can not|not allowed to|shall not) (re-?apply|apply again)|re-?application (is )?not (allowed|permitted)|"
                        r"only once in (a|the) lifetime|once in a lifetime", re.I)


def match(text: str) -> Optional[Tuple[str, str]]:
    """(reason code, matched words) from the first pattern that fits, or None."""
    low = (text or "").lower()
    for code, pat, _ in REASONS:
        m = re.search(pat, low, re.I)
        if m:
            return code, m.group(0)
    return None


def _llm_code(text: str, llm: LLM) -> Optional[str]:
    prompt = ("A citizen got this message about a government scheme application. Which ONE reason code fits best? "
              f"Codes: {', '.join(CODES)}. Reply as JSON {{\"code\": \"...\"}}. Message:\n{text[:1500]}")
    try:
        data = llm.complete_json(prompt)
    except Exception:  # noqa: BLE001
        return None
    code = data.get("code") if isinstance(data, dict) else None
    return code if code in CODES else None


def can_reapply(scheme: Optional[Dict[str, Any]]) -> Optional[bool]:
    if not scheme:
        return None
    secs = scheme.get("sections") or {}
    text = " ".join(str(secs.get(k) or "") for k in ("eligibility", "exclusions", "application_process"))
    if REAPPLY_NO.search(text):
        return False
    if REAPPLY_YES.search(text):
        return True
    return None


def decode(text: str, scheme: Optional[Dict[str, Any]] = None, lang: str = "en", llm: Optional[LLM] = None) -> Dict[str, Any]:
    t = TEXT["hi" if lang == "hi" else "en"]
    hit = match(text)
    by, matched = ("pattern", hit[1]) if hit else (None, None)
    code = hit[0] if hit else None
    if not code:
        llm = llm or get_llm()
        if not llm.is_fake and (text or "").strip():
            code = _llm_code(text, llm)
            by = "llm" if code else None
    code = code or "unknown"
    docs = next((d for c, _, d in REASONS if c == code), [])
    reason, steps = t[code]
    re_ok = can_reapply(scheme)
    slug = (scheme or {}).get("slug")
    portal_code = CODE_HINT.search(text or "")
    return {
        "reason_code": code, "reason": reason, "fix_steps": steps, "matched": matched, "by": by or "none",
        "portal_code": portal_code.group(2) if portal_code else None,
        "documents": [{"doc_id": d, "label": label(d, lang)} for d in docs],
        "can_reapply": re_ok,
        "reapply_note": t["reapply_yes"] if re_ok else t["reapply_no"] if re_ok is False else t["reapply_unknown"],
        "source_url": (scheme or {}).get("source_url"),
        "actions": {"grievance": f"/grievance?slug={slug}" if slug else "/grievance",
                    "rti": f"/rejected?slug={slug}#rti" if slug else "/rejected#rti",
                    "plan": "/plan", "documents": "/result"},
    }
