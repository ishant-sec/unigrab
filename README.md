# UniGrab — All-in-One Video & Audio Downloader

**Live Web App (No Install Required):** https://ishant-sec.github.io/unigrab/

Paste any link from **YouTube, Instagram, Facebook, Dailymotion, TikTok, X (Twitter), Reddit, Vimeo, SoundCloud**, and **1,000+ supported sites** to inspect available formats (`1080p`, `720p`, `480p`, `MP3 / M4A`) and download in 1 click.

## Features
- **Universal Link Support:** Works across YouTube, Instagram Reels/Posts, Facebook Videos, Dailymotion, TikTok, X/Twitter, Reddit, SoundCloud & 1,000+ sites (powered by `yt-dlp`).
- **Format Picker:** Preview title, thumbnail, duration, uploader, and choose exact video quality or Audio-only (`MP3 / M4A`).
- **Web Dashboard + CLI:** Run as a sleek local web app (`http://127.0.0.1:8090/`) or directly from terminal.
- **Cross-Platform:** Works on **Windows**, **macOS**, and **Linux** (`UniGrab.bat` / `launch.sh`).
- **Recent History:** Saves your recently inspected links locally in your browser.

## Quick Start

### Windows (PowerShell / Double-Click)
```powershell
git clone https://github.com/ishant-sec/unigrab.git
cd unigrab
pip install -e .
python -m unigrab desktop --port 8090
```
*(Or simply double-click **`UniGrab.bat`**!)*

### Linux / macOS
```bash
git clone https://github.com/ishant-sec/unigrab.git
cd unigrab
pip3 install -e .
python3 -m unigrab desktop --port 8090
```

## CLI Commands
```bash
python -m unigrab desktop --port 8090             # Start Web UI & open browser
python -m unigrab serve --port 8090               # Start Web server only
python -m unigrab inspect "https://..."           # List available video/audio formats
python -m unigrab download "https://..."          # Download best video
python -m unigrab download "https://..." --audio  # Download audio only
```

## Optional (`ffmpeg`)
For merging 1080p/4K adaptive streams and converting audio to `.mp3`, install `ffmpeg`:
- **Windows:** `winget install Gyan.FFmpeg`
- **macOS:** `brew install ffmpeg`
- **Ubuntu/Debian:** `sudo apt install ffmpeg`
