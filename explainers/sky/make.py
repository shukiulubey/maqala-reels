#!/usr/bin/env python3
"""«لماذا السماء زرقاء؟» — vertical explainer (1080x1920, 30 fps).

  python explainers/sky/make.py            # silent, timings estimated (for checking the drawings)
  python explainers/sky/make.py --voice    # Chatterbox voice cloned from assets/voice/ref_male.wav

The voice sets the timing: every scene lasts as long as its narration, and captions
light up word by word. Drawings live in explainer.html (render(t) draws any instant).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("TASHKEEL", "false")  # the spoken text below is already diacritized by hand

from maqala import tts  # noqa: E402

TITLE = "لماذا السماء زرقاء؟"  # v2: retakes for unhealthy voice takes
FPS, W, H = 30, 1080, 1920

# What the voice says. Diacritics are checked by hand (captions show the text without them).
SCENES = [
    "هَلْ تَسَاءَلْتَ يَوْمًا: لِمَاذَا السَّمَاءُ زَرْقَاءُ، مَعَ أَنَّ ضَوْءَ الشَّمْسِ أَبْيَضُ؟",
    "ضَوْءُ الشَّمْسِ الْأَبْيَضُ هُوَ فِي الْحَقِيقَةِ خَلِيطٌ مِنْ كُلِّ الْأَلْوَانِ، كَمَا نَرَى فِي قَوْسِ قُزَحَ.",
    "وَلِكُلِّ لَوْنٍ مَوْجَةٌ بِطُولٍ مُخْتَلِفٍ: الْأَحْمَرُ مَوْجَتُهُ طَوِيلَةٌ، وَالْأَزْرَقُ مَوْجَتُهُ قَصِيرَةٌ.",
    "وَحِينَ يَدْخُلُ الضَّوْءُ الْغِلَافَ الْجَوِّيَّ، يَصْطَدِمُ بِجُزَيْئَاتِ الْهَوَاءِ الصَّغِيرَةِ، "
    "فَتَتَبَعْثَرُ الْمَوْجَاتُ الزَّرْقَاءُ الْقَصِيرَةُ فِي كُلِّ اتِّجَاهٍ، أَكْثَرَ بِكَثِيرٍ مِنَ الْحَمْرَاءِ.",
    "لِذَلِكَ يَصِلُ الْأَزْرَقُ إِلَى عُيُونِنَا مِنْ كُلِّ أَنْحَاءِ السَّمَاءِ، فَنَرَاهَا زَرْقَاءَ.",
    "أَمَّا عِنْدَ الْغُرُوبِ، فَيَقْطَعُ الضَّوْءُ مَسَافَةً أَطْوَلَ، فَيَتَبَعْثَرُ الْأَزْرَقُ قَبْلَ أَنْ يَصِلَنَا، "
    "وَيَبْقَى الْبُرْتُقَالِيُّ وَالْأَحْمَرُ.",
    "أَعْجَبَكَ الشَّرْحُ؟ تَابِعْنَا لِلْمَزِيدِ.",
]


def track_for(voice: bool, work: Path) -> dict:
    engine = "chatterbox" if voice else "silent"
    track = tts.voice_track(SCENES, work, voice="", rate="+0%", max_seconds=58, engine=engine)
    if voice and track.get("engine") != "chatterbox":
        raise SystemExit(f"voice engine fell back to {track.get('engine')!r}; refusing to make a wrong video")
    for s in track["scenes"]:
        for w in s["words"]:
            w["w"] = tts.display_word(w["w"])
        s["words"] = [w for w in s["words"] if w["w"]]
    return track


def render(track: dict, audio: str | None, out: Path) -> None:
    from playwright.sync_api import sync_playwright

    duration = track["duration"]
    frames = int(round(duration * FPS))
    data = {"title": TITLE, "duration": duration,
            "scenes": [{"start": s["start"], "end": s["end"], "speech_end": s["speech_end"], "words": s["words"]}
                       for s in track["scenes"]]}
    enc = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-"]
    if audio:
        enc += ["-i", audio, "-c:a", "aac", "-b:a", "160k"]
    enc += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-t", f"{duration:.3f}", "-movflags", "+faststart", str(out)]
    ff = subprocess.Popen(enc, stdin=subprocess.PIPE)
    launch = {"args": ["--font-render-hinting=none"]}
    if os.environ.get("CHROME_PATH"):
        launch["executable_path"] = os.environ["CHROME_PATH"]
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch)
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.add_init_script(f"window.DATA = {json.dumps(data, ensure_ascii=False)};")
        page.goto((HERE / "explainer.html").as_uri())
        page.evaluate("() => document.fonts.ready")
        page.wait_for_function("() => window.READY === true")
        for i in range(frames):
            page.evaluate("t => window.render(t)", i / FPS)
            ff.stdin.write(page.screenshot(type="jpeg", quality=92))
            if i % 150 == 0:
                print(f"frame {i}/{frames}", flush=True)
        browser.close()
    ff.stdin.close()
    if ff.wait() != 0:
        raise SystemExit("ffmpeg failed")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", action="store_true")
    ap.add_argument("--out", default=str(HERE / "out" / "sky.mp4"))
    args = ap.parse_args()
    out = Path(args.out)
    work = out.parent / "work"
    work.mkdir(parents=True, exist_ok=True)
    track = track_for(args.voice, work)
    (out.parent / "track.json").write_text(json.dumps(track, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"duration {track['duration']:.1f}s, engine {track.get('engine')}")
    if track["duration"] >= 60:
        print("WARNING: 60 seconds or longer")
    render(track, track["audio"] if args.voice else None, out)
    print("done:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
