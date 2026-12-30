# Security Policy

## Localhost-First Architecture
- LocalDrop Pro binds to `127.0.0.1:8000` by default.
- LAN access is disabled by default and requires PIN-based `HttpOnly` session authentication when enabled.

## Built-in Protections
- **SSRF Protection**: Only `http://` and `https://` URLs are allowed; localhost, private, link-local, multicast, and reserved IPs (including DNS resolution results and redirects) are blocked.
- **Path Safety**: Filenames are sanitized and all writes/reads are confined to the configured download directory.
- **API Hardening**: Host header validation, Origin checks, CSRF tokens (`X-CSRF-Token`), and per-IP rate limiting are enforced.
