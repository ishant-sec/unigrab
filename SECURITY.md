# Security Policy

## Localhost-First Architecture
- UniGrab binds strictly to `127.0.0.1:8000` by default. LAN access is **OFF** unless explicitly requested with `--lan`.
- All `POST` API requests require a per-session CSRF token (`X-UniGrab-Token`) and validate the `Host` header.

## SSRF & URL Validation
- Only `http://` and `https://` URLs are accepted.
- Localhost, `.local`, `.internal`, loopback (`127.0.0.0/8`, `::1`), link-local (`169.254.0.0/16`), and private network IPs (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) are blocked, including after HTTP redirects.

## File & Execution Safety
- Downloads are saved exclusively inside the configured `download_dir` with path-traversal protection and filename sanitization.
- Existing files are never overwritten (`file (1).mp4` suffix is used).
- Maximum file size is capped (default `2048 MB`, configurable in Settings).
- No shell command execution is used on user-provided URLs.

## Reporting a Vulnerability
Please open a private security advisory or issue on `ishant-sec/unigrab` with reproduction steps.
