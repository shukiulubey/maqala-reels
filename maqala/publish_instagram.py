"""Publish a Reel with the Instagram API (free; up to 50 API posts a day per account).

Needs an Instagram professional account (Business or Creator) and a Meta app in
development mode where your own account has a role: no app review is needed to
post to your own account. Instagram fetches the video from a public URL, so
PUBLIC_DIR must be served by your web server at PUBLIC_BASE_URL.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import time

import requests

from . import github_host
from .config import settings

TOKEN_FILE = settings.data_dir / "ig_token.json"
REFRESH_AFTER_DAYS = 20  # long-lived tokens last 60 days


def _base() -> str:
    return f"https://{settings.ig_api_host}/{settings.ig_api_version}"


def _secret_fp() -> str:
    import hashlib
    return hashlib.sha256(settings.ig_token.encode()).hexdigest()[:16] if settings.ig_token else ""


def _load() -> dict:
    data = json.loads(TOKEN_FILE.read_text()) if TOKEN_FILE.exists() else {}
    # A new IG_ACCESS_TOKEN secret always wins over the cached (auto-refreshed) one.
    if settings.ig_token and data.get("source") != _secret_fp():
        data = {"token": settings.ig_token, "refreshed_at": time.time(), "source": _secret_fp()}
    if not data.get("token"):
        raise RuntimeError("IG_ACCESS_TOKEN is not set")
    return data


def _save(data: dict) -> None:
    TOKEN_FILE.write_text(json.dumps(data))
    TOKEN_FILE.chmod(0o600)


def _token() -> str:
    data = _load()
    age_days = (time.time() - data.get("refreshed_at", 0)) / 86400
    if settings.ig_api_host == "graph.instagram.com" and age_days > REFRESH_AFTER_DAYS:
        r = requests.get("https://graph.instagram.com/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": data["token"]}, timeout=30)
        if r.ok and r.json().get("access_token"):
            data = {**data, "token": r.json()["access_token"], "refreshed_at": time.time()}
    _save(data)
    return data["token"]


def _user_id(token: str) -> str:
    """IG_USER_ID is optional: ask the API once and cache it next to the token."""
    if settings.ig_user_id:
        return settings.ig_user_id
    data = _load()
    if data.get("user_id"):
        return data["user_id"]
    me = _check(requests.get(f"{_base()}/me", params={"fields": "user_id,username", "access_token": token}, timeout=30))
    uid = str(me.get("user_id") or me.get("id") or "")
    if not uid:
        raise RuntimeError(f"تعذّر معرفة رقم حساب إنستغرام من التوكن: {me}")
    _save({**data, "user_id": uid})
    return uid


def _check(r: requests.Response) -> dict:
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:300]}
    if not r.ok or "error" in body:
        raise RuntimeError(f"Instagram API error {r.status_code}: {body.get('error', body)}")
    return body


def _publish_public_local(path: str, suffix: str) -> tuple[str, str]:
    if not settings.public_base_url:
        raise RuntimeError(
            "لا يوجد استضافة عامة للفيديو مضبوطة: اضبط PUBLIC_BASE_URL (خادمك الخاص) "
            "أو GH_MEDIA_REPO + GH_MEDIA_TOKEN (استضافة مؤقتة مجانية عبر GitHub Releases، "
            "مناسبة لتشغيل GitHub Actions)."
        )
    settings.public_dir.mkdir(parents=True, exist_ok=True)
    name = secrets.token_urlsafe(12) + suffix
    dest = settings.public_dir / name
    shutil.copyfile(path, dest)
    dest.chmod(0o644)
    return f"{settings.public_base_url}/{name}", str(dest)


def publish(video_path: str, cover_path: str | None, script: dict) -> tuple[str, str]:
    """Returns (media_id, permalink)."""
    token = _token()
    uid = _user_id(token)
    tags = " ".join("#" + h.lstrip("#").replace(" ", "_") for h in script.get("hashtags", []))
    caption = f"{script['instagram_caption'].strip()}\n\n{tags}"[:2200]

    video_file = cover_file = None
    release_ids: list[int] = []
    use_github = github_host.enabled()
    try:
        if use_github:
            video_url, rid = github_host.upload(video_path, "video/mp4")
            release_ids.append(rid)
            cover_url = None
            if cover_path:
                cover_url, rid2 = github_host.upload(cover_path, "image/jpeg")
                release_ids.append(rid2)
        else:
            video_url, video_file = _publish_public_local(video_path, ".mp4")
            cover_url, cover_file = _publish_public_local(cover_path, ".jpg") if cover_path else (None, None)

        params = {"media_type": "REELS", "video_url": video_url, "caption": caption,
                  "share_to_feed": "true", "access_token": token,
                  # the voice is synthetic: apply Instagram's "AI info" label
                  "is_ai_generated": "true"}
        if cover_url:
            params["cover_url"] = cover_url
        container = _check(requests.post(f"{_base()}/{uid}/media", data=params, timeout=60))["id"]

        deadline = time.time() + 15 * 60
        while True:
            st = _check(requests.get(f"{_base()}/{container}", params={"fields": "status_code,status", "access_token": token}, timeout=30))
            code = st.get("status_code")
            if code == "FINISHED":
                break
            if code in ("ERROR", "EXPIRED") or time.time() > deadline:
                raise RuntimeError(f"Instagram could not process the video: {st}")
            time.sleep(10)

        media_id = _check(requests.post(f"{_base()}/{uid}/media_publish",
                                        data={"creation_id": container, "access_token": token}, timeout=60))["id"]
        info = _check(requests.get(f"{_base()}/{media_id}", params={"fields": "permalink", "access_token": token}, timeout=30))
        return media_id, info.get("permalink", "")
    finally:
        for f in (video_file, cover_file):
            if f:
                try:
                    os.remove(f)
                except OSError:
                    pass
        for rid in release_ids:
            github_host.cleanup(rid)
