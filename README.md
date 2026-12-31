# UniGrab — All-in-One Local Downloader

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Security: Localhost-Only](https://img.shields.io/badge/Security-Localhost--Only-blue.svg)](SECURITY.md)

**UniGrab** is a self-hosted, open-source download manager powered by a local **FastAPI + Uvicorn** Python engine (`http://127.0.0.1:8000`) and a modern **Dark/Light SaaS browser dashboard**.

No cloud hosting, external database, paid API, or user account is required — every download, queue item, file, and SQLite history record stays on your own machine.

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

> **Important (YouTube Sign-In / Bot Check):**  
> If YouTube asks to sign in, **use Firefox only** for Browser Cookies:  
> 1. Sign into YouTube in **Firefox**.  
> 2. In UniGrab **Settings → Browser Cookies**, select **Firefox** and click **Save Settings**.  
> *(Chrome and Edge lock their cookie database on Windows while open; Firefox works seamlessly without closing the browser.)*

## Mobile Setup (Android & iPhone)

- **Android (Standalone via Termux — No PC needed):**
  ```bash
  git clone https://github.com/ishant-sec/unigrab.git && cd unigrab && chmod +x termux-setup.sh && ./termux-setup.sh
  ```
- **Android / iPhone (via PC Wi-Fi):** Run `python main.py --lan` on your PC, open the printed `Network URL` on your phone, and enter the **Guest PIN**.
- Full guide: [Mobile Setup Guide](docs/mobile.md)

---

## Features

- **SaaS Browser Dashboard**: Sidebar navigation (*Dashboard, Active Downloads, Download History, Downloaded Files, Statistics, Settings, About*), Dark (`#0B1120`) & Light themes, Electric Blue (`#2563EB`) accents, skeleton loaders, toast notifications, and responsive mobile layout.
- **Smart URL System**: Single & batch multi-line URLs, real SVG brand platform tabs (**YouTube, Instagram, Facebook, X / Dailymotion, Direct HTTP/HTTPS**), URL inspection (thumbnail, title, duration, available resolutions, estimated size), duplicate detection, clipboard paste & clear.
- **Advanced Download Engine**:
  - `yt-dlp` + optional **FFmpeg** for Video (`MP4` / `Original`, up to `4K`), Audio (`MP3` / `Original`), Subtitles, Thumbnails, and Playlists.
  - `HTTPX` streaming for direct files, images, and documents with Range resume support.
  - Real-time progress via **Server-Sent Events (SSE)**, configurable concurrency, automatic retries, bandwidth speed limit, pause/resume/cancel/retry.
- **File & History Management**:
  - Auto-organized folders (`Videos/`, `Audio/`, `Images/`, `Documents/`), safe filename sanitization, collision handling, storage statistics.
  - Persistent **SQLite** history (`~/.unigrab/history.db`) with search, filter, sort, retention pruning, and **JSON/CSV export**.
- **Security**:
  - Binds to `127.0.0.1` by default (LAN mode disabled by default and requires PIN session auth).
  - SSRF protection (blocks `http`/`https` non-public targets, localhost, private/reserved IPs, and DNS rebinding).
  - Host & Origin validation, CSRF token enforcement, per-IP rate limiting, and path traversal prevention.

---

## Testing

```bash
node --check frontend/app.js
python3 -m unittest discover -s tests -v
```

---

## License

[MIT](LICENSE)
