#!/usr/bin/env python3
"""script.json → finished vertical video (voice, captions, animated layouts).

  python autovideo/make.py autovideo/out/script.json --voice user      # the owner's voice
  python autovideo/make.py autovideo/out/script.json --voice podcast   # the podcast voice
  python autovideo/make.py autovideo/out/script.json --silent          # quick check, no voice

Icons are OpenMoji (CC BY-SA 4.0), read from OPENMOJI_DIR (the npm package's folder).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

TAGLINE = "حيث المعرفة أجمل"
END_CARD = 3.0   # seconds of logo card after the last scene
# the closing line is always the same, so one good take of it is saved and reused (see tts._outro_cache)
OUTRO_SPOKEN = "تَابِعُوا مَوْقِعَ الْمَقَالَةِ، حَيْثُ الْمَعْرِفَةُ أَجْمَلُ."

VOICES = {
    # reference recording, expressiveness, cfg, temperature
    "user": ("assets/voice/ref_user.wav", "0.5", "0.5", "0.7"),
    "podcast": ("assets/voice/ref_male.wav", "0.7", "0.4", "0.8"),
}


def icon_svgs(emojis: set[str]) -> dict[str, str]:
    base = Path(os.environ.get("OPENMOJI_DIR", HERE / "openmoji"))
    table = {}
    try:
        for e in json.loads((base / "data" / "openmoji.json").read_text(encoding="utf-8")):
            table[e["emoji"]] = e["hexcode"]
            table[e["emoji"].replace("\ufe0f", "")] = e["hexcode"]
    except FileNotFoundError:
        print("WARNING: OpenMoji data missing; icons will be blank")
    out = {}
    for e in emojis:
        code = table.get(e) or table.get(e.replace("\ufe0f", "")) or "1F4A1"
        f = base / "color" / "svg" / f"{code}.svg"
        if not f.exists():
            f = base / "color" / "svg" / "1F4A1.svg"
        if f.exists():
            svg = f.read_text(encoding="utf-8")
            m = re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S)
            out[e] = m.group(1) if m else ""
    return out


def collect_emojis(script: dict) -> set[str]:
    found = set()
    for s in script["scenes"]:
        for k in ("icon",):
            if s.get(k):
                found.add(s[k])
        for it in s.get("items") or []:
            if it.get("icon"):
                found.add(it["icon"])
        for side in ("left", "right"):
            if isinstance(s.get(side), dict) and s[side].get("icon"):
                found.add(s[side]["icon"])
    found.add("💡")
    return found


def sound_mix(lib, track: dict, params: list[dict], script: dict, work: Path) -> str:
    """Voice + mood music + topic ambience + effects on the animation, at -14 LUFS."""
    from maqala import sound
    dur, end_at = track["duration"], track["duration"] - END_CARD
    pad = sound.music(dur, work / "pad.wav", script.get("mood") or "calm")
    amb = sound.ambience(script.get("ambience") or "none", dur, work / "amb.wav")
    fx = sound.sfx(track["scenes"], params, dur, end_at, work / "sfx.wav")
    print(f"sound: mood {script.get('mood') or 'calm'}, ambience {script.get('ambience') or 'none'}")
    return sound.mix(lib.mute_tails(track, work), pad, dur, work / "final_audio.wav",
                     effects=fx, amb=amb, end_card_at=end_at)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("--voice", choices=list(VOICES), default="user")
    ap.add_argument("--silent", action="store_true")
    ap.add_argument("--out", default=str(HERE / "out" / "video.mp4"))
    args = ap.parse_args()

    ref, exag, cfg, temp = VOICES[args.voice]
    os.environ.setdefault("VOICE_REF", ref)
    os.environ.setdefault("CB_EXAGGERATION", exag)
    os.environ.setdefault("CB_CFG", cfg)
    os.environ.setdefault("CB_TEMPERATURE", temp)
    sys.path.insert(0, str(ROOT / "explainers"))
    import lib  # noqa: E402  (imports maqala.config, which reads the env set above)

    script = json.loads(Path(args.script).read_text(encoding="utf-8"))
    out = Path(args.out)
    work = out.parent / "work"
    work.mkdir(parents=True, exist_ok=True)
    voice = not args.silent
    if script["scenes"] and script["scenes"][-1].get("type") == "outro" and os.environ.get("FIXED_OUTRO", "on") != "off":
        script["scenes"][-1]["spoken"] = OUTRO_SPOKEN
    track = lib.make_track([s["spoken"] for s in script["scenes"]], voice, work)
    if voice:
        lib.align_to_audio(track)
    track["duration"] = round(track["duration"] + END_CARD, 3)     # logo + tagline at the end
    (out.parent / "track.json").write_text(json.dumps(track, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"duration {track['duration']:.1f}s, engine {track.get('engine')}")
    params = [{**{k: v for k, v in s.items() if k != "spoken"}, "keyword": s.get("heading") or ""}
              for s in script["scenes"]]
    audio = None
    if voice:
        try:
            audio = sound_mix(lib, track, params, script, work)
        except Exception as e:      # effects are a bonus: fall back to voice + plain music
            print("sound design failed, plain mix:", e)
            audio = lib.mix(lib.mute_tails(track, work), lib.music(track["duration"], work / "pad.wav"),
                            track["duration"], work / "final_audio.wav")
    article = (script.get("article") or "").replace("https://", "").replace("http://", "")
    lib.render(HERE / "template.html", script["title"], track, audio, out,
               extra={"icons": icon_svgs(collect_emojis(script)), "tagline": TAGLINE, "endCard": END_CARD,
                      "article": article or "elmakale.net.sy", "cta": "اقرأ المقال" if article else "تابع المقالة"},
               scene_params=params)
    print("done:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
