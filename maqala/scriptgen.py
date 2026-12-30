"""Turn an article into a reel script — fully deterministic, no AI call at all.

The site already pays the "AI cost" once, when it writes the article. This module
only reshapes that already-written text into scenes; it never asks any model to
write new sentences. That means: no API quota to run out of, no per-run cost, and
no prompt-injection risk from the article text (there is no model here to inject
into) — the article text is only ever sliced, counted and matched with regular
expressions, never sent anywhere.

Follows style/STYLE.md by construction: a hook from the title, 3–4 body scenes
(point/stat/quote picked by simple pattern matching), an outro that invites a read
of the full article. Mirrors the schema in prompts/script.schema.json exactly
(see samples/sample_script.json for the target shape).
"""
from __future__ import annotations

import re

from .config import settings

WORDS_MIN, WORDS_MAX = 45, 62  # ~35 s + 3 s logo card: the editorial 30-40 s format
# Used on the "too long" retry (reel.py asks for a tighter rewrite): aim lower.
SHORT_WORDS_MIN, SHORT_WORDS_MAX = 38, 52

_SENT_SPLIT = re.compile(r"(?<=[.؟!])\s+")
_DIGIT = re.compile(r"[0-9٠-٩]")
_QUOTE = re.compile(r"[\"“”«»]")
_WORD = re.compile(r"\S+")

# Generic filler/boilerplate openers that add nothing as a hook or a point.
_JUNK_STARTS = ("تابعونا", "اشترك", "شارك", "اضغط", "انقر", "تعليق", "حقوق النشر")


class ScriptError(RuntimeError):
    pass


def _words(text: str) -> list[str]:
    return _WORD.findall(text)


def _word_count(script: dict) -> int:
    return sum(len(_words(s.get("narration", ""))) for s in script.get("scenes", []))


def _clip_words(text: str, n: int) -> str:
    w = _words(text)
    return text if len(w) <= n else " ".join(w[:n]).rstrip("،,:؛") + "…"


