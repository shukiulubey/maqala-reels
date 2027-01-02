"""Shared engine for the vertical explainers (1080x1920, 30 fps).

A topic folder holds make.py (TITLE + SCENES, the spoken text) and explainer.html
(window.render(t) draws any instant). This module makes the voice, lines the captions
up with the real pauses in that voice, films the page frame by frame and muxes it.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("TASHKEEL", "false")  # explainer scripts are diacritized by hand

from maqala import tts  # noqa: E402

FPS, W, H = 30, 1080, 1920


def make_track(scenes: list[str], voice: bool, work: Path) -> dict:
    engine = "chatterbox" if voice else "silent"
    try:
        track = tts.voice_track(scenes, work, voice="", rate="+0%", max_seconds=58, engine=engine)
    except tts.TooLong:
        # takes are cached, so this only re-times them; a couple of seconds over beats no video
        print("WARNING: voice runs past 58 s even sped up; allowing up to 65 s")
        track = tts.voice_track(scenes, work, voice="", rate="+0%", max_seconds=65, engine=engine)
    if voice and track.get("engine") != "chatterbox":
        raise SystemExit(f"voice engine fell back to {track.get('engine')!r}; refusing to make a wrong video")
    for s in track["scenes"]:
        for w in s["words"]:
            w["w"] = tts.display_word(w["w"])
        s["words"] = [w for w in s["words"] if w["w"]]
    return track


def align_to_audio(track: dict) -> None:
    """Re-time captions from the voice itself: each pause-separated stretch of speech is
    matched to a punctuation-separated phrase; words inside share it by length."""
    import numpy as np
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", track["audio"], "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, dtype=np.float32)
    hop = 160  # 10 ms
    env = np.array([np.sqrt((x[i:i + hop] ** 2).mean()) for i in range(0, len(x) - hop, hop)])
    on = env > 0.02

    def segments(a: float, b: float):
        segs, cur = [], None
        for f in range(int(a * 100), min(int(b * 100), len(on))):
            if on[f]:
                if cur and f - cur[1] <= 20:
                    cur[1] = f
                else:
                    if cur:
                        segs.append(cur)
                    cur = [f, f]
        if cur:
            segs.append(cur)
        segs = [s for s in segs if s[1] - s[0] >= 8]
        while segs and env[segs[-1][0]:segs[-1][1] + 1].mean() < 0.04:
            segs.pop()
        while segs and env[segs[0][0]:segs[0][1] + 1].mean() < 0.04:
            segs.pop(0)
        return [(s[0] / 100, (s[1] + 1) / 100) for s in segs]

    def spread(words, a, b):
        wts = [len(w) + 2 for w in words]
        tot, t, out = sum(wts), a, []
        for w, k in zip(words, wts):
            d = (b - a) * k / tot
            out.append({"t0": round(t, 3), "t1": round(t + d, 3), "w": w})
            t += d
        return out

    for i, s in enumerate(track["scenes"]):
        words = [w["w"] for w in s["words"]]
        phrases, cur = [], []
        for w in words:
            cur.append(w)
            if w[-1] in "،:؛,.؟!?":
                phrases.append(cur)
                cur = []
        if cur:
            phrases.append(cur)
        segs = segments(s["start"], s["end"])
        if segs and len(segs) == len(phrases):
            s["words"] = [x for ph, (a, b) in zip(phrases, segs) for x in spread(ph, a, b)]
            how = "phrases"
        elif segs:
            s["words"] = spread(words, segs[0][0], segs[-1][1])
            how = "span"
        else:
            how = "estimate"
        print(f"captions scene {i}: {how} ({len(phrases)} phrases, {len(segs)} speech stretches)")


def mute_tails(track: dict, work: Path) -> str:
    """Silence anything after each scene's last aligned word (quiet mumbles the model adds)."""
    parts = []
    for s in track["scenes"]:
        if s["words"]:
            c = s["words"][-1]["t1"] + 0.25
            if s["end"] - c > 0.2:
                parts.append((round(c, 2), round(s["end"], 2)))
    if not parts:
        return track["audio"]
    out = work / "voice_clean.wav"
    vol = ",".join(f"volume=enable='between(t,{c},{e})':volume=0" for c, e in parts)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", track["audio"], "-af", vol, str(out)], check=True)
    print("muted tails:", parts)
    return str(out)


