#!/usr/bin/env python3
"""Topic → video script (script.json), written by Gemini on its free tier.

  GEMINI_API_KEY=... python autovideo/script_ai.py "موضوع الفيديو" autovideo/out/script.json

The model only writes words and picks layouts/emoji from a fixed menu; the drawing,
voice and timing are all done by code, so a bad answer can at worst produce a weak
script, never run anything. The model name is discovered from the API (Google renames
and retires models often), preferring regular Flash, then Flash-Lite.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import requests

API = "https://generativelanguage.googleapis.com/v1beta"
TYPES = {"hook", "number", "icons", "compare", "steps", "fraction", "quote", "outro"}
HARAKAT = re.compile(r"[\u064B-\u0652\u0670]")
CATEGORIES = ("علوم", "تاريخ", "ثقافة", "ترفيه", "صحة", "تقنية", "طبيعة", "فضاء", "اقتصاد", "فن", "رياضة", "غرائب")
WORDS_MIN, WORDS_MAX = 45, 65   # 30-40 s with the user voice + 3 s logo card

PROMPT = """أنت كاتب فيديوهات قصيرة علمية وتاريخية جذابة لموقع «المقالة». اكتب نص فيديو عمودي مدته بين 30 و40 ثانية عن:
«{topic}»

القواعد:
- العربية الفصحى البسيطة، جمل قصيرة، أسلوب قصصي مشوّق.
- المشهد الأول hook: خطّاف خاطف يثير الفضول من أول ثانية (مفارقة أو سؤال صادم أو نتيجة مدهشة)، بلا «مرحباً» ولا «في هذا الفيديو».
  الخطّاف يجب أن يكون صحيحاً حرفياً: مفاجئ لكن بلا مبالغة ولا تهويل (لا «بُني بالذهب» إن لم يكن كذلك فعلاً).
- اختر من الموضوع تفاصيل محددة ومدهشة (أسماء، أماكن، أرقام موثّقة) بدل العبارات العامة مثل «رمز للحضارة».
- بعد الخطّاف 3 مشاهد بالضبط، كل مشهد فكرة رئيسية واحدة.
- المشهد الأخير outro: بطاقة «اقرأ المقال» تظهر بلا صوت، فاجعل spoken فيه "—" فقط، وآخر فكرة في المشهد الرابع هي خاتمة القصة.
- 5 مشاهد بالضبط، ومجموع كلمات spoken في المشاهد الأربعة الأولى بين {wmin} و{wmax} كلمة.
- spoken: ما يُقرأ بصوت عالٍ، مشكول تشكيلاً كاملاً صحيحاً (حركات الإعراب أيضاً)، والأرقام مكتوبة بالحروف.
- الحقائق والأرقام والتواريخ يجب أن تكون معروفة وموثّقة. لا تخترع أرقاماً ولا اقتباسات. إن لم تكن متأكداً فلا تذكر الرقم.
- heading: كلمة مفتاحية تظهر على الشاشة، من 1 إلى 4 كلمات قصيرة، بلا تشكيل.
- icon وكل أيقونة: رمز إيموجي واحد يعبّر عن الفكرة (مثل 🧼 👨‍⚕️ 🏥 🦠 📉 💡 🌍).
- اختر type لكل مشهد من: hook, number, icons, compare, steps, fraction, quote, outro، بحسب ما يناسب الفكرة:
  number: رقم أو تاريخ لافت → value (مثل "1847" أو "10%") و label قصير.
  icons: 1 إلى 3 عناصر → items: [{{"icon": "…", "label": "≤3 كلمات"}}].
  compare: مقارنة بين شيئين → left و right، كل منهما {{"icon","label","value" اختياري رقم من 0 إلى 100}}.
  steps: خطوات أو نصائح → items: 2 إلى 4 من {{"icon","label": "≤4 كلمات"}}.
  fraction: «واحد من كل عشرة» وما يشبهه → total (≤20) و highlight و icon و label.
  quote: عبارة قصيرة مشهورة موثّقة → text (≤12 كلمة) و by.
- لا تكرر نفس type أكثر من مرتين، ولا تستعمل fraction أو quote إلا إذا كانت المعلومة صحيحة فعلاً.

