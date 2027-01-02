"""Article reel in the brand editorial style (same look as the daily videos).

scriptgen's scenes (hook / point / stat / quote / outro) are mapped onto the layouts of
autovideo/template.html: a keyword pill per scene, flat icons recoloured into the brand
blues (no photos, so no close-up faces), the "اقرأ المقال" call to action with the article
link, the logo card, and soft generated music ducked under the voice.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "autovideo" / "template.html"
TAGLINE = "حيث المعرفة أجمل"
END_CARD = 3.0
CTA_SECONDS = 2.8   # the "اقرأ المقال" card has no voice: music, a pop and a chime only


def add_silent_cta(track: dict, seconds: float = CTA_SECONDS) -> dict:
    """Append the call-to-action scene with no speech (the closing line is not read aloud)."""
    last = track["scenes"][-1]
    start = round(last["end"], 3)
    track["scenes"].append({"text": "", "start": start, "speech_end": start, "end": round(start + seconds, 3), "words": []})
    track["duration"] = round(start + seconds, 3)
    return track

# words in a sentence → a fitting icon; first match wins, so specific words come first
ICONS = [
    (r"ذكاء اصطناعي|الذكاء الاصطناعي|رقائق|خوارزم", "🤖"), (r"فضاء|صاروخ|سبيس|قمر|كوكب", "🚀"),
    (r"انتخاب|اقتراع|تصويت|صناديق", "🗳️"), (r"محكم|قضا|قانون|دستور", "⚖️"),
    (r"ذهب", "🪙"), (r"دولار|جنيه|يورو|عملة|ليرة", "💵"), (r"بورص|أسهم|سوق|أسعار|تضخم|فائدة|اقتصاد|خسائر|مليار", "📈"),
    (r"نفط|غاز|طاقة", "🛢️"), (r"مباراة|دوري|كأس|منتخب|فريق|ملعب|بطولة", "⚽"),
    (r"رواية|كتاب|مخطوط|أدب|كاتب|شعر", "📖"), (r"مسرح|فيلم|سينما", "🎭"), (r"موسيق|غناء|طرب|أغني", "🎵"),
    (r"مهرجان|احتفال", "🎉"), (r"متحف|لوحة|فن", "🖼️"), (r"مرض|وباء|فيروس|طاعون", "🦠"),
    (r"دواء|علاج|مستشفى|طبيب|صحة", "🩺"), (r"مدرس|طلاب|تعليم|جامعة", "🎓"), (r"ماء|بحيرة|نهر|بحر|مياه", "💧"),
    (r"أمن|شرطة|اعتقال|تحقيق|هجوم", "🛡️"), (r"رئيس|حكومة|وزير|برلمان|سياس|دولة", "🏛️"),
    (r"تاريخ|قرن|معركة|حضارة", "📜"), (r"علم|بحث|دراسة|تجربة", "🔬"), (r"مدينة|عاصمة|بلد", "🏙️"),
]
DEFAULT_ICON = "📰"


def _icon(text: str) -> str:
    for pat, emoji in ICONS:
        if re.search(pat, text):
            return emoji
    return DEFAULT_ICON


WEAK = {"في", "من", "على", "إلى", "الى", "عن", "مع", "و", "أو", "كيف", "لماذا", "هل", "التي", "الذي", "بعد", "قبل",
        "بين", "حول", "عند", "منذ", "ثم", "أن", "إن", "لا", "ما", "حتى", "خلال", "ضد", "نحو"}


def category_tag(script: dict, article: dict) -> str:
    """The section the article sits in on the site (first part of "سياسة > شرق أوسط")."""
    cat = (script.get("category") or article.get("category") or "").strip()
    cat = re.split(r"[/،,>|]+", cat)[0].strip()
    return "" if cat in ("", "عام") else cat[:16]


def _mood(text: str) -> str:
    if re.search(r"تاريخ|حضار|قرن|تراث|أدب|ثقاف|رواية|متحف", text):
        return "history"
    if re.search(r"علم|علوم|تقني|تكنولوج|فضاء|ذكاء|طب|صحة|بيئة", text):
        return "science"
    if re.search(r"أمن|جريمة|تحقيق|غموض|لغز|اعتقال|هجوم", text):
        return "mystery"
    return "calm"


def _keyword(headline: str, n: int = 4) -> str:
    words = re.sub(r"[\u064B-\u0652\u0670«»\":؟?!،,.]", "", headline or "").split()[:n]
    while len(words) > 1 and words[-1] in WEAK:
        words.pop()
    return " ".join(words)


def scene_params(script: dict) -> list[dict]:
    out = []
    for s in script["scenes"]:
        text = f"{s.get('headline', '')} {s.get('narration', '')}"
        kind = s.get("type")
        if kind == "hook":
            p = {"type": "hook", "icon": _icon(text)}
        elif kind == "outro":
            p = {"type": "outro"}
        elif kind == "stat" and s.get("number"):
            p = {"type": "number", "value": str(s["number"]), "label": "", "icon": _icon(text)}
        elif kind == "quote" and s.get("attribution"):
            p = {"type": "quote", "text": s.get("headline", ""), "by": s["attribution"], "icon": _icon(text)}
        else:
            p = {"type": "icons", "items": [{"icon": _icon(text), "label": ""}]}
        p["keyword"] = "" if kind == "outro" else _keyword(s.get("headline", ""))
        out.append(p)
    return out


def render(script: dict, track: dict, article: dict, voice_wav: str | None, out: Path) -> dict:
    sys.path.insert(0, str(ROOT / "explainers"))
    sys.path.insert(0, str(ROOT / "autovideo"))
    import lib                       # noqa: E402  (shared renderer + brand music)
    import make as automake          # noqa: E402  (OpenMoji loader)
    from maqala import tts

    for s in track["scenes"]:
        for w in s["words"]:
            w["w"] = tts.display_word(w["w"])
        s["words"] = [w for w in s["words"] if w["w"]]
    params = scene_params(script)
    work = out.parent
    audio = None
    if voice_wav:
        track = {**track, "audio": voice_wav}
        try:
            lib.align_to_audio(track)
        except Exception as e:       # captions keep their estimated timing
            print("align skipped:", e)
    if len(track["scenes"]) == len(params) - 1:      # outro not voiced: add it as a silent card
        add_silent_cta(track)
    track["duration"] = round(track["duration"] + END_CARD, 3)
    if voice_wav:
        from maqala import sound
        dur, end_at = track["duration"], track["duration"] - END_CARD
        try:
            mood = _mood(f"{article.get('category', '')} {article.get('title', '')}")
            audio = sound.mix(lib.mute_tails(track, work), sound.music(dur, work / "pad.wav", mood), dur,
                              work / "final_audio.wav",
                              effects=sound.sfx(track["scenes"], params, dur, end_at, work / "sfx.wav"),
                              end_card_at=end_at)
        except Exception as e:      # effects are a bonus: fall back to voice + plain music
            print("sound design failed, plain mix:", e)
            audio = lib.mix(lib.mute_tails(track, work), lib.music(dur, work / "pad.wav"), dur,
                            work / "final_audio.wav")
    emojis = {p.get("icon") for p in params if p.get("icon")} | {
        it["icon"] for p in params for it in p.get("items", [])} | {"💡", DEFAULT_ICON}
    link = (article.get("url") or "").replace("https://", "").replace("http://", "").rstrip("/")
    lib.render(TEMPLATE, script.get("cover_title") or article.get("title", ""), track, audio, out,
               extra={"icons": automake.icon_svgs(emojis), "tagline": TAGLINE, "endCard": END_CARD,
                      "article": link or "elmakale.net.sy", "cta": "اقرأ المقال",
                      "category": category_tag(script, article)},
               scene_params=params)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.9", "-i", str(out), "-frames:v", "1",
                    str(out.with_name("cover.jpg"))], check=False)
    return {"duration": track["duration"], "style": "editorial"}
