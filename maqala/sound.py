"""Everything the video sounds like apart from the voice, generated here so no licence is involved.

- music(): a soft chord pad in one of four moods (calm / mystery / history / science)
- ambience(): a very quiet bed that fits the topic (water, wind, rain, fire, night, space, city)
- sfx(): small effects placed on the animation: an opening hit, a whoosh on every scene change,
  a pop when the keyword or an icon springs in, ticks while a number counts up, chimes on the
  call to action and the logo card. Timings mirror autovideo/template.html.
- mix(): voice on top; music + ambience ducked under it; effects unducked; music lifts on the
  logo card; the whole thing normalised to -14 LUFS (what Reels / Shorts / TikTok play at).
"""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 44100

# ---------- music ----------
MOODS = {   # four chords (Hz), tremolo speed, low-pass, echo delay
    "calm":    ([(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 261.63, 329.63), (196.0, 246.94, 293.66)], .25, 1800, 120),
    "mystery": ([(146.83, 174.61, 220.0), (116.54, 146.83, 174.61), (98.0, 116.54, 146.83), (110.0, 138.59, 164.81)], .15, 1200, 260),
    "history": ([(130.81, 155.56, 196.0), (103.83, 130.81, 155.56), (155.56, 196.0, 233.08), (116.54, 146.83, 174.61)], .18, 1500, 340),
    "science": ([(261.63, 329.63, 392.0), (196.0, 246.94, 293.66), (220.0, 261.63, 329.63), (174.61, 220.0, 261.63)], .5, 2600, 90),
}
PAD = ("aevalsrc='0.06*(sin(2*PI*{a}*t)+0.7*sin(2*PI*{b}*t)+0.5*sin(2*PI*{c}*t)+0.25*sin(2*PI*{a}/2*t))"
       "*(0.6+0.4*sin(2*PI*{trem}*t))':s=44100:d=4")


def music(duration: float, out: Path, mood: str = "calm") -> Path:
    chords, trem, lp, echo = MOODS.get(mood, MOODS["calm"])
    parts = out.parent / f"pad_parts_{mood}"
    parts.mkdir(exist_ok=True)
    files = []
    for k, (a, b, c) in enumerate(chords):
        f = parts / f"c{k}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", PAD.format(a=a, b=b, c=c, trem=trem),
                        "-af", "afade=t=in:d=1.2,afade=t=out:st=2.6:d=1.4", str(f)], check=True)
        files.append(f)
    lst = parts / "list.txt"
    lst.write_text("".join(f"file '{files[k % 4].name}'\n" for k in range(int(duration // 4) + 2)))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-af", f"lowpass=f={lp},aecho=0.8:0.6:{echo}:0.35,atrim=0:{duration:.2f},"
                           f"afade=t=in:d=0.6,afade=t=out:st={max(duration - 2, 0):.2f}:d=2", str(out)], check=True)
    return out


# ---------- ambience ----------
def _write(x: np.ndarray, out: Path) -> Path:
    x = np.clip(x, -1, 1)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return out


def _lavfi(src: str, af: str, duration: float, out: Path) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-af",
                    f"{af},atrim=0:{duration:.2f},afade=t=in:d=1.5,afade=t=out:st={max(duration - 2, 0):.2f}:d=2",
                    "-ar", str(SR), "-ac", "1", str(out)], check=True)
    return out


def ambience(kind: str, duration: float, out: Path) -> Path | None:
    try:
        return _ambience(kind, duration, out)
    except Exception as e:      # a missing bed must never cost the video
        print('ambience skipped:', e)
        return None


def _ambience(kind: str, duration: float, out: Path) -> Path | None:
    d = f"d={duration + 1:.2f}"
    rng = np.random.default_rng(7)
    if kind == "water":
        return _lavfi(f"anoisesrc=c=brown:a=0.5:{d}", "highpass=f=90,lowpass=f=650,tremolo=f=0.22:d=0.5", duration, out)
    if kind == "wind":
        return _lavfi(f"anoisesrc=c=pink:a=0.45:{d}", "bandpass=f=520:width_type=h:w=420,tremolo=f=0.11:d=0.75", duration, out)
    if kind == "rain":
        return _lavfi(f"anoisesrc=c=white:a=0.18:{d}", "highpass=f=1400,lowpass=f=7000,tremolo=f=0.3:d=0.2", duration, out)
    if kind == "city":
        return _lavfi(f"anoisesrc=c=brown:a=0.5:{d}", "lowpass=f=220,highpass=f=50,tremolo=f=0.1:d=0.4", duration, out)
    if kind == "space":
        return _lavfi(f"aevalsrc='0.12*(sin(2*PI*55*t)+0.6*sin(2*PI*82.4*t)+0.3*sin(2*PI*110.3*t))*(0.7+0.3*sin(2*PI*0.07*t))':s={SR}:{d}",
                      "lowpass=f=400", duration, out)
    n = int(SR * duration)
    t = np.arange(n) / SR
    if kind == "fire":            # low rumble + random crackles
        base = out.with_name("amb_base.wav")
        _lavfi(f"anoisesrc=c=brown:a=0.4:{d}", "lowpass=f=260", duration, base)
        with wave.open(str(base)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)[:n] / 32768
        x = np.pad(x, (0, n - len(x)))
        k = np.exp(-np.arange(int(SR * .012)) / (SR * .002)) * rng.uniform(-1, 1, int(SR * .012))
        for pos in rng.integers(0, n - len(k), int(duration * 9)):
            x[pos:pos + len(k)] += k * rng.uniform(.15, .6)
        return _write(x * .8, out)
    if kind == "night":           # crickets: short chirp bursts at ~4.4 kHz
        gate = np.zeros(n)
        for s0 in np.arange(0.3, duration, 1.15):
            for c in range(3):
                a = int((s0 + c * .07 + rng.uniform(0, .02)) * SR)
                gate[a:a + int(SR * .04)] = np.hanning(int(SR * .04))[: max(0, min(int(SR * .04), n - a))]
        return _write(.12 * gate * np.sin(2 * np.pi * 4400 * t), out)
    return None


