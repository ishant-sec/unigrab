"""Core download engine: yt-dlp inspection, HTTPX direct streaming, queue, and SSE events."""

from __future__ import annotations

import asyncio
import queue
import shutil
import threading
import time
import urllib.parse
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

from .config import SettingsStore
from .history import HistoryStore
from .security import safe_output_path, sanitize_filename, validate_public_url


def detect_platform(url: str) -> str:
    host = urllib.parse.urlparse((url or "").strip()).netloc.lower()
    if any(x in host for x in ("youtube.com", "youtu.be")):
        return "YouTube"
    if "instagram.com" in host or "instagr.am" in host:
        return "Instagram"
    if any(x in host for x in ("facebook.com", "fb.watch", "fb.com")):
        return "Facebook"
    if any(x in host for x in ("dailymotion.com", "dai.ly")):
        return "Dailymotion"
    if any(x in host for x in ("twitter.com", "x.com")):
        return "X / Twitter"
    if "tiktok.com" in host:
        return "TikTok"
    if "reddit.com" in host or "redd.it" in host:
        return "Reddit"
    if "vimeo.com" in host:
        return "Vimeo"
    if "soundcloud.com" in host:
        return "SoundCloud"
    return host.replace("www.", "") or "Direct HTTP"


def _fmt_duration(seconds: Optional[float]) -> Optional[str]:
    if not seconds or seconds <= 0:
        return None
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _fmt_speed(bps: Optional[float]) -> str:
    if not bps or bps <= 0:
        return "0 B/s"
    val = float(bps)
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if val < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} TB/s"


def _fmt_eta(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return "--"
    s = int(seconds)
    m, sec = divmod(s, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {sec:02d}s"
    return f"{sec}s"


def check_dependencies() -> Dict[str, Any]:
    has_ytdlp = False
    ytdlp_ver = ""
    try:
        import yt_dlp  # type: ignore

        has_ytdlp = True
        ytdlp_ver = getattr(yt_dlp.version, "__version__", "installed")
    except Exception:
        pass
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
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:240]}

    if not info:
        return {"ok": False, "error": "Could not extract media metadata for this URL."}

    if "entries" in info and isinstance(info["entries"], list) and info["entries"]:
        info = info["entries"][0] or info

    raw_formats = info.get("formats") or []
    resolutions = sorted(
        {int(f["height"]) for f in raw_formats if f.get("vcodec") not in (None, "none") and f.get("height")},
        reverse=True,
    )
    formats_out: List[Dict[str, Any]] = []
    seen = set()
    for f in reversed(raw_formats):
        fid = str(f.get("format_id") or "")
        ext = str(f.get("ext") or "")
        height = f.get("height")
        vcodec = f.get("vcodec") or "none"
        acodec = f.get("acodec") or "none"
        if vcodec != "none" and height:
            key = ("video", int(height), ext)
            if key in seen:
                continue
            seen.add(key)
            formats_out.append({
                "format_id": fid,
                "label": f"{height}p {ext.upper()}",
                "ext": ext,
                "quality": f"{height}p",
                "filesize": f.get("filesize") or f.get("filesize_approx"),
                "audio_only": False,
            })
        elif acodec != "none" and vcodec == "none":
            key = ("audio", ext)
            if key in seen:
                continue
            seen.add(key)
            formats_out.append({
                "format_id": fid,
                "label": f"Audio ({ext.upper()})",
                "ext": ext,
                "quality": "Audio",
                "filesize": f.get("filesize") or f.get("filesize_approx"),
                "audio_only": True,
            })

    est_size = info.get("filesize") or info.get("filesize_approx")
    if not est_size and formats_out:
        est_size = next((x["filesize"] for x in formats_out if x.get("filesize")), None)

    return {
        "ok": True,
        "url": clean_url,
        "platform": detect_platform(clean_url),
        "title": info.get("title") or Path(urllib.parse.urlparse(clean_url).path).name or "Media",
        "thumbnail": info.get("thumbnail") or "",
        "duration": _fmt_duration(info.get("duration")),
        "estimated_size": est_size,
        "resolutions": [f"{r}p" for r in resolutions],
        "formats": formats_out[:12],
        "has_subtitles": bool(info.get("subtitles") or info.get("automatic_captions")),
        "ffmpeg": bool(shutil.which("ffmpeg")),
    }


