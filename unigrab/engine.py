"""Core yt-dlp inspection, format extraction, and download engine."""

from __future__ import annotations

import mimetypes
import os
import re
import shutil
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


def detect_platform(url: str) -> str:
    host = urllib.parse.urlparse(url.strip()).netloc.lower()
    if any(x in host for x in ("youtube.com", "youtu.be")):
        return "YouTube"
    if "instagram.com" in host or "instagr.am" in host:
        return "Instagram"
    if any(x in host for x in ("facebook.com", "fb.watch", "fb.com")):
        return "Facebook"
    if any(x in host for x in ("dailymotion.com", "dai.ly")):
        return "Dailymotion"
    if "tiktok.com" in host:
        return "TikTok"
    if any(x in host for x in ("twitter.com", "x.com")):
        return "X / Twitter"
    if "reddit.com" in host or "redd.it" in host:
        return "Reddit"
    if "vimeo.com" in host:
        return "Vimeo"
    if "soundcloud.com" in host:
        return "SoundCloud"
    if "twitch.tv" in host:
        return "Twitch"
    return host.replace("www.", "") or "Web Media"


def _fmt_duration(seconds: Optional[float]) -> str:
    if not seconds or seconds <= 0:
        return "Live / Unknown"
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _fmt_size(num_bytes: Optional[int]) -> str:
    if not num_bytes or num_bytes <= 0:
        return "Auto"
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} TB"


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name).strip()
    return cleaned[:120] or "download"


def check_dependencies() -> Dict[str, Any]:
    has_ytdlp = False
    ytdlp_ver = ""
    try:
        import yt_dlp  # type: ignore

        has_ytdlp = True
        ytdlp_ver = getattr(yt_dlp.version, "__version__", "installed")
    except Exception:
        has_ytdlp = bool(shutil.which("yt-dlp"))
        ytdlp_ver = "cli" if has_ytdlp else ""
    return {
        "yt_dlp": has_ytdlp,
        "yt_dlp_version": ytdlp_ver,
        "ffmpeg": bool(shutil.which("ffmpeg")),
    }


def _default_extractor(url: str, cookies_browser: str = "", cookies_file: str = "") -> Dict[str, Any]:
    import yt_dlp  # type: ignore

    opts: Dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
        },
    }
    if cookies_file:
        opts["cookiefile"] = cookies_file
    elif cookies_browser:
        opts["cookiesfrombrowser"] = (cookies_browser,)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        return ydl.sanitize_info(info)


def inspect_url(
    url: str,
    extractor: Optional[Callable[[str], Dict[str, Any]]] = None,
    cookies_browser: str = "",
    cookies_file: str = "",
) -> Dict[str, Any]:
    from .security import validate_public_url

    ok_url, msg_or_url = validate_public_url(url)
    if not ok_url:
        return {"ok": False, "error": msg_or_url}
    clean_url = msg_or_url

    try:
        info = (
            extractor(clean_url)
            if extractor
            else _default_extractor(clean_url, cookies_browser=cookies_browser, cookies_file=cookies_file)
        )
    except ImportError:
        return {
            "ok": False,
            "error": "yt-dlp is not installed. Run: pip install yt-dlp",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:240]}

    if not info:
        return {"ok": False, "error": "Could not extract media info from this URL."}

    # Handle playlist / multi-entry fallback by taking first entry
    if "entries" in info and isinstance(info["entries"], list) and info["entries"]:
        info = info["entries"][0] or info

    raw_formats = info.get("formats") or []
    has_ffmpeg = bool(shutil.which("ffmpeg"))
    options: List[Dict[str, Any]] = [
        {
            "format_id": "bestvideo+bestaudio/best" if has_ffmpeg else "best[ext=mp4]/best",
            "label": "Best Quality (Auto MP4)",
            "ext": "mp4",
            "type": "video",
            "quality": "Best",
            "size": "Auto",
            "audio_only": False,
        },
        {
            "format_id": "bestaudio/best",
            "label": "Best Audio Only (MP3 / M4A)",
            "ext": "mp3" if has_ffmpeg else "m4a",
            "type": "audio",
            "quality": "Audio",
            "size": "Auto",
            "audio_only": True,
        },
    ]

    seen_heights = set()
    for f in reversed(raw_formats):
        fid = str(f.get("format_id") or "")
        ext = str(f.get("ext") or "mp4")
        vcodec = f.get("vcodec") or "none"
        acodec = f.get("acodec") or "none"
        height = f.get("height")
        size = f.get("filesize") or f.get("filesize_approx")

        if vcodec != "none" and height:
            key = (int(height), ext)
            if key in seen_heights:
                continue
            seen_heights.add(key)
            has_audio = acodec != "none"
            if not has_audio and not has_ffmpeg:
                continue
            target_fid = fid if has_audio else f"{fid}+bestaudio/best"
            options.append(
                {
                    "format_id": target_fid,
                    "label": f"{height}p {ext.upper()}" + ("" if has_audio else " (HD)"),
                    "ext": ext if has_audio else "mp4",
                    "type": "video",
                    "quality": f"{height}p",
                    "size": _fmt_size(size),
                    "audio_only": False,
                }
            )
        if len(options) >= 12:
            break

    return {
        "ok": True,
        "url": clean_url,
        "platform": detect_platform(clean_url),
        "title": info.get("title") or "Untitled Media",
        "uploader": info.get("uploader") or info.get("channel") or "Unknown",
        "duration": _fmt_duration(info.get("duration")),
        "thumbnail": info.get("thumbnail") or "",
        "formats": options,
    }


def download_media(
    url: str,
    format_id: str = "best[ext=mp4]/best",
    out_dir: Optional[str] = None,
    audio_only: bool = False,
) -> Dict[str, Any]:
    clean_url = url.strip()
    if not clean_url or not re.match(r"^https?://", clean_url, re.I):
        return {"ok": False, "error": "Invalid URL."}

    try:
        import yt_dlp  # type: ignore
    except ImportError:
        return {"ok": False, "error": "yt-dlp is not installed. Run: pip install yt-dlp"}

    target_dir = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="unigrab_"))
    target_dir.mkdir(parents=True, exist_ok=True)
    has_ffmpeg = bool(shutil.which("ffmpeg"))

    ydl_opts: Dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "outtmpl": str(target_dir / "%(title).100s.%(ext)s"),
        "restrictfilenames": False,
    }
    cookiefile = _get_cookiefile()
    if cookiefile:
        ydl_opts["cookiefile"] = cookiefile

    if audio_only:
        ydl_opts["format"] = "bestaudio/best"
        if has_ffmpeg:
            ydl_opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ]
    else:
        ydl_opts["format"] = format_id or ("bestvideo+bestaudio/best" if has_ffmpeg else "best[ext=mp4]/best")
        if has_ffmpeg:
            ydl_opts["merge_output_format"] = "mp4"

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(clean_url, download=True)
            if "entries" in info and isinstance(info["entries"], list) and info["entries"]:
                info = info["entries"][0] or info
            title = _sanitize_filename(str(info.get("title") or "video"))
            files = sorted(target_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not files:
                return {"ok": False, "error": "Download completed but no output file was found."}
            fpath = files[0]
            mime, _ = mimetypes.guess_type(str(fpath))
            return {
                "ok": True,
                "filepath": str(fpath),
                "filename": f"{title}{fpath.suffix}",
                "mime_type": mime or "application/octet-stream",
                "temp_dir": str(target_dir) if out_dir is None else "",
            }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:240]}
