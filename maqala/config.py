"""Settings, read from .env next to reel.py (no extra dependency)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        os.environ.setdefault(key, value)


_load_env_file(ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _flag(name: str, default: bool = False) -> bool:
    v = _env(name)
    return default if not v else v.lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    # Site
    site_name: str = field(default_factory=lambda: _env("SITE_NAME", "المقالة"))
    site_domain: str = field(default_factory=lambda: _env("SITE_DOMAIN", "almaqala.example"))
    feed_url: str = field(default_factory=lambda: _env("FEED_URL"))
    max_per_run: int = field(default_factory=lambda: int(_env("MAX_PER_RUN", "2")))
    # Voice
    tts_voice: str = field(default_factory=lambda: _env("TTS_VOICE", "ar-SA-HamedNeural"))
    tts_rate: str = field(default_factory=lambda: _env("TTS_RATE", "+0%"))
    piper_model: str = field(default_factory=lambda: _env("PIPER_MODEL"))
    # "chatterbox" = open-source voice cloned from VOICE_REF (falls back to edge-tts if it fails)
    tts_engine: str = field(default_factory=lambda: _env("TTS_ENGINE", "chatterbox"))
    voice_ref: Path = field(default_factory=lambda: ROOT / _env("VOICE_REF", "assets/voice/ref_male.wav"))
    # higher exaggeration = livelier rises and falls; lower cfg = calmer pacing to match
    cb_exaggeration: float = field(default_factory=lambda: float(_env("CB_EXAGGERATION", "0.7")))
    cb_cfg: float = field(default_factory=lambda: float(_env("CB_CFG", "0.4")))
    # add diacritics before speaking (CATT, open source): fixes misread vowels and endings
    tashkeel: bool = field(default_factory=lambda: _env("TASHKEEL", "true").lower() == "true")
    cb_temperature: float = field(default_factory=lambda: float(_env("CB_TEMPERATURE", "0.8")))
    max_seconds: float = field(default_factory=lambda: float(_env("MAX_SECONDS", "58")))
    # Video
    fps: int = field(default_factory=lambda: int(_env("FPS", "30")))
    digits: str = field(default_factory=lambda: _env("DIGITS", "latin"))  # latin | arabic
    music_volume: float = field(default_factory=lambda: float(_env("MUSIC_VOLUME", "0.10")))
    # Publishing
    publish_youtube: bool = field(default_factory=lambda: _flag("PUBLISH_YOUTUBE", True))
    publish_instagram: bool = field(default_factory=lambda: _flag("PUBLISH_INSTAGRAM", True))
    youtube_privacy: str = field(default_factory=lambda: _env("YOUTUBE_PRIVACY", "public"))
    youtube_category: str = field(default_factory=lambda: _env("YOUTUBE_CATEGORY", "25"))
    youtube_client_secret: Path = field(default_factory=lambda: ROOT / _env("YOUTUBE_CLIENT_SECRET", "secrets/youtube_client_secret.json"))
    youtube_token: Path = field(default_factory=lambda: ROOT / _env("YOUTUBE_TOKEN", "secrets/youtube_token.json"))
    ig_user_id: str = field(default_factory=lambda: _env("IG_USER_ID"))
    ig_token: str = field(default_factory=lambda: _env("IG_ACCESS_TOKEN"))
    ig_api_host: str = field(default_factory=lambda: _env("IG_API_HOST", "graph.instagram.com"))
    ig_api_version: str = field(default_factory=lambda: _env("IG_API_VERSION", "v25.0"))
    public_dir: Path = field(default_factory=lambda: Path(_env("PUBLIC_DIR", str(ROOT / "public"))))
    public_base_url: str = field(default_factory=lambda: _env("PUBLIC_BASE_URL").rstrip("/"))
    # GitHub Actions has no web server of its own: instead, the video is hosted for a
    # few minutes as a release asset on a small PUBLIC repo, just so Instagram can fetch
    # it, then deleted. Leave both empty when self-hosting with PUBLIC_DIR/PUBLIC_BASE_URL.
    gh_media_repo: str = field(default_factory=lambda: _env("GH_MEDIA_REPO"))  # "owner/repo"
    gh_media_token: str = field(default_factory=lambda: _env("GH_MEDIA_TOKEN"))
    # Telegram notifications (optional)
    tg_bot_token: str = field(default_factory=lambda: _env("TELEGRAM_BOT_TOKEN"))
    tg_chat_id: str = field(default_factory=lambda: _env("TELEGRAM_CHAT_ID"))
    # Paths
    data_dir: Path = field(default_factory=lambda: ROOT / "data")
    work_dir: Path = field(default_factory=lambda: ROOT / "work")

    @property
    def brand(self) -> dict:
        path = ROOT / "template" / "brand" / "brand.json"
        brand = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        brand.setdefault("name", self.site_name)
        brand.setdefault("domain", self.site_domain)
        brand.setdefault("digits", self.digits)
        return brand


settings = Settings()
for _d in (settings.data_dir, settings.work_dir):
    _d.mkdir(parents=True, exist_ok=True)