# ---------- effects ----------
def _env(n, decay):
    return np.exp(-np.arange(n) / (SR * decay))


def _boom():
    n = int(SR * 1.1); t = np.arange(n) / SR
    f = 40 + 55 * np.exp(-t / .12)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, .32)
    hit = np.convolve(np.random.default_rng(1).uniform(-1, 1, n), np.ones(40) / 40, "same") * _env(n, .04)
    return 1.05 * body + .5 * hit


def _whoosh():
    n = int(SR * .55); rng = np.random.default_rng(2)
    noise = rng.uniform(-1, 1, n)
    lo = np.convolve(noise, np.ones(12) / 12, "same"); band = lo - np.convolve(lo, np.ones(90) / 90, "same")
    return .9 * band * np.sin(np.pi * np.arange(n) / n) ** 2


def _pop():
    n = int(SR * .13); t = np.arange(n) / SR
    f = 330 + 700 * np.exp(-t / .025)
    return .55 * np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, .035)


def _tick():
    n = int(SR * .025)
    return .3 * np.diff(np.random.default_rng(3).uniform(-1, 1, n + 1)) * _env(n, .004)


def _chime(low=False):
    n = int(SR * 1.6); t = np.arange(n) / SR
    base = 659.25 if low else 1318.5
    x = sum(a * np.sin(2 * np.pi * base * m * t) for m, a in ((1, 1), (1.5, .5), (2, .3), (3, .12)))
    return .16 * x * _env(n, .45) * np.minimum(1, t / .004)


def events(scenes: list[dict], params: list[dict], end_card_at: float | None) -> list[tuple[float, str]]:
    """When each effect plays; mirrors the reveal times in autovideo/template.html."""
    def at(s, j, n):
        return s["start"] + .2 + (s["speech_end"] - .3 - s["start"] - .2) * (j + .15) / max(n, 1)

    ev = [(0.0, "boom"), (.7, "chime")]
    for i, (s, p) in enumerate(zip(scenes, params)):
        kind = p.get("type")
        if i > 0:
            ev.append((s["start"] - .12, "whoosh"))
        if p.get("keyword") and kind != "outro":
            ev.append((s["start"] + .32, "pop"))
        if kind == "hook":
            ev.append((s["start"] + .35, "pop"))
        elif kind == "number":
            ev.append((s["start"] + .3, "pop"))
            v = str(p.get("value", ""))
            digits = "".join(ch for ch in v if ch.isdigit())
            is_year = len(digits) == 4 and digits[:2] in ("15", "16", "17", "18", "19", "20")
            if digits and not is_year:
                ev += [(s["start"] + .4 + k * .07, "tick") for k in range(int(1.4 / .07))]
            ev.append((s["start"] + 1.85, "pop"))
        elif kind in ("icons", "steps"):
            items = p.get("items") or p.get("steps") or []
            n = min(len(items), 3 if kind == "icons" else 4) or 1
            ev += [(at(s, j, n) + .15, "pop") for j in range(n)]
        elif kind == "compare":
            ev += [(at(s, 0, 2) + .15, "pop"), (at(s, 1, 2) + .15, "pop")]
        elif kind in ("quote", "fraction"):
            ev.append((s["start"] + .3, "pop"))
        elif kind == "outro":
            ev += [(s["start"] + .45, "pop"), (s["start"] + .95, "chime")]
    if end_card_at:
        ev.append((end_card_at + .1, "chime_low"))
    return ev


def sfx(scenes, params, duration: float, end_card_at: float | None, out: Path) -> Path:
    bank = {"boom": _boom(), "whoosh": _whoosh(), "pop": _pop(), "tick": _tick(),
            "chime": _chime(), "chime_low": _chime(low=True)}
    x = np.zeros(int(SR * (duration + 2)))
    for t0, name in events(scenes, params, end_card_at):
        a = int(max(t0, 0) * SR); clip = bank[name][: len(x) - a]
        x[a:a + len(clip)] += clip
    return _write(x[: int(SR * duration)], out)


# ---------- final mix ----------
def mix(voice: str, pad: Path, duration: float, out: Path, *, effects: Path | None = None,
        amb: Path | None = None, end_card_at: float | None = None) -> str:
    inputs = ["-i", voice, "-i", str(pad)]
    bed = "[1:a]volume=0.55[m0];"
    if amb:
        inputs += ["-i", str(amb)]
        bed = f"[1:a]volume=0.55[m1];[{len(inputs) // 2 - 1}:a]aresample=44100,volume=0.6[a0];[m1][a0]amix=inputs=2:normalize=0[m0];"
    lift = f"volume='if(gte(t,{end_card_at:.2f}),1.7,1)':eval=frame," if end_card_at else ""
    graph = (f"[0:a]aresample=44100,apad=whole_dur={duration:.2f},asplit=2[v][sc];{bed}"
             f"[m0]{lift}anull[m];[m][sc]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400[md];")
    n = 2
    if effects:
        inputs += ["-i", str(effects)]
        graph += f"[{len(inputs) // 2 - 1}:a]aresample=44100,volume=0.32[fx];"
        n = 3
    graph += "[v][md]" + ("[fx]" if effects else "") + f"amix=inputs={n}:duration=first:normalize=0,"
    graph += "loudnorm=I=-14:TP=-1:LRA=11,aresample=44100[out]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph,
                    "-map", "[out]", "-ac", "2", str(out)], check=True)
    return str(out)
