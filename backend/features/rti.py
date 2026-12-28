"""Escalation Ladder + RTI application generator (F20).

    ladder(scheme, applied_on=date(2026, 9, 1), today=date(2026, 12, 19), lang="en")
      -> steps wait -> follow-up letter -> CPGRAMS complaint -> RTI -> first appeal -> second appeal, each with
         `available_from` (a date when applied_on is known, else null + "day N"), `status` (now / later), and the
         legal basis with its source (data/rti_rules.json), or "suggested" when it is a fair-chance gap, not law.

    rti_letter(scheme, application_date="2026-09-01", lang="hi")
      -> a ready-to-print request under Section 6(1) of the RTI Act, 2005, to the PIO of the scheme's department,
         asking for status, daily progress, the officers handling it and the time limit for a decision.

The citizen's name, address and application number stay as [brackets]: we never ask for or store them.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from backend.features.journey import data_file

PLACEHOLDER = {
    "en": {"name": "[Your full name]", "address": "[Your full postal address]", "ref": "[application / reference number]",
           "date": "[date of application]", "phone": "[optional: phone or email for the reply]",
           "dept": "[Department running the scheme]", "sign": "[Signature]", "today": "[Date]", "place": "[Place]"},
    "hi": {"name": "[आपका पूरा नाम]", "address": "[आपका पूरा डाक पता]", "ref": "[आवेदन / संदर्भ संख्या]",
           "date": "[आवेदन की तारीख़]", "phone": "[वैकल्पिक: जवाब के लिए फ़ोन या ईमेल]",
           "dept": "[योजना चलाने वाला विभाग]", "sign": "[हस्ताक्षर]", "today": "[तारीख़]", "place": "[स्थान]"},
}

STEP_TEXT = {
    "en": {
        "wait": ("Wait and check the status", "Check the status on the portal or at the office. Keep your receipt / reference number safe."),
        "follow_up": ("Write a follow-up letter", "Give a short written reminder at the office (keep a stamped copy as proof)."),
        "cpgrams": ("File a complaint on CPGRAMS", "Online public grievance portal of the Government of India; state schemes also have state portals."),
        "rti": ("File an RTI application", "Ask in writing for the status, daily progress record and the officers handling your file. The PIO must reply within {reply} days (Section {reply_sec})."),
        "first_appeal": ("File the first appeal", "No reply in {reply} days, or an unsatisfactory one? Appeal to the officer senior to the PIO within {fa} days (Section {fa_sec})."),
        "second_appeal": ("Second appeal to the Information Commission", "If the first appeal is not decided or you are not satisfied, appeal to the Central / State Information Commission within {sa} days (Section {sa_sec})."),
        "suggested": "Suggested gap to give the office a fair chance (not a legal deadline).",
        "law": "Legal time limit",
    },
    "hi": {
        "wait": ("इंतज़ार करें और स्थिति देखें", "पोर्टल या दफ़्तर में स्थिति देखें। रसीद / संदर्भ संख्या संभालकर रखें।"),
        "follow_up": ("याद-दिहानी पत्र दें", "दफ़्तर में छोटा लिखित पत्र दें (मुहर लगी कॉपी सबूत के तौर पर रखें)।"),
        "cpgrams": ("CPGRAMS पर शिकायत करें", "भारत सरकार का ऑनलाइन शिकायत पोर्टल; राज्य योजनाओं के लिए राज्य के पोर्टल भी हैं।"),
        "rti": ("RTI आवेदन लगाएँ", "लिखकर अपने आवेदन की स्थिति, रोज़ की प्रगति और फ़ाइल देखने वाले अधिकारियों के नाम माँगें। PIO को {reply} दिन में जवाब देना होता है (धारा {reply_sec})।"),
        "first_appeal": ("प्रथम अपील करें", "{reply} दिन में जवाब नहीं या जवाब ठीक नहीं? {fa} दिन के अंदर PIO के वरिष्ठ अधिकारी को अपील करें (धारा {fa_sec})।"),
        "second_appeal": ("सूचना आयोग में द्वितीय अपील", "प्रथम अपील पर फ़ैसला न हो या आप संतुष्ट न हों, तो {sa} दिन के अंदर केंद्रीय / राज्य सूचना आयोग में अपील करें (धारा {sa_sec})।"),
        "suggested": "दफ़्तर को उचित समय देने के लिए सुझाया गया अंतर (कानूनी समय-सीमा नहीं)।",
        "law": "कानूनी समय-सीमा",
    },
}


def rules() -> Dict[str, Any]:
    return data_file("rti_rules.json")


def _fmt_vars() -> Dict[str, Any]:
    f = rules()["facts"]
    return {"reply": f["reply_days"]["value"], "reply_sec": f["reply_days"]["section"],
            "fa": f["first_appeal_days"]["value"], "fa_sec": f["first_appeal_days"]["section"],
            "sa": f["second_appeal_days"]["value"], "sa_sec": f["second_appeal_days"]["section"]}


def ladder(scheme: Optional[Dict[str, Any]], applied_on: Optional[date] = None, today: Optional[date] = None,
           lang: str = "en", rti_filed_on: Optional[date] = None) -> Dict[str, Any]:
    """Steps with dates. The appeals count from the day the RTI was actually filed (Section 19(1)), not from the
    scheme application: with `rti_filed_on` they get real dates, without it they read "30 days after you file"."""
    t = STEP_TEXT["hi" if lang == "hi" else "en"]
    rel = RELATIVE["hi" if lang == "hi" else "en"]
    today = today or date.today()
    v = _fmt_vars()
    offsets: Dict[str, int] = {"applied": 0}        # suggested day counted from the application
    after_rti: Dict[str, int] = {"rti": 0}           # days counted from the RTI filing (the law's clock)
    steps: List[Dict[str, Any]] = []
    for row in rules()["ladder"]:
        day = offsets[row["from"]] + row["after_days"]
        offsets[row["id"]] = day
        chained = row["from"] in after_rti and row["id"] != "rti"
        if row["id"] == "rti":
            when = rti_filed_on or (applied_on + timedelta(days=day) if applied_on else None)
        elif chained:
            rel_days = after_rti[row["from"]] + row["after_days"]
            after_rti[row["id"]] = rel_days
            when = rti_filed_on + timedelta(days=rel_days) if rti_filed_on else None
        else:
            when = applied_on + timedelta(days=day) if applied_on else None
        title, detail = t[row["id"]]
        steps.append({
            "id": row["id"], "title": title, "detail": detail.format(**v), "day": day,
            "counts_from": "rti_filed" if chained else "applied",
            "when_text": rel.format(n=after_rti[row["id"]]) if chained and not when else None,
            "available_from": when.isoformat() if when else None,
            "status": None if not when else ("now" if when <= today else "later"),
            "basis": row["basis"], "basis_note": t[row["basis"]], "source_url": row.get("source_url"),
            "action": {"follow_up": "grievance", "cpgrams": "grievance", "rti": "rti"}.get(row["id"]),
        })
    current = next((s["id"] for s in reversed(steps) if s["status"] == "now"), None)
    return {"slug": (scheme or {}).get("slug"), "scheme": (scheme or {}).get("name"),
            "applied_on": applied_on.isoformat() if applied_on else None,
            "rti_filed_on": rti_filed_on.isoformat() if rti_filed_on else None, "today": today.isoformat(),
            "current_step": current, "steps": steps, "cpgrams_url": "https://pgportal.gov.in/",
            "rti_online_url": rules()["facts"]["online_central"]["value"]}


RELATIVE = {"en": "{n} days after you file your RTI", "hi": "RTI दाख़िल करने के {n} दिन बाद"}


def _department(scheme: Dict[str, Any], lang: str) -> str:
    dept = (scheme.get("ministry") or scheme.get("department") or "").strip()
    if dept and not is_central(scheme) and scheme["state"].lower() not in dept.lower():
        dept = f"{dept}, {scheme['state']}"
    return dept or PLACEHOLDER[lang]["dept"]


def is_central(scheme: Dict[str, Any]) -> bool:
    return str(scheme.get("state") or "ALL").strip().upper() in ("ALL", "CENTRAL", "")


def fee_note(scheme: Dict[str, Any], lang: str = "en") -> Dict[str, Any]:
    f = rules()["facts"]
    fee = f["central_fee_inr"]["value"]
    if lang == "hi":
        text = (f"केंद्रीय सरकारी विभागों के लिए शुल्क ₹{fee} है। गरीबी रेखा से नीचे (BPL) के आवेदकों से शुल्क नहीं लिया जाता: "
                "BPL कार्ड / प्रमाण पत्र की कॉपी लगाएँ। राज्य के विभागों का शुल्क अलग हो सकता है। "
                f"केंद्रीय विभागों के लिए ऑनलाइन: {f['online_central']['value']}")
    else:
        text = (f"Fee: ₹{fee} for central public authorities. Applicants below the poverty line pay no fee: attach a copy "
                "of your BPL card / certificate. State departments may charge a different fee. "
                f"For central departments you can file online at {f['online_central']['value']}")
    return {"text": text, "central": is_central(scheme), "fee_inr": fee,
            "sources": sorted({f[k]["source_url"] for k in ("central_fee_inr", "bpl_exempt", "bpl_proof", "state_fee_differs")}),
            "verify": bool(f["central_fee_inr"].get("verify"))}


def rti_letter(scheme: Dict[str, Any], application_date: Optional[str] = None,
               ref_placeholder: Optional[str] = None, lang: str = "en") -> Dict[str, Any]:
    lang = "hi" if lang == "hi" else "en"
    p = PLACEHOLDER[lang]
    f = rules()["facts"]
    sec, reply = f["request_section"]["value"], f["reply_days"]["value"]
    dept = _department(scheme, lang)
    applied = application_date or p["date"]
    ref = ref_placeholder if ref_placeholder and ref_placeholder.startswith("[") else p["ref"]   # never a real number
    name = scheme.get("name") or scheme.get("slug")
    if lang == "hi":
        subject = f"सूचना का अधिकार अधिनियम, 2005 की धारा {sec} के तहत सूचना हेतु आवेदन: {name}"
        body = [
            "सेवा में,", "लोक सूचना अधिकारी,", dept, "",
            f"विषय: {subject}", "",
            "महोदय / महोदया,",
            f"मैंने {name} के तहत दिनांक {applied} को आवेदन किया था (आवेदन / संदर्भ संख्या: {ref})। "
            f"सूचना का अधिकार अधिनियम, 2005 की धारा {sec} के तहत कृपया मुझे निम्नलिखित सूचना दें:",
            "1. मेरे उपरोक्त आवेदन की वर्तमान स्थिति।",
            "2. मेरे आवेदन पर हुई कार्यवाही का दिन-प्रतिदिन का प्रगति विवरण (किस अधिकारी के पास कब पहुँचा और क्या कार्यवाही हुई)।",
            "3. जिन अधिकारियों / कर्मचारियों के पास मेरा आवेदन रहा या है, उनके नाम और पदनाम।",
            "4. नियमों के अनुसार ऐसे आवेदन पर निर्णय की समय-सीमा, और उस नियम / आदेश की प्रति।",
            "5. यदि आवेदन अस्वीकृत हुआ है, तो अस्वीकृति का लिखित कारण और आदेश की प्रति।",
            "",
            f"धारा 6(2) के अनुसार, मुझे सूचना माँगने का कारण बताने की आवश्यकता नहीं है। कृपया धारा 7(1) के अनुसार {reply} दिन के अंदर सूचना दें।",
            "आवेदन शुल्क: [₹10 का पोस्टल ऑर्डर / डिमांड ड्राफ़्ट / नकद रसीद संलग्न] या [मैं BPL श्रेणी में हूँ, BPL कार्ड की प्रति संलग्न]",
            "",
            f"नाम: {p['name']}", f"पता: {p['address']}", f"संपर्क: {p['phone']}",
            f"दिनांक: {p['today']}", f"स्थान: {p['place']}", p["sign"],
        ]
    else:
        subject = f"Application for information under Section {sec} of the Right to Information Act, 2005: {name}"
        body = [
            "To,", "The Public Information Officer,", dept, "",
            f"Subject: {subject}", "",
            "Sir / Madam,",
            f"I applied under {name} on {applied} (application / reference number: {ref}). Under Section {sec} of the "
            "Right to Information Act, 2005, please provide the following information:",
            "1. The current status of my above application.",
            "2. The daily progress record of action taken on my application (on which date it reached which officer and what action was taken).",
            "3. The names and designations of the officers / staff with whom my application was or is pending.",
            "4. The time limit prescribed for a decision on such applications, with a copy of the rule / order prescribing it.",
            "5. If the application was rejected, the written reasons and a copy of the order.",
            "",
            f"Under Section 6(2) I am not required to give reasons for this request. Please provide the information within {reply} days as required by Section 7(1).",
            "Application fee: [Rs 10 postal order / demand draft / cash receipt attached] OR [I belong to the BPL category; copy of BPL card attached]",
            "",
            f"Name: {p['name']}", f"Address: {p['address']}", f"Contact: {p['phone']}",
            f"Date: {p['today']}", f"Place: {p['place']}", p["sign"],
        ]
    return {"slug": scheme.get("slug"), "lang": lang, "subject": subject, "letter": "\n".join(body),
            "addressed_to": dept, "section": sec, "fee": fee_note(scheme, lang),
            "act_source_url": rules()["act"]["source_url"], "source_url": scheme.get("source_url"),
            "placeholders": [v for k, v in p.items() if k not in ("dept",)]}


def rti_pdf(letter: Dict[str, Any]) -> bytes:
    """English letter as an A4 PDF (the built-in PDF font has no Indian scripts: Hindi users get the copy text)."""
    from backend.features.batches import _latin
    from backend.features.pdfdoc import Document, wrap
    left, width, bottom = 60.0, 475.0, 790.0
    doc = Document("RTI application")
    page, y = doc.page(), 70.0
    for para in letter["letter"].split("\n") + ["", _latin(letter["fee"]["text"])]:
        lines = wrap(_latin(para), 10.5, width) or [""]
        for ln in lines:
            if y > bottom:
                page, y = doc.page(), 70.0
            page.text(left, y, ln, 10.5, "F2" if para.startswith("Subject:") else "F1")
            y += 15
    return doc.output()
