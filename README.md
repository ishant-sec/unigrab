# UniGrab — Self-Hosted Local Media Downloader

**UniGrab** is a fast, secure, self-hosted **All-in-One Media Downloader** that runs locally on your own PC (`http://127.0.0.1:8000`) with a modern Dark/Light Web Dashboard and CLI.

No cloud server, no API keys, no rate limits — downloads are processed locally and saved directly to your PC.

## Features
- **All-in-One Downloads:** Video (`360p` / `480p` / `720p` / `1080p` / `4K`), Audio (`MP3`), Images, Direct Files, Playlists, and Batch URLs.
- **Live Download Manager:** Real-time progress bar, download speed (`MB/s`), ETA, **Pause / Resume**, **Cancel**, **Retry**, and local Download History.
- **Modern Web UI:** Dark & Light themes, mobile-responsive layout, and configurable Download Folder / Max File Size.
- **1,000+ Platforms:** YouTube, Instagram, Facebook, Dailymotion, TikTok, X (Twitter), Reddit, SoundCloud, Google Drive direct links, and direct media URLs.
- **Security Built-In:**
  - Localhost-only (`127.0.0.1:8000`) by default (`--lan` required for Wi-Fi access).
  - SSRF protection (blocks `localhost`, private/loopback/link-local IPs & unsafe schemes).
  - Path traversal protection, filename sanitization, non-overwriting saves, CSRF token & Host header validation.

## Quick Start

### Windows (PowerShell / Double-Click)
```powershell
git clone https://github.com/ishant-sec/unigrab.git
cd unigrab
pip install -r requirements.txt
python main.py
```
*(Or simply double-click **`UniGrab.bat`**!)*

### Linux / macOS
```bash
git clone https://github.com/ishant-sec/unigrab.git
cd unigrab
pip3 install -r requirements.txt
python3 main.py
```

When started, your terminal displays:
```text
Local Engine Started ✅
Local URL   : http://127.0.0.1:8000
Save Folder : /path/to/unigrab/downloads
```

## CLI Commands
```bash
python main.py                                    # Start Local Engine & open http://127.0.0.1:8000
python -m unigrab serve --port 8000               # Start server only (localhost)
python -m unigrab serve --port 8000 --lan         # Share on local Wi-Fi
python -m unigrab inspect "https://..."           # List available video/audio formats
python -m unigrab download "https://..." --audio  # Download MP3 audio via CLI
```
