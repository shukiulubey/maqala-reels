"""Optional Telegram report to the admin after each reel (uses your existing bot)."""
from __future__ import annotations

import os

import requests

from .config import settings


def _api(method: str) -> str:
    return f"https://api.telegram.org/bot{settings.tg_bot_token}/{method}"


def send(text: str, video: str | None = None) -> None:
    if not (settings.tg_bot_token and settings.tg_chat_id):
        return
    try:
        if video and os.path.getsize(video) < 49 * 1024 * 1024:
            with open(video, "rb") as f:
                requests.post(_api("sendVideo"), data={"chat_id": settings.tg_chat_id, "caption": text[:1000],
                                                       "supports_streaming": "true"},
                              files={"video": f}, timeout=120)
        else:
            requests.post(_api("sendMessage"), data={"chat_id": settings.tg_chat_id, "text": text[:4000],
                                                     "disable_web_page_preview": "true"}, timeout=30)
    except requests.RequestException:
        pass  # a failed notice must never fail the job