def _sentences(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        line = line.strip(" \t‏‎")
        # a short line with no closing punctuation is a sub-heading, not a sentence
        if not line or (len(_words(line)) < 9 and not line.endswith((".", "؟", "!", ":"))):
            continue
        for raw in _SENT_SPLIT.split(line):
            s = raw.strip(" \t‏‎")
            if len(s) < 20 or len(_words(s)) < 4:
                continue
            if s.startswith(_JUNK_STARTS):
                continue
            out.append(s)
    return out


# Clause openers: a headline reads better when it stops right before one of these.
_CLAUSE_BREAKS = {"عندما", "حين", "حيث", "بعد", "قبل", "الذي", "التي", "الذين", "لكن", "لكنّ",
                  "رغم", "بينما", "إذ", "مما", "ما", "عبر", "وسط", "خلال", "ليختار", "بهدف", "وذلك"}
_TRAILING_WEAK = {"في", "من", "على", "إلى", "عن", "مع", "و", "أو", "ثم", "بين", "لدى", "أن", "إن", "قد"}


def _headline(sentence: str, max_words: int = 6) -> str:
    w = [x.strip(" .،,؛:") for x in _words(sentence)]
    w = [x for x in w if x]
    head = w[:max_words]
    # stop at the first clause opener after the 3rd word (keeps "subject + verb + object")
    for i in range(3, len(head)):
        if head[i] in _CLAUSE_BREAKS:
            head = head[:i]
            break
    while len(head) > 2 and head[-1] in _TRAILING_WEAK:
        head = head[:-1]
    return " ".join(head)


def _classify(sentence: str) -> str:
    if _QUOTE.search(sentence):
        return "quote"
    if _DIGIT.search(sentence):
        return "stat"
    return "point"


def _number(sentence: str) -> str:
    m = re.search(r"[0-9٠-٩][0-9٠-٩.,]*\s*%?", sentence)
    return m.group(0).strip() if m else ""


def _attribution(sentence: str) -> str:
    # best-effort: "قال فلان" / "حسب فلان" right before or after the quoted part
    m = re.search(r"(?:قال|صرّح|أضاف|أوضح|ذكر|حسب|وفق)\s+([^\"“”«»,،]{2,30})", sentence)
    return m.group(1).strip() if m else ""


def _stem_set(text: str) -> set[str]:
    out = set()
    for w in _words(text):
        w = w.strip(".،,؛:؟!\"“”«»()")
        if w.startswith("و") and len(w) > 4:
            w = w[1:]
        if w.startswith("ال") and len(w) > 4:
            w = w[2:]
        if len(w) > 2:
            out.add(w)
    return out


def _repeats(sentence: str, others: list[str], limit: float = 0.45) -> bool:
    """True when the sentence mostly restates one already used (news text repeats its lead a lot)."""
    a = _stem_set(sentence)
    if not a:
        return True
    for o in others:
        b = _stem_set(o)
        if b and len(a & b) / min(len(a), len(b)) >= limit:
            return True
    return False


def _pick_body_scenes(sentences: list[str], words_min: int, words_max: int, max_scenes: int,
                      avoid: list[str] | None = None) -> list[dict]:
    """Spread picks across the article (lead, middle, tail) instead of just the first lines."""
    if not sentences:
        return []
    n = len(sentences)
    # candidate indices spread across the body, lead-biased (news lead carries the most)
    idx_pool = sorted(set(
        [0, 1] + [n * k // max(max_scenes, 1) for k in range(1, max_scenes)] + [max(0, n - 1)]
    ))
    seen, scenes, total = set(), [], 0
    for i in idx_pool:
        if i in seen or i >= n or len(scenes) >= max_scenes:
            continue
        seen.add(i)
        sentence = sentences[i]
        if _repeats(sentence, (avoid or []) + [x["narration"] for x in scenes]):
            continue
        w = len(_words(sentence))
        if total and total + w > words_max:
            continue
        scenes.append({
            "type": _classify(sentence),
            "narration": sentence,
            "headline": _headline(sentence),
        })
        total += w
        if total >= words_min and len(scenes) >= 3:
            break
    # fill up from the remaining sentences in order if we're short on words/scenes
    i = 0
    while (total < words_min or len(scenes) < 3) and len(scenes) < max_scenes and i < n:
        if i not in seen:
            sentence = sentences[i]
            w = len(_words(sentence))
            if total + w <= words_max + 10 and not _repeats(sentence, (avoid or []) + [x["narration"] for x in scenes]):
                seen.add(i)
                scenes.append({"type": _classify(sentence), "narration": sentence, "headline": _headline(sentence)})
                total += w
        i += 1
    for s in scenes:
        if s["type"] == "stat":
            num = _number(s["narration"])
            if num:
                s["number"] = num
            else:
                s["type"] = "point"  # schema requires a real digit for "stat"
        elif s["type"] == "quote":
            attr = _attribution(s["narration"])
            if attr:
                s["attribution"] = attr
    return scenes


def _hashtags(article: dict) -> list[str]:
    tags: list[str] = []
    cat = (article.get("category") or "").strip()
    for part in re.split(r"[/،,>|]+", cat):  # a category can be "سياسة > شرق أوسط"; keep each whole
        part = part.strip()
        if 2 < len(part) < 25:
            tags.append(part.replace(" ", "_"))
    site_tag = settings.site_name.replace(" ", "_")
    if site_tag:
        tags.append(site_tag)
    for fallback in ("أخبار", "News"):
        if len(tags) >= 3:
            break
        if fallback not in tags:
            tags.append(fallback)
    seen, uniq = set(), []
    for t in tags:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            uniq.append(t)
    return uniq[:8] if len(uniq) >= 3 else (uniq + ["أخبار", "News", site_tag])[:8]


def validate(script: dict) -> list[str]:
    problems = []
    scenes = script.get("scenes") or []
    if not scenes or scenes[0].get("type") != "hook":
        problems.append("المشهد الأول يجب أن يكون hook")
    if not scenes or scenes[-1].get("type") != "outro":
        problems.append("المشهد الأخير يجب أن يكون outro")
    for i, s in enumerate(scenes, 1):
        limit = 14 if s.get("type") == "quote" else 7
        if len(s.get("headline", "").split()) > limit:
            problems.append(f"headline المشهد {i} أطول من اللازم")
        if s.get("type") == "stat" and not re.search(r"\d", s.get("number", "")):
            problems.append(f"المشهد {i} من نوع stat بلا رقم؛ غيّر نوعه إلى point")
    return problems


def generate(article: dict, extra_instruction: str = "") -> dict:
    """Build the script straight from the already-written article text. No model call."""
    title = (article.get("title") or "").strip()
    if not title:
        raise ScriptError("لا يوجد عنوان للمقالة")
    tight = bool(extra_instruction)  # reel.py asks for this when the first script ran too long
    words_min, words_max = (SHORT_WORDS_MIN, SHORT_WORDS_MAX) if tight else (WORDS_MIN, WORDS_MAX)
    max_scenes = 3                     # hook + three ideas + call to action

    sentences = _sentences(article.get("text") or "")
    if not sentences:
        raise ScriptError("نص المقالة فارغ بعد التنظيف")

    hook_words = _words(title)
    hook_narration = title if len(hook_words) >= 6 else (title + ("" if title.endswith((".", "؟", "!")) else "."))
    hook = {"type": "hook", "narration": hook_narration, "headline": _headline(title)}

    body = _pick_body_scenes(sentences, max(0, words_min - len(_words(hook_narration)) - 6), words_max - 6, max_scenes,
                             avoid=[title])

    site = settings.site_name
    outro = {
        "type": "outro",
        "narration": f"التفاصيل كاملة على موقع {site}.",
        "headline": "المقالة كاملة على موقعنا",
    }

    scenes = [hook, *body, outro]
    if len(scenes) < 4:
        # not enough usable sentences: repeat one more pick from what's left rather than fail
        extra = [s for s in sentences if s not in [b["narration"] for b in body]]
        for sentence in extra:
            if len(scenes) >= 4:
                break
            if _repeats(sentence, [title] + [x["narration"] for x in scenes]):
                continue
            scenes.insert(-1, {"type": _classify(sentence), "narration": sentence, "headline": _headline(sentence)})

    category = (article.get("category") or "عام").strip()
    somber_markers = ("مقتل", "وفاة", "ضحايا", "كارثة", "قصف", "مجزرة", "إصابة", "جرحى")
    mood = "somber" if any(m in (title + " ".join(s["narration"] for s in body)) for m in somber_markers) else "neutral"

    lead = _clip_words(sentences[0], 22).rstrip(".") if sentences else title
    youtube_description = f"{title}.\n{lead}.\nاقرأ المقالة كاملة:"
    instagram_caption = f"{hook_narration}\n{(body[0]['narration'] if body else '')}\nالمقالة كاملة: الرابط في البايو"

    script = {
        "mood": mood,
        "category": category[:20] or "عام",
        "cover_title": _headline(title, max_words=6) or title[:30],
        "scenes": scenes,
        "youtube_title": _clip_words(title, 14)[:89],
        "youtube_description": youtube_description[:1800],
        "instagram_caption": instagram_caption.strip()[:2000],
        "hashtags": _hashtags(article),
    }

    problems = validate(script)
    if problems:
        raise ScriptError("السكربت لم يمر الفحص: " + "؛ ".join(problems))
    return script
