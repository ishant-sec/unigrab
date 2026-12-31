"""Security controls: SSRF protection, safe paths, Host/Origin/CSRF, rate limiting, and LAN auth."""

from __future__ import annotations

import hmac
import ipaddress
import re
import secrets
import socket
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Optional, Tuple


BLOCKED_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata",
}

CATEGORY_FOLDERS = {
    "video": "Videos",
    "playlist": "Videos",
    "audio": "Audio",
    "image": "Images",
    "thumbnail": "Images",
    "subtitle": "Documents",
    "file": "Documents",
}


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _default_resolver(host: str) -> Iterable[str]:
    infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return {info[4][0] for info in infos if info and info[4]}


def validate_public_url(
    url: str,
    resolver: Optional[Callable[[str], Iterable[str]]] = None,
) -> Tuple[bool, str]:
    raw = (url or "").strip()
    if not raw:
        return False, "URL cannot be empty."
    if len(raw) > 2048:
        return False, "URL exceeds maximum allowed length."
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        return False, "Only http:// and https:// URLs are allowed."
    if not parsed.netloc or not parsed.hostname:
        return False, "Invalid URL host."
    if parsed.username or parsed.password:
        return False, "Embedded credentials in URL are not allowed."

    host = parsed.hostname.lower().strip(".")
    if host in BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        return False, f"Blocked local/internal host: {host}"

    # Direct IP literal check
    try:
        ipaddress.ip_address(host)
        if _is_forbidden_ip(host):
            return False, f"Blocked private/reserved IP target: {host}"
        return True, raw
    except ValueError:
        pass

    resolve_fn = resolver or _default_resolver
    try:
        ips = list(resolve_fn(host))
    except OSError:
        return False, f"Could not resolve hostname: {host}"
    if not ips:
        return False, f"No DNS records found for: {host}"
    for ip_str in ips:
        if _is_forbidden_ip(ip_str):
            return False, f"Blocked private/reserved DNS target ({ip_str}) for {host}"
    return True, raw


def sanitize_filename(name: str, fallback: str = "download") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", (name or "").strip())
    cleaned = cleaned.strip(" .")
    return cleaned[:120] or fallback


def safe_output_path(
    base_dir: Path,
    filename: str,
    category: Optional[str] = None,
    auto_organize: bool = True,
) -> Path:
    base = base_dir.resolve()
    target_dir = base
    if auto_organize and category:
        sub = CATEGORY_FOLDERS.get(category.lower(), "")
        if sub:
            target_dir = (base / sub).resolve()
            if base not in target_dir.parents and target_dir != base:
                raise ValueError("Unsafe category path")
    target_dir.mkdir(parents=True, exist_ok=True)

    clean = sanitize_filename(filename)
    candidate = (target_dir / clean).resolve()
    if target_dir not in candidate.parents:
        raise ValueError("Path traversal detected")

    if not candidate.exists():
        return candidate

    stem = candidate.stem
    suffix = candidate.suffix
    for idx in range(1, 500):
        alt = (target_dir / f"{stem} ({idx}){suffix}").resolve()
        if not alt.exists():
            return alt
    raise RuntimeError("Too many filename collisions")


class RateLimiter:
    """Simple sliding-window per-client rate limiter."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, client_key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            arr = [t for t in self._hits.get(client_key, []) if t > cutoff]
            if len(arr) >= self.max_requests:
                self._hits[client_key] = arr
                return False
            arr.append(now)
            self._hits[client_key] = arr
            return True


class SecurityContext:
    def __init__(self) -> None:
        self.csrf_token = secrets.token_urlsafe(24)
        self.sessions: Dict[str, Tuple[str, float]] = {}
        self.clients: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def verify_csrf(self, token: Optional[str]) -> bool:
        if not token:
            return False
        return hmac.compare_digest(token, self.csrf_token)

    def create_session(self, role: str = "admin", ttl_seconds: int = 86400) -> str:
        sid = secrets.token_urlsafe(24)
        with self._lock:
            self.sessions[sid] = (role, time.time() + ttl_seconds)
        return sid

    def get_session_role(self, sid: Optional[str]) -> Optional[str]:
        if not sid:
            return None
        now = time.time()
        with self._lock:
            entry = self.sessions.get(sid)
            if not entry or entry[1] < now:
                self.sessions.pop(sid, None)
                return None
            return entry[0]

    def verify_session(self, sid: Optional[str]) -> bool:
        return self.get_session_role(sid) is not None

    def record_client(self, ip: str, role: str, action: str = "") -> None:
        now = time.time()
        with self._lock:
            cur = self.clients.get(ip) or {"ip": ip, "role": role, "requests": 0, "first_seen": now}
            cur["role"] = role
            cur["last_seen"] = now
            cur["requests"] = int(cur.get("requests", 0)) + 1
            if action:
                cur["last_action"] = action
            self.clients[ip] = cur

    def list_clients(self) -> list[Dict[str, Any]]:
        with self._lock:
            return sorted(self.clients.values(), key=lambda c: c.get("last_seen", 0), reverse=True)
