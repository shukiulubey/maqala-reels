#!/usr/bin/env python3
"""More Chatterbox voices (samples 14-17), all reading the same news text.

Chatterbox has one built-in voice; every other voice comes from a short reference
recording it imitates. These references are for listening tests only.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.voice_samples import send_audio, send_text, sample_text  # noqa: E402
from tools.voice_habibi import _asc_reference  # noqa: E402
from maqala.config import settings  # noqa: E402

RAW = "https://raw.githubusercontent.com/SWivid/Habibi-TTS/main/src/habibi_tts/assets/"


def _download(name: str, out: Path) -> Path:
    path = out / name
    r = requests.get(RAW + name, timeout=60)
    r.raise_for_status()
    path.write_bytes(r.content)
    wav = path.with_suffix(".ref.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-ac", "1", "-ar", "24000", str(wav)], check=True)
    return wav


def main() -> int:
    import torchaudio as ta
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    out = settings.work_dir / "voice_samples"
    out.mkdir(parents=True, exist_ok=True)
    text = sample_text()
    print("TEXT:", text)
    send_text("🎙️ أصوات إضافية من Chatterbox (14 إلى 17)، النص نفسه.")
    model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")

    jobs = [
        (14, "Chatterbox — الصوت نفسه (10) بنبرة أهدأ وأقرب لنشرة الأخبار",
         lambda: None, {"exaggeration": 0.35, "cfg_weight": 0.6, "temperature": 0.7}),
        (15, "Chatterbox — صوت رجل فصيح", lambda: _download("MSA.mp3", out), {}),
        (16, "Chatterbox — صوت رجل، مذيع استوديو بلكنة دمشقية", lambda: _asc_reference(out)[0], {}),
        (17, "Chatterbox — صوت رجل عميق", lambda: _download("EGY.mp3", out), {}),
    ]
    for n, label, ref_fn, kw in jobs:
        try:
            ref = ref_fn()
            wav = model.generate(text, language_id="ar", audio_prompt_path=str(ref) if ref else None, **kw)
            path = out / f"{n:02d}-chatterbox.wav"
            ta.save(str(path), wav, model.sr)
            mp3 = path.with_suffix(".mp3")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-b:a", "128k", str(mp3)], check=True)
            send_audio(mp3, f"{n}) {label}")
        except Exception as e:  # noqa: BLE001
            print(n, "failed:", e)
            send_text(f"⚠️ عينة {n} فشلت: {str(e)[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
