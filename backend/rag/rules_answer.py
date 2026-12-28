"""An answer written from the rule engine's matches, for when retrieval or the LLM comes back empty.

The rule engine already knows which schemes fit the person (official criteria, deterministic). If the LLM then says
"I couldn't find this in official sources", the reply contradicts the cards right under it. So whenever the engine
has matches, the reply is built from them instead: no LLM, every line is a rule-engine fact with the scheme's
official link on its card.

    topic_filter(verdicts, schemes_by_id, "vidhwa pension", "widow pension") -> the verdicts about that need
    build(ranked_briefs, maybe_count, follow_up, lang) -> answer text
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from backend.core.lang import STOPWORDS
from backend.rag.store import tokenize

# Hindi / Hinglish need words -> words found in English scheme names
TOPIC_WORDS = {
    "vidhwa": "widow", "vidhva": "widow", "विधवा": "widow", "pension": "pension", "पेंशन": "pension",
    "vridha": "old age", "vriddha": "old age", "budhapa": "old age", "बुढ़ापा": "old age", "वृद्धा": "old age",
    "kisan": "farmer", "किसान": "farmer", "chhatravritti": "scholarship", "scholarship": "scholarship",
    "छात्रवृत्ति": "scholarship", "ghar": "housing", "awas": "housing", "आवास": "housing", "makan": "housing",
    "beti": "girl", "बेटी": "girl", "ladki": "girl", "shaadi": "marriage", "शादी": "marriage", "vivah": "marriage",
    "loan": "loan", "karz": "loan", "ऋण": "loan", "ilaj": "health", "इलाज": "health", "bimari": "health",
    "gas": "lpg", "cylinder": "lpg", "rashan": "ration", "राशन": "ration", "divyang": "disability",
    "viklang": "disability", "दिव्यांग": "disability", "naukri": "employment", "rozgar": "employment",
    "रोज़गार": "employment", "garbhvati": "maternity", "गर्भवती": "maternity",
}
GENERIC = {"scheme", "yojana", "yojna", "chahiye", "need", "want", "mujhe", "help", "madad", "sahayata", "मदद",
           "चाहिए", "योजना", "मुझे", "government", "sarkari", "सरकारी"}

T = {
    "en": {"intro": "From your details, the official rules say these fit you:",
           "intro_topic": "From your details, the official rules say these {topic} schemes fit you:",
           "maybe": "{n} more may fit once you answer a few questions.",
           "amount": "about ₹{amt:,} a year", "why": "why", "apply": "Tap a card below for documents and the official link."},
    "hi": {"intro": "आपकी जानकारी के हिसाब से, आधिकारिक नियमों के अनुसार ये योजनाएँ आप पर लागू होती हैं:",
           "intro_topic": "आपकी जानकारी के हिसाब से, आधिकारिक नियमों के अनुसार ये योजनाएँ ({topic}) आप पर लागू होती हैं:",
           "maybe": "कुछ सवालों के जवाब देने पर {n} और योजनाएँ मिल सकती हैं।", "amount": "लगभग ₹{amt:,} सालाना",
           "why": "क्यों", "apply": "दस्तावेज़ और आधिकारिक लिंक के लिए नीचे का कार्ड खोलें।"},
    "hinglish": {"intro": "Aapki jaankari ke hisaab se, official niyamon ke anusaar ye yojanayein aap par laagu hoti hain:",
                 "intro_topic": "Aapki jaankari ke hisaab se, official niyamon ke anusaar ye ({topic}) yojanayein aap "
                                "par laagu hoti hain:",
                 "maybe": "Kuch sawaalon ke jawab dene par {n} aur yojanayein mil sakti hain.",
                 "amount": "lagbhag ₹{amt:,} saalana", "why": "kyon",
                 "apply": "Documents aur official link ke liye neeche ka card kholiye."},
}
MAYBE_HEAD = {"en": "These may fit (we need a few more details):", "hi": "ये भी मिल सकती हैं (कुछ और जानकारी चाहिए):",
              "hinglish": "Ye bhi mil sakti hain (kuch aur jaankari chahiye):"}


def topic_terms(*texts: Optional[str]) -> set:
    terms = set()
    for text in texts:
        for tok in tokenize(text or ""):
            tok = tok.lower()
            if tok in GENERIC or tok in STOPWORDS or len(tok) < 3:
                continue
            mapped = TOPIC_WORDS.get(tok)
            terms |= set((mapped or tok).split())
    return terms


def topic_filter(verdicts: List[Any], by_id: Dict[int, Dict[str, Any]], *texts: Optional[str]) -> List[Any]:
    """Verdicts whose scheme name or category shares a word with the question's need (all of them when the
    question names no particular need)."""
    terms = topic_terms(*texts)
    if not terms:
        return list(verdicts)
    scored = []
    for v in verdicts:
        s = by_id.get(v.scheme_id) or {}
        words = {w.lower() for w in tokenize(f"{s.get('name', '')} {s.get('category') or ''}")}
        words |= {"old", "age"} if re.search(r"old ?age|vridh", s.get("name", ""), re.I) else set()
        words |= {"girl"} if re.search(r"kanya|beti|balika|girl", s.get("name", ""), re.I) else set()
        n = len(terms & words)
        if n:
            scored.append((n, v))
    best = max((n for n, _ in scored), default=0)
    # "widow pension": widow pensions, not every pension; one-word needs keep every match
    return [v for n, v in scored if n == best]


def build(top: List[Dict[str, Any]], maybe: List[Dict[str, Any]], maybe_count: int,
          follow_up: Optional[Dict[str, Any]], lang: str = "en", topic: Optional[str] = None) -> str:
    t = T.get(lang, T["en"])
    lines: List[str] = []
    if top:
        lines.append(t["intro_topic"].format(topic=topic) if topic else t["intro"])
        for i, s in enumerate(top, start=1):
            amt = f" ({t['amount'].format(amt=s['value'])})" if s.get("value") else ""
            why = "; ".join((s.get("reasons") or [])[:3])
            lines.append(f"{i}. {s['name']}{amt}" + (f": {why}" if why else ""))
    if maybe and not top:
        lines.append(MAYBE_HEAD.get(lang, MAYBE_HEAD["en"]))
        for i, s in enumerate(maybe[:3], start=1):
            lines.append(f"{i}. {s['name']}")
    rest = maybe_count - (0 if top else min(len(maybe), 3))
    if rest > 0:
        lines.append(t["maybe"].format(n=rest))
    if follow_up and follow_up.get("question"):
        lines.append(follow_up["question"])
    lines.append(t["apply"])
    return "\n".join(lines)
