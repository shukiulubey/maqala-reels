"""Film the HTML template frame by frame (deterministic clock) and encode a 1080x1920 MP4."""
from __future__ import annotations

import base64
import hashlib
import random
import subprocess
from pathlib import Path

from .config import ROOT, settings

W, H = 1080, 1920
TEMPLATE = ROOT / "template" / "reel.html"
MUSIC_DIR = ROOT / "assets" / "music"


def _captions(track: dict) -> list[dict]:
    """Group the spoken words of each scene into short on-screen chunks (max 4 words / ~24 letters)."""
    chunks = []
    for scene in track["scenes"]:
        cur: list[dict] = []
        groups = []
        for w in scene["words"]:
            if cur and (len(cur) >= 4 or sum(len(x["w"]) for x in cur) + len(w["w"]) > 24):
                groups.append(cur)
                cur = []
            cur.append(w)
        if cur:
            groups.append(cur)
        for i, g in enumerate(groups):
            t0 = max(scene["start"], g[0]["t0"] - 0.06)
            t1 = groups[i + 1][0]["t0"] - 0.06 if i + 1 < len(groups) else min(scene["end"], g[-1]["t1"] + 0.45)
            chunks.append({"t0": round(t0, 3), "t1": round(t1, 3), "words": g})
    return chunks


def _prepare_images(image_path: str | None, work: Path) -> tuple[str | None, str | None]:
    """Crop the article photo to the frame (+8% for the slow zoom) and make a blurred copy."""
    if not image_path:
        return None, None
    sharp, blur = (work / "bg.jpg").resolve(), (work / "bg_blur.jpg").resolve()
    fit = f"scale={int(W*1.08)}:{int(H*1.08)}:force_original_aspect_ratio=increase,crop={int(W*1.08)}:{int(H*1.08)}"
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", image_path, "-vf", fit, "-q:v", "3", str(sharp)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(sharp), "-vf", "gblur=sigma=26,eq=saturation=0.8",
                        "-q:v", "4", str(blur)], check=True)
    except subprocess.CalledProcessError:
        return None, None
    return sharp.as_uri(), blur.as_uri()


def _pick_music(mood: str, seed: str) -> Path | None:
    if mood == "somber":
        return None
    folder = MUSIC_DIR / mood
    files = sorted(p for p in folder.glob("*") if p.suffix.lower() in {".mp3", ".m4a", ".wav", ".ogg"}) if folder.exists() else []
    if not files:
        files = sorted(p for p in MUSIC_DIR.rglob("*") if p.suffix.lower() in {".mp3", ".m4a", ".wav", ".ogg"})
    if not files:
        return None
    return random.Random(seed).choice(files)


def build_data(script: dict, track: dict, article: dict, work: Path) -> dict:
    img, img_blur = _prepare_images(article.get("image_path"), work)
    scenes = []
    for s, t in zip(script["scenes"], track["scenes"]):
        scenes.append({**s, "start": t["start"], "end": t["end"], "speech_end": t["speech_end"]})
    scenes[0]["start"] = 0.0  # the hook is on screen from the first frame
    return {
        "fps": settings.fps,
        "duration": track["duration"],
        "brand": settings.brand,
        "category": script.get("category") or article.get("category") or "",
        "mood": script.get("mood", "neutral"),
        "image": img,
        "imageBlur": img_blur,
        "scenes": scenes,
        "captions": _captions(track),
    }


def render(data: dict, voice_wav: str | None, out: Path, *, music_seed: str = "") -> dict:
    from playwright.sync_api import sync_playwright

    fps, dur = data["fps"], data["duration"]
    n_frames = int(round(dur * fps))
    cover_frame = int(min(dur - 0.1, 1.9) * fps)
    cover_path = out.with_name("cover.jpg")
    music = _pick_music(data.get("mood", "neutral"), music_seed or out.stem)

    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-"]
    if voice_wav:
        cmd += ["-i", voice_wav]
    else:
        cmd += ["-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=48000:cl=mono"]
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
        mv = settings.music_volume
        fade_out = max(dur - 2.0, 0)
        cmd += ["-filter_complex",
                f"[1:a]aresample=48000,asplit[v1][v2];"
                f"[2:a]aresample=48000,volume={mv},afade=t=in:d=1.2,afade=t=out:st={fade_out:.2f}:d=2[m];"
                f"[m][v2]sidechaincompress=threshold=0.04:ratio=5:attack=15:release=350[md];"
                f"[v1][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-filter_complex", "[1:a]aresample=48000,loudnorm=I=-14:TP=-1.5:LRA=11[a]", "-map", "0:v", "-map", "[a]"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-r", str(fps), "-g", str(fps * 2), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-t", f"{dur:.3f}", "-movflags", "+faststart", str(out)]

    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--allow-file-access-from-files", "--disable-gpu", "--font-render-hinting=none"])
            page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
            page.goto(TEMPLATE.as_uri())
            page.evaluate("d => window.init(d)", data)
            cdp = page.context.new_cdp_session(page)
            for i in range(n_frames):
                page.evaluate("t => window.renderAt(t)", i / fps)
                shot = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 90, "optimizeForSpeed": True})
                frame = base64.b64decode(shot["data"])
                enc.stdin.write(frame)
                if i == cover_frame:
                    cover_path.write_bytes(frame)
            browser.close()
    finally:
        enc.stdin.close()
        code = enc.wait()
    if code != 0:
        raise RuntimeError(f"ffmpeg exited with {code}")
    return {"video": str(out), "cover": str(cover_path), "duration": dur, "frames": n_frames,
            "music": music.name if music else None,
            "sha1": hashlib.sha1(out.read_bytes()).hexdigest()[:12]}
