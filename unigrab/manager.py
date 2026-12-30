"""Background multi-threaded Download Manager with live progress, speed, pause/resume, retry, and history."""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
import urllib.parse
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .engine import detect_platform
from .history import HistoryStore
from .security import safe_output_path, sanitize_filename, validate_public_url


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


@dataclass
class DownloadJob:
    id: str
    url: str
    mode: str = "video"  # video | audio | image | file | playlist
    quality: str = "720"  # 360 | 480 | 720 | 1080 | 2160 | best
    platform: str = "Web Media"
    title: str = "Queued..."
    status: str = "queued"  # queued | downloading | paused | completed | failed | canceled
    progress: float = 0.0
    speed: str = "0 B/s"
    eta: str = "--"
    downloaded_bytes: int = 0
    total_bytes: int = 0
    filename: str = ""
    filepath: str = ""
    error: str = ""
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DownloadManager:
    def __init__(
        self,
        download_dir: Optional[Path] = None,
        history_path: Optional[Path] = None,
        max_concurrent: int = 3,
        max_file_size_mb: int = 2048,
    ) -> None:
        self.download_dir = (download_dir or (Path.cwd() / "downloads")).resolve()
        self.download_dir.mkdir(parents=True, exist_ok=True)
        db_path = history_path if (history_path and str(history_path).endswith(".db")) else (Path.home() / ".unigrab" / "history.db")
        if history_path and not str(history_path).endswith(".db"):
            db_path = history_path.with_suffix(".db")
        self.history = HistoryStore(db_path=db_path)
        self._settings_path = db_path.parent / "settings.json"
        self.max_concurrent = max(1, min(6, max_concurrent))
        self.max_file_size_mb = max(10, max_file_size_mb)
        self.cookies_browser: str = ""
        self.cookies_file: str = ""
        self._sem = threading.Semaphore(self.max_concurrent)
        self._lock = threading.Lock()
        self._jobs: Dict[str, DownloadJob] = {}
        self._pause_events: Dict[str, threading.Event] = {}
        self._cancel_flags: Dict[str, bool] = {}
        self._load_settings()
        self._load_history()

    def _load_settings(self) -> None:
        try:
            if self._settings_path.exists():
                data = json.loads(self._settings_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    if data.get("download_dir"):
                        p = Path(str(data["download_dir"])).expanduser().resolve()
                        p.mkdir(parents=True, exist_ok=True)
                        self.download_dir = p
                    if data.get("max_file_size_mb"):
                        self.max_file_size_mb = max(10, min(20480, int(data["max_file_size_mb"])))
                    if data.get("cookies_browser") in {"", "chrome", "edge", "firefox", "brave", "opera"}:
                        self.cookies_browser = str(data.get("cookies_browser") or "")
                    cf = str(data.get("cookies_file") or "").strip()
                    if cf and Path(cf).is_file():
                        self.cookies_file = cf
        except Exception:
            pass

    def _save_settings(self) -> None:
        try:
            self._settings_path.parent.mkdir(parents=True, exist_ok=True)
            self._settings_path.write_text(json.dumps(self.get_settings(), indent=2), encoding="utf-8")
        except Exception:
            pass

    def _load_history(self) -> None:
        try:
            for raw in self.history.load_jobs(limit=50):
                job = DownloadJob(**{k: v for k, v in raw.items() if k in DownloadJob.__dataclass_fields__})
                if job.status in ("queued", "downloading", "paused"):
                    job.status = "canceled"
                self._jobs[job.id] = job
        except Exception:
            pass

    def _save_history(self) -> None:
        try:
            for j in self.list_jobs()[:50]:
                self.history.upsert_job(j.to_dict())
        except Exception:
            pass

    def get_settings(self) -> Dict[str, Any]:
        return {
            "download_dir": str(self.download_dir),
            "max_concurrent": self.max_concurrent,
            "max_file_size_mb": self.max_file_size_mb,
            "cookies_browser": self.cookies_browser,
            "cookies_file": self.cookies_file,
        }

    def update_settings(
        self,
        download_dir: Optional[str] = None,
        max_file_size_mb: Optional[int] = None,
        cookies_browser: Optional[str] = None,
        cookies_file: Optional[str] = None,
    ) -> Dict[str, Any]:
        allowed_browsers = {"", "chrome", "edge", "firefox", "brave", "opera"}
        with self._lock:
            if download_dir:
                p = Path(download_dir).expanduser().resolve()
                p.mkdir(parents=True, exist_ok=True)
                self.download_dir = p
            if max_file_size_mb is not None:
                self.max_file_size_mb = max(10, min(20480, int(max_file_size_mb)))
            if cookies_browser is not None:
                b = str(cookies_browser).strip().lower()
                if b not in allowed_browsers:
                    raise ValueError(f"Unsupported browser for cookies: {cookies_browser}")
                self.cookies_browser = b
            if cookies_file is not None:
                cf = str(cookies_file).strip().strip('"').strip("'")
                if cf:
                    cp = Path(cf).expanduser().resolve()
                    if not cp.is_file():
                        raise ValueError(f"Cookies file not found: {cf}")
                    self.cookies_file = str(cp)
                else:
                    self.cookies_file = ""
        self._save_settings()
        return self.get_settings()

    def list_jobs(self) -> List[DownloadJob]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)

    def get_job(self, job_id: str) -> Optional[DownloadJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def clear_history(self) -> None:
        with self._lock:
            active = {jid: j for jid, j in self._jobs.items() if j.status in ("queued", "downloading", "paused")}
            self._jobs = active
        self.history.clear_inactive()

    def enqueue(self, url: str, mode: str = "video", quality: str = "720", force: bool = False) -> Dict[str, Any]:
        ok, msg = validate_public_url(url)
        if not ok:
            return {"ok": False, "error": msg}

        clean_mode = mode if mode in ("video", "audio", "image", "file", "playlist") else "video"
        clean_q = quality if quality in ("360", "480", "720", "1080", "2160", "best") else "720"

        if not force:
            with self._lock:
                for existing in self._jobs.values():
                    if (
                        existing.url == msg
                        and existing.mode == clean_mode
                        and existing.quality == clean_q
                        and existing.status in ("queued", "downloading", "paused", "completed")
                    ):
                        return {
                            "ok": False,
                            "duplicate": True,
                            "error": f"Duplicate download detected (already {existing.status}: {existing.filename or existing.title}).",
                        }

        jid = uuid.uuid4().hex[:10]
        job = DownloadJob(
            id=jid,
            url=msg,
            mode=clean_mode,
            quality=clean_q,
            platform=detect_platform(msg),
            title=msg[:70],
            status="queued",
        )
        ev = threading.Event()
        ev.set()
        with self._lock:
            self._jobs[jid] = job
            self._pause_events[jid] = ev
            self._cancel_flags[jid] = False
        self._save_history()
        threading.Thread(target=self._run_job, args=(jid,), daemon=True).start()
        return {"ok": True, "job": job.to_dict()}

    def pause_job(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            ev = self._pause_events.get(job_id)
            if not job or not ev or job.status != "downloading":
                return False
            ev.clear()
            job.status = "paused"
            job.speed = "Paused"
        return True

    def resume_job(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            ev = self._pause_events.get(job_id)
            if not job or not ev or job.status != "paused":
                return False
            job.status = "downloading"
            ev.set()
        return True

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            self._cancel_flags[job_id] = True
            ev = self._pause_events.get(job_id)
            if ev:
                ev.set()
            if job.status in ("queued", "downloading", "paused"):
                job.status = "canceled"
                job.speed = "0 B/s"
        self._save_history()
        return True

    def retry_job(self, job_id: str) -> Dict[str, Any]:
        job = self.get_job(job_id)
        if not job:
            return {"ok": False, "error": "Job not found"}
        return self.enqueue(job.url, mode=job.mode, quality=job.quality)

    def _run_job(self, job_id: str) -> None:
        with self._sem:
            job = self.get_job(job_id)
            if not job or self._cancel_flags.get(job_id):
                return
            with self._lock:
                job.status = "downloading"
                job.error = ""
            try:
                is_direct_img = job.mode == "image" and any(
                    urllib.parse.urlparse(job.url).path.lower().endswith(ext)
                    for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".svg")
                )
                if job.mode == "file" or is_direct_img:
                    self._download_direct_file(job)
                else:
                    self._download_ytdlp(job)
            except Exception as exc:
                msg = str(exc)
                if "Sign in to confirm" in msg or "cookies-from-browser" in msg:
                    msg = (
                        "YouTube sign-in required for this video/IP. "
                        "Open ⚙ Settings → choose Firefox (or close Chrome/Edge & choose it), "
                        "or drop cookies.txt in the UniGrab folder."
                    )
                with self._lock:
                    if not self._cancel_flags.get(job_id):
                        job.status = "failed"
                        job.error = msg[:220]
                        job.speed = "0 B/s"
            self._save_history()

    def _download_direct_file(self, job: DownloadJob) -> None:
        parsed = urllib.parse.urlparse(job.url)
        raw_name = Path(parsed.path).name or f"{job.mode}_{job.id}"
        dest = safe_output_path(self.download_dir, raw_name)
        part = dest.with_suffix(dest.suffix + ".part")

        existing = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": "UniGrab/1.0"}
        if existing > 0:
            headers["Range"] = f"bytes={existing}-"

        req = urllib.request.Request(job.url, headers=headers)
        max_bytes = self.max_file_size_mb * 1024 * 1024
        with urllib.request.urlopen(req, timeout=30) as resp:
            ok_redir, redir_msg = validate_public_url(resp.geturl())
            if not ok_redir:
                raise RuntimeError(redir_msg)

            total = int(resp.headers.get("Content-Length") or 0)
            if resp.status == 206:
                total += existing
            if total > max_bytes:
                raise RuntimeError(f"File exceeds max limit ({self.max_file_size_mb} MB)")

            with self._lock:
                job.title = dest.name
                job.filename = dest.name
                job.total_bytes = total

            mode = "ab" if resp.status == 206 else "wb"
            downloaded = existing if resp.status == 206 else 0
            t0 = time.perf_counter()
            last_t = t0
            last_b = downloaded

            with open(part, mode) as fh:
                while True:
                    if self._cancel_flags.get(job.id):
                        fh.close()
                        part.unlink(missing_ok=True)
                        return
                    ev = self._pause_events.get(job.id)
                    if ev and not ev.is_set():
                        ev.wait()
                        last_t = time.perf_counter()
                        last_b = downloaded
                        continue
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > max_bytes:
                        fh.close()
                        part.unlink(missing_ok=True)
                        raise RuntimeError(f"File exceeds max limit ({self.max_file_size_mb} MB)")
                    fh.write(chunk)

                    now = time.perf_counter()
                    dt = now - last_t
                    if dt >= 0.25 or (total and downloaded >= total):
                        bps = (downloaded - last_b) / max(dt, 0.01)
                        pct = (downloaded / total * 100.0) if total > 0 else 0.0
                        eta = ((total - downloaded) / bps) if (total > 0 and bps > 0) else None
                        with self._lock:
                            job.downloaded_bytes = downloaded
                            job.progress = round(min(100.0, pct), 1)
                            job.speed = _fmt_speed(bps)
                            job.eta = _fmt_eta(eta)
                        last_t = now
                        last_b = downloaded

        shutil.move(str(part), str(dest))
        with self._lock:
            job.status = "completed"
            job.progress = 100.0
            job.speed = "Done"
            job.eta = "0s"
            job.filepath = str(dest)
            job.filename = dest.name

    def _download_ytdlp(self, job: DownloadJob) -> None:
        import yt_dlp  # type: ignore

        has_ffmpeg = bool(shutil.which("ffmpeg"))
        out_dir = self.download_dir
        if job.mode == "playlist":
            out_dir = safe_output_path(self.download_dir, f"playlist_{job.id}")
            out_dir.mkdir(parents=True, exist_ok=True)

        def hook(d: Dict[str, Any]) -> None:
            if self._cancel_flags.get(job.id):
                raise RuntimeError("Download canceled by user")
            ev = self._pause_events.get(job.id)
            if ev and not ev.is_set():
                ev.wait()
            st = d.get("status")
            if st == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                dl = d.get("downloaded_bytes") or 0
                pct = (dl / total * 100.0) if total else 0.0
                with self._lock:
                    job.downloaded_bytes = int(dl)
                    job.total_bytes = int(total)
                    job.progress = round(min(99.5, pct), 1)
                    job.speed = _fmt_speed(d.get("speed"))
                    job.eta = _fmt_eta(d.get("eta"))
            elif st == "finished":
                fname = Path(d.get("filename") or "").name
                with self._lock:
                    job.progress = 99.0
                    job.speed = "Processing..."
                    if fname:
                        job.filename = fname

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
            "noplaylist": job.mode != "playlist",
            "outtmpl": str(out_dir / "%(title).100s.%(ext)s"),
            "progress_hooks": [hook],
            "max_filesize": self.max_file_size_mb * 1024 * 1024,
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
        cookie_path = self.cookies_file
        if not cookie_path:
            for candidate in (Path.cwd() / "cookies.txt", Path.home() / ".unigrab" / "cookies.txt"):
                if candidate.is_file():
                    cookie_path = str(candidate)
                    break
        if cookie_path:
            ydl_opts["cookiefile"] = cookie_path
        elif self.cookies_browser:
            ydl_opts["cookiesfrombrowser"] = (self.cookies_browser,)
        if job.mode == "audio":
            ydl_opts["format"] = "bestaudio/best"
            if has_ffmpeg:
                ydl_opts["postprocessors"] = [
                    {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
                ]
        else:
            ydl_opts["format"] = q_map.get(job.quality, q_map["720"]) if has_ffmpeg else f"best[height<={job.quality}][ext=mp4]/best[ext=mp4]/best"
            if has_ffmpeg:
                ydl_opts["merge_output_format"] = "mp4"

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(job.url, download=True)
        except Exception as exc:
            if "403" in str(exc) or "Forbidden" in str(exc):
                fallback_opts = dict(ydl_opts)
                fallback_opts["extractor_args"] = {"youtube": {"player_client": ["android_vr", "tv", "web"]}}
                with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                    info = ydl.extract_info(job.url, download=True)
            else:
                raise

        title = sanitize_filename(str((info or {}).get("title") or "video"))
        files = sorted(out_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
        fpath = str(files[0]) if files else ""
        fname = files[0].name if files else f"{title}.mp4"
        with self._lock:
            job.title = str((info or {}).get("title") or title)
            job.status = "completed"
            job.progress = 100.0
            job.speed = "Done"
            job.eta = "0s"
            job.filepath = fpath
            job.filename = fname
