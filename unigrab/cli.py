"""CLI entry point for UniGrab."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import webbrowser
from typing import List, Optional

from .engine import download_media, inspect_url
from .server import run_server


def _open_browser(url: str) -> None:
    time.sleep(0.7)
    webbrowser.open(url)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="unigrab",
        description="UniGrab — All-in-One Video & Audio Downloader (YouTube, Instagram, Facebook, Dailymotion & 1000+ sites)",
    )
    sub = p.add_subparsers(dest="command", required=True)

    default_port = int(os.environ.get("PORT", "8000"))
    default_host = "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"

    p_srv = sub.add_parser("serve", help="Start the UniGrab Web Downloader server")
    p_srv.add_argument("--host", default=default_host, help="Bind host (default: 127.0.0.1)")
    p_srv.add_argument("--port", type=int, default=default_port, help="Bind port (default: 8000)")
    p_srv.add_argument("--lan", action="store_true", help="Allow LAN access on your local Wi-Fi")

    p_desk = sub.add_parser("desktop", help="Start UniGrab and open the Web UI in your browser")
    p_desk.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_desk.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    p_desk.add_argument("--lan", action="store_true", help="Allow LAN access on your local Wi-Fi")

    p_insp = sub.add_parser("inspect", help="Inspect a media URL and list available download qualities")
    p_insp.add_argument("url", help="Video/Audio URL")

    p_dl = sub.add_parser("download", help="Download a video or audio file from any supported URL")
    p_dl.add_argument("url", help="Video/Audio URL")
    p_dl.add_argument("--audio", action="store_true", help="Download best audio only (MP3/M4A)")
    p_dl.add_argument("--format", default="", help="Optional yt-dlp format ID")
    p_dl.add_argument("--out", default="./downloads", help="Output directory (default: ./downloads)")

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "serve":
        run_server(host=args.host, port=args.port, lan=args.lan)
    elif args.command == "desktop":
        url = f"http://{args.host}:{args.port}/"
        threading.Thread(target=_open_browser, args=(url,), daemon=True).start()
        run_server(host=args.host, port=args.port, lan=args.lan)
    elif args.command == "inspect":
        res = inspect_url(args.url)
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1
    elif args.command == "download":
        res = download_media(
            url=args.url,
            format_id=args.format or "best[ext=mp4]/best",
            out_dir=args.out,
            audio_only=args.audio,
        )
        if res.get("ok"):
            print(f"[+] Downloaded: {res['filepath']}")
            return 0
        print(f"[!] Error: {res.get('error')}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
