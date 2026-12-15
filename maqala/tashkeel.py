"""Add Arabic diacritics (tashkeel) before text-to-speech, so the voice stops guessing
vowels and case endings. Uses CATT (open source, Apache-2.0) on CPU via ONNX.

CATT drops punctuation and anything non-Arabic, so we diacritize the bare words and
then put each diacritized word back in place of its original, keeping punctuation,
numbers and Latin text exactly as they were. Any word we can't match stays as-is.
"""
from __future__ import annotations

import re

_HARAKAT = re.compile(r"[ً-ْٰ]")
_ARABIC = re.compile(r"[ء-غف-يٱ]+")
_MODEL = None


def _bare(word: str) -> str:
    return "".join(_ARABIC.findall(_HARAKAT.sub("", word)))


def _model():
    global _MODEL
    if _MODEL is None:
        from catt_tashkeel import CATTEncoderDecoder
        _MODEL = CATTEncoderDecoder()
    return _MODEL


def diacritize(text: str) -> str:
    tokens = text.split()
    arabic_only = " ".join(b for b in (_bare(t) for t in tokens) if b)
    if not arabic_only:
        return text
    try:
        out_words = _model().do_tashkeel(arabic_only, verbose=False).split()
    except Exception as e:  # noqa: BLE001
        print("tashkeel failed, using plain text:", e)
        return text
    result, j = [], 0
    for tok in tokens:
        bare = _bare(tok)
        if not bare:
            result.append(tok)
            continue
        if j < len(out_words) and _bare(out_words[j]) == bare:
            m = _ARABIC.search(_HARAKAT.sub("", tok))
            # keep any prefix/suffix (quotes, punctuation) around the Arabic part
            start = len(tok) - len(tok.lstrip("\"'«“(["))
            end = len(tok.rstrip(".,،؛:!؟?»”)]\"'"))
            core = tok[start:end]
            result.append(tok[:start] + (out_words[j] if _bare(core) == bare and m else core) + tok[end:])
            j += 1
        else:
            result.append(tok)
            # resync: skip ahead if the model merged/split differently
            for k in range(j, min(j + 3, len(out_words))):
                if _bare(out_words[k]) == bare:
                    j = k + 1
                    break
    return " ".join(result)
