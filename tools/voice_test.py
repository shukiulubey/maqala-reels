"""Check the free Arabic voice on this server, before running the whole pipeline.

  python tools/voice_test.py            # list the Arabic voices and make a sample with TTS_VOICE
  python tools/voice_test.py all        # one sample for every Arabic voice, to choose by ear

Samples go to work/voice_test/. Listen to them, then set TTS_VOICE in .env.
"""
import asyncio
import sys
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from maqala.config import settings  # noqa: E402

TEXT = "قبل ألف عام تقريباً، أثبت عالمٌ عربي أن العين لا تُطلق الضوء، بل تستقبله. التفاصيل الكاملة في المقالة."
OUT = ROOT / "work" / "voice_test"


async def sample(voice: str) -> None:
    comm = edge_tts.Communicate(TEXT, voice, rate=settings.tts_rate, boundary="WordBoundary")
    audio, words = bytearray(), 0
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            words += 1
    path = OUT / f"{voice}.mp3"
    path.write_bytes(bytes(audio))
    print(f"OK  {voice:28s} {len(audio)//1024:4d} KB, word timings: {words}  -> {path}")


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    voices = [v["ShortName"] for v in await edge_tts.list_voices() if v["Locale"].startswith("ar-")]
    print("Arabic voices:", ", ".join(voices))
    targets = voices if sys.argv[1:] == ["all"] else [settings.tts_voice]
    for v in targets:
        try:
            await sample(v)
        except Exception as e:  # noqa: BLE001
            print(f"ERR {v}: {type(e).__name__}: {e}")


asyncio.run(main())
