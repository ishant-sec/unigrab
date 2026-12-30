#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
python3 -c "import yt_dlp" 2>/dev/null || pip3 install yt-dlp
python3 -m unigrab desktop --port 8090
