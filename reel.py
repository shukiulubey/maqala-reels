#!/usr/bin/env python3
"""المقالة → ريلز: من كل مقالة جديدة، فيديو عمودي أقل من 60 ثانية على يوتيوب وإنستغرام.

  python reel.py poll                      # check the RSS feed and process new articles (run by the timer)
  python reel.py poll --mark-existing      # first run: mark every article already in the feed as done
  python reel.py make URL [--no-publish] [--no-voice]
  python reel.py retry                     # retry failed / half-published jobs
  python reel.py lesson "ملاحظة"            # add a rule to style/LESSONS.md (the improvement loop)
  python reel.py cleanup --days 7          # delete old work folders
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

from maqala import fetch, notify, render, scriptgen, state, tts
from maqala.config import ROOT, settings

MAX_ATTEMPTS = 3


def job_dir(url: str) -> Path:
    d = settings.work_dir / hashlib.sha1(url.encode()).hexdigest()[:12]
    d.mkdir(parents=True, exist_ok=True)
    return d


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---------------- steps ----------------

def build_video(url: str, *, voice: bool = True, script_file: str | None = None) -> Path:
    work = job_dir(url)
    log("fetch", url)
    article = fetch.fetch_article(url, work)
    (work / "article.json").write_text(json.dumps(article, ensure_ascii=False, indent=1), encoding="utf-8")

    if script_file:
        script = json.loads(Path(script_file).read_text(encoding="utf-8"))
    elif (work / "script.json").exists():
        script = json.loads((work / "script.json").read_text(encoding="utf-8"))
    else:
        log("script")
        script = scriptgen.generate(article)
        (work / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")
    # editorial style: the closing "اقرأ المقال" card is shown, not read aloud
    silent_outro = (os.environ.get("REEL_STYLE", "editorial") != "classic"
                    and script["scenes"] and script["scenes"][-1].get("type") == "outro")

    def spoken(sc):
        return [s["narration"] for s in (sc["scenes"][:-1] if silent_outro else sc["scenes"])]

    narr = spoken(script)
    engine = settings.tts_engine if voice else "silent"

    log("voice", engine)
    try:
        track = tts.voice_track(narr, work, voice=settings.tts_voice, rate=settings.tts_rate,
                                max_seconds=settings.max_seconds, engine=engine, piper_model=settings.piper_model)
    except tts.TooLong:
        log("too long, asking for a shorter script")
        script = scriptgen.generate(article, "السكربت السابق كان أطول من 60 ثانية. اكتبه في 100 كلمة كحد أقصى.")
        # Shorts and Reels both accept up to 3 minutes now: a slightly long reel beats no reel
        track = tts.voice_track(spoken(script), work, voice=settings.tts_voice,
                                rate=settings.tts_rate, max_seconds=max(settings.max_seconds, 90), engine=engine,
                                piper_model=settings.piper_model)
    (work / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")

    data = render.build_data(script, track, article, work)
    (work / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    log(f"render {data['duration']:.1f}s")
    out = (work / "reel.mp4").resolve()
    if os.environ.get("REEL_STYLE", "editorial") == "classic":
        info = render.render(data, track["audio"] if voice else None, out, music_seed=url)
    else:                                     # brand editorial look, same as the daily videos
        from maqala import editorial
        info = editorial.render(script, track, article, track["audio"] if voice else None, out)
    from maqala import frame
    frame.apply(str(out))                     # brand story frame (off unless STORY_FRAME=true)
    (work / "render.json").write_text(json.dumps({**info, "voice": track["engine"]}), encoding="utf-8")
    return work


def x_post(script: dict, url: str) -> str:
    title = (script.get("youtube_title") or script.get("cover_title") or "").replace("#Shorts", "").strip()
    tags = " ".join("#" + h.lstrip("#").replace(" ", "_") for h in script.get("hashtags", [])[:2])
    room = 280 - len(url) - len(tags) - 4   # X counts any link as 23 characters; this stays on the safe side
    return f"{title[:room].rstrip()}\n{url}\n{tags}".strip()


def publish(url: str, work: Path) -> str:
    """Publish to every enabled platform not done yet. Returns the new status."""
    row = state.get(url)
    script = json.loads((work / "script.json").read_text(encoding="utf-8"))
    video, cover = str(work / "reel.mp4"), str(work / "cover.jpg")
    links, errors = [], []

    if settings.publish_youtube and not (row and row["youtube_id"]):
        try:
            from maqala import publish_youtube
            yt = publish_youtube.upload(video, script, url)
            state.upsert(url, youtube_id=yt)
            links.append(f"YouTube: https://youtube.com/shorts/{yt}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"YouTube: {e}")
    if settings.publish_instagram and not (row and row["ig_media_id"]):
        try:
            from maqala import publish_instagram
            media_id, permalink = publish_instagram.publish(video, cover, script)
            state.upsert(url, ig_media_id=media_id)
            links.append(f"Instagram: {permalink or media_id}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"Instagram: {e}")

    status = "partial" if errors else "published"
    state.upsert(url, status=status, error="\n".join(errors) or None)
    title = script.get("cover_title", "")
    from maqala.editorial import category_tag
    cat = category_tag(script, {})
    report = f"🎬 {title}\n" + (f"#{cat.replace(' ', '_')}\n" if cat else "") + f"{url}\n" + "\n".join(links) + ("\n⚠️ " + "\n⚠️ ".join(errors) if errors else "")
    notify.send(report, video if not errors else None)
    tags = " ".join("#" + h.lstrip("#").replace(" ", "_") for h in script.get("hashtags", []))
    if not settings.publish_instagram:
        # until Instagram is linked: a caption ready to copy, to post the video by hand
        notify.send(f"📸 إنستغرام:\n\n{script.get('instagram_caption', '').strip()}\n\n{tags}")
    # X has no free API any more: a post ready to copy (fits 280 characters, with the link)
    notify.send(x_post(script, url))
    log(status, *links, *errors)
    return status


def process(url: str, title: str = "", *, voice: bool = True, do_publish: bool = True, script_file: str | None = None):
    state.upsert(url, title=title, status="pending")
    attempts = state.bump_attempts(url)
    try:
        work = build_video(url, voice=voice, script_file=script_file)
        if do_publish:
            state.upsert(url, status="rendered", video=str(work / "reel.mp4"), error=None)
            publish(url, work)
        else:
            state.upsert(url, status="preview", video=str(work / "reel.mp4"), error=None)
            log("preview ready (not published):", work / "reel.mp4")
            try:
                engine = json.loads((work / "render.json").read_text(encoding="utf-8")).get("voice", "")
            except Exception:  # noqa: BLE001
                engine = ""
            notify.send(f"👀 معاينة (لم تُنشر) — الصوت: {engine}\n{url}", str(work / "reel.mp4"))
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
        state.upsert(url, status="failed", error=err[:2000])
        log("FAILED", url, err)
        traceback.print_exc()
        if attempts >= MAX_ATTEMPTS or not do_publish:
            notify.send(f"❌ تعذّر إنتاج الفيديو (محاولة {attempts})\n{url}\n{err[:600]}")


# ---------------- commands ----------------

def cmd_poll(args):
    if not settings.feed_url:
        sys.exit("FEED_URL is not set in .env")
    items = fetch.feed_items(settings.feed_url)
    first_run = not state.by_status("seen", "pending", "rendered", "preview", "published", "partial", "failed", "skipped")
    if args.mark_existing or first_run:
        for it in items:
            if not state.get(it["url"]):
                state.upsert(it["url"], title=it["title"], status="seen")
        log(f"marked {len(items)} existing articles as seen; new ones from now on will be made into reels")
        return
    new = [it for it in items if not state.get(it["url"])]
    for it in reversed(new[: settings.max_per_run]):  # oldest of the newest first
        process(it["url"], it["title"])
    for it in new[settings.max_per_run:]:
        log("queued for next run:", it["url"])
    cmd_retry(args, quiet=True)


def cmd_retry(args, quiet=False):
    for row in state.by_status("partial", "rendered"):
        work = Path(row["video"]).parent if row["video"] else None
        if work and (work / "reel.mp4").exists() and (work / "script.json").exists():
            publish(row["url"], work)
    for row in state.by_status("failed"):
        # wait at least 20 minutes between attempts (the timer runs every 10)
        if row["attempts"] < MAX_ATTEMPTS and time.time() - row["updated"] > 20 * 60:
            process(row["url"], row["title"] or "")
    if not quiet:
        log("retry done")


def cmd_make(args):
    process(args.url, voice=not args.no_voice, do_publish=not args.no_publish and not args.no_voice,
            script_file=args.script)


def cmd_lesson(args):
    path = ROOT / "style" / "LESSONS.md"
    with path.open("a", encoding="utf-8") as f:
        f.write(f"- ({dt.date.today().isoformat()}) {args.text.strip()}\n")
    log("added to", path)


def cmd_cleanup(args):
    limit = time.time() - args.days * 86400
    for d in settings.work_dir.iterdir():
        if d.is_dir() and d.stat().st_mtime < limit:
            shutil.rmtree(d, ignore_errors=True)
            log("removed", d.name)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("poll"); s.add_argument("--mark-existing", action="store_true"); s.set_defaults(fn=cmd_poll)
    s = sub.add_parser("make"); s.add_argument("url"); s.add_argument("--no-publish", action="store_true")
    s.add_argument("--no-voice", action="store_true", help="silent preview, never published")
    s.add_argument("--script", help="use this script.json instead of generating one"); s.set_defaults(fn=cmd_make)
    s = sub.add_parser("retry"); s.set_defaults(fn=cmd_retry)
    s = sub.add_parser("lesson"); s.add_argument("text"); s.set_defaults(fn=cmd_lesson)
    s = sub.add_parser("cleanup"); s.add_argument("--days", type=int, default=7); s.set_defaults(fn=cmd_cleanup)
    args = p.parse_args()

    if args.cmd in ("poll", "make", "retry"):
        lock = open(settings.data_dir / "run.lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("another run is in progress; exiting")
            return
    args.fn(args)


if __name__ == "__main__":
    main()
