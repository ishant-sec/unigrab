#!/usr/bin/env bash
set -e

echo "Installing UniGrab dependencies for Android Termux..."
pkg update -y
pkg install -y python ffmpeg git

if command -v termux-setup-storage >/dev/null 2>&1; then
  termux-setup-storage || true
fi

cd "$(dirname "$0")"
pip install -r requirements.txt

echo ""
echo "UniGrab Mobile Setup Complete!"
echo "Open http://127.0.0.1:8000 in your mobile browser."
python main.py
