"""Pydantic-validated local configuration with persistent JSON storage."""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Literal, Optional

try:
    from pydantic import BaseModel, Field, field_validator  # type: ignore
    _PYDANTIC_V2 = True
except ImportError:
    from pydantic import BaseModel, Field, validator  # type: ignore
    _PYDANTIC_V2 = False

    def field_validator(field_name: str):  # type: ignore
        return validator(field_name, allow_reuse=True)


def _dump_dict(model: BaseModel) -> dict:
    return model.model_dump() if hasattr(model, "model_dump") else model.dict()


def _dump_json(model: BaseModel) -> str:
    return model.model_dump_json(indent=2) if hasattr(model, "model_dump_json") else model.json(indent=2)


DATA_DIR = Path.home() / ".unigrab"


def _default_download_dir() -> Path:
    termux_dl = Path.home() / "storage" / "downloads"
    android_dl = Path("/storage/emulated/0/Download")
    if os.environ.get("TERMUX_VERSION") or termux_dl.exists():
        if termux_dl.exists():
            return (termux_dl / "UniGrab").resolve()
        if android_dl.exists():
            return (android_dl / "UniGrab").resolve()
    return (Path.home() / "Downloads" / "UniGrab").resolve()


DEFAULT_DOWNLOAD_DIR = _default_download_dir()
ALLOWED_BROWSERS = {"", "chrome", "edge", "firefox", "brave", "opera"}


class AppSettings(BaseModel):
    download_dir: str = Field(default=str(DEFAULT_DOWNLOAD_DIR))
    max_concurrent: int = Field(default=3, ge=1, le=6)
    default_quality: Literal["360", "480", "720", "1080", "2160", "best"] = "720"
    default_format: Literal["video", "audio", "image", "file", "playlist", "subtitle", "thumbnail"] = "video"
    retry_count: int = Field(default=2, ge=0, le=5)
    speed_limit_kbps: int = Field(default=0, ge=0, le=1000000)
    max_file_size_mb: int = Field(default=2048, ge=10, le=20480)
    auto_organize: bool = True
    theme: Literal["dark", "light"] = "dark"
    language: Literal["en", "hi"] = "en"
    notifications: bool = True
    history_retention_days: int = Field(default=90, ge=1, le=3650)
    lan_access: bool = False
    lan_pin: str = Field(default="", max_length=64)
    guest_pin: str = Field(default="", max_length=64)
    cookies_browser: str = Field(default="")
    cookies_file: str = Field(default="")

    @field_validator("download_dir")
    @classmethod
    def validate_download_dir(cls, v: str) -> str:
        p = Path(v).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return str(p)

    @field_validator("cookies_browser")
    @classmethod
    def validate_cookies_browser(cls, v: str) -> str:
        b = v.strip().lower()
        if b not in ALLOWED_BROWSERS:
            raise ValueError(f"Unsupported browser: {v}")
        return b

    @field_validator("cookies_file")
    @classmethod
    def validate_cookies_file(cls, v: str) -> str:
        cf = v.strip().strip('"').strip("'")
        if not cf:
            return ""
        p = Path(cf).expanduser().resolve()
        if not p.is_file():
            raise ValueError(f"Cookies file not found: {cf}")
        return str(p)


class SettingsStore:
    def __init__(self, settings_path: Optional[Path] = None) -> None:
        self.path = (settings_path or (DATA_DIR / "settings.json")).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.settings = self._load()

    def _load(self) -> AppSettings:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    cfg = AppSettings(**raw)
                    if cfg.lan_access and (not cfg.lan_pin or not cfg.guest_pin):
                        return self.save(cfg)
                    return cfg
            except Exception:
                pass
        cfg = AppSettings()
        self.save(cfg)
        return cfg

    def save(self, cfg: AppSettings) -> AppSettings:
        if cfg.lan_access:
            if not cfg.lan_pin:
                cfg.lan_pin = secrets.token_urlsafe(6)
            if not cfg.guest_pin:
                cfg.guest_pin = secrets.token_urlsafe(4)
        self.settings = cfg
        self.path.write_text(_dump_json(cfg), encoding="utf-8")
        return self.settings

    def update(self, patch: dict) -> AppSettings:
        merged = _dump_dict(self.settings)
        for k, v in patch.items():
            if v is not None and k in merged:
                merged[k] = v
        return self.save(AppSettings(**merged))
