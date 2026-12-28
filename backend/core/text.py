"""Sentence splitting that doesn't break after abbreviations ("The Prof. Jayashankar ...", "Dr. B.R. Ambedkar",
"Rs. 500", "No. 12", "Smt."), which official scheme text is full of."""
from __future__ import annotations

import re
from typing import List

ABBREV = re.compile(r"(?:\b(?:Prof|Dr|Mr|Mrs|Ms|Smt|Shri|Sri|Km|Kum|Kumari|St|No|Nos|Rs|Govt|Dept|Sec|Sr|Jr|Ltd|Pvt|"
                    r"Co|Inc|vs|etc|viz|approx|Hon|Ph|Sh|Er|Adv|Col|Capt|Lt|Gen|Maj|Retd|Fig|Vol|Ch|Art|Cl|Sl|Reg|"
                    r"i\.e|e\.g|M\.Sc|B\.Sc|M\.A|B\.A|B\.Ed|M\.Ed|M\.Tech|B\.Tech|U\.P|M\.P|A\.P|H\.P)|\b[A-Z])\.$")


class AbbrevSplitter:
    """Wraps a sentence-splitting regex; pieces that end in an abbreviation are joined back to the next piece."""

    def __init__(self, pattern: "re.Pattern[str]") -> None:
        self.pattern = pattern

    def split(self, text: str) -> List[str]:
        out: List[str] = []
        for piece in self.pattern.split(text or ""):
            if piece is None:
                continue
            if out and ABBREV.search(out[-1].rstrip()):
                out[-1] = f"{out[-1].rstrip()} {piece.lstrip()}"
            else:
                out.append(piece)
        return out
