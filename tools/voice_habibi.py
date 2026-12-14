#!/usr/bin/env python3
"""Two male news-reader samples with Habibi-TTS (open source, Arabic, F5-TTS based),
sent to Telegram as samples 12 and 13.

Habibi copies the voice of a short reference recording (zero-shot). We use its MSA
"Specialized" model, which is Apache-2.0 (the "Unified" model is non-commercial only).

  12: male MSA reference that ships with Habibi itself (assets/MSA.mp3)
  13: male studio voice talent (Damascene accent) from the Arabic Speech Corpus
"""
from __future__ import annotations

import io
import subprocess
import sys
from importlib.resources import files
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.voice_samples import send_audio, send_text, sample_text  # noqa: E402
from maqala.config import settings  # noqa: E402

MSA_REF_TEXT = ("كان اللعيب حاضرًا في العديد من الأنشطة والفعاليات المرتبطة بكأس العالم، "
                "مما سمح للجماهير بالتفاعل معه والتقاط الصور التذكارية.")

_BW = dict(zip("'|><&}AbptvjHxd*rzs$SDTZEg_fqklmnhwYyFNKaui~o`{",
               "ءآأإؤئابةتثجحخدذرزسشصضطظعغـفقكلمنهوىيًٌٍَُِّْٰٱ"))


def _from_buckwalter(text: str) -> str:
    return "".join(_BW.get(c, c if c == " " else "") for c in text).strip()


def _asc_reference(out: Path) -> tuple[Path, str]:
    """One 6–11 s sentence from the Arabic Speech Corpus (male voice talent, studio)."""
    import pyarrow.parquet as pq
    import soundfile as sf
    from huggingface_hub import hf_hub_download, list_repo_files

    repo = "tunis-ai/arabic_speech_corpus"
    shard = sorted(f for f in list_repo_files(repo, repo_type="dataset") if f.endswith(".parquet"))[0]
    table = pq.read_table(hf_hub_download(repo, shard, repo_type="dataset"))
    cols = table.column_names
    text_col = next(c for c in ("text", "orthographic", "sentence", "transcription") if c in cols)
    for row in table.to_pylist():
        audio = row["audio"]
        data, sr = sf.read(io.BytesIO(audio["bytes"]))
        dur = len(data) / sr
        text = _from_buckwalter(row[text_col]) if row[text_col].isascii() else row[text_col]
        if 6 <= dur <= 11 and len(text.split()) >= 8:
            wav = out / "ref_asc.wav"
            sf.write(wav, data, sr)
            return wav, text
    raise RuntimeError("no suitable reference clip found")


def _habibi(ref: Path, ref_text: str, text: str, out: Path, name: str) -> Path:
    subprocess.run([
        "habibi-tts_infer-cli", "--model", "Specialized", "--dialect", "MSA",
        "--ref_audio", str(ref), "--ref_text", ref_text, "--gen_text", text,
        "--output_dir", str(out), "--output_file", f"{name}.wav", "--device", "cpu",
    ], check=True)
    mp3 = out / f"{name}.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out / f"{name}.wav"), "-b:a", "128k", str(mp3)], check=True)
    return mp3


def main() -> int:
    out = settings.work_dir / "voice_samples"
    out.mkdir(parents=True, exist_ok=True)
    text = sample_text()
    print("TEXT:", text)
    send_text("🎙️ عينتا Habibi (صوت رجل، قراءة إخبارية): 12 و13. النص نفسه في العينات السابقة.")

    jobs = [(12, "Habibi — صوت رجل 1 (فصحى)",
             lambda: (Path(str(files("habibi_tts").joinpath("assets/MSA.mp3"))), MSA_REF_TEXT))]
    jobs.append((13, "Habibi — صوت رجل 2 (مذيع استوديو، لكنة دمشقية)", lambda: _asc_reference(out)))
    for n, label, ref_fn in jobs:
        try:
            ref, ref_text = ref_fn()
            print(n, "ref:", ref, ref_text)
            send_audio(_habibi(ref, ref_text, text, out, f"{n:02d}-habibi"), f"{n}) {label}")
        except Exception as e:  # noqa: BLE001
            print(n, "failed:", e)
            send_text(f"⚠️ عينة Habibi رقم {n} فشلت: {str(e)[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
