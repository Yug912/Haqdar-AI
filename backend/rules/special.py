"""Special conditions: who a scheme is really for, beyond the structured criteria.

Most schemes carry free-text conditions the criteria fields can't hold (criteria._not_expressible, written from the
official eligibility text), and some say who they are for only in their name. Read together, they tell the engine
that "Indo-French Postdoctoral Research Programme for Women in Science" is for researchers with a PhD, that "Social
Security for Tea Plantation Workers in Assam" is for tea workers in Assam, and that "Assistance to Voluntary
Organizations" isn't for individuals at all. Without this, a 42-year-old widow matched all three as "eligible".

    requirements(scheme) -> {"requires": [req, ...], "open": [condition text the engine still can't check]}

req = {"key": "researcher", "field": "occupation", "op": "any_of", "values": [...]}   occupation (with implications)
      {"key": "family_death", "field": "family_death", "op": "true"}                    a yes/no profile field
      {"key": "children", "field": "children", "op": "min", "value": 1}                  a count
      {"key": "education", "field": "education", "op": "min_level", "value": "postgraduate"}
      {"key": "region", "field": "state", "op": "any_of", "values": ["Assam"]}           a state named in the text
      {"key": "organisation", "op": "never"}                                             not for individuals

The engine checks each one like any other condition: unknown -> "maybe" + the field is asked; known and wrong ->
"no". Deterministic (regular expressions over official text), so the TypeScript offline engine gets the same list
precomputed in its bundle (criteria._requires / _open) and never needs these patterns.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from backend.core.states import STATES

EDUCATION_LEVELS = ["none", "primary", "secondary", "higher_secondary", "graduate", "postgraduate"]

# Conditions that say nothing the profile could contradict (or that the structured criteria already cover).
TRIVIAL = re.compile(
    r"\b(citizen|resident|domicile|native|bona ?fide|bank account|savings account|aadhaa?r|mobile number|"
    r"must be a widow|should be a widow|widow(s)? only|applicant must be (a )?(woman|female)|"
    r"not (be )?(an )?income[- ]tax|income tax payer|not (be )?receiving (any )?(other |similar )?(pension|benefit)|"
    r"not (be )?(availing|getting) (any )?(other|similar)|below (the )?poverty|bpl|ration card|"
    r"one (connection|application) per|only once|apply (online|offline)|within the prescribed|valid documents?)\b", re.I)

# (key, pattern over name + condition lines, requirement). Order matters only for readability.
OCC_FROM_NAME: List[Tuple[str, str, List[str]]] = [
    ("fisherman", r"\b(fisher(man|men|folk|ies)?|matsya|machhua?ra|fishing)\b", ["fisherman"]),
    ("weaver", r"\b(weavers?|handloom|bunkar|powerloom)\b", ["weaver"]),
    ("artisan", r"\b(artisans?|craftsm[ae]n|handicraft|vishwakarma|karigar)\b", ["artisan", "weaver"]),
    ("street_vendor", r"\b(street vendors?|hawkers?|svanidhi|rehri|patri)\b", ["street_vendor"]),
    ("sportsperson", r"\b(sports ?persons?|athletes?|players?|khiladi|khel|sportsm[ae]n|sports? (talent|scholarship))\b",
     ["sportsperson"]),
    ("journalist", r"\b(journalists?|patrakar|media persons?)\b", ["journalist"]),
    ("lawyer", r"\b(advocates?|lawyers?)\b", ["lawyer"]),
    ("artist", r"\b(artistes?|artists?|kalakar|folk art|performing art)\b", ["artist"]),
    ("safai", r"\b(safai karamchari|manual scaveng\w*|sanitation (workers?|ecosystem)|sewer|septic|namaste|"
              r"cleaning and prone|unclean occupations?)\b", ["safai_karamchari"]),
    ("farmer", r"\b(kisan|kisaan|farmers?|krishak|krishi|agricultur\w*|horticultur\w*|crop|kheti)\b",
     ["farmer", "dairy_farmer"]),
    ("dairy", r"\b(dairy|milk producers?|pashupalak|animal husbandry|livestock|cattle)\b", ["dairy_farmer", "farmer"]),
    ("teacher", r"\b(teachers?|shikshak|faculty members?)\b", ["teacher", "researcher"]),
    ("health_worker", r"\b(asha|anganwadi workers?|health workers?|nurses?|doctors?)\b", ["health_worker"]),
]

RESEARCH = re.compile(r"\b(ph\.? ?d|doctoral|post-?doc\w*|research(ers?)?|scientists?|fellowships?|"
                      r"women in science|visiting (scientist|faculty|professor)|sabbatical)\b", re.I)
RESEARCH_LINE = re.compile(r"\b(ph\.? ?d|doctoral|post-?doc\w*|scientists?|researchers?|research (project|work|"
                           r"fellow\w*|experience|institut\w*))\b", re.I)
STUDENT_LINE = re.compile(r"\b((must|should) be (a )?(regular |bona ?fide )?students?|studying in|enrol+ed in|"
                          r"pursuing|admission in|passed class|class (8|9|10|11|12)(th)?)\b", re.I)
ORGANISATION = re.compile(
    r"\b(voluntary organi[sz]ations?|ngos?|non-governmental|organi[sz]ation (must|should|shall)|"
    r"registered under (the )?societies|societies registration|trusts? (registered|must)|"
    r"institutions? (must|should|shall)|implementing agenc|gram panchayats? (must|should)|"
    r"(assistance|grants?) to (voluntary|ngo|institution|organi[sz]ation|state governments?|universities)|"
    r"startups? (must|should)|companies (must|should)|cooperative societ(y|ies) (must|should))", re.I)
TEA = re.compile(r"\btea (garden|plantation|estate|factory|workers?|tribes? (workers?|labou?rers?))|"
                 r"plantation (workers?|labou?rers?|employees?)|(employee|worker|labou?rer)s? (of|in|on) (a )?"
                 r"(tea|plantation)", re.I)
REGISTERED_WORKER = re.compile(
    r"\b(shramik|bocw|building and other construction|construction workers?|nirman (shramik|mazdoor)|"
    r"registered (with|under|in) .{0,40}(board|bocw|welfare fund)|registered (construction|building|unorgani[sz]ed) "
    r"workers?|labou?r card|shramik card|factories act|beneficiary of the board|member of the board)\b", re.I)
BEREAVEMENT = re.compile(
    r"\b(death|died|dies|deceased|demise|expired?|expire[sd]|mratak|mritak|mrityu|antyesh?ti|antyeshthi|"
    r"funeral|cremation|bereave\w*|ex-?gratia|family benefit|loss of (the )?(bread ?winner|earning member))\b", re.I)
MARRIAGE = re.compile(r"\b(re-?marriage|punarvivah|vivah|vivaah|kanyadan|kanya vivah|shaadi|shadi|samuhik vivah|marriage (grant|assistance|"
                      r"incentive|scheme|help)|marriage of (the )?(girl|daughter|beneficiary)|daughters? marriage|"
                      r"inter-?caste marriage)\b", re.I)
MATERNITY = re.compile(r"\b(pregnan\w*|maternity|matritva|matru|janani|garbh\w*|lactating|"
                       r"institutional deliver\w*|new ?born|ante-?natal|post-?natal|prasav)\b", re.I)
STUDENT = re.compile(r"\b(scholarships?|vidyarthi|students?|chhatravritti|studying|enrol+ed in|pursuing|"
                     r"post-?matric|pre-?matric|merit (cum|scholarship)|tuition|hostel|coaching)\b", re.I)
WARDS = re.compile(r"\b(wards? of|children of|sons? (and|or) daughters? of|daughters? of)\b", re.I)
GIRL_CHILD = re.compile(r"\b(girl child(ren)?|beti|kanya|balika|sukanya|daughters?)\b", re.I)
DISABILITY = re.compile(r"\b(disab\w*|divyang\w*|viklang|handicap\w*|blind|deaf|visually impaired|"
                        r"hearing impaired|pwds?|persons with disabilit\w*|benchmark disability|leprosy|"
                        r"cerebral palsy|autism)\b", re.I)
EX_SERVICEMAN = re.compile(r"\b(ex-? ?servicem[ae]n|veterans?|sainik|armed forces|defence personnel|"
                           r"war widows?|para-?military|esm)\b", re.I)
# public works and services: real schemes, but nothing a person applies for and receives
COMMUNITY = re.compile(r"\b(gram sadak|adarsh gram|svamitva|survey of villages|bhujal|jal jeevan|social audit|"
                       r"helplines?|smart cit(y|ies)|amrut|monitoring,? evaluation|capacity building|infrastructure "
                       r"development fund|mapping with|heritage cit(y|ies)|city development|waqf)\b", re.I)
# narrow groups the profile can't express: never "eligible", shown as "confirm on the official page"
NICHE = re.compile(r"\b(coconut|toddy|kera|beedi|cine workers?|iomc|lsdm|mine workers?|mica|bonded labou?r\w*|"
                   r"transgenders?|acid attack|cancer|patients?|tuberculosis|hiv|aids|dialysis|kidney|thalass\w*|"
                   r"haemophilia|rare diseases?|leprosy|awards?|puraskar|samman (yojana|puraskar)|"
                   r"freedom fighters?|swatantrata sainani|migrants?|refugees?|displaced|riot|victims?|"
                   r"orphans?|destitute|sex workers?|beggars?|prisoners?|released convicts?|artisans? of|"
                   r"discretionary grant|medical (assistance|treatment|relief)|treatment of|technology development|"
                   r"adoption|energy audit|composition scheme|gst|tax ?payers?|home guards?|police personnel|"
                   r"tourism|pilgrims?|yatra|solar rooftop)\b",
                   re.I)
_STATE_PATTERN = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(STATES, key=len, reverse=True)) + r")\b",
                            re.I)
_CANON = {s.lower(): s for s in STATES}
NORTH_EAST = ["Arunachal Pradesh", "Assam", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Sikkim", "Tripura"]


def _text(scheme: Dict[str, Any]) -> Tuple[str, List[str]]:
    c = scheme.get("criteria") or {}
    return scheme.get("name") or "", [str(x) for x in (c.get("_not_expressible") or []) if x]


def _occupation_known(c: Dict[str, Any]) -> bool:
    return bool(c.get("occupation"))


@lru_cache(maxsize=20000)
def _derive(name: str, lines: Tuple[str, ...], has_occ: bool, has_disability: bool, scheme_state: str,
            tag_occ: Tuple[str, ...], tag_student: bool) -> Tuple[Tuple[Tuple[str, Any], ...], Tuple[str, ...]]:
    reqs: List[Dict[str, Any]] = []
    used = set()                       # condition lines that turned into a requirement
    name_low = name.lower()

    def hit(pattern: re.Pattern, in_name: bool = True, in_lines: bool = True) -> bool:
        found = bool(in_name and pattern.search(name))
        for i, ln in enumerate(lines):
            if in_lines and pattern.search(ln):
                used.add(i)
                found = True
        return found

    def add(req: Dict[str, Any]) -> None:
        if req["key"] not in {r["key"] for r in reqs}:
            reqs.append(req)

    if hit(ORGANISATION):
        add({"key": "organisation", "op": "never"})
    if COMMUNITY.search(name):
        add({"key": "community", "op": "never"})
    niche = NICHE.search(name) or next((m for m in (NICHE.search(ln) for ln in lines) if m), None)
    if niche:
        add({"key": "group", "op": "confirm", "values": [niche.group(1).lower()]})
    if hit(TEA):
        add({"key": "tea_worker", "field": "occupation", "op": "any_of", "values": ["tea_worker"]})
    research = bool(RESEARCH.search(name))
    for i, ln in enumerate(lines):
        if RESEARCH_LINE.search(ln):
            used.add(i)
            research = True
    strong = bool(re.search(r"ph\.? ?d|doctoral|post-?doc|scientist|women in science", name, re.I))
    if research and (strong or not STUDENT.search(name)):
        add({"key": "researcher", "field": "occupation", "op": "any_of", "values": ["researcher", "teacher"]})
        add({"key": "education", "field": "education", "op": "min_level", "value": "postgraduate"})
    if hit(REGISTERED_WORKER):
        add({"key": "labour_card", "field": "labour_card", "op": "true"})
    if hit(BEREAVEMENT):
        add({"key": "family_death", "field": "family_death", "op": "true"})
    if hit(MARRIAGE):
        add({"key": "marriage_planned", "field": "marriage_planned", "op": "true"})
    if hit(MATERNITY, in_lines=True):
        add({"key": "pregnant", "field": "pregnant", "op": "true"})
    if not has_disability and hit(DISABILITY):
        add({"key": "disability", "field": "disability", "op": "true"})
    if hit(EX_SERVICEMAN):
        add({"key": "ex_serviceman", "field": "occupation", "op": "any_of", "values": ["ex_serviceman"]})
    wards = bool(WARDS.search(name)) or any(WARDS.search(ln) for ln in lines)
    student = bool(STUDENT.search(name)) or tag_student
    for i, ln in enumerate(lines):
        if STUDENT_LINE.search(ln):
            used.add(i)
            student = True
    if student and not any(r["key"] == "researcher" for r in reqs):
        if wards:
            add({"key": "children", "field": "children", "op": "min", "value": 1})
        else:
            add({"key": "student", "field": "occupation", "op": "any_of", "values": ["student"]})
    elif not any(r["key"] in ("marriage_planned",) for r in reqs) and GIRL_CHILD.search(name):
        add({"key": "girl_children", "field": "girl_children", "op": "min", "value": 1})
    if not any(r.get("field") == "occupation" for r in reqs):
        # A name that names a trade narrows a generic "labourer" tag (PM SVANidhi is for street vendors). Farming
        # words only count when nothing else says who the scheme is for (agriculture labour schemes exist).
        for key, pat, values in OCC_FROM_NAME:
            if key in ("farmer", "dairy") and (has_occ or tag_occ):
                continue
            if re.search(pat, name_low, re.I):
                add({"key": key, "field": "occupation", "op": "any_of", "values": values})
                break
    # post-graduate / overseas study: needs a degree first
    if re.search(r"\b(post[- ]?graduate|pg\b|m\.? ?tech|gate|gpat|master'?s|overseas|abroad)", name, re.I) and \
            any(r["key"] == "student" for r in reqs):
        add({"key": "graduate", "field": "education", "op": "min_level", "value": "graduate"})
    if re.search(r"\b(north[- ]?east\w*|n\.?e\.?r\.?|n\.e\.)(\b|\s)", " | ".join([name, *lines]), re.I) and \
            scheme_state in ("", "ALL"):
        add({"key": "region", "field": "state", "op": "any_of", "values": NORTH_EAST})
    # a central listing whose name or conditions name one state ("... Workers in Assam")
    if scheme_state in ("", "ALL"):
        named = {_CANON[m.group(1).lower()] for m in _STATE_PATTERN.finditer(" | ".join([name, *lines]))}
        if len(named) == 1 and not any(r["key"] == "region" for r in reqs):
            add({"key": "region", "field": "state", "op": "any_of", "values": sorted(named)})
    open_lines = tuple(ln for i, ln in enumerate(lines) if i not in used and not TRIVIAL.search(ln))
    return tuple(tuple(sorted(r.items())) for r in reqs), open_lines


def requirements(scheme: Dict[str, Any]) -> Dict[str, Any]:
    """Special requirements + still-unchecked conditions for one scheme (precomputed values in criteria win)."""
    c = scheme.get("criteria") or {}
    if "_requires" in c:
        return {"requires": list(c.get("_requires") or []), "open": list(c.get("_open") or [])}
    if c.get("_extracted_by") == "manual-draft" or scheme.get("verification") == "verified":
        # a person wrote these rules: they are complete; only show the text conditions to confirm
        return {"requires": [], "open": [x for x in (c.get("_not_expressible") or []) if not TRIVIAL.search(str(x))]}
    name, lines = _text(scheme)
    tags = scheme.get("tags") or {}
    reqs, open_lines = _derive(name, tuple(lines), _occupation_known(c), c.get("disability") is True,
                               str(scheme.get("state") or "ALL"), tuple(tags.get("occupation") or []),
                               bool(tags.get("isStudent")) and (tags.get("isStudent") or [""])[0] in ("Yes", "yes", True))
    return {"requires": [dict(r) for r in reqs], "open": list(open_lines)}


def education_rank(level: Optional[str]) -> int:
    return EDUCATION_LEVELS.index(level) if level in EDUCATION_LEVELS else -1


# ---- not money you get: loans, savings, insurance cover, deposits ----
NOT_A_GRANT = re.compile(r"\b(loans?|credit|savings?|certificates?|deposits?|interest subvention|insurance|"
                         r"premium|bima|pension fund|provident|bonds?|mudra|venture|equity|guarantee|maan-?dhan|"
                         r"atal pension|national pension system|contributory|samriddhi)\b", re.I)


def is_grant(scheme: Dict[str, Any]) -> bool:
    """False for schemes whose stated amount is a loan, a savings limit or an insurance cover, not money you get."""
    kinds = {str(k).lower() for k in ((scheme.get("tags") or {}).get("benefitTypes") or [])}
    if kinds & {"loan", "subsidy on loan", "insurance"}:
        return False
    return not NOT_A_GRANT.search(scheme.get("name") or "")


# Reason text per requirement: (who it is for, what the person is) in en / hi / hinglish.
LABELS: Dict[str, Dict[str, str]] = {
    "organisation": {"en": "organisations (NGOs, institutions), not individuals",
                     "hi": "संस्थाओं (NGO, संस्थान) के लिए, व्यक्तियों के लिए नहीं",
                     "hinglish": "sansthaon (NGO, institution) ke liye, vyakti ke liye nahi"},
    "tea_worker": {"en": "tea garden / plantation workers", "hi": "चाय बागान / प्लांटेशन मज़दूर",
                   "hinglish": "chai bagaan / plantation workers"},
    "researcher": {"en": "researchers / scientists", "hi": "शोधकर्ता / वैज्ञानिक", "hinglish": "researchers / scientists"},
    "education": {"en": "post-graduates (PhD / master's)", "hi": "स्नातकोत्तर (PhD / मास्टर्स)",
                  "hinglish": "post-graduate (PhD / masters)"},
    "labour_card": {"en": "workers registered with the labour / construction board",
                    "hi": "श्रम / निर्माण बोर्ड में पंजीकृत मज़दूर", "hinglish": "labour board mein registered workers"},
    "family_death": {"en": "families who lost a member (death in the family)", "hi": "जिन परिवारों में किसी की मृत्यु हुई",
                     "hinglish": "jin parivaron mein kisi ki mrityu hui"},
    "marriage_planned": {"en": "families with a marriage (usually a daughter's) coming up",
                         "hi": "जिनके परिवार में शादी (आम तौर पर बेटी की) होने वाली है",
                         "hinglish": "jinke parivar mein shaadi (beti ki) hone wali hai"},
    "pregnant": {"en": "pregnant women / new mothers", "hi": "गर्भवती / नई माँ", "hinglish": "garbhvati / nayi maa"},
    "disability": {"en": "persons with disability", "hi": "दिव्यांग व्यक्ति", "hinglish": "divyang log"},
    "ex_serviceman": {"en": "ex-servicemen and their families", "hi": "पूर्व सैनिक और उनके परिवार",
                      "hinglish": "purv sainik aur unke parivar"},
    "children": {"en": "parents of school / college students", "hi": "पढ़ने वाले बच्चों के माता-पिता",
                 "hinglish": "padhne wale bachchon ke mata-pita"},
    "girl_children": {"en": "families with a daughter", "hi": "जिन परिवारों में बेटी है", "hinglish": "jin parivaron mein beti hai"},
    "student": {"en": "students", "hi": "छात्र / छात्राएँ", "hinglish": "students"},
    "graduate": {"en": "graduates (for post-graduate / overseas study)", "hi": "स्नातक (आगे की पढ़ाई के लिए)",
                 "hinglish": "graduate (aage ki padhai ke liye)"},
    "region": {"en": "residents of {v}", "hi": "{v} के निवासी", "hinglish": "{v} ke residents"},
    "women_or_scst": {"en": "women, or SC / ST men", "hi": "महिलाएँ, या SC / ST पुरुष", "hinglish": "mahilayein, ya SC / ST purush"},
    "ration": {"en": "Antyodaya (AAY) / priority household (PHH) ration card holders",
               "hi": "अंत्योदय (AAY) / प्राथमिक परिवार (PHH) राशन कार्ड वाले", "hinglish": "AAY / PHH ration card wale"},
    "community": {"en": "community works / public services (nothing to apply for as a person)",
                  "hi": "सामुदायिक काम / सार्वजनिक सेवा (व्यक्तिगत आवेदन नहीं)",
                  "hinglish": "community kaam / public service (vyaktigat aavedan nahi)"},
    "group": {"en": "a specific group ({v}): confirm on the official page",
              "hi": "एक ख़ास वर्ग ({v}): आधिकारिक पेज पर पुष्टि करें",
              "hinglish": "ek khaas varg ({v}): official page par confirm karein"},
}
for _key, _pat, _vals in OCC_FROM_NAME:
    LABELS.setdefault(_key, {"en": _vals[0].replace("_", " ") + "s", "hi": _vals[0].replace("_", " "),
                             "hinglish": _vals[0].replace("_", " ")})


def label(req: Dict[str, Any], lang: str = "en") -> str:
    lab = LABELS.get(req["key"], {}).get(lang) or LABELS.get(req["key"], {}).get("en") or req["key"]
    return lab.format(v=", ".join(req.get("values") or []))
