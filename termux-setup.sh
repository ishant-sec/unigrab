#!/usr/bin/env bash
set -e

echo "Installing UniGrab dependencies for Android Termux (fast pure-Python wheels)..."
pkg update -y
pkg install -y python ffmpeg git

if [ ! -d "$HOME/storage" ] && command -v termux-setup-storage >/dev/null 2>&1; then
  termux-setup-storage || true
fi

cd "$(dirname "$0")"
pip install --no-cache-dir "pydantic==1.10.21" "fastapi>=0.115.0" "uvicorn>=0.30.0" "httpx>=0.27.0" "yt-dlp>=2024.10.0"

echo ""
echo "UniGrab Mobile Setup Complete!"
echo "Open http://127.0.0.1:8000 in your mobile browser."
python main.py
