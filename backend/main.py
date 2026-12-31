"""FastAPI local REST API, SSE real-time stream, and security middleware for UniGrab."""

from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import platform
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .assistant import ask_assistant
from .config import SettingsStore
from .downloader import DownloadManager, check_dependencies, inspect_url
from .history import HistoryStore
from .security import RateLimiter, SecurityContext

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


class InspectRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)


class AssistantRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)


class EnqueueRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)
    mode: str = Field(default="video")
    quality: str = Field(default="720")
    file_format: str = Field(default="mp4")
    force: bool = False
    title: str = ""
    thumbnail: str = ""


class AuthLoginRequest(BaseModel):
    pin: str = Field(..., min_length=1, max_length=64)


def create_app(
    settings_store: Optional[SettingsStore] = None,
    history_store: Optional[HistoryStore] = None,
) -> FastAPI:
    cfg_store = settings_store or SettingsStore()
    hist_store = history_store or HistoryStore()
    mgr = DownloadManager(settings_store=cfg_store, history_store=hist_store)
    sec = SecurityContext()
    limiter = RateLimiter(max_requests=180, window_seconds=60)

    app = FastAPI(title="UniGrab", version="1.0.0", docs_url=None, redoc_url=None)
    app.state.manager = mgr
    app.state.security = sec
    app.state.settings_store = cfg_store

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        client_ip = request.client.host if request.client else "127.0.0.1"
        if not limiter.allow(client_ip):
            return JSONResponse({"ok": False, "error": "Rate limit exceeded"}, status_code=429)

        host_hdr = (request.headers.get("host") or "").split(":")[0].lower()
        lan_on = cfg_store.settings.lan_access
        if host_hdr and not lan_on and host_hdr not in ("127.0.0.1", "localhost", "testserver"):
            return JSONResponse({"ok": False, "error": "Invalid Host header"}, status_code=403)

        is_local = client_ip in ("127.0.0.1", "::1", "testclient")
        role: Optional[str] = "admin" if is_local else sec.get_session_role(request.cookies.get("ldp_session"))

        # Require session auth in LAN mode for non-local clients
        if lan_on and not is_local:
            if request.url.path.startswith("/api/") and request.url.path not in ("/api/health", "/api/auth/login"):
                if not role:
                    return JSONResponse({"ok": False, "error": "LAN authentication required"}, status_code=401)

        request.state.role = role or "guest"
        request.state.client_ip = client_ip
        if request.url.path.startswith("/api/") and request.url.path != "/api/events":
            sec.record_client(client_ip, request.state.role, f"{request.method} {request.url.path}")

        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path != "/api/auth/login":
            origin = request.headers.get("origin") or ""
            if origin and not lan_on:
                if not (origin.startswith("http://127.0.0.1") or origin.startswith("http://localhost")):
                    return JSONResponse({"ok": False, "error": "Forbidden Origin"}, status_code=403)
            if not sec.verify_csrf(request.headers.get("x-csrf-token")):
                return JSONResponse({"ok": False, "error": "Invalid or missing CSRF token"}, status_code=403)

        resp: Response = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "SAMEORIGIN"
        return resp

    def _require_admin(request: Request) -> None:
        if getattr(request.state, "role", "guest") != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
        html = html.replace("__CSRF_TOKEN__", sec.csrf_token)
        return HTMLResponse(html)

    @app.get("/api/health")
    async def health(request: Request) -> Dict[str, Any]:
        deps = check_dependencies()
        client_ip = request.client.host if request.client else "127.0.0.1"
        lan_on = cfg_store.settings.lan_access
        is_remote = lan_on and client_ip not in ("127.0.0.1", "::1", "testclient")
        role = sec.get_session_role(request.cookies.get("ldp_session")) if is_remote else "admin"
        import shutil

        dl_dir = Path(cfg_store.settings.download_dir)
        dl_dir.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(dl_dir)
        return {
            "ok": True,
            "engine": "UniGrab",
            "version": "1.0.0",
            "host": "0.0.0.0" if lan_on else "127.0.0.1",
            "lan_access": lan_on,
            "auth_required": is_remote and (role is None),
            "role": role or "guest",
            "client_ip": client_ip,
            "disk_free_bytes": usage.free,
            "disk_total_bytes": usage.total,
            **deps,
        }

    @app.post("/api/auth/login")
    async def auth_login(body: AuthLoginRequest, response: Response) -> Dict[str, Any]:
        if not cfg_store.settings.lan_access:
            return {"ok": True, "role": "admin"}
        if body.pin == cfg_store.settings.lan_pin:
            role = "admin"
        elif cfg_store.settings.guest_pin and body.pin == cfg_store.settings.guest_pin:
            role = "guest"
        else:
            raise HTTPException(status_code=401, detail="Invalid PIN")
        sid = sec.create_session(role=role)
        response.set_cookie("ldp_session", sid, httponly=True, samesite="strict", max_age=86400)
        return {"ok": True, "role": role}

    @app.post("/api/inspect")
    async def api_inspect(body: InspectRequest) -> JSONResponse:
        cfg = cfg_store.settings
        res = await asyncio.to_thread(
            inspect_url,
            body.url,
            None,
            cfg.cookies_browser,
            cfg.cookies_file,
        )
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    @app.post("/api/assistant")
    async def api_assistant(body: AssistantRequest) -> JSONResponse:
        res = ask_assistant(body.message, mgr, cfg_store)
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    @app.get("/api/jobs")
    async def list_jobs(
        status: Optional[str] = Query(default=None),
        search: Optional[str] = Query(default=None),
        sort: str = Query(default="newest"),
    ) -> Dict[str, Any]:
        if status or search or sort != "newest":
            items = hist_store.list_items(status=status, search=search, sort=sort, limit=100)
        else:
            items = [j.to_dict() for j in mgr.list_jobs()]
        return {"ok": True, "jobs": items}

    @app.get("/api/events")
    async def sse_events(request: Request) -> StreamingResponse:
        q = mgr.subscribe()

        async def event_stream():
            try:
                initial = json.dumps([j.to_dict() for j in mgr.list_jobs()])
                yield f"data: {initial}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        payload = await asyncio.to_thread(q.get, True, 1.0)
                        yield f"data: {json.dumps(payload)}\n\n"
                    except Exception:
                        yield ": keep-alive\n\n"
            finally:
                mgr.unsubscribe(q)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    @app.post("/api/jobs")
    async def create_job(body: EnqueueRequest, request: Request) -> JSONResponse:
        who = f"{getattr(request.state, 'client_ip', '127.0.0.1')} ({getattr(request.state, 'role', 'admin')})"
        res = mgr.enqueue(
            url=body.url,
            mode=body.mode,
            quality=body.quality,
            file_format=body.file_format,
            force=body.force,
            title=body.title,
            thumbnail=body.thumbnail,
            requested_by=who,
        )
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    @app.post("/api/jobs/clear")
    async def clear_jobs(request: Request) -> Dict[str, Any]:
        _require_admin(request)
        removed = mgr.clear_history()
        return {"ok": True, "removed": removed}

    @app.post("/api/jobs/{job_id}/pause")
    async def pause_job(job_id: str) -> Dict[str, Any]:
        return {"ok": mgr.pause(job_id)}

    @app.post("/api/jobs/{job_id}/resume")
    async def resume_job(job_id: str) -> Dict[str, Any]:
        return {"ok": mgr.resume(job_id)}

    @app.post("/api/jobs/{job_id}/cancel")
    async def cancel_job(job_id: str) -> Dict[str, Any]:
        return {"ok": mgr.cancel(job_id)}

    @app.post("/api/jobs/{job_id}/retry")
    async def retry_job(job_id: str) -> JSONResponse:
        res = mgr.retry(job_id)
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    @app.delete("/api/jobs/{job_id}")
    async def delete_job(job_id: str, request: Request, delete_file: bool = False) -> Dict[str, Any]:
        _require_admin(request)
        return {"ok": mgr.remove_record(job_id, delete_file=delete_file)}

    @app.get("/api/jobs/{job_id}/file")
    async def serve_job_file(job_id: str):
        item = mgr.get_job(job_id)
        if not item or not item.filepath:
            raise HTTPException(status_code=404, detail="File not found")
        fpath = Path(item.filepath).resolve()
        base = Path(cfg_store.settings.download_dir).resolve()
        if base not in fpath.parents or not fpath.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        mime, _ = mimetypes.guess_type(str(fpath))
        return FileResponse(path=str(fpath), media_type=mime or "application/octet-stream", filename=fpath.name)

    @app.post("/api/jobs/{job_id}/open-folder")
    async def open_job_folder(job_id: str, request: Request) -> Dict[str, Any]:
        _require_admin(request)
        item = mgr.get_job(job_id)
        if not item or not item.filepath:
            raise HTTPException(status_code=404, detail="File not found")
        fpath = Path(item.filepath).resolve()
        base = Path(cfg_store.settings.download_dir).resolve()
        if base not in fpath.parents or not fpath.exists():
            raise HTTPException(status_code=404, detail="Folder not found")
        sys_name = platform.system()
        try:
            if sys_name == "Windows":
                subprocess.Popen(["explorer", "/select,", str(fpath)])
            elif sys_name == "Darwin":
                subprocess.Popen(["open", "-R", str(fpath)])
            else:
                subprocess.Popen(["xdg-open", str(fpath.parent)])
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True}

    @app.get("/api/files")
    async def list_downloaded_files() -> Dict[str, Any]:
        base = Path(cfg_store.settings.download_dir).resolve()
        files: List[Dict[str, Any]] = []
        if base.exists():
            for p in sorted(base.rglob("*"), key=lambda x: x.stat().st_mtime, reverse=True):
                if p.is_file() and not p.name.endswith(".part"):
                    rel = p.relative_to(base)
                    files.append({
                        "name": p.name,
                        "category": rel.parts[0] if len(rel.parts) > 1 else "Other",
                        "size": p.stat().st_size,
                        "path": str(p),
                        "modified": p.stat().st_mtime,
                    })
        return {"ok": True, "download_dir": str(base), "files": files[:200]}

    @app.delete("/api/files")
    async def delete_downloaded_file(request: Request, path: str = Query(..., min_length=1)) -> Dict[str, Any]:
        _require_admin(request)
        base = Path(cfg_store.settings.download_dir).resolve()
        target = Path(path).resolve()
        if base not in target.parents or not target.is_file():
            raise HTTPException(status_code=404, detail="File not found in download directory")
        target.unlink()
        return {"ok": True, "deleted": target.name}

    @app.get("/api/files/checksum")
    async def file_checksum(path: str = Query(..., min_length=1)) -> Dict[str, Any]:
        import hashlib

        base = Path(cfg_store.settings.download_dir).resolve()
        target = Path(path).resolve()
        if base not in target.parents or not target.is_file():
            raise HTTPException(status_code=404, detail="File not found in download directory")
        h = hashlib.sha256()
        with open(target, "rb") as fh:
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        return {"ok": True, "name": target.name, "sha256": h.hexdigest()}

    @app.get("/api/stats")
    async def get_stats() -> Dict[str, Any]:
        return {"ok": True, **mgr.storage_stats()}

    @app.get("/api/admin/clients")
    async def admin_clients(request: Request) -> Dict[str, Any]:
        _require_admin(request)
        return {
            "ok": True,
            "clients": sec.list_clients(),
            "lan_access": cfg_store.settings.lan_access,
            "admin_pin": cfg_store.settings.lan_pin,
            "guest_pin": cfg_store.settings.guest_pin,
        }

    @app.get("/api/history/export")
    async def export_history(request: Request, format: str = Query(default="json")):
        _require_admin(request)
        if format.lower() == "csv":
            return PlainTextResponse(
                hist_store.export_csv(),
                media_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="unigrab_history.csv"'},
            )
        return PlainTextResponse(
            hist_store.export_json(),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="unigrab_history.json"'},
        )

    @app.get("/api/settings")
    async def get_settings(request: Request) -> Dict[str, Any]:
        _require_admin(request)
        from .config import _dump_dict
        return {"ok": True, "settings": _dump_dict(cfg_store.settings)}

    @app.post("/api/settings")
    async def update_settings(request: Request) -> JSONResponse:
        _require_admin(request)
        from .config import _dump_dict
        try:
            patch = await request.json()
            updated = cfg_store.update(patch if isinstance(patch, dict) else {})
            return JSONResponse({"ok": True, "settings": _dump_dict(updated)})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    if FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    return app


app = create_app()
