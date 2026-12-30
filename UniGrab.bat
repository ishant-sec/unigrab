@echo off
cd /d "%~dp0"
python -c "import fastapi, uvicorn, httpx, pydantic, yt_dlp" 2>nul || pip install -r requirements.txt
python main.py
pause
