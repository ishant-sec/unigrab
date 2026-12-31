#!/usr/bin/env bash
set -e

echo "Installing UniGrab dependencies for Android Termux..."
pkg update -y
pkg install -y python ffmpeg git

if [ ! -d "$HOME/storage" ] && command -v termux-setup-storage >/dev/null 2>&1; then
  termux-setup-storage || true
fi

if command -v getprop >/dev/null 2>&1; then
  export ANDROID_API_LEVEL="$(getprop ro.build.version.sdk 2>/dev/null || echo 24)"
fi

cd "$(dirname "$0")"
if ! pip install -r requirements.txt; then
  echo "Installing build tools for Termux (rust/binutils) and retrying..."
  pkg install -y rust binutils
  pip install -r requirements.txt
fi

echo ""
echo "UniGrab Mobile Setup Complete!"
echo "Open http://127.0.0.1:8000 in your mobile browser."
python main.py
