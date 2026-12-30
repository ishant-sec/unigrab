"""Secure Local HTTP Server & Web Dashboard for UniGrab."""

from __future__ import annotations

import json
import mimetypes
import secrets
import shutil
import socket
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

from .engine import check_dependencies, download_media, inspect_url
from .manager import DownloadManager
from .security import validate_host_header

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
DASHBOARD_HTML = (WEB_DIR / "index.html").read_text(encoding="utf-8") if (WEB_DIR / "index.html").exists() else "<h1>UniGrab</h1>"


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def make_handler(manager: Optional[DownloadManager] = None, bind_host: str = "127.0.0.1", csrf_token: Optional[str] = None):
    mgr = manager or DownloadManager()
    token = csrf_token or secrets.token_hex(16)

    class UniGrabHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _check_host(self) -> bool:
            host_hdr = self.headers.get("Host") or ""
            if not validate_host_header(host_hdr, bind_host):
                self._send_json(403, {"ok": False, "error": "Invalid Host header"})
                return False
            return True

        def _check_csrf(self) -> bool:
            got = self.headers.get("X-UniGrab-Token") or ""
            if got != token:
                self._send_json(403, {"ok": False, "error": "Invalid or missing CSRF token"})
                return False
            return True

        def _send_json(self, code: int, data: dict) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_file_asset(self, path: Path, content_type: str, replace_token: bool = False) -> None:
            if not path.exists():
                self._send_json(404, {"ok": False, "error": "Asset not found"})
                return
            txt = path.read_text(encoding="utf-8")
            if replace_token:
                txt = txt.replace("__CSRF_TOKEN__", token)
            body = txt.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if not self._check_host():
                return
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self._send_file_asset(WEB_DIR / "index.html", "text/html; charset=utf-8", replace_token=True)
            elif parsed.path == "/style.css":
                self._send_file_asset(WEB_DIR / "style.css", "text/css; charset=utf-8")
            elif parsed.path == "/script.js":
                self._send_file_asset(WEB_DIR / "script.js", "application/javascript; charset=utf-8")
            elif parsed.path == "/api/health":
                self._send_json(200, check_dependencies())
            elif parsed.path == "/api/settings":
                self._send_json(200, mgr.get_settings())
            elif parsed.path == "/api/jobs":
                self._send_json(200, {"jobs": [j.to_dict() for j in mgr.list_jobs()]})
            elif parsed.path.startswith("/api/jobs/") and parsed.path.endswith("/file"):
                jid = parsed.path.split("/")[3]
                job = mgr.get_job(jid)
                if not job or not job.filepath or not Path(job.filepath).exists():
                    self._send_json(404, {"ok": False, "error": "File not found"})
                    return
                fpath = Path(job.filepath)
                mime, _ = mimetypes.guess_type(str(fpath))
                data = fpath.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mime or "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{fpath.name}"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif parsed.path == "/api/download":
                qs = urllib.parse.parse_qs(parsed.query)
                url = (qs.get("url") or [""])[0]
                format_id = (qs.get("format_id") or ["best[ext=mp4]/best"])[0]
                audio_only = (qs.get("audio") or ["0"])[0] == "1"
                res = download_media(url=url, format_id=format_id, audio_only=audio_only)
                if not res.get("ok"):
                    self._send_json(400, res)
                    return
                fpath = res["filepath"]
                fname = res["filename"]
                try:
                    content = Path(fpath).read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", res.get("mime_type", "application/octet-stream"))
                    self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                    self.send_header("Content-Length", str(len(content)))
                    self.end_headers()
                    self.wfile.write(content)
                finally:
                    if res.get("temp_dir"):
                        shutil.rmtree(res["temp_dir"], ignore_errors=True)
            else:
                self._send_json(404, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:
            if not self._check_host() or not self._check_csrf():
                return
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
                return

            if self.path == "/api/inspect":
                res = inspect_url(
                    str(payload.get("url") or ""),
                    cookies_browser=mgr.cookies_browser,
                    cookies_file=mgr.cookies_file,
                )
                self._send_json(200 if res.get("ok") else 400, res)
            elif self.path == "/api/jobs":
                res = mgr.enqueue(
                    url=str(payload.get("url") or ""),
                    mode=str(payload.get("mode") or "video"),
                    quality=str(payload.get("quality") or "720"),
                )
                self._send_json(200 if res.get("ok") else 400, res)
            elif self.path == "/api/jobs/clear":
                mgr.clear_history()
                self._send_json(200, {"ok": True})
            elif self.path.startswith("/api/jobs/"):
                parts = self.path.strip("/").split("/")
                if len(parts) == 4:
                    jid, action = parts[2], parts[3]
                    if action == "pause":
                        self._send_json(200, {"ok": mgr.pause_job(jid)})
                        return
                    if action == "resume":
                        self._send_json(200, {"ok": mgr.resume_job(jid)})
                        return
                    if action == "cancel":
                        self._send_json(200, {"ok": mgr.cancel_job(jid)})
                        return
                    if action == "retry":
                        res = mgr.retry_job(jid)
                        self._send_json(200 if res.get("ok") else 400, res)
                        return
                self._send_json(404, {"ok": False, "error": "Unknown job action"})
            elif self.path == "/api/settings":
                try:
                    settings = mgr.update_settings(
                        download_dir=payload.get("download_dir"),
                        max_file_size_mb=payload.get("max_file_size_mb"),
                        cookies_browser=payload.get("cookies_browser"),
                        cookies_file=payload.get("cookies_file"),
                    )
                    self._send_json(200, {"ok": True, "settings": settings})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
            else:
                self._send_json(404, {"ok": False, "error": "Not found"})

    return UniGrabHandler


def run_server(host: str = "127.0.0.1", port: int = 8000, lan: bool = False) -> None:
    bind_host = "0.0.0.0" if lan else host
    mgr = DownloadManager()
    srv = ThreadingHTTPServer((bind_host, port), make_handler(manager=mgr, bind_host=bind_host))
    print("Local Engine Started ✅")
    print(f"Local URL   : http://127.0.0.1:{port}")
    if lan:
        print(f"Network URL : http://{_get_lan_ip()}:{port}")
    print(f"Save Folder : {mgr.download_dir}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[!] Shutting down UniGrab Local Engine...")
        srv.server_close()
