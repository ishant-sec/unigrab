"""Local context-aware UniGrab AI Assistant (zero external API keys required)."""

from __future__ import annotations

from typing import Any, Dict

from .config import SettingsStore
from .downloader import DownloadManager, check_dependencies


def ask_assistant(
    question: str,
    manager: DownloadManager,
    settings_store: SettingsStore,
) -> Dict[str, Any]:
    q = (question or "").strip().lower()
    deps = check_dependencies()
    cfg = settings_store.settings
    stats = manager.storage_stats()
    jobs = manager.list_jobs()
    failed = [j for j in jobs if j.status == "failed"]

    if not q:
        return {"ok": False, "error": "Please enter a question."}

    # 1. Diagnose recent failed download or YouTube sign-in/403
    if any(k in q for k in ("fail", "error", "youtube", "bot", "sign", "403", "kyu", "kyun", "nahi")):
        if failed:
            last = failed[0]
            err = last.error or "Unknown error"
            if "sign-in" in err.lower() or "cookies" in err.lower() or "bot" in err.lower():
                return {
                    "ok": True,
                    "reply": (
                        f"Your last failed job ({last.title[:40]}) hit a YouTube sign-in check. "
                        "Fix: Open Settings -> set Browser Cookies to Firefox (stay signed into YouTube in Firefox), "
                        "or place a cookies.txt file in the UniGrab folder, then click Retry."
                    ),
                    "action": "settings",
                }
            return {
                "ok": True,
                "reply": f"Last failed job ({last.title[:40]}) error: {err}. Try updating yt-dlp (pip install -U yt-dlp) or clicking Retry.",
            }
        return {
            "ok": True,
            "reply": (
                "No failed jobs right now. If YouTube asks to sign in, use Firefox in Settings -> Browser Cookies "
                "or drop cookies.txt into the UniGrab folder."
            ),
        }

    # 2. Engine / FFmpeg / Disk health check
    if any(k in q for k in ("health", "status", "ffmpeg", "disk", "storage", "space", "check")):
        import shutil
        free_gb = shutil.disk_usage(cfg.download_dir).free / (1024 ** 3)
        ff = "installed" if deps.get("ffmpeg") else "missing (install FFmpeg for MP3 & 4K merge)"
        return {
            "ok": True,
            "reply": (
                f"Engine is Online. yt-dlp: {deps.get('yt_dlp_version') or 'ready'}, "
                f"FFmpeg: {ff}, Free Disk Space: {free_gb:.1f} GB, "
                f"Completed Jobs: {stats.get('completed_jobs', 0)}."
            ),
        }

    # 3. Wi-Fi / LAN / Admin sharing help
    if any(k in q for k in ("wifi", "wi-fi", "lan", "share", "phone", "admin", "guest", "pin")):
        if cfg.lan_access:
            return {
                "ok": True,
                "reply": (
                    "LAN Mode is Enabled. Share your Network URL (shown in terminal) with Wi-Fi devices. "
                    "Check Statistics -> Wi-Fi & Admin Monitor to see Guest/Admin PINs and connected IPs."
                ),
                "action": "stats",
            }
        return {
            "ok": True,
            "reply": (
                "Currently Localhost-Only (127.0.0.1:8000). To use on Wi-Fi, run 'python main.py --lan' "
                "or enable Optional LAN Access in Settings and restart."
            ),
            "action": "settings",
        }

    # 4. Format / Audio / Quality presets
    if any(k in q for k in ("mp3", "audio", "music", "song", "quality", "4k", "data", "preset")):
        return {
            "ok": True,
            "reply": (
                "Quick tip: Use 'Audio MP3' preset for music, 'Balanced 720p' for fast HD video, "
                "'Data Saver 360p' for low data, or 'Best Quality' for up to 4K (requires FFmpeg)."
            ),
        }

    # 5. General / fallback
    return {
        "ok": True,
        "reply": (
            "Hi! I'm UniGrab Assistant. Ask me about failed downloads, YouTube Firefox cookies, "
            "FFmpeg/disk health, Audio/4K presets, or Wi-Fi Admin & Guest access."
        ),
    }
