"""Which schemes exclude each other: regex rules over the official exclusions / eligibility text (F17).

    find_conflicts(text, known_names={slug: name}) -> [{"type": "category", "value": "pension", "evidence": "..."}]
    kinds(scheme) -> {"pension"}      what kind of benefit a scheme is (for category conflicts)
    conflict_edges(schemes) -> {(slug_a, slug_b): evidence}   symmetric edges among the person's schemes

Every conflict carries `evidence`: the official sentence it came from. No sentence, no conflict.
Extraction runs offline (python -m ingest.conflicts) and is stored as criteria._conflicts =
{"by": "regex" | "llm" | "none", "items": [...]}; the optimizer only reads what is stored.
"""
from __future__ import annotations

from backend.core.text import AbbrevSplitter

import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

CATEGORIES = ("pension", "scholarship", "housing", "lpg", "maternity", "insurance", "unemployment_allowance",
              "marriage_assistance")

# kind -> words in a scheme's name / category that mark it as that kind of benefit
KIND_WORDS = {
    "pension": r"pension|पेंशन|vridha|vriddha|वृद्धावस्था|old age allowance|widow allowance",
    "scholarship": r"scholarship|छात्रवृत्ति|fellowship|stipend",
    "housing": r"awas|आवास|housing|house construction|pucca house",
    "lpg": r"\blpg\b|ujjwala|उज्ज्वला|gas connection",
    "maternity": r"matru|मातृ|maternity|janani|जननी|pregnan",
    "insurance": r"bima|बीमा|insurance",
    "unemployment_allowance": r"unemployment allowance|berozgari bhatta|बेरोजगारी भत्ता",
    "marriage_assistance": r"vivah|विवाह|marriage|shaadi|kanyadan|कन्यादान",
}

_NOT = r"(?:not|no|neither|nor|shall not|should not|must not|cannot|can't|ineligible|excluded|not eligible)"
_GET = r"(?:receiv\w*|avail\w*|gett\w*|draw\w*|benefit\w*|beneficiar\w*|in receipt of|covered)"
# (category, pattern) — a negation near "any other <kind>" or "<kind> from any other source"
RULES: List[Tuple[str, str]] = [
    ("pension", rf"{_NOT}[^.;]{{0,60}}{_GET}[^.;]{{0,40}}(?:any )?(?:other )?(?:\w+ )?pension|any other pension|"
                rf"already (?:a )?pension(?:er)?|other pension scheme|pension from any other|"
                r"किसी (?:अन्य|और) पेंशन|अन्य पेंशन|पहले से (?:किसी )?(?:अन्य )?पेंशन"),
    ("scholarship", rf"{_NOT}[^.;]{{0,60}}{_GET}[^.;]{{0,40}}(?:any )?other scholarship|any other scholarship|"
                    r"other scholarship (?:or|/) stipend|more than one scholarship|"
                    r"किसी अन्य छात्रवृत्ति|अन्य छात्रवृत्ति"),
    ("housing", rf"{_NOT}[^.;]{{0,60}}{_GET}[^.;]{{0,60}}(?:any )?(?:other )?(?:housing|awas|house) scheme|"
                r"already (?:own|owns|has|have) a pucca house|availed (?:assistance|benefit) under any (?:other )?housing|"
                r"किसी (?:अन्य )?आवास योजना"),
    ("lpg", r"already (?:has|have|having) an? lpg connection|no lpg connection in the (?:name|household)|"
            r"पहले से (?:कोई )?एलपीजी"),
    ("maternity", rf"{_NOT}[^.;]{{0,60}}{_GET}[^.;]{{0,40}}(?:any )?other maternity|other maternity benefit"),
    ("unemployment_allowance", r"any other unemployment allowance|other unemployment allowance"),
    ("marriage_assistance", rf"{_NOT}[^.;]{{0,60}}{_GET}[^.;]{{0,40}}(?:any )?other (?:marriage|vivah)"),
]
# "not availing benefit under any other scheme of the same nature / department"
SAME_KIND = re.compile(rf"{_NOT}[^.;]{{0,60}}{_GET}[^.;]{{0,60}}(?:any )?(?:other|similar) (?:central |state )?"
                       r"(?:government )?scheme(?:s)? (?:of|with) (?:the )?(?:same|similar) (?:nature|purpose|kind|type)|"
                       r"same benefit under any other scheme|similar benefit from any other|"
                       r"इसी प्रकार की किसी अन्य योजना", re.I)

