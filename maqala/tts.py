"""Free Arabic voice-over with per-word timings (for synced captions).

1. edge-tts (free, natural Arabic voices, gives exact word timings). It uses the
   read-aloud service behind Microsoft Edge: unofficial, so it can stop working one day.
2. Piper (offline, free) if PIPER_MODEL is set: word timings are estimated.
3. Chatterbox (open source, MIT): clones the voice in a short reference recording.
   Runs on CPU; word timings are estimated per scene. Falls back to edge-tts.
4. "silent": no voice, timings estimated. Only for previews; never published.
"""
from __future__ import annotations

import asyncio
import re
import shutil
import dataclasses
import hashlib
import os
import subprocess
from pathlib import Path

SR = 48000            # sample rate of the final voice track
LEAD_IN = 0.30        # silence before the first word
GAP = 0.22            # silence between scenes
TAIL = 1.2            # hold after the last word, for the outro
TASHKEEL = re.compile(r"[ً-ْٰ]")


class TooLong(RuntimeError):
    pass


def display_word(w: str) -> str:
    return TASHKEEL.sub("", w).strip()


def _decode_to_pcm(src: Path) -> bytes:
    """Any audio file -> raw mono s16le at SR."""
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(src), "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
        check=True, capture_output=True,
    ).stdout


def _seconds(pcm: bytes) -> float:
    return len(pcm) / 2 / SR


def _silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(round(seconds * SR))


def _estimate_words(text: str, start: float, end: float) -> list[dict]:
    words = [w for w in text.split() if display_word(w)]
    if not words:
        return []
    weights = [len(display_word(w)) + 2 for w in words]
    total, span, t = sum(weights), max(end - start, 0.1), start
    out = []
    for w, k in zip(words, weights):
        d = span * k / total
        out.append({"t0": round(t, 3), "t1": round(t + d, 3), "w": display_word(w)})
        t += d
    return out


# ---------- engines ----------

async def _edge_one(text: str, voice: str, rate: str, mp3: Path) -> list[dict]:
    import edge_tts

    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    words, audio = [], bytearray()
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            t0 = chunk["offset"] / 1e7
            words.append({"t0": t0, "t1": t0 + chunk["duration"] / 1e7, "w": display_word(chunk["text"])})
    if not audio:
        raise RuntimeError("edge-tts returned no audio")
    mp3.write_bytes(bytes(audio))
    return [w for w in words if w["w"]]


def _edge(texts: list[str], voice: str, rate: str, work: Path):
    out = []
    for i, text in enumerate(texts):
        mp3 = work / f"voice_{i}.mp3"
        words = asyncio.run(_edge_one(text, voice, rate, mp3))
        out.append((_decode_to_pcm(mp3), words))
    return out


def _piper(texts: list[str], model: str, rate_pct: int, work: Path):
    exe = shutil.which("piper")
    if not exe:
        raise RuntimeError("piper is not installed")
    out = []
    for i, text in enumerate(texts):
        wav = work / f"voice_{i}.wav"
        length_scale = str(round(1 / (1 + rate_pct / 100), 3))
        subprocess.run([exe, "--model", model, "--length_scale", length_scale, "--output_file", str(wav)],
                       input=text.encode(), check=True, capture_output=True)
        pcm = _decode_to_pcm(wav)
        out.append((pcm, _estimate_words(text, 0.05, _seconds(pcm) - 0.05)))
    return out


_CB_MODEL = None
_CB_CACHE: dict[tuple[int, str], Path] = {}
TRIM = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse,"
        "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,areverse")
# light "broadcast" polish on the final voice track
MASTER = ("highpass=f=70,equalizer=f=180:t=q:w=1:g=2,equalizer=f=3500:t=q:w=1.2:g=2.5,"
          "acompressor=threshold=-20dB:ratio=3:attack=10:release=120,loudnorm=I=-16:TP=-1.5")


# A healthy take reads Arabic at roughly 0.35-0.7 s per word. Far slower usually means the
# model repeated a phrase or mumbled after the sentence; far faster means it skipped words.
SEC_PER_WORD = (0.33, 0.72)
MAX_PAUSE = 0.8  # natural pauses at commas run 0.2-0.6 s


def _take_stats(raw: Path) -> tuple[float, float]:
    """(seconds of audio after trimming, longest silent gap inside it). A long gap followed
    by more sound is how a repeated or mumbled tail usually shows up."""
    import numpy as np
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(raw), "-af", TRIM, "-f", "s16le", "-ac", "1",
                          "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
    hop = SR // 100
    env = np.array([np.sqrt((x[i:i + hop] ** 2).mean()) for i in range(0, max(len(x) - hop, 0), hop)])
    voiced = np.where(env > 0.02)[0]
    gap = float(np.diff(voiced).max() - 1) / 100 if len(voiced) > 1 else 0.0
    return _seconds(pcm), gap


