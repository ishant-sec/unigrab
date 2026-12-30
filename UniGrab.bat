@echo off
cd /d "%~dp0"
python -c "import yt_dlp" 2>nul || pip install yt-dlp
python -m unigrab desktop --port 8090
pause
