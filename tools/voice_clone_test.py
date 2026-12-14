#!/usr/bin/env python3
"""Chatterbox reading the newest article in the voice of assets/voice/ref_male.wav
(samples 18 and 19), sent to Telegram."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.voice_samples import send_audio, send_text, sample_text  # noqa: E402
from maqala.config import settings  # noqa: E402

REF = ROOT / "assets" / "voice" / "ref_male.wav"
# light "broadcast" polish: cut rumble, a touch of presence, gentle compression, loudness
MASTER = ("highpass=f=70,equalizer=f=180:t=q:w=1:g=2,equalizer=f=3500:t=q:w=1.2:g=2.5,"
          "acompressor=threshold=-20dB:ratio=3:attack=10:release=120,loudnorm=I=-16:TP=-1.5")


def main() -> int:
    import torchaudio as ta
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    out = settings.work_dir / "voice_samples"
    out.mkdir(parents=True, exist_ok=True)
    text = sample_text()
    send_text("🎙️ صوت الرجل من البودكاست يقرأ خبراً من موقعك (18 و19).")
    model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    for n, label, kw in [
        (18, "صوت البودكاست — تقليد مباشر", {}),
        (19, "صوت البودكاست — نبرة أهدأ لنشرة أخبار + تحسين صوت استوديو",
         {"exaggeration": 0.35, "cfg_weight": 0.6, "temperature": 0.7}),
    ]:
        try:
            wav = model.generate(text, language_id="ar", audio_prompt_path=str(REF), **kw)
            raw = out / f"{n:02d}-clone.wav"
            ta.save(str(raw), wav, model.sr)
            mp3 = raw.with_suffix(".mp3")
            af = ["-af", MASTER] if n == 19 else []
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), *af, "-b:a", "128k", str(mp3)], check=True)
            send_audio(mp3, f"{n}) {label}")
        except Exception as e:  # noqa: BLE001
            print(n, "failed:", e)
            send_text(f"⚠️ عينة {n} فشلت: {str(e)[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
