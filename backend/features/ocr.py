"""Read the text in a photo (rejection letter, screenshot of a forward) with the vision model, in memory only.

The bytes go to the LLM provider and are dropped when the request ends: nothing is written to disk, database,
cache, logs or traces (same rule as features.doccheck). Offline (no GEMINI_API_KEY) this returns "".
"""
from __future__ import annotations

from typing import Optional

from backend.providers.llm import LLM, get_llm

PROMPT = ("Transcribe every piece of text in this image exactly as written (Hindi, English or any Indian language), "
          "line by line. Do not summarise, translate or add anything. If there is no text, return an empty string.")


def ocr_text(data: bytes, mime: str, llm: Optional[LLM] = None) -> str:
    llm = llm or get_llm()
    if llm.is_fake:
        return ""
    try:
        return (llm.vision(PROMPT, data, mime) or "").strip()[:4000]
    except Exception:  # noqa: BLE001 - the caller tells the person to type the text instead
        return ""