def _healthy(err_parts: tuple[float, float]) -> bool:
    spw, gap = err_parts
    return SEC_PER_WORD[0] <= spw <= SEC_PER_WORD[1] and gap < MAX_PAUSE


def _cb_best_take(spoken: str, n_words: int, work: Path, i, settings, ta, takes: int = 4,
                  split: bool = True) -> Path:
    """Generate up to `takes` takes, stop at the first healthy one. If none is healthy, read
    the sentence phrase by phrase (short inputs are far steadier) and keep whichever is better."""
    best, best_err, best_parts = _cb_takes(spoken, n_words, work, i, settings, ta, takes)
    phrases = [p for p in re.split(r"(?<=[،,:؛.؟!])\s+", spoken) if p.strip()]
    if split and not _healthy(best_parts) and len(phrases) > 1:
        pieces = []
        for k, ph in enumerate(phrases):
            nw = len([w for w in ph.split() if display_word(w)])
            pieces.append(_cb_best_take(ph, nw, work, f"{i}p{k}", settings, ta, takes=3, split=False))
        joined = work / f"voice_{i}.phrases.wav"
        inputs, chain = [], ""
        for k, piece in enumerate(pieces):
            inputs += ["-i", str(piece)]
            chain += f"[{k}:a]{TRIM},aresample={SR},apad=pad_dur=0.18[a{k}];"
        chain += "".join(f"[a{k}]" for k in range(len(pieces))) + f"concat=n={len(pieces)}:v=0:a=1[out]"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", chain, "-map", "[out]",
                        "-ac", "1", str(joined)], check=True)
        secs, gap = _take_stats(joined)
        spw = secs / max(n_words, 1)
        err = abs(spw - 0.5) + max(0.0, gap - 0.6)
        print(f"voice scene {i} phrase by phrase: {spw:.2f} s/word, longest pause {gap:.2f}s")
        if err < best_err:
            return joined
    return best


def _cb_takes(spoken: str, n_words: int, work: Path, i, settings, ta, takes: int):
    best, best_err, best_parts = None, None, (0.0, 9.9)
    for take in range(takes):
        temp = settings.cb_temperature if take == 0 else max(0.5, settings.cb_temperature - 0.1 * take)
        exag = settings.cb_exaggeration if take < 2 else max(0.45, settings.cb_exaggeration - 0.15)
        wav = _CB_MODEL.generate(spoken, language_id="ar", audio_prompt_path=str(settings.voice_ref),
                                 exaggeration=exag, cfg_weight=settings.cb_cfg, temperature=temp)
        raw = work / f"voice_{i}.take{take}.wav"
        ta.save(str(raw), wav, _CB_MODEL.sr)
        secs, gap = _take_stats(raw)
        spw = secs / max(n_words, 1)
        print(f"voice scene {i} take {take}: {spw:.2f} s/word, longest pause {gap:.2f}s")
        err = abs(spw - 0.5) + max(0.0, gap - 0.6)
        if best is None or err < best_err:
            best, best_err, best_parts = raw, err, (spw, gap)
        if _healthy((spw, gap)):
            break
    return best, best_err, best_parts


# A little more life on the hook, the steady base for the ideas, warmth on the outro.
# TONE_STYLE=off reads every scene with the same settings.
TONE = {"hook": (+0.15, -0.05), "body": (0.0, 0.0), "outro": (+0.05, 0.0)}   # (exaggeration, cfg)


def _styled(settings, role: str):
    if os.environ.get("TONE_STYLE", "on").lower() in ("off", "0", "false", "no"):
        return settings
    dx, dc = TONE[role]
    return dataclasses.replace(settings, cb_exaggeration=round(min(0.8, settings.cb_exaggeration + dx), 2),
                               cb_cfg=round(max(0.3, settings.cb_cfg + dc), 2))


def _outro_cache(spoken: str, settings) -> Path | None:
    """The closing line is the same in every video: keep one good take of it (per voice and
    settings) in VOICE_CACHE, so it never stumbles and costs no time after the first run."""
    root = os.environ.get("VOICE_CACHE", str(Path.home() / ".cache" / "maqala-voice"))
    if not root or not settings.voice_ref.exists():
        return None
    h = hashlib.sha1(settings.voice_ref.read_bytes())
    h.update(f"{spoken}|{settings.cb_exaggeration}|{settings.cb_cfg}|{settings.cb_temperature}".encode())
    return Path(root) / f"outro-{h.hexdigest()[:16]}.wav"