def render(html: Path, title: str, track: dict, audio: str | None, out: Path,
           extra: dict | None = None, scene_params: list[dict] | None = None) -> None:
    from playwright.sync_api import sync_playwright

    duration = track["duration"]
    frames = int(round(duration * FPS))
    data = {"title": title, "duration": duration,
            "scenes": [{"start": s["start"], "end": s["end"], "speech_end": s["speech_end"], "words": s["words"]}
                       for s in track["scenes"]]}
    if scene_params:
        for s, p in zip(data["scenes"], scene_params):
            s.update({k: v for k, v in p.items() if k not in s})
    data.update(extra or {})
    enc = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-"]
    if audio:
        enc += ["-i", audio, "-c:a", "aac", "-b:a", "160k"]
    enc += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-maxrate", "2500k", "-bufsize", "5000k",
            "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-r", str(FPS), "-t", f"{duration:.3f}", "-movflags", "+faststart", str(out)]
    ff = subprocess.Popen(enc, stdin=subprocess.PIPE)
    launch = {"args": ["--font-render-hinting=none"]}
    if os.environ.get("CHROME_PATH"):
        launch["executable_path"] = os.environ["CHROME_PATH"]
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch)
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.add_init_script(f"window.DATA = {json.dumps(data, ensure_ascii=False)};")
        page.goto(html.as_uri())
        page.evaluate("() => document.fonts.ready")
        page.wait_for_function("() => window.READY === true")
        for i in range(frames):
            page.evaluate("t => window.render(t)", i / FPS)
            ff.stdin.write(page.screenshot(type="jpeg", quality=92))
            if i % 300 == 0:
                print(f"frame {i}/{frames}", flush=True)
        browser.close()
    ff.stdin.close()
    if ff.wait() != 0:
        raise SystemExit("ffmpeg failed")


def main(here: Path, title: str, scenes: list[str], name: str) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", action="store_true")
    args = ap.parse_args()
    out = here / "out" / f"{name}.mp4"
    work = out.parent / "work"
    work.mkdir(parents=True, exist_ok=True)
    track = make_track(scenes, args.voice, work)
    if args.voice:
        align_to_audio(track)
    (out.parent / "track.json").write_text(json.dumps(track, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"duration {track['duration']:.1f}s, engine {track.get('engine')}")
    audio = mute_tails(track, work) if args.voice else None
    render(here / "explainer.html", title, track, audio, out)
    print("done:", out)
    return 0


# soft original pad (A minor → F → C → G), generated here, so no music licence is involved
PAD = ("aevalsrc='0.06*(sin(2*PI*{a}*t)+0.7*sin(2*PI*{b}*t)+0.5*sin(2*PI*{c}*t))"
       "*(0.6+0.4*sin(2*PI*0.25*t))':s=44100:d=4")
CHORDS = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 261.63, 329.63), (196.0, 246.94, 293.66)]


def music(duration: float, out: Path) -> Path:
    parts = out.parent / "pad_parts"
    parts.mkdir(exist_ok=True)
    files = []
    for k, (a, b, c) in enumerate(CHORDS):
        f = parts / f"c{k}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", PAD.format(a=a, b=b, c=c),
                        "-af", "afade=t=in:d=1.2,afade=t=out:st=2.6:d=1.4", str(f)], check=True)
        files.append(f)
    loops = int(duration // 4) + 2
    lst = parts / "list.txt"
    lst.write_text("".join(f"file '{files[k % 4].name}'\n" for k in range(loops)))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-af", f"lowpass=f=1800,aecho=0.8:0.6:120:0.35,atrim=0:{duration:.2f},"
                           f"afade=t=out:st={duration - 2:.2f}:d=2", str(out)], check=True)
    return out


def mix(voice: str, pad: Path, duration: float, out: Path) -> str:
    """Music ducked under the voice (sidechain), padded to the full length with the logo card."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", voice, "-i", str(pad), "-filter_complex",
                    f"[0:a]aresample=44100,apad=whole_dur={duration:.2f},asplit=2[v][sc];"
                    "[1:a]volume=0.55[m];[m][sc]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400[md];"
                    "[v][md]amix=inputs=2:duration=first:normalize=0[out]",
                    "-map", "[out]", "-ac", "2", str(out)], check=True)
    return str(out)
