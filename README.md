# UniGrab — Local Download Engine & Browser Dashboard

[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Release v1.0.0](https://img.shields.io/badge/Release-v1.0.0-blue.svg)](https://github.com/ishant-sec/unigrab/releases/tag/v1.0.0)
[![Localhost Only](https://img.shields.io/badge/Security-Localhost--Only-orange.svg)](SECURITY.md)

A fast, secure, open-source download manager powered by a **local Python engine** (`127.0.0.1:8000`) and a modern **Dark/Light browser dashboard**.  
Supports **YouTube**, **Instagram (IG)**, **Facebook (FB)**, **Dailymotion**, **X / Twitter**, **Direct Videos, Images, Audio (MP3), Files & Playlists** — every download and SQLite history record stays on your own machine.

![UniGrab Dashboard — YouTube, Instagram, Facebook & Direct Downloader](docs/dashboard.png)

---

## Quick Start

```bash
git clone https://github.com/ishant-sec/unigrab.git
cd unigrab
pip install -r requirements.txt
python3 main.py
```

Or use the one-click launchers:
- **Windows**: Double-click `UniGrab.bat`
- **Linux / macOS**: Run `./launch.sh`

Then open **`http://127.0.0.1:8000`** in your browser.

---

## Completed Features (v1.0.0)

- **Local Python Engine**: Runs on `127.0.0.1:8000` using Python stdlib + `yt-dlp` (with optional FFmpeg for MP3/4K merging).
- **Modern Responsive Dashboard**: Dark & Light themes, mobile-friendly layout, URL paste box, format (`MP4`, `MP3`, `Original`) and quality (`360p` to `4K` / Best) selection.
- **Download Queue & Controls**: Real-time progress bar, speed & ETA indicator, concurrent downloads, pause/resume, cancel, and retry for failed downloads.
- **SQLite History & Duplicate Detection**: Persistent local history stored in `~/.unigrab/history.db` plus duplicate URL/format detection.
- **Configurable Download Folder**: Choose and save your target download folder from Settings.
- **Security Controls**:
  - Localhost-only binding by default (`127.0.0.1`)
  - `http://` and `https://` URL validation + SSRF private/loopback IP blocking
  - Sanitized filenames & path-traversal protection
  - Same-origin / CSRF protection on mutating API endpoints

---

## Roadmap (Planned)

Features not yet implemented in `v1.0.0`:
- Bandwidth / speed throttling
- Multi-language UI support
- Browser extension integration
- Optional LAN access with authentication

---

## Documentation

- [Installation Guide](docs/installation.md)
- [Features Overview](docs/features.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Security Policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)

---

## FAQ

**Q: Why a local engine instead of a hosted website?**  
A: Cloud servers often get blocked by video platforms (e.g., YouTube bot checks on datacenter IPs) and have bandwidth/storage limits. Running locally uses your own PC and residential IP, with files saved directly to your storage.

**Q: Do I need FFmpeg?**  
A: `yt-dlp` works without FFmpeg for basic formats, but FFmpeg is recommended for MP3 extraction and merging high-resolution (1080p/4K) video + audio streams.

**Q: How do I run tests?**  
```bash
node --check web/script.js
python3 -m unittest discover -s tests -v
```

---

## License

[MIT](LICENSE)
