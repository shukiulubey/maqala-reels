"""Temporary public hosting for the video Instagram must download, using a GitHub
Release's assets as a free "dumb CDN" — no server, no nginx, works from GitHub
Actions runners. Needs a small PUBLIC repo (release assets on a private repo are
not fetchable without auth, and Instagram cannot send one) and a token with
`contents: write` on that repo only.

Flow: create a release with a throwaway tag → upload the file as an asset → get
its permanent-looking browser_download_url → caller uses that URL → caller calls
cleanup() afterwards, success or not, to delete the release and its tag so the
media repo never grows.
"""
from __future__ import annotations

import time
import uuid

import requests

from .config import settings

API = "https://api.github.com"


class GithubHostError(RuntimeError):
    pass


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.gh_media_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def enabled() -> bool:
    return bool(settings.gh_media_repo and settings.gh_media_token)


def upload(path: str, content_type: str = "video/mp4") -> tuple[str, int]:
    """Returns (public_url, release_id). Caller must call cleanup(release_id) later."""
    if not enabled():
        raise GithubHostError("GH_MEDIA_REPO / GH_MEDIA_TOKEN غير مضبوطين")
    tag = f"tmp-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    r = requests.post(
        f"{API}/repos/{settings.gh_media_repo}/releases",
        headers=_headers(),
        json={"tag_name": tag, "name": tag, "body": "مؤقت: فيديو ريلز قيد النشر، يُحذف تلقائياً بعد قليل.",
              "draft": False, "prerelease": True},
        timeout=30,
    )
    if not r.ok:
        raise GithubHostError(f"تعذّر إنشاء إصدار مؤقت: {r.status_code} {r.text[:300]}")
    release = r.json()
    release_id = release["id"]
    upload_url = release["upload_url"].split("{")[0]
    name = path.rsplit("/", 1)[-1]
    with open(path, "rb") as f:
        ur = requests.post(
            upload_url, headers={**_headers(), "Content-Type": content_type},
            params={"name": name}, data=f, timeout=180,
        )
    if not ur.ok:
        cleanup(release_id)
        raise GithubHostError(f"تعذّر رفع الملف للإصدار المؤقت: {ur.status_code} {ur.text[:300]}")
    url = ur.json().get("browser_download_url")
    if not url:
        cleanup(release_id)
        raise GithubHostError("لم يرجع GitHub رابط تنزيل للملف المرفوع")
    return url, release_id


def cleanup(release_id: int) -> None:
    try:
        r = requests.get(f"{API}/repos/{settings.gh_media_repo}/releases/{release_id}", headers=_headers(), timeout=30)
        tag = r.json().get("tag_name") if r.ok else None
        requests.delete(f"{API}/repos/{settings.gh_media_repo}/releases/{release_id}", headers=_headers(), timeout=30)
        if tag:
            requests.delete(f"{API}/repos/{settings.gh_media_repo}/git/refs/tags/{tag}", headers=_headers(), timeout=30)
    except requests.RequestException:
        pass  # best effort; a leftover temporary release is harmless, just untidy
