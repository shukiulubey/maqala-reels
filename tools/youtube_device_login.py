#!/usr/bin/env python3
"""Link the YouTube channel from a phone — no program to run on your computer.

Uses Google's "TVs and Limited Input devices" OAuth flow: this script asks Google for
a short code, sends it to you on Telegram, then waits while you open
google.com/device on your phone, type the code and approve. The resulting token is
saved to YOUTUBE_TOKEN (inside data/, which the workflow keeps encrypted between runs).

Needs the OAuth client JSON (type "TVs and Limited Input devices") at
YOUTUBE_CLIENT_SECRET. Exits 0 without doing anything if a token already exists, or if
a code was already sent less than COOLDOWN_HOURS ago (so you're not spammed hourly).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maqala import notify  # noqa: E402
from maqala.config import settings  # noqa: E402

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_URI = "https://oauth2.googleapis.com/token"
COOLDOWN_HOURS = 6
MAX_WAIT = 12 * 60  # stop waiting after 12 minutes; the next scheduled run will ask again later
STAMP = settings.data_dir / "youtube_login_sent"


def _client() -> tuple[str, str]:
    path = settings.youtube_client_secret
    if not path.exists() or not path.read_text().strip():
        raise SystemExit("youtube: no client secret yet (YOUTUBE_CLIENT_SECRET_JSON) — skipping")
    raw = json.loads(path.read_text())
    info = raw if "client_id" in raw else (raw.get("installed") or raw.get("web") or next(iter(raw.values()), {}))
    return info["client_id"], info.get("client_secret", "")


def main() -> int:
    force = "--force" in sys.argv
    if settings.youtube_token.exists() and not force:
        print("youtube: already linked")
        return 0
    try:
        last = float(STAMP.read_text().strip() or 0) if STAMP.exists() else 0.0
    except ValueError:
        last = 0.0
    if time.time() - last < COOLDOWN_HOURS * 3600 and not force:
        print("youtube: a login code was sent recently; waiting for the next window")
        return 0
    client_id, client_secret = _client()

    r = requests.post("https://oauth2.googleapis.com/device/code",
                      data={"client_id": client_id, "scope": " ".join(SCOPES)}, timeout=30)
    if not r.ok:
        notify.send("⚠️ ربط يوتيوب: رفض Google طلب الرمز. تأكد أن نوع OAuth client هو "
                    f"«TVs and Limited Input devices».\n{r.text[:300]}")
        print("device/code failed:", r.status_code, r.text[:300])
        return 1
    d = r.json()
    url = d.get("verification_url") or d.get("verification_uri") or "https://www.google.com/device"
    STAMP.parent.mkdir(parents=True, exist_ok=True)
    STAMP.write_text(str(time.time()))
    msg = (f"🔗 ربط قناة يوتيوب (مرة واحدة فقط)\n\n"
           f"1) افتح: {url}\n2) اكتب الرمز: {d['user_code']}\n3) اختر حساب القناة ووافق.\n\n"
           f"الرمز صالح {d.get('expires_in', 1800) // 60} دقيقة.")
    notify.send(msg)
    print(f"youtube: open {url} and enter {d['user_code']}")

    interval = int(d.get("interval", 5))
    deadline = time.time() + min(MAX_WAIT, int(d.get("expires_in", 1800)))
    while time.time() < deadline:
        time.sleep(interval)
        t = requests.post(TOKEN_URI, data={
            "client_id": client_id, "client_secret": client_secret, "device_code": d["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}, timeout=30)
        body = t.json() if t.headers.get("content-type", "").startswith("application/json") else {}
        if t.ok and body.get("refresh_token"):
            settings.youtube_token.parent.mkdir(parents=True, exist_ok=True)
            settings.youtube_token.write_text(json.dumps({
                "token": body["access_token"], "refresh_token": body["refresh_token"],
                "token_uri": TOKEN_URI, "client_id": client_id, "client_secret": client_secret,
                "scopes": SCOPES,
            }))
            settings.youtube_token.chmod(0o600)
            STAMP.unlink(missing_ok=True)
            notify.send("✅ تم ربط قناة يوتيوب. الفيديوهات القادمة ستُرفع عليها تلقائياً.")
            print("youtube: linked")
            return 0
        err = body.get("error")
        if err == "slow_down":
            interval += 5
        elif err not in ("authorization_pending", None):
            notify.send(f"⚠️ ربط يوتيوب لم يكتمل ({err}). سيصلك رمز جديد لاحقاً.")
            print("youtube: stopped:", err)
            return 0
    print("youtube: no approval yet; will ask again in a later run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
