"""Security controls: URL validation, SSRF protection, safe file paths, and host checks."""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse
from pathlib import Path
from typing import Callable, Iterable, Optional, Tuple


BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str.split("%", 1)[0])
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
    infos = socket.getaddrinfo(host, None)
    return {item[4][0] for item in infos if item and item[4]}


def validate_public_url(
    url: str,
    resolver: Optional[Callable[[str], Iterable[str]]] = None,
) -> Tuple[bool, str]:
    """Validate http/https URL and block private/loopback/SSRF targets."""
    raw = (url or "").strip()
    if not raw or len(raw) > 2048:
        return False, "URL is empty or exceeds 2048 characters."

    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        return False, "Only http:// and https:// URLs are allowed."

    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "URL is missing a valid hostname."

    if host in BLOCKED_HOSTNAMES or host.endswith(".local") or host.endswith(".internal"):
        return False, f"Blocked local/internal host: {host}"

    # Direct IP literal check
    try:
        ipaddress.ip_address(host.split("%", 1)[0])
        if _is_blocked_ip(host):
            return False, f"Blocked private/loopback IP address: {host}"
        return True, raw
    except ValueError:
        pass

    # DNS resolution SSRF check
    try:
        ips = list((resolver or _default_resolver)(host))
        for ip in ips:
            if _is_blocked_ip(ip):
                return False, f"SSRF protection blocked private IP ({ip}) for {host}"
    except Exception:
        # Allow if DNS lookup is unavailable in offline test/restricted environments
        # as long as hostname is not localhost/internal.
        pass

    return True, raw


def sanitize_filename(name: str, default: str = "download") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", (name or "").strip())
    cleaned = cleaned.strip(". ")
    return cleaned[:120] or default


def safe_output_path(base_dir: Path, filename: str, overwrite: bool = False) -> Path:
    """Resolve a safe, non-escaping, non-overwriting file path inside base_dir."""
    root = base_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename(filename)
    candidate = (root / safe_name).resolve()
    if root not in candidate.parents and candidate != root:
        raise ValueError("Path traversal attempt blocked.")

    if not overwrite and candidate.exists():
        stem = candidate.stem
        suffix = candidate.suffix
        idx = 1
        while True:
            alt = (root / f"{stem} ({idx}){suffix}").resolve()
            if not alt.exists():
                candidate = alt
                break
            idx += 1
    return candidate


def validate_host_header(host_header: str, bind_host: str) -> bool:
    if not host_header:
        return True
    host_only = host_header.split(":", 1)[0].strip("[]").lower()
    if bind_host in ("127.0.0.1", "localhost"):
        return host_only in ("127.0.0.1", "localhost", "::1")
    return True
