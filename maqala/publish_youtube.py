"""Upload a Short with the YouTube Data API (free: 100 uploads a day per Google Cloud project).

One-time setup: tools/youtube_auth.py creates secrets/youtube_token.json.
Note: uploads from an API project that Google has not audited are forced to
*private*. Request the free audit (see README) to publish them as public.
"""
from __future__ import annotations

from google.auth.exceptions import RefreshError
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from .config import settings

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _client():
    path = settings.youtube_token
    if not path.exists():
        raise RuntimeError(f"YouTube token missing: run tools/youtube_auth.py ({path})")
    creds = Credentials.from_authorized_user_file(str(path), SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except RefreshError as e:
            # Most likely the Google Cloud app is still in "Testing" (links expire every 7
            # days there). Drop the dead token so the next run sends a fresh login code to
            # Telegram automatically (tools/youtube_device_login.py).
            path.unlink(missing_ok=True)
            raise RuntimeError(
                "انتهى ربط يوتيوب. سيصلك رمز ربط جديد على تلغرام في التشغيل القادم. "
                "إن تكرر هذا كل أسبوع: غيّر Publishing status إلى «In production» "
                f"في OAuth consent screen على Google Cloud. ({e})"
            ) from e
        path.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def _clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def upload(video_path: str, script: dict, article_url: str) -> str:
    tags = [h.lstrip("#").replace("_", " ") for h in script.get("hashtags", [])]
    hashtags = " ".join("#" + h.lstrip("#").replace(" ", "_") for h in script.get("hashtags", []))
    title = script["youtube_title"]
    if "#shorts" not in title.lower():
        title = f"{title} #Shorts"
    description = f"{script['youtube_description'].strip()}\n{article_url}\n\n{hashtags}"
    body = {
        "snippet": {
            "title": _clip(title.replace("<", "").replace(">", ""), 100),
            "description": _clip(description.replace("<", "").replace(">", ""), 4900),
            "tags": tags[:15],
            "categoryId": settings.youtube_category,
            "defaultLanguage": "ar",
            "defaultAudioLanguage": "ar",
        },
        "status": {"privacyStatus": settings.youtube_privacy, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = _client().videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    retries = 0
    while response is None:
        try:
            _, response = request.next_chunk()
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and retries < 5:
                retries += 1
                continue
            raise
    return response["id"]
