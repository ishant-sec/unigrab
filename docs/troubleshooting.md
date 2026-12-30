# Troubleshooting

## `yt-dlp` not found or outdated
Update `yt-dlp` inside your Python environment:
```bash
pip install -U yt-dlp
```

## MP3 or 1080p/4K video fails to merge
Make sure **FFmpeg** is installed and available on your `PATH`:
```bash
ffmpeg -version
```

## Port 8000 is already in use
Start UniGrab on a different port:
```bash
python3 main.py --port 8085
```

## YouTube asks to sign in / bot check
Some networks or datacenter IPs trigger YouTube bot checks. UniGrab runs on your **local PC** using your residential connection, which avoids most cloud-IP blocks. If needed, update `yt-dlp` to the latest version.

## Where are files and history saved?
- Downloads: Configurable in Dashboard Settings (default `~/Downloads/UniGrab`).
- History DB: `~/.unigrab/history.db`.
