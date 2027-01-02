"""Optional Telegram report to the admin after each reel (uses your existing bot)."""
from __future__ import annotations

import os

import requests

from .config import settings


def _api(method: str) -> str:
    return f"https://api.telegram.org/bot{settings.tg_bot_token}/{method}"


def _post(method: str, timeout: int, **kw) -> bool:
    try:
        r = requests.post(_api(method), timeout=timeout, **kw)
        if r.ok:
            return True
        print(f"telegram {method} failed: {r.status_code} {r.text[:300]}")
    except requests.RequestException as e:
        print(f"telegram {method} error: {e}")
    return False


def send(text: str, video: str | None = None) -> None:
    """Never raises: a failed notice must never fail the job. Falls back video → file → text."""
    if not (settings.tg_bot_token and settings.tg_chat_id):
        return
    chat = settings.tg_chat_id
    if video and os.path.exists(video) and os.path.getsize(video) < 49 * 1024 * 1024:
        from .mp4meta import meta
        try:
            dur, w, h = meta(video)      # Telegram shows 0:00 for bot uploads without these
        except Exception:
            dur, w, h = 0, 0, 0
        with open(video, "rb") as f:
            if _post("sendVideo", 300, data={"chat_id": chat, "caption": text[:1000], "supports_streaming": "true",
                                             **({"duration": dur, "width": w, "height": h} if dur else {})},
                     files={"video": f}):
                return
        with open(video, "rb") as f:
            if _post("sendDocument", 300, data={"chat_id": chat, "caption": text[:1000]}, files={"document": f}):
                return
        text += "\n⚠️ تعذّر إرسال ملف الفيديو إلى تلغرام."
    _post("sendMessage", 30, data={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": "true"})
