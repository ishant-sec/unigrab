# Changelog

All notable changes to **UniGrab** will be documented in this file.

## [1.0.0] - 2026-12-30

### Added
- **Local Python Engine**: Localhost-first server (`127.0.0.1:8000`) powered by Python stdlib HTTP server + `yt-dlp`.
- **Responsive Browser Dashboard**: Dark & Light themes, mobile-friendly layout, URL paste input, format (`MP4`, `MP3`, `Original`) and quality (`360p` to `4K` / Best) selection.
- **Download Queue & Controls**: Real-time progress bar, speed & ETA indicator, pause/resume, cancel, retry failed downloads, and configurable download folder.
- **SQLite History & Duplicate Detection**: Local persistent history at `~/.unigrab/history.db` and duplicate URL/format detection with optional force re-download.
- **Security Controls**: `http://`/`https://` URL validation, SSRF private-IP/localhost blocking, path-traversal protection, sanitized filenames, and CSRF origin/token checks.
- **One-Click Launchers**: `UniGrab.bat` (Windows) and `launch.sh` (Linux/macOS) plus `main.py` entry point.
- **Documentation & Community Files**: `SECURITY.md`, `CONTRIBUTING.md`, `docs/`, and GitHub Issue templates.
