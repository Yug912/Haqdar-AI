""""Why this result": every condition the rule engine checked for one scheme, as ✅ / ❌ / ❓, each next to the official
sentence it comes from (the scheme's eligibility text on myScheme), so a person can see it isn't a guess.

    explain(scheme, profile, lang) -> {"slug", "name", "verdict", "source_url",
                                       "checks": [{"field", "status": ok|fail|unknown, "text", "official"?}]}
"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

from backend.features.scheme_extras import FIELD_CUES, _SENT, evidence
from backend.rules import special
from backend.rules.engine import evaluate_one

# extra fields -> the pattern that finds their sentence in the official text
EXTRA_CUES = {
    "family_death": special.BEREAVEMENT, "labour_card": special.REGISTERED_WORKER, "marriage_planned": special.MARRIAGE,
    "pregnant": special.MATERNITY, "education": special.RESEARCH_LINE, "children": special.WARDS,
    "girl_children": special.GIRL_CHILD, "occupation": re.compile(FIELD_CUES["occupation"], re.I),
    "state": re.compile(FIELD_CUES["states"], re.I), "organisation": special.ORGANISATION,
}


def _sentence(text: str, pattern) -> Optional[str]:
    for s in _SENT.split(re.sub(r"\s+", " ", text or "")):
        s = s.strip()
        if len(s) > 8 and pattern.search(s):
            return s[:400]
    return None


def explain(scheme: Dict[str, Any], profile: Dict[str, Any], lang: str = "en") -> Dict[str, Any]:
    v = evaluate_one(profile, scheme, lang)
    secs = scheme.get("sections") or {}
    text = " ".join(x for x in (secs.get("eligibility"), secs.get("exclusions")) if x)
    found = evidence(scheme.get("criteria") or {}, text)
    checks = []
    for c in v.checks:
        item = dict(c)
        fld = c["field"]
        if fld == "_text":                    # an official condition the engine can't check: it is its own source
            item["official"] = c["text"]
        else:
            official = found.get("states" if fld == "state" else fld)
            if not official and fld in EXTRA_CUES:
                official = _sentence(text, EXTRA_CUES[fld])
            if official:
                item["official"] = official
        checks.append(item)
    return {"slug": scheme["slug"], "name": scheme["name"], "verdict": v.verdict, "missing": v.missing,
            "source_url": scheme.get("source_url"), "checks": checks,
            "note": "Checked by fixed rules against the official eligibility text; the department decides."}
