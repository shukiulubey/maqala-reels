#!/usr/bin/env python3
"""Send numbered voice samples of the same news text to Telegram, so the owner can pick
a voice by ear and reply with its number.

  python tools/voice_samples.py edge         # free Microsoft neural voices (seconds)
  python tools/voice_samples.py chatterbox   # open-source Chatterbox Multilingual (MIT), CPU, slow
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maqala.config import settings  # noqa: E402

FALLBACK = ("فتحت مراكز الاقتراع أبوابها صباح اليوم أمام الناخبين، في انتخابات توصف بأنها الأكثر "
            "حساسية منذ سنوات. ويتوقع المراقبون نسبة مشاركة مرتفعة، وسط تنافس حاد بين القوائم الرئيسية "
            "على المقاعد المتبقية في البرلمان.")

# (number, voice, label). Numbers stay stable so the owner can just reply "3".
EDGE = [
    (1, "ar-SA-HamedNeural", "حامد (سعودي) — الصوت الحالي بسرعته الطبيعية"),
    (2, "ar-SY-LaithNeural", "ليث (سوري)"),
    (3, "ar-SY-AmanyNeural", "أماني (سورية)"),
    (4, "ar-EG-ShakirNeural", "شاكر (مصري)"),
    (5, "ar-SA-ZariyahNeural", "زارية (سعودية)"),
    (6, "en-US-AndrewMultilingualNeural", "أندرو (متعدد اللغات — أكثر تعبيراً)"),
    (7, "en-US-AvaMultilingualNeural", "آفا (متعددة اللغات — أكثر تعبيراً)"),
    (8, "en-US-BrianMultilingualNeural", "براين (متعدد اللغات)"),
    (9, "en-US-EmmaMultilingualNeural", "إيما (متعددة اللغات)"),
]


def sample_text() -> str:
    """Two real sentences from the newest article, picked exactly as a reel would pick them."""
    try:
        from maqala import fetch, scriptgen
        url = fetch.feed_items(settings.feed_url)[0]["url"]
        work = settings.work_dir / "voice_samples"
        work.mkdir(parents=True, exist_ok=True)
        script = scriptgen.generate(fetch.fetch_article(url, work))
        body = [s["narration"] for s in script["scenes"][1:-1]][:2]
        text = " ".join(body)
        return text if len(text.split()) >= 15 else FALLBACK
    except Exception as e:  # noqa: BLE001
        print("using fallback text:", e)
        return FALLBACK


def send_audio(path: Path, caption: str) -> None:
    if not (settings.tg_bot_token and settings.tg_chat_id):
        print("no telegram config; sample at", path)
        return
    with open(path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{settings.tg_bot_token}/sendAudio",
                          data={"chat_id": settings.tg_chat_id, "caption": caption, "title": caption[:60]},
                          files={"audio": (path.name, f)}, timeout=120)
    print(caption, "->", r.status_code)


def send_text(text: str) -> None:
    if settings.tg_bot_token and settings.tg_chat_id:
        requests.post(f"https://api.telegram.org/bot{settings.tg_bot_token}/sendMessage",
                      data={"chat_id": settings.tg_chat_id, "text": text}, timeout=30)


def run_edge(text: str, out: Path) -> None:
    import edge_tts
    send_text("🎙️ عينات أصوات للاختيار. كلها تقرأ النص نفسه بسرعتها الطبيعية.\n"
              "استمع وأرسل لـClaude رقم الصوت الذي أعجبك.\n\nالنص: " + text)
    for n, voice, label in EDGE:
        mp3 = out / f"{n:02d}-{voice}.mp3"
        try:
            asyncio.run(edge_tts.Communicate(text, voice).save(str(mp3)))
            send_audio(mp3, f"{n}) {label}")
        except Exception as e:  # noqa: BLE001
            print(voice, "failed:", e)


def run_chatterbox(text: str, out: Path) -> None:
    import torch
    import torchaudio as ta
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    torch.set_num_threads(max(1, (torch.get_num_threads() or 4)))
    model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    for n, kw, label in [
        (10, {}, "Chatterbox (مفتوح المصدر، يعمل على GitHub نفسه) — إعداد عادي"),
        (11, {"exaggeration": 0.7, "cfg_weight": 0.3}, "Chatterbox — أكثر حيوية وأبطأ قليلاً"),
    ]:
        try:
            wav = model.generate(text, language_id="ar", **kw)
            path = out / f"{n:02d}-chatterbox.wav"
            ta.save(str(path), wav, model.sr)
            mp3 = path.with_suffix(".mp3")
            import subprocess
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-b:a", "128k", str(mp3)], check=True)
            send_audio(mp3, f"{n}) {label}")
        except Exception as e:  # noqa: BLE001
            print("chatterbox", n, "failed:", e)
            send_text(f"⚠️ عينة Chatterbox رقم {n} فشلت: {str(e)[:200]}")


def main() -> int:
    which = sys.argv[1] if len(sys.argv) > 1 else "edge"
    out = settings.work_dir / "voice_samples"
    out.mkdir(parents=True, exist_ok=True)
    text = sample_text()
    print("TEXT:", text)
    {"edge": run_edge, "chatterbox": run_chatterbox}[which](text, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
