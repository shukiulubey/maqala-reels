#!/usr/bin/env python3
"""Editorial news-explainer style (navy / sky / cream / gold), 30-40 s, from a site article.

  python explainers/editorial/make.py            # silent check
  python explainers/editorial/make.py --voice    # owner's voice + soft generated music

Structure: hook → 3 ideas → "اقرأ المقال" call to action → 3 s logo card.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ.setdefault("VOICE_REF", "assets/voice/ref_user.wav")
os.environ.setdefault("CB_EXAGGERATION", "0.5")
os.environ.setdefault("CB_CFG", "0.5")
os.environ.setdefault("CB_TEMPERATURE", "0.7")
sys.path.insert(0, str(HERE.parent))
import lib  # noqa: E402

TITLE = "الليلة التي خنقت فيها بحيرة نايوس الآلاف"
ARTICLE = "elmakale.net.sy/lake-nyos-disaster-cameroon-history"
TAGLINE = "حيث المعرفة أجمل"
END_CARD = 3.0  # seconds of logo at the end

# (keyword on screen ≤ 4 words, spoken text — diacritized by hand)
SCENES = [
    ("بحيرة قاتلة", "بُحَيْرَةٌ هَادِئَةٌ قَتَلَتْ قُرًى كَامِلَةً فِي لَيْلَةٍ وَاحِدَةٍ."),
    ("سحابة لا تُرى", "عَامَ أَلْفٍ وَتِسْعِمِئَةٍ وَسِتَّةٍ وَثَمَانِينَ، أَطْلَقَتْ بُحَيْرَةُ نَايُوسَ فِي الْكَامِيرُونِ "
                      "سَحَابَةً خَفِيَّةً مِنْ ثَانِي أُكْسِيدِ الْكَرْبُونِ."),
    ("أثقل من الهواء", "الْغَازُ أَثْقَلُ مِنَ الْهَوَاءِ، فَزَحَفَ فِي الْوِدْيَانِ، "
                       "وَخَنَقَ أَلْفًا وَسَبْعَمِئَةٍ وَسِتَّةً وَأَرْبَعِينَ شَخْصًا وَهُمْ نِيَامٌ."),
    ("أنابيب تنقذ الأرواح", "وَالْيَوْمَ تَسْحَبُ أَنَابِيبُ عِلْمِيَّةٌ الْغَازَ مِنْ قَاعِ الْبُحَيْرَةِ بِبُطْءٍ، "
                            "كَيْ لَا تَتَكَرَّرَ الْكَارِثَةُ."),
    ("اقرأ المقال", "الْقِصَّةُ كَامِلَةً عَلَى مَوْقِعِ الْمَقَالَةِ."),
]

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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", action="store_true")
    args = ap.parse_args()
    out = HERE / "out" / "editorial.mp4"
    work = out.parent / "work"
    work.mkdir(parents=True, exist_ok=True)
    track = lib.make_track([s for _, s in SCENES], args.voice, work)
    if args.voice:
        lib.align_to_audio(track)
    track["duration"] = round(track["duration"] + END_CARD, 3)
    (out.parent / "track.json").write_text(json.dumps(track, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"duration {track['duration']:.1f}s, engine {track.get('engine')}")
    audio = None
    if args.voice:
        audio = mix(lib.mute_tails(track, work), music(track["duration"], work / "pad.wav"), track["duration"],
                    work / "final_audio.wav")
    lib.render(HERE / "explainer.html", TITLE, track, audio, out,
               extra={"tagline": TAGLINE, "article": ARTICLE, "endCard": END_CARD},
               scene_params=[{"keyword": k} for k, _ in SCENES])
    print("done:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
