"""Get articles: new ones from the site's RSS feed, and the text + main image of one article."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import feedparser
import requests
import trafilatura

UA = {"User-Agent": "Mozilla/5.0 (MaqalaReels/1.0; +reels bot)"}


def feed_items(feed_url: str) -> list[dict]:
    """Newest first: [{url, title, published}]"""
    resp = requests.get(feed_url, headers=UA, timeout=30)
    resp.raise_for_status()
    parsed = feedparser.parse(resp.content)
    items = []
    for e in parsed.entries:
        url = e.get("link")
        if url:
            items.append({"url": url, "title": e.get("title", ""), "published": e.get("published", "")})
    return items


def _og(html: str, prop: str) -> str:
    m = re.search(
        rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)["\']', html, re.I
    ) or re.search(
        rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']', html, re.I
    )
    return m.group(1).strip() if m else ""


def fetch_article(url: str, work: Path) -> dict:
    """Return {url, title, text, category, image_path, published}."""
    resp = requests.get(url, headers=UA, timeout=30)
    resp.raise_for_status()
    if "charset=" not in resp.headers.get("content-type", "").lower():
        # no charset in the header: requests would assume Latin-1 and garble Arabic
        m = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", resp.content[:4096], re.I)
        resp.encoding = m.group(1).decode() if m else "utf-8"
    html = resp.text
    extracted = trafilatura.extract(
        html, url=url, output_format="json", with_metadata=True,
        include_comments=False, include_tables=False, favor_precision=True,
    )
    meta = json.loads(extracted) if extracted else {}
    text = (meta.get("text") or "").strip()
    if len(text) < 200:
        raise ValueError(f"article text too short or not found ({len(text)} chars): {url}")

    title = meta.get("title") or _og(html, "og:title")
    category = (meta.get("categories") or "").split(";")[0].strip() or _og(html, "article:section")
    image_url = meta.get("image") or _og(html, "og:image") or _og(html, "twitter:image")

    image_path = None
    if image_url:
        try:
            img = requests.get(urljoin(url, image_url), headers=UA, timeout=30)
            img.raise_for_status()
            ctype = img.headers.get("content-type", "")
            if ctype.startswith("image/") and len(img.content) > 5_000:
                ext = {"image/png": ".png", "image/webp": ".webp"}.get(ctype.split(";")[0], ".jpg")
                image_path = work / f"cover{ext}"
                image_path.write_bytes(img.content)
        except requests.RequestException:
            image_path = None

    return {
        "url": url,
        "title": title.strip(),
        "text": text[:12000],
        "category": category,
        "image_path": str(image_path) if image_path else None,
        "published": meta.get("date") or "",
    }