@dataclass
class DownloadItem:
    id: str
    url: str
    platform: str
    mode: str
    quality: str
    file_format: str
    title: str
    filename: str = ""
    thumbnail: str = ""
    file_size: int = 0
    downloaded_bytes: int = 0
    status: str = "queued"
    progress: float = 0.0
    speed: str = "0 B/s"
    eta: str = "--"
    filepath: str = ""
    error: str = ""
    retries_left: int = 0
    requested_by: str = "127.0.0.1"
    created_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DownloadManager:
    def __init__(
        self,
        settings_store: Optional[SettingsStore] = None,
        history_store: Optional[HistoryStore] = None,
    ) -> None:
        self.cfg_store = settings_store or SettingsStore()
        self.history = history_store or HistoryStore()
        self._lock = threading.Lock()
        self._sem = threading.Semaphore(self.cfg_store.settings.max_concurrent)
        self._jobs: Dict[str, DownloadItem] = {}
        self._pause_events: Dict[str, threading.Event] = {}
        self._cancel_flags: Dict[str, bool] = {}
        self._subscribers: List[queue.Queue] = []
        self._load_existing()

    def _load_existing(self) -> None:
        self.history.prune_older_than(self.cfg_store.settings.history_retention_days)
        self.cleanup_stale_parts()
        for row in self.history.list_items(limit=100):
            item = DownloadItem(**{k: v for k, v in row.items() if k in DownloadItem.__dataclass_fields__})
            if item.status in ("queued", "downloading", "paused", "processing"):
                item.status = "cancelled"
            self._jobs[item.id] = item

    def cleanup_stale_parts(self, max_age_hours: int = 24) -> int:
        base = Path(self.cfg_store.settings.download_dir)
        if not base.exists():
            return 0
        cutoff = time.time() - (max_age_hours * 3600)
        removed = 0
        for p in base.rglob("*.part"):
            try:
                if p.is_file() and p.stat().st_mtime < cutoff:
                    p.unlink(missing_ok=True)
                    removed += 1
            except Exception:
                pass
        return removed

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=50)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def _broadcast(self) -> None:
        payload = [j.to_dict() for j in self.list_jobs()]
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                if q.full():
                    q.get_nowait()
                q.put_nowait(payload)
            except Exception:
                pass

    def list_jobs(self) -> List[DownloadItem]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda x: x.created_at, reverse=True)

    def get_job(self, job_id: str) -> Optional[DownloadItem]:
        with self._lock:
            return self._jobs.get(job_id)

    def enqueue(
        self,
        url: str,
        mode: str = "video",
        quality: str = "720",
        file_format: str = "mp4",
        force: bool = False,
        title: str = "",
        thumbnail: str = "",
        requested_by: str = "127.0.0.1",
    ) -> Dict[str, Any]:
        ok_url, msg_or_url = validate_public_url(url)
        if not ok_url:
            return {"ok": False, "error": msg_or_url}
        clean_url = msg_or_url

        if not force:
            for existing in self.list_jobs():
                if (
                    existing.url == clean_url
                    and existing.mode == mode
                    and existing.quality == quality
                    and existing.status in ("queued", "downloading", "paused", "processing", "completed")
                ):
                    return {
                        "ok": False,
                        "duplicate": True,
                        "error": f"Duplicate download already {existing.status} for this URL ({mode} {quality}).",
                    }

        jid = uuid.uuid4().hex[:12]
        item = DownloadItem(
            id=jid,
            url=clean_url,
            platform=detect_platform(clean_url),
            mode=mode,
            quality=quality,
            file_format=file_format,
            title=title or clean_url,
            thumbnail=thumbnail,
            retries_left=self.cfg_store.settings.retry_count,
            requested_by=requested_by,
        )
        ev = threading.Event()
        ev.set()
        with self._lock:
            self._jobs[jid] = item
            self._pause_events[jid] = ev
            self._cancel_flags[jid] = False
        self.history.upsert(item.to_dict())
        self._broadcast()
        threading.Thread(target=self._run_worker, args=(jid,), daemon=True).start()
        return {"ok": True, "job": item.to_dict()}

    def pause(self, job_id: str) -> bool:
        with self._lock:
            item = self._jobs.get(job_id)
            ev = self._pause_events.get(job_id)
            if not item or not ev or item.status != "downloading":
                return False
            ev.clear()
            item.status = "paused"
            item.speed = "Paused"
        self.history.upsert(item.to_dict())
        self._broadcast()
        return True

    def resume(self, job_id: str) -> bool:
        with self._lock:
            item = self._jobs.get(job_id)
            ev = self._pause_events.get(job_id)
            if not item or not ev or item.status != "paused":
                return False
            item.status = "downloading"
            ev.set()
        self.history.upsert(item.to_dict())
        self._broadcast()
        return True

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            item = self._jobs.get(job_id)
            if not item:
                return False
            self._cancel_flags[job_id] = True
            ev = self._pause_events.get(job_id)
            if ev:
                ev.set()
            if item.status in ("queued", "downloading", "paused", "processing"):
                item.status = "cancelled"
                item.speed = "0 B/s"
        self.history.upsert(item.to_dict())
        self._broadcast()
        return True

    def retry(self, job_id: str) -> Dict[str, Any]:
        item = self.get_job(job_id)
        if not item:
            return {"ok": False, "error": "Download not found"}
        return self.enqueue(
            url=item.url,
            mode=item.mode,
            quality=item.quality,
            file_format=item.file_format,
            force=True,
            title=item.title,
            thumbnail=item.thumbnail,
        )

    def remove_record(self, job_id: str, delete_file: bool = False) -> bool:
        item = self.get_job(job_id)
        if not item:
            return self.history.delete(job_id)
        if item.status in ("queued", "downloading", "paused", "processing"):
            self.cancel(job_id)
        if delete_file and item.filepath:
            p = Path(item.filepath)
            if p.is_file():
                p.unlink(missing_ok=True)
        with self._lock:
            self._jobs.pop(job_id, None)
        self.history.delete(job_id)
        self._broadcast()
        return True

    def clear_history(self) -> int:
        removed = self.history.clear_inactive()
        with self._lock:
            to_drop = [k for k, v in self._jobs.items() if v.status not in ("queued", "downloading", "paused", "processing")]
            for k in to_drop:
                self._jobs.pop(k, None)
        self._broadcast()
        return removed

    def storage_stats(self) -> Dict[str, Any]:
        base = Path(self.cfg_store.settings.download_dir)
        total_bytes = 0
        counts: Dict[str, int] = {"Videos": 0, "Audio": 0, "Images": 0, "Documents": 0, "Other": 0}
        if base.exists():
            for p in base.rglob("*"):
                if p.is_file() and not p.name.endswith(".part"):
                    sz = p.stat().st_size
                    total_bytes += sz
                    rel_top = p.relative_to(base).parts[0] if len(p.relative_to(base).parts) > 1 else "Other"
                    counts[rel_top if rel_top in counts else "Other"] += 1
        jobs = self.list_jobs()
        return {
            "download_dir": str(base),
            "total_bytes": total_bytes,
            "file_counts": counts,
            "total_jobs": len(jobs),
            "completed_jobs": sum(1 for j in jobs if j.status == "completed"),
            "failed_jobs": sum(1 for j in jobs if j.status == "failed"),
        }

    def _run_worker(self, job_id: str) -> None:
        with self._sem:
            item = self.get_job(job_id)
            if not item or self._cancel_flags.get(job_id):
                return
            while True:
                with self._lock:
                    item.status = "downloading"
                    item.error = ""
                self.history.upsert(item.to_dict())
                self._broadcast()
                try:
                    is_direct_img = item.mode == "image" and any(
                        urllib.parse.urlparse(item.url).path.lower().endswith(ext)
                        for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".svg")
                    )
                    if item.mode == "file" or is_direct_img:
                        self._download_httpx(item)
                    else:
                        self._download_ytdlp(item)
                    break
                except Exception as exc:
                    if self._cancel_flags.get(job_id):
                        break
                    if item.retries_left > 0:
                        with self._lock:
                            item.retries_left -= 1
                            item.speed = "Retrying..."
                        self._broadcast()
                        time.sleep(1.5)
                        continue
                    msg = str(exc)
                    if "Sign in to confirm" in msg or "cookies-from-browser" in msg:
                        msg = "YouTube sign-in required for this video/IP. Set Browser Cookies (Firefox) or cookies.txt in Settings."
                    with self._lock:
                        item.status = "failed"
                        item.error = msg[:240]
                        item.speed = "0 B/s"
                    break
            self.history.upsert(item.to_dict())
            self._broadcast()

    def _download_httpx(self, item: DownloadItem) -> None:
        cfg = self.cfg_store.settings
        parsed = urllib.parse.urlparse(item.url)
        raw_name = Path(parsed.path).name or f"{item.mode}_{item.id}"
        dest = safe_output_path(Path(cfg.download_dir), raw_name, category=item.mode, auto_organize=cfg.auto_organize)
        part = dest.with_suffix(dest.suffix + ".part")
        existing = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": "UniGrab/1.0"}
        if existing > 0:
            headers["Range"] = f"bytes={existing}-"

        max_bytes = cfg.max_file_size_mb * 1024 * 1024
        limit_bps = cfg.speed_limit_kbps * 1024 if cfg.speed_limit_kbps > 0 else 0

        with httpx.Client(follow_redirects=True, timeout=30.0) as client:
            with client.stream("GET", item.url, headers=headers) as resp:
                ok_redir, redir_msg = validate_public_url(str(resp.url))
                if not ok_redir:
                    raise RuntimeError(redir_msg)
                resp.raise_for_status()
                total = int(resp.headers.get("Content-Length") or 0)
                if resp.status_code == 206:
                    total += existing
                if total > max_bytes:
                    raise RuntimeError(f"File exceeds max limit ({cfg.max_file_size_mb} MB)")

                with self._lock:
                    item.title = dest.name
                    item.filename = dest.name
                    item.file_size = total
                    item.file_format = dest.suffix.lstrip(".") or item.file_format

                mode = "ab" if resp.status_code == 206 else "wb"
                downloaded = existing if resp.status_code == 206 else 0
                last_t = time.perf_counter()
                last_b = downloaded

                with open(part, mode) as fh:
                    for chunk in resp.iter_bytes(chunk_size=65536):
                        if self._cancel_flags.get(item.id):
                            fh.close()
                            part.unlink(missing_ok=True)
                            return
                        ev = self._pause_events.get(item.id)
                        if ev and not ev.is_set():
                            ev.wait()
                            last_t = time.perf_counter()
                            last_b = downloaded
                        downloaded += len(chunk)
                        if downloaded > max_bytes:
                            fh.close()
                            part.unlink(missing_ok=True)
                            raise RuntimeError(f"File exceeds max limit ({cfg.max_file_size_mb} MB)")
                        fh.write(chunk)
                        if limit_bps > 0:
                            time.sleep(len(chunk) / limit_bps)
                        now = time.perf_counter()
                        dt = now - last_t
                        if dt >= 0.35 or (total and downloaded >= total):
                            bps = (downloaded - last_b) / max(dt, 0.01)
                            pct = (downloaded / total * 100.0) if total > 0 else 0.0
                            eta = ((total - downloaded) / bps) if (total > 0 and bps > 0) else None
                            with self._lock:
                                item.downloaded_bytes = downloaded
                                item.progress = round(min(100.0, pct), 1)
                                item.speed = _fmt_speed(bps)
                                item.eta = _fmt_eta(eta)
                            self._broadcast()
                            last_t = now
                            last_b = downloaded

        shutil.move(str(part), str(dest))
        with self._lock:
            item.status = "completed"
            item.progress = 100.0
            item.speed = "Done"
            item.eta = "0s"
            item.filepath = str(dest)
            item.filename = dest.name
            item.file_size = dest.stat().st_size
            item.completed_at = time.time()

    def _download_ytdlp(self, item: DownloadItem) -> None:
        import yt_dlp  # type: ignore

        cfg = self.cfg_store.settings
        has_ffmpeg = bool(shutil.which("ffmpeg"))
        base = Path(cfg.download_dir)
        out_dir = base / ("Videos" if item.mode in ("video", "playlist") else "Audio" if item.mode == "audio" else "Images" if item.mode == "thumbnail" else "Documents") if cfg.auto_organize else base
        if item.mode == "playlist":
            out_dir = out_dir / f"playlist_{item.id}"
        out_dir.mkdir(parents=True, exist_ok=True)

        last_push = 0.0

        def hook(d: Dict[str, Any]) -> None:
            nonlocal last_push
            if self._cancel_flags.get(item.id):
                raise RuntimeError("Download cancelled by user")
            ev = self._pause_events.get(item.id)
            if ev and not ev.is_set():
                ev.wait()
            st = d.get("status")
            if st == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                dl = d.get("downloaded_bytes") or 0
                pct = (dl / total * 100.0) if total else 0.0
                with self._lock:
                    item.downloaded_bytes = int(dl)
                    item.file_size = int(total)
                    item.progress = round(min(99.5, pct), 1)
                    item.speed = _fmt_speed(d.get("speed"))
                    item.eta = _fmt_eta(d.get("eta"))
                now = time.perf_counter()
                if now - last_push >= 0.4:
                    last_push = now
                    self._broadcast()
            elif st == "finished":
                fname = Path(d.get("filename") or "").name
                with self._lock:
                    item.status = "processing"
                    item.progress = 99.0
                    item.speed = "Processing..."
                    if fname:
                        item.filename = fname
                self._broadcast()

        q_map = {
            "360": "bestvideo[height<=360]+bestaudio/best[height<=360]/best",
            "480": "bestvideo[height<=480]+bestaudio/best[height<=480]/best",
            "720": "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
            "1080": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
            "2160": "bestvideo[height<=2160]+bestaudio/best[height<=2160]/best",
            "best": "bestvideo+bestaudio/best" if has_ffmpeg else "best[ext=mp4]/best",
        }
        ydl_opts: Dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": item.mode != "playlist",
            "outtmpl": str(out_dir / "%(title).100s.%(ext)s"),
            "progress_hooks": [hook],
            "max_filesize": cfg.max_file_size_mb * 1024 * 1024,
            "retries": 5,
            "fragment_retries": 5,
            "cachedir": False,
            "http_headers": {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                )
            },
        }
        if cfg.speed_limit_kbps > 0:
            ydl_opts["ratelimit"] = cfg.speed_limit_kbps * 1024
        cookie_path = cfg.cookies_file
        if not cookie_path:
            for candidate in (Path.cwd() / "cookies.txt", Path.home() / ".unigrab" / "cookies.txt"):
                if candidate.is_file():
                    cookie_path = str(candidate)
                    break
        if cookie_path:
            ydl_opts["cookiefile"] = cookie_path
        elif cfg.cookies_browser:
            ydl_opts["cookiesfrombrowser"] = (cfg.cookies_browser,)

        if item.mode == "audio":
            ydl_opts["format"] = "bestaudio/best"
            if has_ffmpeg and item.file_format == "mp3":
                ydl_opts["postprocessors"] = [
                    {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
                ]
        elif item.mode == "subtitle":
            ydl_opts["skip_download"] = True
            ydl_opts["writesubtitles"] = True
            ydl_opts["writeautomaticsub"] = True
        elif item.mode == "thumbnail":
            ydl_opts["skip_download"] = True
            ydl_opts["writethumbnail"] = True
        else:
            if item.file_format == "original":
                ydl_opts["format"] = "best"
            else:
                ydl_opts["format"] = q_map.get(item.quality, q_map["720"]) if has_ffmpeg else f"best[height<={item.quality}][ext=mp4]/best[ext=mp4]/best"
                if has_ffmpeg:
                    ydl_opts["merge_output_format"] = "mp4"

        info: Dict[str, Any] = {}
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(item.url, download=True) or {}
        except Exception as exc:
            err_txt = str(exc)
            if "403" in err_txt or "Forbidden" in err_txt:
                try:
                    fallback_opts = dict(ydl_opts)
                    fallback_opts["extractor_args"] = {"youtube": {"player_client": ["android_vr", "tv", "web"]}}
                    with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                        info = ydl.extract_info(item.url, download=True) or {}
                except Exception:
                    self._download_ytdlp_cli(item, out_dir, ydl_opts.get("format", "best"), cookie_path, cfg.cookies_browser or "firefox")
            else:
                try:
                    self._download_ytdlp_cli(item, out_dir, ydl_opts.get("format", "best"), cookie_path, cfg.cookies_browser or "firefox")
                except Exception:
                    raise exc

        title = sanitize_filename(str((info or {}).get("title") or "download"))
        files = sorted(out_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
        fpath = str(files[0]) if files else ""
        fname = files[0].name if files else f"{title}.mp4"
        fsize = files[0].stat().st_size if files else 0
        with self._lock:
            item.title = str((info or {}).get("title") or (files[0].stem if files else title))
            item.thumbnail = str((info or {}).get("thumbnail") or item.thumbnail)
            item.status = "completed"
            item.progress = 100.0
            item.speed = "Done"
            item.eta = "0s"
            item.filepath = fpath
            item.filename = fname
            item.file_size = fsize
            item.completed_at = time.time()

    def _download_ytdlp_cli(
        self,
        item: DownloadItem,
        out_dir: Path,
        fmt: str,
        cookie_path: str,
        browser: str,
    ) -> None:
        ytdlp_bin = shutil.which("yt-dlp")
        cmd: List[str] = [ytdlp_bin] if ytdlp_bin else [sys.executable, "-m", "yt_dlp"]
        if item.mode != "playlist":
            cmd.append("--no-playlist")
        if cookie_path:
            cmd.extend(["--cookies", cookie_path])
        elif browser:
            cmd.extend(["--cookies-from-browser", browser])
        if fmt and item.mode not in ("subtitle", "thumbnail"):
            cmd.extend(["-f", fmt])
        cmd.extend(["-o", str(out_dir / "%(title).100s.%(ext)s"), "--", item.url])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if proc.returncode != 0:
            raise RuntimeError((proc.stderr or proc.stdout or "yt-dlp CLI failed").strip()[:240])
