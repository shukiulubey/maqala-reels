"""Pronunciation dictionary for the voice (assets/pronounce.json).

Only the text the voice reads is changed; captions keep the original words. A word matches
when its letters (diacritics ignored) equal a key, also with one leading و / ف / ب / ل / ك.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "assets" / "pronounce.json"
HARAKAT = re.compile(r"[\u064B-\u0652\u0670\u0640]")
TOKEN = re.compile(r"^([«\"'(]*)(.*?)([»\"').,،؛:؟!]*)$")


@lru_cache(maxsize=1)
def table() -> dict[str, str]:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:          # a broken file must never stop a video
        return {}
    return {HARAKAT.sub("", k): v for k, v in d.items() if not k.startswith("_")}


def apply(text: str) -> str:
    t = table()
    if not t:
        return text
    out = []
    for tok in text.split(" "):
        lead, core, trail = TOKEN.match(tok).groups()
        bare = HARAKAT.sub("", core)
        if bare in t:
            core = t[bare]
        else:                                    # up to two prefix letters, e.g. وَبِـ
            for k in (1, 2):
                if len(bare) > k + 1 and all(c in "وفبلك" for c in bare[:k]) and bare[k:] in t:
                    m = re.match(r"^((?:.[\u064B-\u0652]*){%d})" % k, core)   # prefixes keep their own vowels
                    core = m.group(1) + t[bare[k:]]
                    break
        out.append(lead + core + trail)
    return " ".join(out)