def _chatterbox(texts: list[str], rate_pct: int, work: Path):
    """Each scene is generated once; a later speed-up only re-times the cached audio."""
    global _CB_MODEL
    from .config import settings
    if not settings.voice_ref.exists():
        raise RuntimeError(f"voice reference missing: {settings.voice_ref}")
    if _CB_MODEL is None:
        import torch
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        torch.set_num_threads(max(1, torch.get_num_threads()))
        _CB_MODEL = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    import torchaudio as ta
    from . import pronounce
    out = []
    for i, text in enumerate(texts):
        raw = _CB_CACHE.get((i, text))
        if raw is None:
            spoken = text
            if settings.tashkeel:
                from .tashkeel import diacritize
                spoken = diacritize(text)
                print("tashkeel:", spoken)
            spoken = pronounce.apply(spoken)
            n_words = len([w for w in text.split() if display_word(w)])
            role = "hook" if i == 0 else ("outro" if i == len(texts) - 1 and len(texts) > 2 else "body")
            styled = _styled(settings, role)
            # only a closing line that names the site repeats across videos, so only that is saved
            cached = _outro_cache(spoken, styled) if role == "outro" and "المقالة" in display_word(text.replace(" ", "_")) else None
            if cached and cached.exists():
                raw = work / f"voice_{i}.cached.wav"
                shutil.copy(cached, raw)
                print(f"voice scene {i}: reused the saved outro take")
            else:
                raw = _cb_best_take(spoken, n_words, work, i, styled, ta)
                if cached:
                    secs, gap = _take_stats(raw)
                    if _healthy((secs / max(n_words, 1), gap)):
                        cached.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy(raw, cached)
                        print(f"voice scene {i}: outro take saved for next time")
            _CB_CACHE[(i, text)] = raw
        af = TRIM + (f",atempo={1 + rate_pct / 100:.3f}" if rate_pct > 0 else "")
        fixed = work / f"voice_{i}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", af, str(fixed)], check=True)
        pcm = _decode_to_pcm(fixed)
        out.append((pcm, _estimate_words(text, 0.03, _seconds(pcm) - 0.03)))
    return out


def _silent(texts: list[str]):
    out = []
    for text in texts:
        secs = 0.42 * len(text.split()) + 0.2
        out.append((_silence(secs), _estimate_words(text, 0.0, secs)))
    return out


# ---------- public ----------

def _assemble(parts, work: Path) -> dict:
    pcm, t, scenes = bytearray(_silence(LEAD_IN)), LEAD_IN, []
    for i, (chunk, words) in enumerate(parts):
        start = t
        pcm += chunk
        t += _seconds(chunk)
        scenes.append({"start": round(start, 3), "speech_end": round(t, 3),
                       "words": [{"t0": round(start + w["t0"], 3), "t1": round(start + w["t1"], 3), "w": w["w"]}
                                 for w in words]})
        gap = TAIL if i == len(parts) - 1 else GAP
        pcm += _silence(gap)
        t += gap
    for i, s in enumerate(scenes):  # each scene lasts until the next one starts
        s["end"] = scenes[i + 1]["start"] if i + 1 < len(scenes) else round(t, 3)
    wav = work / "voice.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", str(wav)],
                   input=bytes(pcm), check=True)
    return {"audio": str(wav), "duration": round(t, 3), "scenes": scenes}


def voice_track(narrations: list[str], work: Path, *, voice: str, rate: str,
                max_seconds: float, engine: str = "edge", piper_model: str = "") -> dict:
    """Synthesize every scene; speed up (up to +22%) if the total runs over max_seconds."""
    rate_pct = int(rate.replace("%", "") or 0)
    for _ in range(4):
        if engine == "chatterbox":
            try:
                parts = _chatterbox(narrations, rate_pct, work)
            except Exception as e:  # noqa: BLE001
                print("chatterbox failed, falling back to edge-tts:", e)
                engine = "edge"
                continue
        elif engine == "edge":
            try:
                parts = _edge(narrations, voice, f"{rate_pct:+d}%", work)
            except Exception:
                if not piper_model:
                    raise
                engine = "piper"
                continue
        elif engine == "piper":
            parts = _piper(narrations, piper_model, rate_pct, work)
        else:
            parts = _silent(narrations)
        track = _assemble(parts, work)
        track["engine"] = engine
        if engine == "chatterbox":
            wav = Path(track["audio"])
            mastered = wav.with_name("voice_master.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-af", MASTER, "-ar", str(SR), str(mastered)],
                           check=True)
            mastered.replace(wav)
        if track["duration"] <= max_seconds:
            return track
        need = track["duration"] / max_seconds
        new_rate = int((1 + rate_pct / 100) * need * 100 - 100) + 2
        if new_rate > 10 or engine == "silent":
            break
        rate_pct = new_rate
    raise TooLong(f"voice-over is {track['duration']:.1f}s, over {max_seconds}s even when sped up")