أعد JSON فقط بهذا الشكل:
{{"title": "عنوان الفيديو ≤ 6 كلمات بلا تشكيل",
  "category": "نوع الفيديو، واحد فقط من: علوم، تاريخ، ثقافة، ترفيه، صحة، تقنية، طبيعة، فضاء، اقتصاد، فن، رياضة، غرائب",
  "mood": "calm | mystery | history | science  (مزاج الموسيقى: هادئ، غموض، تاريخ، علوم)",
  "ambience": "none | water | wind | rain | fire | night | space | city  (صوت خلفية خافت يناسب المكان، أو none)",
  "scenes": [{{"type": "hook", "spoken": "…", "heading": "…", "icon": "…"}}, …]}}"""


def _models(key: str) -> list[str]:
    forced = os.environ.get("GEMINI_MODEL", "").strip()
    if forced:
        return [forced]
    r = requests.get(f"{API}/models", params={"key": key, "pageSize": 200}, timeout=30)
    r.raise_for_status()
    names = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    bad = ("tts", "image", "vision", "embedding", "audio", "live", "thinking", "exp", "learnlm", "gemma")
    flash = [n for n in names if "flash" in n and not any(b in n for b in bad)]

    def rank(n: str):
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", n)[:1]] or [0.0]
        return ("lite" in n, "preview" in n, -nums[0], n)
    return sorted(flash, key=rank) or names[:3]


def _ask(key: str, model: str, prompt: str) -> dict:
    r = requests.post(f"{API}/models/{model}:generateContent", params={"key": key}, timeout=120, json={
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.8, "responseMimeType": "application/json"},
    })
    if r.status_code in (429, 503):
        raise RuntimeError(f"busy:{r.status_code}")
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0) if m else text)


def _problems(s: dict) -> list[str]:
    out = []
    scenes = s.get("scenes") or []
    if not 5 <= len(scenes) <= 6:
        out.append(f"عدد المشاهد {len(scenes)}، المطلوب 5")
    if scenes and scenes[0].get("type") != "hook":
        out.append("المشهد الأول يجب أن يكون hook")
    if scenes and scenes[-1].get("type") != "outro":
        out.append("المشهد الأخير يجب أن يكون outro")
    words = sum(len((x.get("spoken") or "").split()) for x in scenes)
    if not WORDS_MIN <= words <= WORDS_MAX:
        out.append(f"مجموع الكلمات {words}، المطلوب بين {WORDS_MIN} و{WORDS_MAX}")
    for i, x in enumerate(scenes, 1):
        if x.get("type") not in TYPES:
            out.append(f"المشهد {i}: نوع غير معروف {x.get('type')!r}")
        if not x.get("spoken"):
            out.append(f"المشهد {i} بلا spoken")
    return out


def _clean(s: dict) -> dict:
    s["title"] = HARAKAT.sub("", s.get("title") or "")[:60]
    s["category"] = (s.get("category") or "").strip().lstrip("#")
    if s["category"] not in CATEGORIES:
        s["category"] = "ثقافة"
    s["mood"] = s.get("mood") if s.get("mood") in ("calm", "mystery", "history", "science") else "calm"
    s["ambience"] = s.get("ambience") if s.get("ambience") in ("water", "wind", "rain", "fire", "night", "space", "city") else "none"
    for x in s["scenes"]:
        if x.get("type") == "quote" and not (x.get("by") and x.get("text")):
            # a "quote" without a real source is not a quote: show it as a plain icon card
            x["type"] = "icons"
            x["items"] = [{"icon": x.get("icon") or "💡", "label": x.get("heading") or ""}]
        x["spoken"] = re.sub(r"\s+", " ", x["spoken"]).strip()
        x["heading"] = " ".join(HARAKAT.sub("", x.get("heading") or "").split()[:4])[:30]
        x.setdefault("icon", "💡")
    return s


TOPIC_PROMPT = """اقترح موضوعاً واحداً لفيديو قصير جذاب (أقل من دقيقة) لجمهور عربي عام: قصة علمية أو تاريخية أو صحية
أو عن الفضاء أو الاختراعات أو جسم الإنسان أو الحيوانات أو الظواهر الطبيعية. يجب أن يكون الموضوع معروف الحقائق وموثّقاً،
وفيه مفارقة أو سؤال يثير الفضول. لا تكرر أياً من هذه المواضيع السابقة ولا ما يشبهها:
{history}

أعد JSON فقط: {{"topic": "الموضوع في جملة قصيرة"}}"""


def choose_topic(key: str, history: list[str]) -> str:
    prompt = TOPIC_PROMPT.format(history="\n".join(f"- {h}" for h in history[-120:]) or "- (لا يوجد)")
    for model in _models(key):
        try:
            t = (_ask(key, model, prompt).get("topic") or "").strip()
            if t:
                print("auto topic:", t)
                return t
        except Exception as e:  # noqa: BLE001
            print(model, "topic failed:", e)
    raise SystemExit("could not choose a topic")


def write_script(topic: str) -> dict:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("GEMINI_API_KEY is not set")
    prompt = PROMPT.format(topic=topic, wmin=WORDS_MIN + 10, wmax=WORDS_MAX - 10)
    last = "no model answered"
    for model in _models(key):
        feedback = ""
        for attempt in range(3):
            try:
                s = _ask(key, model, prompt + feedback)
            except RuntimeError as e:
                last = f"{model}: {e}"
                time.sleep(5)
                break  # quota or overload: try the next model
            except Exception as e:  # noqa: BLE001
                last = f"{model}: {e}"
                break
            probs = _problems(s)
            print(f"{model} attempt {attempt}: {probs or 'ok'}")
            if not probs:
                s = _clean(s)
                s["model"] = model
                return s
            feedback = "\n\nالنسخة السابقة فيها مشاكل، أصلحها: " + "؛ ".join(probs)
            last = f"{model}: {probs}"
    raise SystemExit(f"could not get a valid script: {last}")


if __name__ == "__main__":
    topic, out = sys.argv[1].strip(), Path(sys.argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    if topic in ("", "auto", "تلقائي"):
        hist_file = Path(os.environ.get("HISTORY_FILE", "/nonexistent"))
        history = hist_file.read_text(encoding="utf-8").splitlines() if hist_file.exists() else []
        topic = choose_topic(os.environ.get("GEMINI_API_KEY", "").strip(), history)
    script = write_script(topic)
    script["topic"] = topic
    out.write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(script, ensure_ascii=False, indent=1))