_SENT = AbbrevSplitter(re.compile(r"(?<=[.;!?।])\s+|(?<=[a-z0-9)][.;])(?=[A-Z(])|\n+|\s+[•●▪]\s*|\s+-\s+(?=[A-Z])|"
                                  r"(?<=[a-z])(?=(?:Exclusions|Eligibility)\b)"))
_HEADER = re.compile(r"^[^|\n]{3,200}\|\s*(?:Exclusions|Eligibility|Eligibility Criteria)\s*:\s*(?:Exclusions\s*)?", re.I)


def sentences(text: str) -> List[str]:
    """Split official text into sentences; chunk headers ("<scheme name> | Eligibility:") are removed first."""
    lines = [_HEADER.sub("", ln) for ln in (text or "").split("\n")]
    return [s.strip(" -•\t") for s in _SENT.split("\n".join(lines)) if len(s.strip()) > 8]


def kinds(scheme: Dict[str, Any]) -> Set[str]:
    text = f"{scheme.get('name') or ''} {scheme.get('name_hi') or ''} {scheme.get('category') or ''}".lower()
    return {k for k, pat in KIND_WORDS.items() if re.search(pat, text)}


def find_conflicts(text: str, own: Optional[Dict[str, Any]] = None,
                   known_names: Optional[Dict[str, str]] = None) -> List[Dict[str, str]]:
    """Conflicts stated in `text` (exclusions + eligibility). `own` = the scheme itself (for "same kind" rules),
    `known_names` = {slug: name} of other schemes, matched when a sentence names one next to a negation."""
    out: List[Dict[str, str]] = []
    seen = set()

    def add(kind: str, value: str, sent: str) -> None:
        if (kind, value) not in seen:
            seen.add((kind, value))
            out.append({"type": kind, "value": value, "evidence": sent[:400]})

    own_slug = (own or {}).get("slug")
    own_name = ((own or {}).get("name") or "").strip().lower()
    for sent in sentences(text):
        low = sent.lower()
        for cat, pat in RULES:
            if re.search(pat, low, re.I):
                add("category", cat, sent)
        if SAME_KIND.search(low):
            for k in kinds(own or {}):
                add("category", k, sent)
        if known_names and re.search(_NOT, low):
            for slug, name in known_names.items():
                if slug != own_slug and len(name) >= 8 and name.strip().lower() != own_name and name.lower() in low:
                    add("scheme", slug, sent)
    return out


def stored(scheme: Dict[str, Any]) -> List[Dict[str, str]]:
    c = (scheme.get("criteria") or {}).get("_conflicts") or {}
    items = c.get("items") if isinstance(c, dict) else c
    return [i for i in (items or []) if isinstance(i, dict) and i.get("evidence")]


def conflict_edges(schemes: Iterable[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, str]]:
    """{(a, b): {"evidence", "source": slug whose text says it}} for every clashing pair, a < b."""
    schemes = list(schemes)
    by_slug = {s["slug"]: s for s in schemes}
    kind_of = {s["slug"]: kinds(s) for s in schemes}
    edges: Dict[Tuple[str, str], Dict[str, str]] = {}
    for s in schemes:
        for c in stored(s):
            if c["type"] == "category":
                # "must not be drawing any other pension": clashes with every pension-kind scheme the person has
                targets = [t for t in by_slug if t != s["slug"] and c["value"] in kind_of[t]]
            elif c["type"] == "scheme":
                targets = [c["value"]] if c["value"] in by_slug and c["value"] != s["slug"] else []
            else:
                targets = []
            for t in targets:
                key = tuple(sorted((s["slug"], t)))
                edges.setdefault(key, {"evidence": c["evidence"], "source": s["slug"]})
    return edges
